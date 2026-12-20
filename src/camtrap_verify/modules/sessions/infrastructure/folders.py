"""Sessions kept as folders on disk, and the app's own list of them."""
import json
import os
import shutil
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional

import pandas as pd

from camtrap_verify.modules.sessions.domain.records import folders_of
from camtrap_verify.modules.sessions.domain.ports import SessionStore
from camtrap_verify.modules.sessions.infrastructure.transfer import MANIFEST_OPTIONS, check_zip, export_zip, extract_zip, folder_state, restore_zip
from camtrap_verify.shared.infrastructure.atomic import replacing
from camtrap_verify.shared.infrastructure.file_tables import FileTables
from camtrap_verify.shared.tables import Tables
from camtrap_verify.modules.sessions.domain.shapes import RecentEntry, SessionConfig


class SessionFolders(SessionStore):
    """``app_dir`` and ``output_dir`` are asked each time, so a change is seen at once."""

    def __init__(self, app_dir: Callable[[], Path], output_dir: Callable[[], Path]) -> None:
        self._app_dir = app_dir
        self._output_dir = output_dir

    def _pointer(self) -> Path:
        return self._app_dir() / "last_session.json"

    def _recent(self) -> Path:
        return self._app_dir() / "recent_sessions.json"

    def read_config(self, session_dir: Path) -> SessionConfig:
        return json.loads((folders_of(session_dir)["config"]).read_text())

    def write_config(self, session_dir: Path, config: SessionConfig) -> None:
        cfg_file = folders_of(session_dir)["config"]
        with replacing(cfg_file) as tmp:
            tmp.write_text(json.dumps(config, indent=2))

    def has_config(self, session_dir: Path) -> bool:
        return (folders_of(session_dir)["config"]).exists()

    def has_manifest(self, session_dir: Path) -> bool:
        return (folders_of(session_dir)["manifest"]).exists()

    def read_manifest(self, session_dir: Path) -> pd.DataFrame:
        return pd.read_csv(folders_of(session_dir)["manifest"], **MANIFEST_OPTIONS)

    def read_rejected(self, session_dir: Path) -> set[str]:
        f = folders_of(session_dir)["rejected"]
        return set(json.loads(f.read_text())) if f.exists() else set()

    def write_rejected(self, session_dir: Path, media_ids: set[str]) -> None:
        with replacing(folders_of(session_dir)["rejected"]) as tmp:
            tmp.write_text(json.dumps(list(media_ids)))

    def same_folder(self, left: Path, right: Path) -> bool:
        try:
            return left.resolve() == right.resolve()
        except (OSError, RuntimeError):
            return os.path.normcase(str(left)) == os.path.normcase(str(right))

    def create_folder(self, base_out: Path) -> Path:
        name = datetime.now().strftime("%Y-%m-%d_%H%M%S")
        base_out.mkdir(parents=True, exist_ok=True)
        sd, n = base_out / name, 1
        while True:
            try:
                sd.mkdir()          # fails when it is taken: never write over another session
                return sd
            except FileExistsError:
                n += 1
                sd = base_out / f"{name}_{n}"

    def write_manifest(self, session_dir: Path, candidates: pd.DataFrame, exclusions: pd.DataFrame) -> None:
        candidates.to_csv(folders_of(session_dir)["manifest"], index=False)
        exclusions.to_csv(folders_of(session_dir)["exclusions"], index=False)

    def read_recent(self) -> list[RecentEntry]:
        if not self._recent().exists():
            return []
        try:
            return json.loads(self._recent().read_text())
        except (OSError, json.JSONDecodeError):
            return []

    def write_recent(self, entries: list[RecentEntry]) -> None:
        self._app_dir().mkdir(parents=True, exist_ok=True)
        with replacing(self._recent()) as tmp:
            tmp.write_text(json.dumps(entries))

    def read_pointer(self) -> Optional[Path]:
        if not self._pointer().exists():
            return None
        return Path(json.loads(self._pointer().read_text())["session_dir"])

    def write_pointer(self, session_dir: Path) -> None:
        self._app_dir().mkdir(parents=True, exist_ok=True)
        with replacing(self._pointer()) as tmp:
            tmp.write_text(json.dumps({"session_dir": str(session_dir)}))

    def export_zip(self, session_dir: Path) -> bytes:
        return export_zip(session_dir)

    def extract_zip(self, zip_path: str, output_dir: Path) -> Path:
        return extract_zip(zip_path, output_dir)

    def check_zip(self, data: bytes) -> None:
        check_zip(data)

    def folder_state(self, folder: Path) -> str:
        return folder_state(folder)

    def restore_zip(self, data: bytes, dest: Path, replace: bool) -> str:
        return restore_zip(data, dest, replace)

    def remove_folder(self, folder: Path) -> None:
        shutil.rmtree(folder, ignore_errors=True)

    def tables(self, folder: Path) -> Tables:
        return FileTables(folder)

    def mark(self, session_dir: Path, marker: str, text: str) -> None:
        (session_dir / marker).write_text(text)

    def unmark(self, session_dir: Path, marker: str) -> None:
        (session_dir / marker).unlink(missing_ok=True)

    def marked(self, session_dir: Path, marker: str) -> bool:
        return (session_dir / marker).exists()

    def is_dir(self, folder: Path) -> bool:
        return folder.is_dir()

    def is_file(self, path: Path) -> bool:
        return path.is_file()

    def reach(self, path: Path) -> None:
        path.stat()

    def first_bytes(self, path: Path) -> bytes:
        with path.open("rb") as f:
            return f.read(16)

    def has_contents(self, folder: Path) -> bool:
        return folder.is_dir() and any(folder.iterdir())

    def default_output_dir(self) -> Path:
        return self._output_dir()
