# results

Everything derived from the decisions: detection histories, effort reports, occupancy fits and the verified package.

## Its contract

`ResultsService` (`domain/ports.py`): `rebuild`, `ensure_fresh`, `mark_stale`, `summary`, `occupancy`, `archive`, `open_folder`.

It needs `VerifiedPackage`, `SessionArchiver` and `FileManager` from outside.

## How it is made

- `domain/` — histories, effort, summary, occupancy, random subsample and the verified observations.
- `application/use_cases.py` — what is rebuilt and when.
- `infrastructure/` — `export.py` (the package), `archive.py`, `file_manager.py`, `session_folder.py` (a finished session, for the command line).

The web app reaches it at `/api/results` and `/api/open-folder`; `entrypoints/wiring/results.py` puts it together.
