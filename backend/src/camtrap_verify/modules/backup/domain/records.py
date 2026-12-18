"""The rules of a backup: what it is called, what its files are called and the version of its format.

A backup is a ``.zip`` of ``manifest.json``, ``settings.json`` and, when the user asked for them, ``sessions/<folder>.zip`` (the review
state of a session, as its own export)."""
from dataclasses import dataclass

FORMAT = "camtrap-verify-backup"
VERSION = 1
MANIFEST = "manifest.json"
SETTINGS = "settings.json"
SESSIONS = "sessions"


def session_entry(folder: str) -> str:
    return f"{SESSIONS}/{folder}.zip"


@dataclass(frozen=True)
class BackupSession:
    """A session a backup holds: the name of its folder and the name the user gave it."""
    folder: str
    session_name: str
