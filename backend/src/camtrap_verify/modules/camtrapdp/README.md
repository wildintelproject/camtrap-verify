# camtrapdp

Camtrap DP packages: looking into them, reading them and making them from a classifier's CSV.

## Its contract

`CamtrapService` (`domain/ports.py`): `read_resource`, `folder_exists`, `resource`, `datapackage`, `load`, `deployments`, `validate`, `fingerprint`, `observed_species`, `inspect`, `convert_deepfaune_file`, `convert_csv_file`, `archive_stats`, `convert_deepfaune`, `convert_csv`.

It needs `CamtrapFolders` from outside.

## How it is made

- `domain/` — records, `observationTags`, the default descriptor and what is read from a source folder or CSV.
- `application/use_cases.py` — the contract over the port.
- `infrastructure/files.py` — the folders on disk; `conversions.py` — the converters; `api_schemas.py` — what `/api/convert` is asked.

The web app reaches it at `/api/convert` and `/api/fs/inspect`; `entrypoints/wiring/camtrapdp.py` puts it together.
