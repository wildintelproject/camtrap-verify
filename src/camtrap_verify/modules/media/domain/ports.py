"""The contract of the media module and what it needs from outside."""
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Protocol

import pandas as pd

from camtrap_verify.modules.media.domain.shapes import AmbiguousFile, ImageCheck


class MediaLocator(Protocol):
    """Finds the photos of a session on this computer."""

    def resolve(self, file_path: str, deployment_id: str, file_name: str) -> Path:
        """Local path of a photo (which may not exist)."""
        ...

    def exists(self, path: Path) -> bool:
        """Whether that file is there."""
        ...

    def status(self, path: Path) -> str:
        """``ok``, ``missing`` or ``denied``."""
        ...


class MediaService(ABC):
    """The photos of the data on this computer."""

    @abstractmethod
    def locator(self, image_base_dir: str, fallback_base: Path, flat_search: bool, extra_bases: tuple[str, ...]) -> MediaLocator:
        """A locator for those folders (it keeps the folder listings it reads)."""

    @abstractmethod
    def check(self, camtrap_dir: str, image_base_dir: str, flat_search: bool) -> ImageCheck:
        """How many photos of ``media.csv`` are on this computer."""

    @abstractmethod
    def remote(self, url: str) -> tuple[bytes, str]:
        """A remote photo, as ``(bytes, media type)``; a placeholder image when it cannot be had."""

    @abstractmethod
    def ambiguities(self, media: pd.DataFrame, image_base_dir: str) -> list[AmbiguousFile]:
        """Photos that the search by file name could not tell apart."""

    @abstractmethod
    def extra_bases(self, camtrap_dir: str, image_base_dir: str) -> tuple[str, ...]:
        """Folders also searched by the end of each ``filePath``."""

    @abstractmethod
    def forget(self) -> None:
        """Forget the folder listings (the folders changed)."""

    @abstractmethod
    def with_boxes(self, path: Path, boxes: list[list[float]]) -> tuple[bytes, str]:
        """The photo with the boxes drawn, as ``(bytes, media type)``; raises when it cannot be drawn."""


class MediaFiles(ABC):
    """What the module needs from the disk."""

    @abstractmethod
    def locator(self, image_base_dir: str, fallback_base: Path, flat_search: bool, extra_bases: tuple[str, ...]) -> MediaLocator:
        """A locator for those folders."""

    @abstractmethod
    def ambiguities(self, media: pd.DataFrame, image_base_dir: str) -> list[AmbiguousFile]:
        """Photos that the search by file name could not tell apart."""

    @abstractmethod
    def extra_bases(self, camtrap_dir: str, image_base_dir: str) -> tuple[str, ...]:
        """Folders also searched by the end of each ``filePath``."""

    @abstractmethod
    def forget(self) -> None:
        """Forget the cached listings."""

    @abstractmethod
    def with_boxes(self, path: Path, boxes: list[list[float]]) -> tuple[bytes, str]:
        """The photo with the boxes drawn, as ``(bytes, media type)``."""


class RemoteImages(ABC):
    @abstractmethod
    def fetch(self, url: str) -> tuple[int, bytes, str]:
        """Status, content and media type of a remote photo."""
