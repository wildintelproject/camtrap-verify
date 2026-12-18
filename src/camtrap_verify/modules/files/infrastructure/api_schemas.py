"""What the files routes are asked and answer."""
from camtrap_verify.shared.answers import Answer


class Entry(Answer):
    name: str
    path: str


class BrowseAnswer(Answer):
    current: str
    parent: str | None
    dirs: list[Entry]
    files: list[Entry]


class CsvHeadersAnswer(Answer):
    columns: list[str]


class CsvLabelsAnswer(Answer):
    labels: list[str]
    prefilled: dict[str, str]
