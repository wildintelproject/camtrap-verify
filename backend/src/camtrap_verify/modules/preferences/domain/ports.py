"""The contract of the preferences module and what it needs from outside."""
import re
from abc import ABC, abstractmethod
from pathlib import Path

from camtrap_verify.shared.documents import Document

# what the id of a config may be: it names a file, so nothing that could leave its folder
CONFIG_ID = re.compile(r"[a-z0-9][a-z0-9_.-]{0,39}")


class PreferencesService(ABC):
    """What the user chose to keep between runs of the app."""

    @abstractmethod
    def get(self) -> Document:
        """The preferences, each with its default when it was never set."""

    @abstractmethod
    def update(self, changes: Document) -> Document:
        """Keeps the preferences named in ``changes`` (the others stay as they were); returns all of them.

        Raises ``AppError`` 422 for a preference that does not exist or a value that is not of its kind."""

    @abstractmethod
    def configs(self) -> list[Document]:
        """The configs (each a saved set of all the preferences) the user can switch to, the one in use flagged:
        ``id``, ``name``, ``path`` and ``active``. The default one is always there."""

    @abstractmethod
    def create_config(self, name: str) -> list[Document]:
        """Writes a new config with the default values (it does not become the active one); returns the list.

        Raises ``AppError`` 422 for a name that is not valid or already taken."""

    @abstractmethod
    def activate_config(self, config_id: str) -> list[Document]:
        """Makes ``config_id`` the config the whole app reads and saves; returns the list. ``AppError`` 404 if unknown."""

    @abstractmethod
    def config_file(self, config_id: str) -> Path:
        """The file of that config, as saved. ``AppError`` 404 if unknown or never saved."""

    @abstractmethod
    def set_show_welcome(self, show: bool) -> Document:
        """Whether the welcome page opens first (``False``: the app opens on what comes after it); returns the preferences."""


class PreferencesStore(ABC):
    """Several configs, one of them active: ``read`` and ``write`` are of the active one."""

    @abstractmethod
    def read(self, config_id: str | None = None) -> Document:
        """What was saved in a config (the active one when none is named), or nothing when there is no file or it cannot be read."""

    @abstractmethod
    def write(self, preferences: Document, config_id: str | None = None) -> None:
        """Saves the preferences, all of them, in a config (the active one when none is named): an update names the config it read, so
        that another instance switching config in between cannot make it write into another."""

    @abstractmethod
    def ids(self) -> list[str]:
        """Every config, the default first."""

    @abstractmethod
    def active(self) -> str:
        """The id of the config in use (the default when none was chosen or the chosen one is gone)."""

    @abstractmethod
    def set_active(self, config_id: str) -> None:
        """Makes that config the one in use."""

    @abstractmethod
    def path_of(self, config_id: str) -> Path:
        """Where the file of that config is (or would be)."""

    @abstractmethod
    def create(self, config_id: str, preferences: Document) -> None:
        """Writes a new config; AppError 422 when there is one with that id already (two instances creating the same name)."""
