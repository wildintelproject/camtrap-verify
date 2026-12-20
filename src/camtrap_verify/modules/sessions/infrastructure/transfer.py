"""Export a session to a ZIP and import it on another computer.

Only the review state travels (config, candidate manifest, decisions and logs); the photos and the
CamtrapDP stay where they are and are re-linked on the receiving computer. Outputs are not shipped:
they are regenerated from the decisions.
"""
from typing import Any
import io
import json
import logging
import lzma
import os
import re
import shutil
import uuid
import zipfile
import zlib
from datetime import datetime
from pathlib import Path, PurePosixPath

import pandas as pd

from camtrap_verify.modules.sessions.domain.records import EXPORT_STALE_MARKER, OUTPUTS_STALE_MARKER
from camtrap_verify.shared.errors import AppError

logger = logging.getLogger(__name__)

SESSION_FILES = (
    "config.json",
    "candidate_manifest.csv",
    "rejected_media.json",
    "min_score_exclusions.csv",
    "rejection_corrections.csv",
    "review_log.csv",
)
MAX_UNCOMPRESSED_BYTES = 2 * 1024**3          # guards against zip bombs
MAX_RESTORE_BYTES = 256 * 1024**2             # what a session of a backup may hold once opened: its review state is small
MAX_MEMBERS = 5000
MAX_ENTRIES = 2 * MAX_MEMBERS                  # every entry of the zip, also the ones that would be ignored: the central directory is read whole
MAX_CONFIG_BYTES = 2 * 1024**2                # a config is read whole
# how the app reads the manifest of a session: a ZIP is checked with the same, so one the app could not open is never restored
MANIFEST_OPTIONS: dict[str, Any] = {"dtype": {"mediaID": str, "observationID": str}, "parse_dates": ["ts"]}
BAD_JSON = (ValueError, RecursionError)       # a document nested deeper than the parser allows is not a config either
BROKEN = (zipfile.BadZipFile, zlib.error, lzma.LZMAError, OSError, UnicodeDecodeError, EOFError, RuntimeError, NotImplementedError)     # what a damaged member raises when it is read: bzip2 says OSError, lzma its own, a name that is not UTF-8 says UnicodeDecodeError


def export_zip(sd: Path) -> bytes:
    """Zip the session's review state in memory."""
    if not (sd / "config.json").exists():
        raise AppError(400, "No es una sesión válida.")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name in SESSION_FILES:
            f = sd / name
            if f.is_file():
                zf.write(f, name)
        dec = sd / "decisions"
        if dec.is_dir():
            for f in sorted(dec.glob("*.csv")):
                zf.write(f, f"decisions/{f.name}")
    return buf.getvalue()


def _safe_member(name: str) -> str | None:
    """Return the normalised member name if it is an allowed, non-escaping path, else None."""
    if not name or name.endswith("/") or "\\" in name:
        return None
    p = PurePosixPath(name)
    if p.is_absolute() or ".." in p.parts or re.match(r"^[A-Za-z]:", name):
        return None
    if len(p.parts) == 1 and p.name in SESSION_FILES:
        return p.name
    if len(p.parts) == 2 and p.parts[0] == "decisions" and p.name.lower().endswith(".csv"):       # as the export finds them on a system that ignores case
        return str(p)
    return None


def _members(zf: zipfile.ZipFile, limit: int = MAX_UNCOMPRESSED_BYTES) -> dict[str, zipfile.ZipInfo]:
    """The files of a session ZIP that may be extracted (nothing that escapes the folder, nothing unexpected); the ZIP must be a session."""
    members: dict[str, zipfile.ZipInfo] = {}
    seen: set[str] = set()
    total = 0
    infos = zf.infolist()
    if len(infos) > MAX_ENTRIES:
        raise AppError(400, "El ZIP tiene demasiados archivos.")
    for info in infos:
        safe = _safe_member(info.filename)
        if safe is None:
            continue                                   # ignore anything unexpected
        if safe.lower() in seen:                       # also in other letters: a system that ignores case would write one over the other
            raise AppError(400, f"El ZIP tiene dos archivos llamados {safe}.")           # which one would be meant?
        seen.add(safe.lower())
        total += info.file_size
        members[safe] = info
        if len(members) > MAX_MEMBERS:
            raise AppError(400, "El ZIP tiene demasiados archivos.")
    if total > limit:
        raise AppError(400, "El ZIP es demasiado grande.")
    if "config.json" not in members or "candidate_manifest.csv" not in members:
        raise AppError(400, "El ZIP no es una sesión de CamTrap Verify (faltan config.json o candidate_manifest.csv).")
    if members["config.json"].file_size > MAX_CONFIG_BYTES:
        raise AppError(400, "config.json del ZIP no es válido.")
    return members


def _read(zf: zipfile.ZipFile, info: zipfile.ZipInfo) -> bytes:
    """A member, read whole; a damaged one (a bad CRC, a broken stream) is an answer, not a crash."""
    try:
        return zf.read(info)
    except BROKEN:
        raise AppError(400, "El ZIP está dañado.") from None


def _write(zf: zipfile.ZipFile, members: dict[str, zipfile.ZipInfo], folder: Path, final: Path, keep: dict | None = None) -> None:
    """Writes the files into ``folder``, and points the config at ``final``, where the folder will be. ``keep``: what of the config of
    this computer stays over the ZIP's (where its data and photos are here)."""
    for safe, info in members.items():
        target = folder / safe
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(_read(zf, info))
    cfg_file = folder / "config.json"
    try:
        config = json.loads(cfg_file.read_text())
    except BAD_JSON:
        raise AppError(400, "config.json del ZIP no es válido.")
    if not isinstance(config, dict):
        raise AppError(400, "config.json del ZIP no es válido.")
    config.update(keep or {})
    config["session_dir"] = str(final)
    config["output_dir"] = str(final.parent)        # where sessions are kept, as when one is made
    tmp = cfg_file.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(config, indent=2))
    tmp.replace(cfg_file)


def extract_zip(zip_path: str, output_dir: Path) -> Path:
    """Extract a session ZIP into a new folder of ``output_dir``."""
    zp = Path(zip_path)
    if not zp.is_file():
        raise AppError(400, f"Archivo no encontrado: {zp}")
    try:
        zf = zipfile.ZipFile(zp)
    except (zipfile.BadZipFile, UnicodeDecodeError):
        raise AppError(400, "El archivo no es un ZIP válido.")
    with zf:
        members = _members(zf)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        dest = output_dir / f"{re.sub(r'[^A-Za-z0-9_.-]+', '_', zp.stem)}_imported_{stamp}"
        dest.mkdir(parents=True, exist_ok=False)
        _write(zf, members, dest, dest)
    logger.info("Session imported from %s into %s", zp, dest)
    return dest


STATE = (*SESSION_FILES, "decisions")        # what a session ZIP holds: the review state


def _remove(path: Path) -> None:
    if path.is_symlink() or path.is_file():
        path.unlink(missing_ok=True)
    elif path.exists():
        shutil.rmtree(path, ignore_errors=True)


def _scalar(value: object) -> bool:
    return value is None or (isinstance(value, (str, int, float)) and not isinstance(value, bool))


def _listable(config: dict) -> bool:
    """Whether the recent list can show this session: its name and its dates are plain values and its species a list of names. A config
    that says otherwise would make the list of every session fail, with no way to get it back but deleting the folder."""
    species = config.get("target_species", [])
    return (_scalar(config.get("session_name", "") or "") and _scalar(config.get("study_start")) and _scalar(config.get("study_end"))
            and isinstance(species, list) and all(isinstance(s, str) for s in species))


def check_zip(data: bytes) -> None:
    """Raises ``AppError`` 400 when ``data`` is not the ZIP of a session that can be restored: a ZIP, with the config and the manifest, not
    too big, no file twice, and every file readable (a damaged one is found here, before anything is written)."""
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
    except (zipfile.BadZipFile, UnicodeDecodeError):
        raise AppError(400, "El archivo no es un ZIP válido.")
    with zf:
        members = _members(zf, MAX_RESTORE_BYTES)
        try:
            config = json.loads(_read(zf, members["config.json"]))
        except BAD_JSON:
            raise AppError(400, "config.json del ZIP no es válido.")
        if not isinstance(config, dict) or not _listable(config):
            raise AppError(400, "config.json del ZIP no es válido.")
        try:
            pd.read_csv(io.BytesIO(_read(zf, members["candidate_manifest.csv"])), **MANIFEST_OPTIONS)     # as the app will open it
        except Exception:
            raise AppError(400, "candidate_manifest.csv del ZIP no es válido.") from None
        for info in members.values():                  # each one is read once: the CRC says whether it is whole
            try:
                with zf.open(info) as member:
                    while member.read(1024 * 1024):
                        pass
            except BROKEN:
                raise AppError(400, "El ZIP está dañado.") from None


# what of a session's config says where its data and photos are on this computer: a replace keeps it
LOCAL_KEYS = ("camtrap_dir", "image_base_dir", "flat_search", "dataset_fingerprint")


def _local_config(dest: Path) -> dict | None:
    """The config of the session at ``dest`` if it is a session (a config that is a file, not a link, and an object), else None."""
    config = dest / "config.json"
    if config.is_symlink() or not config.is_file():
        return None
    try:
        content = json.loads(config.read_text())
    except (OSError, *BAD_JSON):
        return None                                  # a config that cannot be read is not a session that can be told from another folder
    return content if isinstance(content, dict) else None


def folder_state(dest: Path) -> str:
    """``none`` (nothing there), ``session`` (a folder with a config that is a file) or ``other`` (anything else: a file, a link, a folder with no config)."""
    if not (dest.exists() or dest.is_symlink()):
        return "none"
    return "session" if not dest.is_symlink() and _local_config(dest) is not None else "other"


def restore_zip(data: bytes, dest: Path, replace: bool) -> str:
    """Put a session ZIP back at ``dest``: ``added`` when there was nothing, ``replaced`` when its review state was swapped for the
    ZIP's (everything else in the folder stays; where its data and photos are on this computer stays; the outputs are marked stale),
    ``kept`` when there was a session and ``replace`` is off, or what is there is not a session of this app (a link, a folder without
    a config) or is the session of another dataset (the fingerprints differ, or only one side has one)."""
    existed = dest.exists() or dest.is_symlink()
    local = _local_config(dest) if existed else None
    if existed and (not replace or dest.is_symlink() or local is None):
        return "kept"
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
    except (zipfile.BadZipFile, UnicodeDecodeError):
        raise AppError(400, "El archivo no es un ZIP válido.")
    with zf:
        members = _members(zf, MAX_RESTORE_BYTES)
        dest.parent.mkdir(parents=True, exist_ok=True)
        staging = dest.parent / f".{dest.name}.restoring-{uuid.uuid4().hex[:8]}"      # a folder of its own: two runs do not meet
        staging.mkdir()
        try:
            if existed:
                try:
                    theirs = json.loads(_read(zf, members["config.json"]))
                except BAD_JSON:
                    raise AppError(400, "config.json del ZIP no es válido.")
                mine, other = (local or {}).get("dataset_fingerprint"), theirs.get("dataset_fingerprint") if isinstance(theirs, dict) else None
                if bool(mine) != bool(other) or (mine and mine != other):
                    return "kept"                      # the review of another dataset (or of one that cannot be told) is not this session's
            _write(zf, members, staging, dest, {k: local[k] for k in LOCAL_KEYS if local and k in local} if existed else None)
            if not existed:
                os.replace(staging, dest)
            else:
                _swap_state(staging, dest)
        finally:
            shutil.rmtree(staging, ignore_errors=True)
    logger.info("Session %s %s from a backup", dest, "replaced" if existed else "added")
    return "replaced" if existed else "added"


def _swap_state(staging: Path, dest: Path) -> None:
    """Swaps the review state of ``dest`` for the one in ``staging``, name by name; if one fails, what was swapped is put back. If even that
    cannot be done, what is left of the old state stays in a folder of its own, and the error says where: it is the only copy."""
    holder = dest / f".replaced-{uuid.uuid4().hex[:8]}"
    holder.mkdir()
    moved_out: list[str] = []
    placed: list[str] = []
    keep_holder = False
    try:
        for name in STATE:
            if (dest / name).exists() or (dest / name).is_symlink():
                os.replace(dest / name, holder / name)
                moved_out.append(name)
            if (staging / name).exists():
                os.replace(staging / name, dest / name)
                placed.append(name)
        (dest / OUTPUTS_STALE_MARKER).write_text(datetime.now().isoformat())     # the outputs belong to the decisions that were there
        (dest / EXPORT_STALE_MARKER).write_text("")
    except BaseException:
        unplaced: list[str] = []
        for name in placed:
            try:
                _remove(dest / name)
            except OSError:
                unplaced.append(name)
        for name in moved_out:
            try:
                os.replace(holder / name, dest / name)
            except OSError:
                keep_holder = True                     # this one is not back: it is only in the holder
        if keep_holder:
            raise OSError(f"No se pudo devolver el estado anterior de la sesión; lo que queda de él está en {holder}") from None
        raise
    finally:
        if not keep_holder:
            shutil.rmtree(holder, ignore_errors=True)
