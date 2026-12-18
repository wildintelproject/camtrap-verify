"""Export a session to a ZIP and import it on another computer.

Only the review state travels (config, candidate manifest, decisions and logs); the photos and the
CamtrapDP stay where they are and are re-linked on the receiving computer. Outputs are not shipped:
they are regenerated from the decisions.
"""
import io
import json
import logging
import os
import re
import shutil
import uuid
import zipfile
from datetime import datetime
from pathlib import Path, PurePosixPath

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
    if len(p.parts) == 2 and p.parts[0] == "decisions" and p.name.endswith(".csv"):
        return str(p)
    return None


def _members(zf: zipfile.ZipFile) -> dict[str, zipfile.ZipInfo]:
    """The files of a session ZIP that may be extracted (nothing that escapes the folder, nothing unexpected); the ZIP must be a session."""
    members: dict[str, zipfile.ZipInfo] = {}
    total = 0
    for info in zf.infolist():
        safe = _safe_member(info.filename)
        if safe is None:
            continue                                   # ignore anything unexpected
        total += info.file_size
        members[safe] = info
    if total > MAX_UNCOMPRESSED_BYTES:
        raise AppError(400, "El ZIP es demasiado grande.")
    if "config.json" not in members or "candidate_manifest.csv" not in members:
        raise AppError(400, "El ZIP no es una sesión de CamTrap Verify (faltan config.json o candidate_manifest.csv).")
    return members


def _write(zf: zipfile.ZipFile, members: dict[str, zipfile.ZipInfo], folder: Path, final: Path) -> None:
    """Writes the files into ``folder``, and points the config at ``final``, where the folder will be."""
    for safe, info in members.items():
        target = folder / safe
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(zf.read(info))
    cfg_file = folder / "config.json"
    try:
        config = json.loads(cfg_file.read_text())
    except ValueError:
        raise AppError(400, "config.json del ZIP no es válido.")
    config["session_dir"] = str(final)
    config["output_dir"] = str(final / "camtrap_dp_verified")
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
    except zipfile.BadZipFile:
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


def check_zip(data: bytes) -> None:
    """Raises ``AppError`` 400 when ``data`` is not the ZIP of a session (a ZIP, with the config and the manifest, not too big)."""
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise AppError(400, "El archivo no es un ZIP válido.")
    with zf:
        _members(zf)
        try:
            config = json.loads(zf.read(zf.getinfo("config.json")))
        except ValueError:
            raise AppError(400, "config.json del ZIP no es válido.")
        if not isinstance(config, dict):
            raise AppError(400, "config.json del ZIP no es válido.")


def restore_zip(data: bytes, dest: Path, replace: bool) -> str:
    """Put a session ZIP back at ``dest``: ``added`` when there was nothing, ``replaced`` when its review state was swapped for the
    ZIP's (everything else in the folder stays; the outputs are marked stale), ``kept`` when there was a session and ``replace`` is off,
    or what is there is not a session of this app (a link, a folder without a config)."""
    existed = dest.exists() or dest.is_symlink()
    if existed and (not replace or dest.is_symlink() or not (dest / "config.json").is_file()):
        return "kept"
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise AppError(400, "El archivo no es un ZIP válido.")
    with zf:
        members = _members(zf)
        dest.parent.mkdir(parents=True, exist_ok=True)
        staging = dest.parent / f".{dest.name}.restoring-{uuid.uuid4().hex[:8]}"      # a folder of its own: two runs do not meet
        staging.mkdir()
        try:
            _write(zf, members, staging, dest)
            if not existed:
                os.replace(staging, dest)
            else:
                _swap_state(staging, dest)
        finally:
            shutil.rmtree(staging, ignore_errors=True)
    logger.info("Session %s %s from a backup", dest, "replaced" if existed else "added")
    return "replaced" if existed else "added"


def _swap_state(staging: Path, dest: Path) -> None:
    """Swaps the review state of ``dest`` for the one in ``staging``, name by name; if one fails, what was swapped is put back."""
    holder = dest / f".replaced-{uuid.uuid4().hex[:8]}"
    holder.mkdir()
    moved_out: list[str] = []
    placed: list[str] = []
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
        for name in placed:
            _remove(dest / name)
        for name in moved_out:
            os.replace(holder / name, dest / name)
        raise
    finally:
        shutil.rmtree(holder, ignore_errors=True)
