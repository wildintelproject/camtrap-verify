"""The shapes the files ports answer with: the keys of each dict and the kind of each."""
from typing import TypedDict


class Entry(TypedDict):
    """A folder or a file of the picker."""

    name: str
    path: str


class Folder(TypedDict):
    """What the picker shows of a folder."""

    current: str
    parent: str | None
    dirs: list[Entry]
    files: list[Entry]


class CsvHeaders(TypedDict):
    """The column names of a CSV."""

    columns: list[str]


class CsvLabels(TypedDict):
    """The values of a column, and the ones already matched."""

    labels: list[str]
    prefilled: dict[str, str]
