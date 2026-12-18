"""The contract of the updates module."""
from abc import ABC, abstractmethod
from camtrap_verify.shared.documents import Document


class UpdatesService(ABC):
    @abstractmethod
    async def version(self) -> Document:
        """The running version and whether a newer release exists."""


class Releases(ABC):
    @abstractmethod
    def current(self) -> str:
        """Version of this build, or ``dev``."""

    @abstractmethod
    async def latest(self) -> tuple[str, str | None]:
        """Tag and page of the latest published release; raises when they cannot be had."""
