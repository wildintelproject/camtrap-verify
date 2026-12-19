"""What the files routes are asked and answer."""
from camtrap_verify.shared.answers import ExactAnswer


class Entry(ExactAnswer):
    name: str
    path: str


class BrowseAnswer(ExactAnswer):
    current: str
    parent: str | None
    dirs: list[Entry]
    files: list[Entry]


class CsvHeadersAnswer(ExactAnswer):
    columns: list[str]


class CsvLabelsAnswer(ExactAnswer):
    labels: list[str]
    prefilled: dict[str, str]
