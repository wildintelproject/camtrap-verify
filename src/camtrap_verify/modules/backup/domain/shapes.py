"""The shapes the backup ports answer with: the keys of each dict and the kind of each."""
from typing import TypedDict

from camtrap_verify.modules.preferences.domain.shapes import SettingsComparison, SettingsRestoration


# The description of a backup, as written in its file: a file of another version can hold more keys.
Manifest = dict[str, object]


class PlannedSession(TypedDict):
    """A session a backup would hold."""

    folder: str
    session_name: str


class LeftOutSession(TypedDict):
    """A session a backup would not hold, and why."""

    folder: str
    reason: str


class BackupPlan(TypedDict):
    """What a backup would hold of the sessions."""

    sessions: list[PlannedSession]
    left_out: list[LeftOutSession]


class BackupSessionState(TypedDict):
    """A session of a backup and what is here in its place."""

    folder: str
    session_name: str
    exists: bool
    blocked: bool
    invalid: bool


class BackupContents(TypedDict):
    """What a backup holds and how much of it is already here."""

    manifest: Manifest
    settings: SettingsComparison
    sessions: list[BackupSessionState]


class FailedSession(TypedDict):
    """A session that could not be written."""

    folder: str
    error: str


class SessionsRestoration(TypedDict):
    """What was done with the sessions of a backup."""

    added: int
    replaced: int
    kept: int
    failed: list[FailedSession]


class Restoration(TypedDict):
    """What a restore did."""

    settings: SettingsRestoration
    sessions: SessionsRestoration
