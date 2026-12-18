"""The contract of the preferences module and what it needs from outside."""
from abc import ABC, abstractmethod

from camtrap_verify.shared.documents import Document


class PreferencesService(ABC):
    """What the user chose to keep between runs of the app."""

    @abstractmethod
    def get(self) -> Document:
        """The preferences, each with its default when it was never set."""

    @abstractmethod
    def set_show_welcome(self, show: bool) -> Document:
        """Whether the welcome page opens first (``False``: the app opens on what comes after it); returns the preferences."""


class PreferencesStore(ABC):
    @abstractmethod
    def read(self) -> Document:
        """What was saved, or nothing when there is no file or it cannot be read."""

    @abstractmethod
    def write(self, preferences: Document) -> None:
        """Saves the preferences, all of them."""
