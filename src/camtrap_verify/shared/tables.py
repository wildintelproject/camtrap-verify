"""A folder of CSV tables, as the rules see it: they read and write tables by name, never paths."""
from abc import ABC, abstractmethod
from fnmatch import fnmatch

import pandas as pd


class Tables(ABC):
    """The tables of one folder. Names are file names (``decisions_Vulpes_vulpes_iter1.csv``)."""

    @abstractmethod
    def exists(self) -> bool:
        """Whether the folder is there."""

    @abstractmethod
    def ensure(self) -> None:
        """Create the folder if it is not there."""

    @abstractmethod
    def glob(self, pattern: str) -> list[str]:
        """Names of the tables that match ``pattern``."""

    @abstractmethod
    def has(self, name: str) -> bool:
        """Whether a table is there."""

    @abstractmethod
    def read(self, name: str, *, dtype: type | None = str, **options) -> pd.DataFrame:
        """The table, with the options of ``pandas.read_csv`` (text columns unless told otherwise)."""

    @abstractmethod
    def write(self, name: str, table: pd.DataFrame) -> None:
        """Write the table without its index."""

    @abstractmethod
    def delete(self, name: str) -> None:
        """Remove the table if it is there."""

    @abstractmethod
    def set_aside(self, name: str, stamp: str) -> None:
        """Keep a copy of the table, out of the way of ``glob``, and remove it."""


class MemoryTables(Tables):
    """Tables that are only kept while the object lives: for outputs nobody needs on disk."""

    def __init__(self) -> None:
        self.tables: dict[str, pd.DataFrame] = {}

    def exists(self) -> bool:
        return True

    def ensure(self) -> None:
        pass

    def glob(self, pattern: str) -> list[str]:
        return [name for name in self.tables if fnmatch(name, pattern)]

    def has(self, name: str) -> bool:
        return name in self.tables

    def read(self, name: str, *, dtype: type | None = str, **options) -> pd.DataFrame:
        return self.tables[name].copy()

    def write(self, name: str, table: pd.DataFrame) -> None:
        self.tables[name] = table.copy()

    def delete(self, name: str) -> None:
        self.tables.pop(name, None)

    def set_aside(self, name: str, stamp: str) -> None:
        if name in self.tables:
            self.tables[f"reopened/{name.removesuffix('.csv')}.{stamp}.bak"] = self.tables.pop(name)
