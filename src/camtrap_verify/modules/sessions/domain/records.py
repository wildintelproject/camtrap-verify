"""The names a session folder keeps its state under."""
from typing import Optional
import re
from pathlib import Path

MAX_RECENT_SESSIONS = 8
DEFAULT_CLASSIFIED_BY = "expert_review"
EXPORT_STALE_MARKER = ".outputs_stale"
OUTPUTS_STALE_MARKER = ".outputs_all_stale"   # the histories, reports and fits too (a click that must answer at once)


# What the folder of a session may be called when it is restored from a backup: it names a folder of the output folder, so nothing
# that could leave it, nothing Windows cannot create
_FOLDER_NAME = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9_.-]{0,98}[A-Za-z0-9_-])?")
_RESERVED = re.compile(r"(?i)(con|prn|aux|nul|com[1-9]|lpt[1-9])(\..*)?")


def is_folder_name(name: str) -> bool:
    return bool(_FOLDER_NAME.fullmatch(name)) and not _RESERVED.fullmatch(name)


def folder_name_of(name: str) -> str:
    """The name of a session folder as it travels in a backup: what it has that a name may not have becomes ``_``."""
    clean = re.sub(r"[^A-Za-z0-9_.-]+", "_", name).strip("._-")[:100].rstrip("._-") or "session"
    return clean if is_folder_name(clean) else f"s-{clean}"[:100].rstrip("._-")


def clean_session_name(name: Optional[str]) -> str:
    """A session name with its whitespace collapsed (an empty name means "no name")."""
    return " ".join((name or "").split())


def folders_of(session_dir: Path) -> dict[str, Path]:
    """Well-known paths of a session folder."""
    return {
        "config":        session_dir / "config.json",
        "manifest":      session_dir / "candidate_manifest.csv",
        "exclusions":    session_dir / "min_score_exclusions.csv",
        "corrections":   session_dir / "rejection_corrections.csv",
        "review_log":    session_dir / "review_log.csv",
        "rejected":      session_dir / "rejected_media.json",
        "decisions":     session_dir / "decisions",
        "camtrap_out":   session_dir / "camtrap_dp_verified",
        "occupancy_out": session_dir / "occupancy_inputs",
    }
