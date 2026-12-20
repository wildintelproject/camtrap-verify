"""The contract of the backup module and what it needs from outside."""
from abc import ABC, abstractmethod
from dataclasses import dataclass

from camtrap_verify.modules.backup.domain.records import BackupSession
from camtrap_verify.modules.sessions.domain.ports import SessionArchive
from camtrap_verify.modules.backup.domain.shapes import BackupContents, BackupPlan, Manifest, Restoration
from camtrap_verify.modules.preferences.domain.shapes import SettingValues


@dataclass(frozen=True)
class Backup:
    """What a backup file holds, read and checked: nothing of it has been put anywhere."""
    manifest: Manifest
    settings: SettingValues
    sessions: list[BackupSession]
    data: dict[str, bytes]          # the zip of each session by its folder, read once: what is checked is what is written


class BackupService(ABC):
    """A copy of what the user would hate to lose, and the way to put it back."""

    @abstractmethod
    def make(self, with_sessions: bool) -> tuple[str, bytes]:
        """File name and contents of a backup of the settings that mean the same on another computer and, when ``with_sessions``,
        of the review state of the sessions of the recent list (a session that cannot be read, or that a restore would refuse, is left out and the
        manifest says it in ``left_out``). Never a folder of this computer, a password or a photo."""

    @abstractmethod
    def plan(self, with_sessions: bool) -> BackupPlan:
        """What ``make`` would hold of the sessions (``sessions``: folder and name) and what it would leave out and why (``left_out``:
        folder and reason), so that the user knows before downloading. Nothing is written."""

    @abstractmethod
    def read(self, zip_path: str) -> BackupContents:
        """What a backup holds and how much of it is already here (``manifest``, ``settings`` as counts and each value, ``sessions``
        each flagged ``exists``, ``blocked`` (a folder that is not a session is in the way) or ``invalid`` (it cannot be restored). Nothing is written. ``AppError`` 400 when the file is not a backup, is damaged or is of a newer version."""

    @abstractmethod
    def restore(self, zip_path: str, replace: bool) -> Restoration:
        """Puts a backup back: what is not here is added; what is, is left as it is unless ``replace``. Everything is checked before
        anything is written, so a backup that cannot be restored changes nothing. Returns what was ``added``, ``replaced`` and
        ``kept`` of the ``settings`` and of the ``sessions`` (these with the ones that ``failed`` while being written)."""


class BackupArchive(ABC):
    """The file: how a backup is written and read."""

    @abstractmethod
    def write(self, manifest: Manifest, settings: SettingValues, sessions: list[SessionArchive]) -> bytes:
        """The zip of a backup."""

    @abstractmethod
    def read(self, zip_path: str) -> Backup:
        """Reads and checks a backup file, once, whole (the sessions in it too, within limits); ``AppError`` 400 when it cannot be one."""

