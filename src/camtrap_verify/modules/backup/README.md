# backup

A copy of what the user would hate to lose, and the way to put it back: the settings that mean the same on another computer and, when asked for, the review state of the sessions of the recent list. Photos, CamtrapDP packages, folders of this computer and passwords are never in it.

A backup is a `.zip` of `manifest.json` (format, version, app version, date, sessions), `settings.json` and `sessions/<folder>.zip` (each session as its own export). A backup of a newer version is refused.

## Its contract

`BackupService` (`domain/ports.py`): `make`, `plan`, `read`, `restore`.

It needs `PreferencesService` and `SessionService` (their domains only) and `BackupArchive` from outside.

## How it is made

- `domain/` — the contract, the ports and the names of the files of a backup.
- `application/use_cases.py` — `read` shows what is already here, which sessions could not be restored and each setting with its value (a backup can name a Trapper server); `restore` checks every session before writing anything, then adds what is missing (and replaces what is here only when asked), lists the sessions that could not be written and adds the ones put back to the recent list.
- `infrastructure/zip_archive.py` — the zip, built and read once into memory (names checked, sizes and counts limited, a damaged file is an answer, nothing extracted to a folder: what is checked is what is written); `api_schemas.py`.

The web app reaches it at `/api/backup`; `entrypoints/wiring/backup.py` puts it together.
