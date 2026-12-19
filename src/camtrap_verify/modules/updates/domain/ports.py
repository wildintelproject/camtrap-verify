"""The contract of the updates module."""
from abc import ABC, abstractmethod
from camtrap_verify.shared.documents import Document


class ReleasesUnavailable(Exception):
    """The release could not be had (offline, a rate limit, an answer that is not JSON); the message says why."""


class UpdatesService(ABC):
    @abstractmethod
    def version(self) -> Document:
        """The running version and whether a newer release exists. ``error`` is set, and the rest says nothing, when the release could not be
        had: that is not "up to date"."""


class Releases(ABC):
    @abstractmethod
    def current(self) -> str:
        """Version of this build, or ``dev``."""

    @abstractmethod
    def latest(self) -> tuple[str, str | None]:
        """Tag and page of the latest published release; raises ``ReleasesUnavailable`` when they cannot be had."""
