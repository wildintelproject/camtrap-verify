# preferences

What the user chose to keep between runs of the app (the settings page): whether the welcome page opens first, Normal or Expert mode, where the pickers of local data open, where new sessions are kept, the log level, the starting values of the parameters of a new session and the Trapper server, user and certificate option. The Trapper password is never kept.

There can be several **configs**, each a saved set of all the preferences, one of them in use (the others start from the defaults): the user switches between them in the settings.

## Its contract

`PreferencesService` (`domain/ports.py`): `get`, `update`, `output_dir`, `log_info`, `log_file`, `clear_log`, `configs`, `create_config`, `activate_config`, `config_file`, `portable`, `compare`, `restore` (the last three are for the backup: what travels, how it stands against what is here, and putting it back), `set_show_welcome`.

It needs `PreferencesStore` and `AppLog` (the log file and its level) from outside.

## How it is made

- `domain/` — the contract and the port.
- `application/use_cases.py` — the defaults of each preference.
- `infrastructure/file.py` — `preferences.json` (the default config) and `configs/<id>.json` in the app's folder (`CAMTRAP_APP_DIR`), and `active_config.txt` naming the one in use; `app_log.py` — the log; `api_schemas.py`.

The web app reaches it at `/api/preferences`; `entrypoints/wiring/preferences.py` puts it together.
