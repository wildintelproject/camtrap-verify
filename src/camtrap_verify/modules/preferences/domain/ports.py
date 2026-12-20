"""The contract of the preferences module and what it needs from outside."""
import re
from abc import ABC, abstractmethod
from pathlib import Path

from camtrap_verify.modules.preferences.domain.shapes import ConfigEntry, LogInfo, PreferencesView, SettingValues, SettingsComparison, SettingsRestoration

# what the id of a config may be: it names a file, so nothing that could leave its folder
CONFIG_ID = re.compile(r"[a-z0-9][a-z0-9_.-]{0,39}")


class PreferencesService(ABC):
    """What the user chose to keep between runs of the app."""

    @abstractmethod
    def get(self) -> PreferencesView:
        """The preferences, each with its default when it was never set."""

    @abstractmethod
    def update(self, changes: SettingValues) -> PreferencesView:
        """Keeps the preferences named in ``changes`` (the others stay as they were); returns all of them.

        Raises ``AppError`` 422 for a preference that does not exist or a value that is not of its kind."""

    @abstractmethod
    def output_dir(self, fallback: Path) -> Path:
        """Where new sessions are kept: the folder the user chose, else ``fallback``."""

    @abstractmethod
    def log_info(self) -> LogInfo:
        """The log: its ``file``, whether it ``exists`` and the ``level_override`` of the environment."""

    @abstractmethod
    def log_file(self) -> Path:
        """The current log file. ``AppError`` 404 when there is none yet."""

    @abstractmethod
    def clear_log(self) -> int:
        """Deletes the log and its rotated copies; the logging goes on, into a new one. Returns how many files were deleted."""

    @abstractmethod
    def configs(self) -> list[ConfigEntry]:
        """The configs (each a saved set of all the preferences) the user can switch to, the one in use flagged:
        ``id``, ``name``, ``path`` and ``active``. The default one is always there."""

    @abstractmethod
    def create_config(self, name: str) -> list[ConfigEntry]:
        """Writes a new config with the default values (it does not become the active one); returns the list.

        Raises ``AppError`` 422 for a name that is not valid or already taken."""

    @abstractmethod
    def activate_config(self, config_id: str) -> list[ConfigEntry]:
        """Makes ``config_id`` the config the whole app reads and saves; returns the list. ``AppError`` 404 if unknown."""

    @abstractmethod
    def config_file(self, config_id: str) -> Path:
        """The file of that config, as saved. ``AppError`` 404 if unknown or never saved."""

    @abstractmethod
    def portable(self) -> SettingValues:
        """What the user chose in the config in use that means the same on another computer: every preference saved in it but the
        folders (they name this computer). Only what was said is there, not the defaults, so a backup does not pin them."""

    @abstractmethod
    def compare(self, values: SettingValues) -> SettingsComparison:
        """How the ``values`` of a backup stand against the config in use, as counts: ``new`` (not saved here), ``same``,
        ``different`` (saved here with another value) and ``ignored`` (not a preference, a folder, or a value that does not fit); and
        ``items``, each preference that can be used with its ``key``, its ``value`` and its ``state`` (``new``, ``same`` or ``different``),
        so that the user sees what a restore would put in, not only how many."""

    @abstractmethod
    def restore(self, values: SettingValues, replace: bool) -> SettingsRestoration:
        """Keeps the ``values`` of a backup in the config in use: the ones not saved here are added; the ones saved with another
        value are replaced only when ``replace``, else left as they are. Returns the counts ``added``, ``replaced``, ``kept``
        (the same or left) and ``ignored``."""

    @abstractmethod
    def set_show_welcome(self, show: bool) -> PreferencesView:
        """Whether the welcome page opens first (``False``: the app opens on what comes after it); returns the preferences."""


class AppLog(ABC):
    """The log of the app: the file it writes and the level it writes at."""

    @abstractmethod
    def file(self) -> Path:
        """Where the current log file is (or would be)."""

    @abstractmethod
    def exists(self) -> bool:
        """Whether there is a log file yet."""

    @abstractmethod
    def level_override(self) -> str | None:
        """The level the environment sets, which wins over the saved one, or None."""

    @abstractmethod
    def apply_level(self) -> None:
        """Writes from now on at the level that rules now: the environment's, else the saved one."""

    @abstractmethod
    def clear(self) -> int:
        """Deletes the log file and its rotated copies; returns how many. ``AppError`` 409 if one cannot be deleted."""


class PreferencesStore(ABC):
    """Several configs, one of them active: ``read`` and ``write`` are of the active one."""

    @abstractmethod
    def read(self, config_id: str | None = None) -> SettingValues:
        """What was saved in a config (the active one when none is named), or nothing when there is no file or it cannot be read."""

    @abstractmethod
    def write(self, preferences: SettingValues, config_id: str | None = None) -> None:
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
    def expand(self, path: str) -> str:
        """A path as the user typed it, with ``~`` as their home folder."""

    @abstractmethod
    def own_file(self, config_id: str) -> Path | None:
        """The saved file of a config: None when there is none, or when it is a link to a file elsewhere."""

    @abstractmethod
    def create(self, config_id: str, preferences: SettingValues) -> None:
        """Writes a new config; AppError 422 when there is one with that id already (two instances creating the same name)."""
