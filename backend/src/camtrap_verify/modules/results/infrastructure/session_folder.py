"""A session folder read from outside the app (the simulate-random command)."""
from pathlib import Path

import pandas as pd

from camtrap_verify.shared.infrastructure.file_tables import FileTables


def load_session(session_dir: Path) -> tuple[pd.DataFrame, FileTables]:
    """Read ``candidate_manifest.csv`` and locate ``decisions/`` of a session folder."""
    manifest = session_dir / "candidate_manifest.csv"
    if not manifest.exists():
        raise FileNotFoundError(f"Not a session folder (no candidate_manifest.csv): {session_dir}")
    candidates = pd.read_csv(manifest, dtype={"mediaID": str, "observationID": str})
    return candidates, FileTables(session_dir / "decisions")
