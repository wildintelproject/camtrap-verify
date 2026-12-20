"""The contract of the files module: what the user picks on this computer."""
from abc import ABC, abstractmethod
from pathlib import Path

from camtrap_verify.modules.files.domain.shapes import CsvHeaders, CsvLabels, Folder


class FilesService(ABC):
    @abstractmethod
    def browse(self, path: str, show_files: bool, ext: str) -> Folder:
        """Folders (and optionally files) of a path, for the picker."""

    @abstractmethod
    def csv_headers(self, path: str) -> CsvHeaders:
        """Column names of a CSV file."""

    @abstractmethod
    def csv_labels(self, path: str, col: str) -> CsvLabels:
        """Distinct values of a column, with the DeepFaune matches filled in."""


class Disk(ABC):
    @abstractmethod
    def closest_folder(self, path: str) -> Path:
        """The folder asked for, or the nearest one above it that is there (the home folder otherwise)."""

    @abstractmethod
    def entries(self, folder: Path) -> list[tuple[Path, bool]]:
        """Visible and hidden entries, each with whether it is a folder; raises PermissionError."""

    @abstractmethod
    def is_file(self, path: Path) -> bool:
        """Whether that file is there."""

    @abstractmethod
    def columns(self, path: Path) -> list[str]:
        """Column names of a CSV."""

    @abstractmethod
    def values(self, path: Path, column: str) -> list[str]:
        """Non-empty values of a CSV column."""
