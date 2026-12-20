"""The sessions contract: the state of the active session over its store."""
import json
import logging
import os
from datetime import datetime
from pathlib import Path
from typing import Optional, cast

import pandas as pd

from camtrap_verify.modules.sessions.domain.shapes import RecentEntry, RecentSession
from camtrap_verify.modules.camtrapdp.domain.ports import CamtrapService
from camtrap_verify.modules.media.domain.paths import is_remote_path
from camtrap_verify.modules.media.domain.ports import MediaService
from camtrap_verify.modules.sessions.domain.ports import SessionArchive, SessionExport, SessionLeftOut, SessionBackupService, SessionLibraryService, SessionService, SessionStore
from camtrap_verify.modules.sessions.domain.records import (
    DEFAULT_CLASSIFIED_BY,
    MAX_RECENT_SESSIONS,
    clean_session_name,
    folder_name_of,
    folders_of,
    is_folder_name,
)
from camtrap_verify.shared.errors import NOT_LOADED, AppError, NoSession
from camtrap_verify.shared.tables import Tables
from camtrap_verify.modules.sessions.domain.shapes import AppState, RecentSession, RelinkStatus, SessionConfig, SessionName

logger = logging.getLogger(__name__)


class SessionUseCases(SessionService, SessionLibraryService, SessionBackupService):
    def __init__(self, store: SessionStore, camtrap: CamtrapService, media: MediaService) -> None:
        self._store = store
        self._camtrap = camtrap
        self._media = media
        self.state: dict = {}
        self._revision = 0

    # ── Readers ───────────────────────────────────────────────────────────

    def session_dir(self) -> Optional[Path]:
        return self.state.get("session_dir")

    def revision(self) -> int:
        return self._revision

    def config(self) -> Optional[SessionConfig]:
        return self.state.get("config")

    def candidates(self) -> Optional[pd.DataFrame]:
        return self.state.get("candidates")

    def loaded_candidates(self) -> pd.DataFrame:
        candidates = self.candidates()
        if candidates is None:
            raise AppError(400, NOT_LOADED)
        return candidates

    def loaded_config(self) -> SessionConfig:
        config = self.config()
        if config is None:
            raise AppError(400, NOT_LOADED)
        return config

    def rejected_media(self) -> set[str]:
        return self.state.get("rejected_media", set())

    def _open_dir(self) -> Path:
        """The folder of the session in use; a ``NoSession`` when there is none."""
        sd = self.session_dir()
        if sd is None:
            raise NoSession(400, "No hay sesión activa. POST /api/setup primero.")
        return sd

    def paths(self) -> dict[str, Path]:
        sd = self.session_dir()
        if sd is None:
            raise NoSession(400, "No hay sesión activa. POST /api/setup primero.")
        return folders_of(sd)

    def tables(self) -> Tables:
        return self._store.tables(self._open_dir())

    def decisions(self) -> Tables:
        return self._store.tables(self.paths()["decisions"])

    def outputs(self) -> Tables:
        return self._store.tables(self.paths()["occupancy_out"])

    def has_outputs(self) -> bool:
        return self._store.has_contents(self.paths()["occupancy_out"])

    def mark(self, marker: str, text: str = "") -> None:
        self._store.mark(self._open_dir(), marker, text)

    def unmark(self, marker: str) -> None:
        self._store.unmark(self._open_dir(), marker)

    def marked(self, marker: str) -> bool:
        sd = self.session_dir()
        return sd is not None and self._store.marked(sd, marker)

    def default_output_dir(self) -> Path:
        return self._store.default_output_dir()

    # ── Photos ────────────────────────────────────────────────────────────

    def state_summary(self) -> AppState:
        config = self.config()
        if config is None:
            return {"ready": False, "default_output_dir": str(self.default_output_dir())}
        return {
            "ready": True,
            "config": config,
            "default_output_dir": str(self.default_output_dir()),
            "session_dir": str(self.session_dir()),
            "relink": self.relink_status(),
        }

    # ── Opening and making sessions ───────────────────────────────────────

    def create(self, base_out: Optional[Path], config: SessionConfig, candidates: pd.DataFrame, exclusions: pd.DataFrame) -> Path:
        base_out = base_out or self.default_output_dir()
        sd = self._store.create_folder(base_out)
        config["output_dir"] = str(base_out)
        config["session_dir"] = str(sd)
        self._store.write_config(sd, config)
        self._store.write_manifest(sd, candidates, exclusions)
        self._store.write_pointer(sd)
        self._revision += 1
        self.state["session_dir"] = sd
        self.state["config"] = config
        self.state["candidates"] = candidates
        self.state["rejected_media"] = set()
        self._record_recent(sd)
        logger.info("Session initialized: %s (%d candidates)", sd, len(candidates))
        return sd

    def open(self, session_dir: Path) -> None:
        sd = session_dir
        logger.info("Loading session from %s", sd)
        if not self._store.has_config(sd) or not self._store.has_manifest(sd):
            logger.warning("Invalid session directory (missing config or manifest): %s", sd)
            raise AppError(400, f"No es una sesión válida: faltan config.json o candidate_manifest.csv en {sd}")
        try:        # all of it is read before the active session is touched
            config = self._store.read_config(sd)
            candidates = self._store.read_manifest(sd)
            rejected = self._store.read_rejected(sd)
        except Exception as exc:
            logger.warning("Could not read the session %s", sd, exc_info=True)
            raise AppError(400, f"No se puede leer la sesión de {sd}: {exc}") from exc
        self._revision += 1
        self.state["session_dir"] = sd
        self.state["config"] = config
        self.state["candidates"] = candidates
        self.state["rejected_media"] = rejected
        self._store.write_pointer(sd)
        self._record_recent(sd)
        logger.info("Session loaded: %s (%d candidates, %d rejected)",
                    sd, len(self.state["candidates"]), len(self.state["rejected_media"]))

    def open_existing(self, session_dir: str) -> Path:
        sd = Path(session_dir)
        if not self._store.is_dir(sd):
            logger.warning("Session directory not found: %s", sd)
            raise AppError(400, f"Directorio no encontrado: {sd}")
        self.open(sd)
        return sd

    def reload(self) -> None:
        """Runs when the app starts: a session that cannot be read is left aside, never an error."""
        try:        # all of it is read before the active session is touched
            sd = self._store.read_pointer()
            if sd is None:
                logger.debug("No previous session file found")
                return
            if not self._store.has_config(sd):
                logger.warning("Last session dir no longer valid (missing config): %s", sd)
                return
            logger.info("Rehydrating last session from %s", sd)
            config = self._store.read_config(sd)
            if not isinstance(config, dict):
                raise ValueError("config.json does not hold the settings of a session")
            candidates = self._store.read_manifest(sd) if self._store.has_manifest(sd) else None
            rejected = self._store.read_rejected(sd)
        except Exception:
            logger.warning("Could not read the last session: the app starts without it", exc_info=True)
            return
        self._revision += 1
        self.state["session_dir"] = sd
        self.state["config"] = config
        if candidates is not None:
            self.state["candidates"] = candidates
        self.state["rejected_media"] = rejected

    def recent(self) -> list[RecentSession]:
        """Entries whose directory or config.json have since disappeared are dropped."""
        entries = self._store.read_recent()
        valid: list[RecentSession] = []
        for entry in entries:
            try:
                config = self._store.read_config(Path(entry["session_dir"]))
            except (OSError, json.JSONDecodeError):
                continue
            valid.append({
                "session_dir":    entry["session_dir"],
                "last_opened":    entry["last_opened"],
                "session_name":   config.get("session_name", "") or "",
                "target_species": config.get("target_species", []),
                "study_start":    config.get("study_start"),
                "study_end":      config.get("study_end"),
            })
        if len(valid) != len(entries):
            self._store.write_recent([{"session_dir": v["session_dir"], "last_opened": v["last_opened"]} for v in valid])
        return valid

    def _record_recent(self, sd: Path) -> None:
        entries = [e for e in self._store.read_recent() if e["session_dir"] != str(sd)]
        entries.insert(0, {"session_dir": str(sd), "last_opened": datetime.now().isoformat()})
        self._store.write_recent(entries[:MAX_RECENT_SESSIONS])

    # ── Changing the session ──────────────────────────────────────────────

    def save_config(self) -> None:
        self._store.write_config(self._open_dir(), self.loaded_config())

    def rename(self, session_dir: str, name: str) -> SessionName:
        """Only the active session or a recent one can be renamed, so this cannot be used to write
        ``config.json`` files elsewhere."""
        active = self.state.get("session_dir")
        target = Path(session_dir) if session_dir else active
        if target is None:
            raise NoSession(400, "No hay sesión activa.")
        known = {os.path.normcase(str(Path(cast(str, e["session_dir"])))) for e in self._store.read_recent()}
        if active is not None:
            known.add(os.path.normcase(str(Path(active))))
        if os.path.normcase(str(Path(target))) not in known:
            raise AppError(400, f"No es una sesión conocida: {target}")
        cfg_file = Path(target) / "config.json"
        try:
            config = self._store.read_config(Path(target))
        except (OSError, json.JSONDecodeError) as exc:
            raise AppError(400, f"No se puede leer {cfg_file}: {exc}") from exc
        clean = clean_session_name(name)
        config["session_name"] = clean
        self._store.write_config(Path(target), config)
        if active is not None and os.path.normcase(str(Path(active))) == os.path.normcase(str(Path(target))):
            current = self.state.get("config")
            if current is not None:
                current["session_name"] = clean
        logger.info("Session %s renamed to %r", target, clean)
        return {"session_dir": str(target), "session_name": clean}

    def set_classified_by(self, value: str) -> str:
        """One value per session; an empty one goes back to the default label."""
        if self.config() is None or self.session_dir() is None:
            raise NoSession(400, "No hay sesión activa.")
        clean = " ".join((value or "").split()) or DEFAULT_CLASSIFIED_BY
        self.loaded_config()["classified_by"] = clean
        self.save_config()
        logger.info("Session %s: classified_by set to %r", self.session_dir(), clean)
        return clean

    def relink(self, camtrap_dir: str, image_base_dir: str, flat_search: bool) -> RelinkStatus:
        config = self.config()
        if config is None:
            raise NoSession(400, "No hay sesión activa.")
        folder = Path(camtrap_dir)
        if not self._store.is_dir(folder):
            raise AppError(400, f"Directorio no encontrado: {folder}")
        if image_base_dir and not self._store.is_dir(Path(image_base_dir)):
            raise AppError(400, f"Directorio de imágenes no encontrado: {image_base_dir}")
        expected = config.get("dataset_fingerprint")
        actual = self._camtrap.fingerprint(folder)
        if actual is None:
            raise AppError(400, "La carpeta no contiene un CamtrapDP válido (falta deployments).")
        if expected and actual != expected:
            raise AppError(400, "Esa carpeta contiene un dataset distinto al de la sesión (las deployments no coinciden).")
        self._update_paths(str(folder), image_base_dir, flat_search)
        return self.relink_status()

    def _update_paths(self, camtrap_dir: str, image_base_dir: str, flat_search: bool) -> None:
        config = self.config()
        if config is None or self.session_dir() is None:
            raise NoSession(400, "No hay sesión activa.")
        config["camtrap_dir"] = camtrap_dir
        config["image_base_dir"] = image_base_dir
        config["flat_search"] = flat_search
        self.save_config()
        self._media.forget()                                  # listings of the old folders are stale
        self._revision += 1
        logger.info("Session relinked: camtrap_dir=%s image_base_dir=%s flat=%s", camtrap_dir, image_base_dir, flat_search)

    def relink_status(self) -> RelinkStatus:
        """A session opened on another computer (or after moving the data) keeps the original absolute
        paths; the frontend uses this to ask for the right folders before anything needs them."""
        config = self.config() or {}
        camtrap_dir = cast(str, config.get("camtrap_dir", ""))
        image_base_dir = cast(str, config.get("image_base_dir", "") or "")
        camtrap_ok = bool(camtrap_dir) and self._camtrap.resource(Path(camtrap_dir), "observations") is not None
        image_dir_ok = (not image_base_dir) or self._store.is_dir(Path(image_base_dir))

        # A few candidate photos: catches absolute filePaths from another computer even when no
        # images folder is configured. Remote addresses (e.g. TRAPPER URLs) are looked up in the
        # images folder when there is one, as the gallery does; without one they are fetched on
        # demand and skipped here.
        sample_ok: Optional[bool] = None
        candidates = self.candidates()
        if candidates is not None and not candidates.empty and camtrap_ok and image_dir_ok:
            sample = candidates.drop_duplicates("mediaID")
            if not image_base_dir:
                sample = sample[~sample["filePath"].astype(str).map(is_remote_path)]
            sample = sample.head(10)
            if len(sample):
                fallback = Path(image_base_dir) if image_base_dir else Path(camtrap_dir)
                resolver = self._media.locator(image_base_dir, fallback, bool(config.get("flat_search", False)),
                                               self._media.extra_bases(camtrap_dir, image_base_dir))
                found = 0
                for r in sample.itertuples():
                    path = resolver.resolve(str(r.filePath), str(getattr(r, "deploymentID", "")),
                                            str(getattr(r, "fileName", "")))
                    if self._store.is_file(path):
                        found += 1
                sample_ok = found > 0
        images_ok = image_dir_ok and sample_ok is not False
        return {
            "camtrap_dir_ok": camtrap_ok,
            "images_ok": images_ok,
            "needs_relink": not (camtrap_ok and images_ok),
            "camtrap_dir": camtrap_dir,
            "image_base_dir": image_base_dir,
            "flat_search": bool(config.get("flat_search", False)),
        }

    def auto_relink(self) -> RelinkStatus:
        status = self.relink_status()
        config = self.config() or {}
        fp = config.get("dataset_fingerprint")
        if not status["needs_relink"] or not fp:
            return status
        current = self.session_dir()
        for entry in self._store.read_recent():
            other = Path(cast(str, entry.get("session_dir", "")))
            if current is not None and other == current:
                continue
            try:
                other_cfg = self._store.read_config(other)
            except (OSError, ValueError):
                continue
            cdir = other_cfg.get("camtrap_dir", "")
            if cdir and self._store.is_dir(Path(cast(str, cdir))) and self._camtrap.fingerprint(Path(cast(str, cdir))) == fp:
                self._update_paths(cast(str, cdir), cast(str, other_cfg.get("image_base_dir", "") or ""),
                                   bool(other_cfg.get("flat_search", False)))
                return self.relink_status()
        return status

    def add_rejected_media(self, media_ids: list[str]) -> set[str]:
        rm = self.state.setdefault("rejected_media", set())
        rm.update(media_ids)
        self._persist_rejected(rm)
        logger.info("Rejected %d media IDs (total rejected: %d)", len(media_ids), len(rm))
        return rm

    def discard_rejected_media(self, media_ids: list[str]) -> None:
        rm = self.rejected_media()
        for m in media_ids:
            rm.discard(m)
        self.state["rejected_media"] = rm
        self._persist_rejected(rm)
        logger.info("Unrejected %d media IDs (total rejected: %d)", len(media_ids), len(rm))

    def _persist_rejected(self, rm: set[str]) -> None:
        sd = self.session_dir()
        if sd is not None:
            self._store.write_rejected(sd, rm)

    # ── Export and import ─────────────────────────────────────────────────

    def export_zip(self) -> tuple[str, bytes]:
        sd = self.session_dir()
        if sd is None:
            raise NoSession(400, "No hay sesión activa.")
        name = clean_session_name(cast("str | None", (self.config() or {}).get("session_name"))) or sd.name
        safe = "".join(c if c.isalnum() or c in "-_." else "_" for c in name) or "session"
        return f"{safe}.zip", self._store.export_zip(sd)

    def import_zip(self, zip_path: str) -> Path:
        dest = self._store.extract_zip(zip_path, self.default_output_dir())
        try:
            self.open(dest)
        except AppError:
            self._store.remove_folder(dest)
            raise
        except Exception:
            # a manifest the app cannot read (columns missing, wrong format): refuse it cleanly
            logger.exception("Imported session could not be loaded: %s", dest)
            self._store.remove_folder(dest)
            raise AppError(400, "El ZIP contiene una sesión que no se puede abrir (el candidate_manifest.csv no es válido).")
        return dest

    # ── Backup ────────────────────────────────────────────────────────────

    def export_recent(self) -> SessionExport:
        archives: list[SessionArchive] = []
        left_out: list[SessionLeftOut] = []
        taken: set[str] = set()
        for entry in self.recent():
            session_dir = Path(entry["session_dir"])
            folder = self._unused(folder_name_of(session_dir.name), taken)
            try:
                data = self._store.export_zip(session_dir)
            except (AppError, OSError):
                logger.warning("A session left out of the backup, it cannot be read: %s", session_dir, exc_info=True)
                left_out.append(SessionLeftOut(folder, "unreadable"))
                continue
            taken.add(folder.lower())
            archives.append(SessionArchive(folder, cast(str, entry["session_name"]), data))
        return SessionExport(archives, left_out)

    @staticmethod
    def _unused(name: str, taken: set[str]) -> str:
        candidate, number = name, 1
        while candidate.lower() in taken:
            number += 1
            candidate = f"{name[:100 - len(str(number)) - 1]}-{number}"
        return candidate

    def check_zip(self, data: bytes) -> None:
        self._store.check_zip(data)

    def session_folder_state(self, folder: str) -> str:
        if not is_folder_name(folder):
            return "other"
        return self._store.folder_state(self.default_output_dir() / folder)

    def restore_session(self, folder: str, data: bytes, replace: bool) -> str:
        if not is_folder_name(folder):
            raise AppError(400, "El nombre de la carpeta de la sesión no es válido.")
        dest = self.default_output_dir() / folder
        active = self.state.get("session_dir")
        if replace and active is not None and self._store.same_folder(Path(active), dest):
            return "kept"                          # the session that is open is not swapped under the user
        return self._store.restore_zip(data, dest, replace)

    def remember_restored(self, folders: list[str]) -> None:
        out = self.default_output_dir()
        previous = self._store.read_recent()
        known = {os.path.normcase(cast(str, e["session_dir"])) for e in previous}
        now = datetime.now().isoformat()
        fresh: list[RecentEntry] = []
        for folder in folders:
            path = str(out / folder)
            if is_folder_name(folder) and os.path.normcase(path) not in known:
                known.add(os.path.normcase(path))
                fresh.append({"session_dir": path, "last_opened": now})
        if fresh:
            fresh = fresh[:MAX_RECENT_SESSIONS]            # a backup lists the most recent first: if it holds more than the list does, those stay
            self._store.write_recent(previous[:MAX_RECENT_SESSIONS - len(fresh)] + fresh)
