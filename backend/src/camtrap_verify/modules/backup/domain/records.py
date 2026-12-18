"""The rules of a backup: what it is called, what its files are called and the version of its format.

A backup is a ``.zip`` of ``manifest.json``, ``settings.json`` and, when the user asked for them, ``sessions/<folder>.zip`` (the review
state of a session, as its own export)."""
from dataclasses import dataclass

FORMAT = "camtrap-verify-backup"
VERSION = 1
MANIFEST = "manifest.json"
SETTINGS = "settings.json"
SESSIONS = "sessions"

# What a backup can hold and still be read back: a backup made here must be one this app restores, so the ones that make it and the
# ones that read it are the same numbers.
MAX_BYTES = 256 * 1024**2                       # the whole file, and all of it opened: it is read once into memory
MAX_SESSION_BYTES = 64 * 1024**2                # a session zip (the review state of a session is small)
MAX_JSON_BYTES = 1024 * 1024                    # the manifest and the settings are small: more than this is not a backup
MAX_SESSIONS = 200


def session_entry(folder: str) -> str:
    return f"{SESSIONS}/{folder}.zip"


@dataclass(frozen=True)
class LeftOut:
    """A session of the recent list that a backup does not hold, and why: ``unreadable``, ``too_large``, ``too_many`` or ``not_restorable``."""
    folder: str
    reason: str


@dataclass(frozen=True)
class BackupSession:
    """A session a backup holds: the name of its folder and the name the user gave it."""
    folder: str
    session_name: str
