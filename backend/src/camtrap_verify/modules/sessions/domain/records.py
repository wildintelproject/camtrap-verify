"""The names a session folder keeps its state under."""
from pathlib import Path

MAX_RECENT_SESSIONS = 8
DEFAULT_CLASSIFIED_BY = "expert_review"
EXPORT_STALE_MARKER = ".outputs_stale"
OUTPUTS_STALE_MARKER = ".outputs_all_stale"   # the histories, reports and fits too (a click that must answer at once)


def clean_session_name(name: str) -> str:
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
