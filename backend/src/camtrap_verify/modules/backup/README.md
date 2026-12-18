# backup

A copy of what the user would hate to lose, and the way to put it back: the settings that mean the same on another computer and, when asked for, the review state of the sessions of the recent list. Photos, CamtrapDP packages, folders of this computer and passwords are never in it.

A backup is a `.zip` of `manifest.json` (format, version, app version, date, sessions), `settings.json` and `sessions/<folder>.zip` (each session as its own export). A backup of a newer version is refused.

## Its contract

`BackupService` (`domain/ports.py`): `make`, `read`, `restore`.

It needs `PreferencesService` and `SessionService` (their domains only) and `BackupArchive` from outside.

## How it is made

- `domain/` — the contract, the ports and the names of the files of a backup.
- `application/use_cases.py` — `read` shows what is already here; `restore` checks every session before writing anything, then adds what is missing (and replaces what is here only when asked), and lists the sessions that could not be written.
- `infrastructure/zip_archive.py` — the zip, built and read in memory (names checked, sizes limited, nothing extracted to a folder); `api_schemas.py`.

The web app reaches it at `/api/backup`; `entrypoints/wiring/backup.py` puts it together.
