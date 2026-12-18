"""This computer's disk."""
from pathlib import Path

import pandas as pd

from camtrap_verify.modules.files.domain.ports import Disk


class LocalDisk(Disk):
    def closest_folder(self, path: str) -> Path:
        p = Path(path).resolve() if path else Path.home()
        while not p.exists() or not p.is_dir():
            parent = p.parent
            if parent == p:
                return Path.home()
            p = parent
        return p

    def entries(self, folder: Path) -> list[tuple[Path, bool]]:
        return [(item, item.is_dir()) for item in folder.iterdir() if item.is_dir() or item.is_file()]

    def is_file(self, path: Path) -> bool:
        return path.is_file()

    def columns(self, path: Path) -> list[str]:
        return list(pd.read_csv(path, nrows=0, dtype=str).columns)

    def values(self, path: Path, column: str) -> list[str]:
        return pd.read_csv(path, dtype=str, usecols=[column])[column].dropna().astype(str).tolist()
