# files

What the user picks on this computer: folders, files and the columns of a CSV.

## Its contract

`FilesService` (`domain/ports.py`): `browse`, `csv_headers`, `csv_labels`.

It needs `Disk` from outside.

## How it is made

- `domain/` — the contract and the port.
- `application/use_cases.py` — the contract over the port.
- `infrastructure/disk.py` — this computer's disk.

The web app reaches it at `/api/fs`; `entrypoints/wiring/files.py` puts it together.
