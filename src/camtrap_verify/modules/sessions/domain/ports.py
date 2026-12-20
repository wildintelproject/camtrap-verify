"""The contract of the sessions module and what it needs from outside."""
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import pandas as pd

from camtrap_verify.modules.media.domain.ports import MediaLocator
from camtrap_verify.shared.tables import Tables
from camtrap_verify.modules.sessions.domain.shapes import AppState, MediaRow, RecentEntry, RecentSession, RelinkStatus, SessionConfig, SessionName


@dataclass(frozen=True)
class SessionArchive:
    """A session of the recent list, zipped (its review state only), under the name its folder has in a backup."""
    folder: str
    session_name: str
    data: bytes


@dataclass(frozen=True)
class SessionLeftOut:
    """A session of the recent list that is not in an export, and why (``unreadable``)."""
    folder: str
    reason: str


@dataclass(frozen=True)
class SessionExport:
    """The sessions of the recent list, zipped, and the ones that could not be."""
    archives: list[SessionArchive]
    left_out: list[SessionLeftOut]


@dataclass
class Photo:
    """A photo to serve: its file, or the bytes made from it."""

    path: Path
    content: Optional[bytes] = None
    media_type: Optional[str] = None


class PhotoService(ABC):
    """The photos of the active session: where they are on this computer and how they are served."""

    @abstractmethod
    def resolver(self) -> Optional[MediaLocator]:
        """Locator of the photos of the active session, kept while the session and its folders stay."""

    @abstractmethod
    def resolve_image_path(self, media_id: str) -> Optional[Path]:
        """Local path of a candidate photo, or None when the ID is unknown."""

    @abstractmethod
    def photo(self, media_id: str, observation_id: Optional[str], boxes: bool) -> "Photo":
        """A candidate photo, with the boxes of an observation drawn when asked."""

    @abstractmethod
    def remote_photo(self, url: str) -> tuple[bytes, str]:
        """A photo of the active session kept on another server, as ``(bytes, media type)``. No other address is fetched."""

    @abstractmethod
    def media_lookup(self, media_id: str) -> Optional[MediaRow]:
        """``filePath``, ``deploymentID`` and ``fileName`` of a candidate photo."""

    @abstractmethod
    def observation_boxes(self, observation_id: str) -> Optional[str]:
        """Raw ``bboxes`` text of an observation, or None."""

    @abstractmethod
    def image_token(self) -> str:
        """Short token of the session for image URLs, so a browser can cache them."""


class SessionService(ABC):
    """The active session: the review of one dataset, kept in its folder."""

    @abstractmethod
    def session_dir(self) -> Optional[Path]:
        """Folder of the active session, or None."""

    @abstractmethod
    def revision(self) -> int:
        """Grows each time a session is made, opened or relinked: what was read before is stale."""

    @abstractmethod
    def config(self) -> Optional[SessionConfig]:
        """``config.json`` of the active session, or None."""

    @abstractmethod
    def candidates(self) -> Optional[pd.DataFrame]:
        """Candidate manifest of the active session, or None."""

    @abstractmethod
    def loaded_candidates(self) -> pd.DataFrame:
        """The candidate manifest of the session in use; an ``AppError`` (400) when there is none."""

    @abstractmethod
    def loaded_config(self) -> SessionConfig:
        """``config.json`` of the session in use; an ``AppError`` (400) when there is none."""

    @abstractmethod
    def rejected_media(self) -> set[str]:
        """Photos removed by hand."""

    @abstractmethod
    def paths(self) -> dict[str, Path]:
        """Well-known paths of the active session; refused when there is none."""

    @abstractmethod
    def tables(self) -> Tables:
        """The tables of the session folder itself."""

    @abstractmethod
    def decisions(self) -> Tables:
        """The decision tables of the active session."""

    @abstractmethod
    def outputs(self) -> Tables:
        """The derived tables (``occupancy_inputs/``) of the active session."""

    @abstractmethod
    def has_outputs(self) -> bool:
        """Whether ``occupancy_inputs/`` has anything."""

    @abstractmethod
    def mark(self, marker: str, text: str = "") -> None:
        """Leave a marker in the session folder."""

    @abstractmethod
    def unmark(self, marker: str) -> None:
        """Remove a marker."""

    @abstractmethod
    def marked(self, marker: str) -> bool:
        """Whether the marker is there."""

    @abstractmethod
    def state_summary(self) -> AppState:
        """What the app needs to know when it starts."""

    @abstractmethod
    def default_output_dir(self) -> Path:
        """Where sessions are made when no folder is chosen."""

    @abstractmethod
    def set_classified_by(self, value: str) -> str:
        """Change who is credited in ``classifiedBy``."""

    @abstractmethod
    def save_config(self) -> None:
        """Write the configuration of the active session."""

    @abstractmethod
    def add_rejected_media(self, media_ids: list[str]) -> set[str]:
        """Remove photos from the review."""

    @abstractmethod
    def discard_rejected_media(self, media_ids: list[str]) -> None:
        """Put photos back."""


class SessionLibraryService(ABC):
    """The sessions on this computer: making, opening, listing and moving them. The one opened becomes the active one."""

    @abstractmethod
    def create(self, base_out: Optional[Path], config: SessionConfig, candidates: pd.DataFrame, exclusions: pd.DataFrame) -> Path:
        """Make a new session folder with its manifest and open it."""

    @abstractmethod
    def open(self, session_dir: Path) -> None:
        """Load a session folder and make it the active one."""

    @abstractmethod
    def open_existing(self, session_dir: str) -> Path:
        """Open the folder the user asked for; refused when it is not there."""

    @abstractmethod
    def reload(self) -> None:
        """Restore the last active session, if it is still there."""

    @abstractmethod
    def recent(self) -> list[RecentSession]:
        """Recently opened sessions still on disk, most recent first."""

    @abstractmethod
    def rename(self, session_dir: str, name: str) -> SessionName:
        """Name the active session or a recent one."""

    @abstractmethod
    def relink(self, camtrap_dir: str, image_base_dir: str, flat_search: bool) -> RelinkStatus:
        """Point the session at its data on this computer, after checking it is the same dataset."""

    @abstractmethod
    def relink_status(self) -> RelinkStatus:
        """Whether the data and photos of the session are reachable."""

    @abstractmethod
    def auto_relink(self) -> RelinkStatus:
        """Reuse the data folder of another local session on the same dataset, if needed."""

    @abstractmethod
    def export_zip(self) -> tuple[str, bytes]:
        """File name and contents of the ZIP of the active session."""

    @abstractmethod
    def import_zip(self, zip_path: str) -> Path:
        """Extract an exported session into a new folder and open it."""


class SessionBackupService(ABC):
    """What the backup needs of the recent sessions: their review state, and putting one back by the name of its folder."""

    @abstractmethod
    def export_recent(self) -> SessionExport:
        """The review state of every session of the recent list, each zipped as ``export_zip`` does; a folder name that two
        sessions share gets a number. A session that cannot be read is left out, logged and said in ``left_out``."""

    @abstractmethod
    def check_zip(self, data: bytes) -> None:
        """Says whether ``data`` is the ZIP of a session that can be restored; ``AppError`` 400 when it is not. Nothing is written."""

    @abstractmethod
    def session_folder_state(self, folder: str) -> str:
        """What the folder of that name in the folder of new sessions is: ``none`` (there is nothing), ``session`` (a session of this app)
        or ``other`` (something is there that is not a session: a folder without a config, a file, a link)."""

    @abstractmethod
    def restore_session(self, folder: str, data: bytes, replace: bool) -> str:
        """Puts the session zipped in ``data`` back in the folder of that name of the folder of new sessions: ``added`` (there was none),
        ``replaced`` (its review state is now the one of the zip, the rest of the folder stays, and where its data and photos are on this
        computer stays) or ``kept`` (there was one and ``replace`` is off, it is the open session, the folder is not a session, or it is
        the session of another dataset). ``AppError`` 400 for a name that is not a folder name or a zip that is not a session."""

    @abstractmethod
    def remember_restored(self, folders: list[str]) -> None:
        """Adds the sessions that were put back (by the name of their folder) to the recent list, after the ones there, and dropping
        the oldest of the ones there when the list is full, never the ones just put back."""


class SessionHistory(ABC):
    """What the app remembers of its sessions, in its own folder: the recent ones and the last active one."""

    @abstractmethod
    def read_recent(self) -> list[RecentEntry]:
        """The recent-sessions list."""

    @abstractmethod
    def write_recent(self, entries: list[RecentEntry]) -> None:
        """Save it."""

    @abstractmethod
    def read_pointer(self) -> Optional[Path]:
        """Folder of the last active session, or None."""

    @abstractmethod
    def write_pointer(self, session_dir: Path) -> None:
        """Remember the active session."""


class SessionArchives(ABC):
    """Sessions as ZIP files."""

    @abstractmethod
    def export_zip(self, session_dir: Path) -> bytes:
        """The review state of a session as a ZIP."""

    @abstractmethod
    def extract_zip(self, zip_path: str, output_dir: Path) -> Path:
        """Extract an exported session into a new folder of ``output_dir``."""

    @abstractmethod
    def check_zip(self, data: bytes) -> None:
        """``AppError`` 400 when ``data`` is not the ZIP of a session that can be restored (every file in it readable). Nothing is written."""

    @abstractmethod
    def folder_state(self, folder: Path) -> str:
        """``none``, ``session`` or ``other``; see ``SessionService.session_folder_state``."""

    @abstractmethod
    def restore_zip(self, data: bytes, dest: Path, replace: bool) -> str:
        """Put a session zipped in ``data`` at ``dest`` (``added``, ``replaced`` or ``kept``; see ``SessionService.restore_session``)."""


class SessionStore(SessionHistory, SessionArchives):
    """What the module needs from the disk: session folders and the app's own files."""

    @abstractmethod
    def same_folder(self, left: Path, right: Path) -> bool:
        """Whether both name one folder, whatever the way (a link, a ``.``, another case on a system that ignores it)."""

    @abstractmethod
    def read_config(self, session_dir: Path) -> SessionConfig:
        """Read ``config.json``; raises OSError or ValueError."""

    @abstractmethod
    def write_config(self, session_dir: Path, config: SessionConfig) -> None:
        """Write ``config.json`` whole or not at all."""

    @abstractmethod
    def has_config(self, session_dir: Path) -> bool:
        """Whether the folder has a ``config.json``."""

    @abstractmethod
    def has_manifest(self, session_dir: Path) -> bool:
        """Whether the folder has a candidate manifest."""

    @abstractmethod
    def read_manifest(self, session_dir: Path) -> pd.DataFrame:
        """Read the candidate manifest."""

    @abstractmethod
    def read_rejected(self, session_dir: Path) -> set[str]:
        """Photos removed by hand in that session."""

    @abstractmethod
    def write_rejected(self, session_dir: Path, media_ids: set[str]) -> None:
        """Save them."""

    @abstractmethod
    def create_folder(self, base_out: Path) -> Path:
        """A new session folder, named after the moment."""

    @abstractmethod
    def write_manifest(self, session_dir: Path, candidates: pd.DataFrame, exclusions: pd.DataFrame) -> None:
        """Write the manifest and the events left out by the score."""

    @abstractmethod
    def remove_folder(self, folder: Path) -> None:
        """Delete a half-imported folder."""

    @abstractmethod
    def tables(self, folder: Path) -> Tables:
        """The CSV tables of a folder."""

    @abstractmethod
    def mark(self, session_dir: Path, marker: str, text: str) -> None:
        """Write a marker file."""

    @abstractmethod
    def unmark(self, session_dir: Path, marker: str) -> None:
        """Remove a marker file."""

    @abstractmethod
    def marked(self, session_dir: Path, marker: str) -> bool:
        """Whether the marker file is there."""

    @abstractmethod
    def is_dir(self, folder: Path) -> bool:
        """Whether that folder is there."""

    @abstractmethod
    def is_file(self, path: Path) -> bool:
        """Whether that file is there."""

    @abstractmethod
    def reach(self, path: Path) -> None:
        """Check the file can be reached; raises OSError."""

    @abstractmethod
    def first_bytes(self, path: Path) -> bytes:
        """The start of a file, enough to tell what kind of image it is; raises OSError."""

    @abstractmethod
    def has_contents(self, folder: Path) -> bool:
        """Whether the folder is there and not empty."""

    @abstractmethod
    def default_output_dir(self) -> Path:
        """Where sessions are made when no folder is chosen."""
