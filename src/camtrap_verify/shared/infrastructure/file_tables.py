"""Tables kept as CSV files of one folder."""
from pathlib import Path

import pandas as pd

from camtrap_verify.shared.tables import Tables


class FileTables(Tables):
    def __init__(self, folder: Path) -> None:
        self.folder = Path(folder)

    def exists(self) -> bool:
        return self.folder.exists()

    def ensure(self) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)

    def glob(self, pattern: str) -> list[str]:
        return [f.name for f in self.folder.glob(pattern)]

    def has(self, name: str) -> bool:
        return (self.folder / name).exists()

    def read(self, name: str, *, dtype: type | None = str, **options) -> pd.DataFrame:
        return pd.read_csv(self.folder / name, dtype=dtype, **options)

    def write(self, name: str, table: pd.DataFrame) -> None:
        target = self.folder / name
        tmp = target.with_name(target.name + ".tmp")
        table.to_csv(tmp, index=False)
        tmp.replace(target)                                 # written whole or not at all

    def delete(self, name: str) -> None:
        (self.folder / name).unlink(missing_ok=True)

    def set_aside(self, name: str, stamp: str) -> None:
        source = self.folder / name
        if source.exists():
            backup = self.folder / "reopened"
            backup.mkdir(parents=True, exist_ok=True)
            source.replace(backup / f"{source.stem}.{stamp}.bak")
