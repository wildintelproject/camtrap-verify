"""The shapes the sessions ports answer with: the keys of each dict and the kind of each."""
from typing import NotRequired, TypedDict


# ``config.json``: what was chosen for the session. One written by another version can lack keys or hold more.
SessionConfig = dict[str, object]


# ``filePath``, ``deploymentID``, ``fileName`` and ``mediaID`` of a photo, as the manifest holds them.
MediaRow = dict[str, object]


class RelinkStatus(TypedDict):
    """Whether the data and the photos of the session are reachable."""

    camtrap_dir_ok: bool
    images_ok: bool
    needs_relink: bool
    camtrap_dir: str
    image_base_dir: str
    flat_search: bool


class AppState(TypedDict):
    """What the app needs to know when it starts."""

    ready: bool
    default_output_dir: str
    config: NotRequired[SessionConfig]
    session_dir: NotRequired[str]
    relink: NotRequired[RelinkStatus]


class RecentEntry(TypedDict):
    """A line of the recent list, as it is kept."""

    session_dir: str
    last_opened: str


class RecentSession(RecentEntry):
    """A session of the recent list and what its config says."""

    session_name: object
    target_species: object
    study_start: object
    study_end: object


class SessionName(TypedDict):
    """The name a session has now."""

    session_dir: str
    session_name: str
