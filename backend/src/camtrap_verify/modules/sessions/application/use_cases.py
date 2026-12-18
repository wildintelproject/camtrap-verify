"""The sessions contract: the state of the active session over its store."""
import hashlib
import json
import logging
import os
from datetime import datetime
from pathlib import Path
from typing import Optional

import pandas as pd

from camtrap_verify.modules.camtrapdp.domain.ports import CamtrapService
from camtrap_verify.modules.media.domain.paths import count_boxes, is_remote_path
from camtrap_verify.modules.media.domain.ports import MediaLocator, MediaService
from camtrap_verify.modules.sessions.domain.ports import Photo, SessionService, SessionStore
from camtrap_verify.modules.sessions.domain.records import (
    DEFAULT_CLASSIFIED_BY,
    MAX_RECENT_SESSIONS,
    clean_session_name,
    folders_of,
)
from camtrap_verify.shared.errors import AppError
from camtrap_verify.shared.tables import Tables

logger = logging.getLogger(__name__)


class SessionUseCases(SessionService):
    def __init__(self, store: SessionStore, camtrap: CamtrapService, media: MediaService) -> None:
        self._store = store
        self._camtrap = camtrap
        self._media = media
        self.state: dict = {}

    # ── Readers ───────────────────────────────────────────────────────────

    def session_dir(self) -> Optional[Path]:
        return self.state.get("session_dir")

    def config(self) -> Optional[dict]:
        return self.state.get("config")

    def candidates(self) -> Optional[pd.DataFrame]:
        return self.state.get("candidates")

    def rejected_media(self) -> set[str]:
        return self.state.get("rejected_media", set())

    def paths(self) -> dict[str, Path]:
        sd = self.session_dir()
        if sd is None:
            raise AppError(400, "No hay sesión activa. POST /api/setup primero.")
        return folders_of(sd)

    def tables(self) -> Tables:
        self.paths()
        return self._store.tables(self.session_dir())

    def decisions(self) -> Tables:
        return self._store.tables(self.paths()["decisions"])

    def outputs(self) -> Tables:
        return self._store.tables(self.paths()["occupancy_out"])

    def has_outputs(self) -> bool:
        return self._store.has_contents(self.paths()["occupancy_out"])

    def mark(self, marker: str, text: str = "") -> None:
        self._store.mark(self.session_dir(), marker, text)

    def unmark(self, marker: str) -> None:
        self._store.unmark(self.session_dir(), marker)

    def marked(self, marker: str) -> bool:
        sd = self.session_dir()
        return sd is not None and self._store.marked(sd, marker)

    def default_output_dir(self) -> Path:
        return self._store.default_output_dir()

    # ── Photos ────────────────────────────────────────────────────────────

    def resolver(self) -> Optional[MediaLocator]:
        """One listing per photo folder, kept while the session and where its photos are looked up
        stay the same (opening another session or relinking the folders makes a new one)."""
        config = self.config()
        if config is None:
            return None
        image_base_dir = config.get("image_base_dir", "") or ""
        camtrap_dir = config.get("camtrap_dir", "")
        flat_search = bool(config.get("flat_search", False))
        key = (str(self.session_dir()), camtrap_dir, image_base_dir, flat_search)
        cur = self.state.get("_resolver")
        if cur is None or cur[0] != key:
            fallback = Path(image_base_dir) if image_base_dir else Path(camtrap_dir or ".")
            locator = self._media.locator(image_base_dir, fallback, flat_search,
                                          self._media.extra_bases(camtrap_dir, image_base_dir))
            cur = (key, locator, {})
            self.state["_resolver"] = cur
        return cur[1]

    def resolve_image_path(self, media_id: str) -> Optional[Path]:
        row = self.media_lookup(media_id)
        if row is None:
            return None
        resolver = self.resolver()
        cache = self.state["_resolver"][2]
        if media_id not in cache:
            cache[media_id] = resolver.resolve(str(row["filePath"]), str(row.get("deploymentID", "")),
                                               str(row.get("fileName", "")))
        return cache[media_id]

    def state_summary(self) -> dict:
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

    def photo(self, media_id: str, observation_id: Optional[str], boxes: bool) -> Photo:
        if self.candidates() is None:
            raise AppError(404, "No data loaded")
        if self.media_lookup(media_id) is None:
            logger.warning("Image not found: mediaId=%s", media_id)
            raise AppError(404, f"Media {media_id} not found")
        file_path = self.resolve_image_path(media_id)
        try:
            stat_result = self._store.stat(file_path)
        except FileNotFoundError:
            logger.warning("Image file missing on disk: %s", file_path)
            raise AppError(404, f"File not found: {file_path}")
        except PermissionError:
            logger.warning("Permission denied reading image file: %s", file_path)
            raise AppError(403, "Permiso denegado. Revisa los permisos de acceso de la aplicación.")
        if boxes and observation_id:
            raw = self.observation_boxes(observation_id)
            if count_boxes(raw):
                try:
                    content, media_type = self._media.with_boxes(file_path, json.loads(raw))
                    return Photo(file_path, stat_result, content, media_type)
                except Exception:                   # unreadable or unsupported image: fall back to the file
                    logger.warning("Could not draw boxes on %s; serving the original", file_path, exc_info=True)
        return Photo(file_path, stat_result)

    def media_lookup(self, media_id: str) -> Optional[dict]:
        """Built once per loaded manifest (a pandas scan of every candidate per image request does not
        scale to archives of millions of rows). The first row of a mediaID wins."""
        candidates = self.candidates()
        if candidates is None:
            return None
        idx = self.state.get("_media_index")
        if idx is None or idx[0] is not candidates:
            first = candidates.drop_duplicates("mediaID")
            cols = [c for c in ("filePath", "deploymentID", "fileName") if c in first.columns]
            records = first[["mediaID"] + cols].to_dict("records")
            idx = (candidates, {str(r["mediaID"]): r for r in records})
            self.state["_media_index"] = idx
        return idx[1].get(media_id)

    def observation_boxes(self, observation_id: str) -> Optional[str]:
        candidates = self.candidates()
        if candidates is None or "bboxes" not in candidates.columns:
            return None
        idx = self.state.get("_box_index")
        if idx is None or idx[0] is not candidates:
            with_boxes = candidates[candidates["bboxes"].notna() & (candidates["bboxes"].astype(str) != "")]
            with_boxes = with_boxes.drop_duplicates("observationID")
            idx = (candidates, dict(zip(with_boxes["observationID"].astype(str), with_boxes["bboxes"])))
            self.state["_box_index"] = idx
        return idx[1].get(observation_id)

    def image_token(self) -> str:
        config = self.config() or {}
        raw = "|".join(str(x) for x in (
            self.session_dir(), config.get("camtrap_dir", ""), config.get("image_base_dir", ""),
            config.get("flat_search", False),
        ))
        return hashlib.sha1(raw.encode()).hexdigest()[:10]

    # ── Opening and making sessions ───────────────────────────────────────

    def create(self, base_out: Optional[Path], config: dict, candidates: pd.DataFrame, exclusions: pd.DataFrame) -> Path:
        base_out = base_out or self.default_output_dir()
        sd = self._store.create_folder(base_out)
        config["output_dir"] = str(base_out)
        config["session_dir"] = str(sd)
        self._store.write_config(sd, config)
        self._store.write_manifest(sd, candidates, exclusions)
        self._store.write_pointer(sd)
        self.state["session_dir"] = sd
        self.state["config"] = config
        self.state["candidates"] = candidates
        self.state.pop("_resolver", None)                     # a new session: new listings of the photo folders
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
        self.state["session_dir"] = sd
        self.state["config"] = self._store.read_config(sd)
        self.state.pop("_resolver", None)
        self.state["candidates"] = self._store.read_manifest(sd)
        self.state["rejected_media"] = self._store.read_rejected(sd)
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
        sd = self._store.read_pointer()
        if sd is None:
            logger.debug("No previous session file found")
            return
        if not self._store.has_config(sd):
            logger.warning("Last session dir no longer valid (missing config): %s", sd)
            return
        logger.info("Rehydrating last session from %s", sd)
        self.state["session_dir"] = sd
        self.state["config"] = self._store.read_config(sd)
        if self._store.has_manifest(sd):
            try:
                self.state["candidates"] = self._store.read_manifest(sd)
            except Exception as exc:
                logger.warning("Could not load candidate manifest (%s): %s — skipping session", type(exc).__name__, sd)
                self.state.clear()
                return
        self.state["rejected_media"] = self._store.read_rejected(sd)

    def recent(self) -> list[dict]:
        """Entries whose directory or config.json have since disappeared are dropped."""
        entries = self._store.read_recent()
        valid: list[dict] = []
        for entry in entries:
            try:
                config = self._store.read_config(Path(entry["session_dir"]))
            except (OSError, ValueError):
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
        self._store.write_config(self.session_dir(), self.config())

    def rename(self, session_dir: str, name: str) -> dict:
        """Only the active session or a recent one can be renamed, so this cannot be used to write
        ``config.json`` files elsewhere."""
        active = self.state.get("session_dir")
        target = Path(session_dir) if session_dir else active
        if target is None:
            raise AppError(400, "No hay sesión activa.")
        known = {os.path.normcase(str(Path(e["session_dir"]))) for e in self._store.read_recent()}
        if active is not None:
            known.add(os.path.normcase(str(Path(active))))
        if os.path.normcase(str(Path(target))) not in known:
            raise AppError(400, f"No es una sesión conocida: {target}")
        cfg_file = Path(target) / "config.json"
        try:
            config = self._store.read_config(Path(target))
        except (OSError, ValueError) as exc:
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
            raise AppError(400, "No hay sesión activa.")
        clean = " ".join((value or "").split()) or DEFAULT_CLASSIFIED_BY
        self.config()["classified_by"] = clean
        self.save_config()
        logger.info("Session %s: classified_by set to %r", self.session_dir(), clean)
        return clean

    def relink(self, camtrap_dir: str, image_base_dir: str, flat_search: bool) -> dict:
        config = self.config()
        if config is None:
            raise AppError(400, "No hay sesión activa.")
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
            raise AppError(400, "No hay sesión activa.")
        config["camtrap_dir"] = camtrap_dir
        config["image_base_dir"] = image_base_dir
        config["flat_search"] = flat_search
        self.save_config()
        self._media.forget()                                  # listings of the old folders are stale
        self.state.pop("_resolver", None)
        logger.info("Session relinked: camtrap_dir=%s image_base_dir=%s flat=%s", camtrap_dir, image_base_dir, flat_search)

    def relink_status(self) -> dict:
        """A session opened on another computer (or after moving the data) keeps the original absolute
        paths; the frontend uses this to ask for the right folders before anything needs them."""
        config = self.config() or {}
        camtrap_dir = config.get("camtrap_dir", "")
        image_base_dir = config.get("image_base_dir", "") or ""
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

    def auto_relink(self) -> dict:
        status = self.relink_status()
        config = self.config() or {}
        fp = config.get("dataset_fingerprint")
        if not status["needs_relink"] or not fp:
            return status
        current = self.session_dir()
        for entry in self._store.read_recent():
            other = Path(entry.get("session_dir", ""))
            if current is not None and other == current:
                continue
            try:
                other_cfg = self._store.read_config(other)
            except (OSError, ValueError):
                continue
            cdir = other_cfg.get("camtrap_dir", "")
            if cdir and self._store.is_dir(Path(cdir)) and self._camtrap.fingerprint(Path(cdir)) == fp:
                self._update_paths(cdir, other_cfg.get("image_base_dir", "") or "",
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
        if self.session_dir() is not None:
            self._store.write_rejected(self.session_dir(), rm)

    # ── Export and import ─────────────────────────────────────────────────

    def export_zip(self) -> tuple[str, bytes]:
        sd = self.session_dir()
        if sd is None:
            raise AppError(400, "No hay sesión activa.")
        name = clean_session_name((self.config() or {}).get("session_name")) or sd.name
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
