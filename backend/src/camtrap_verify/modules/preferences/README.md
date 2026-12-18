# preferences

What the user chose to keep between runs of the app (the settings page): whether the welcome page opens first, where the pickers of local data open, where new sessions are kept, the log level and the Trapper server, user and certificate option. The Trapper password is never kept.

## Its contract

`PreferencesService` (`domain/ports.py`): `get`, `update`, `set_show_welcome`.

It needs `PreferencesStore` from outside.

## How it is made

- `domain/` — the contract and the port.
- `application/use_cases.py` — the defaults of each preference.
- `infrastructure/file.py` — `preferences.json` in the app's folder (`CAMTRAP_APP_DIR`); `api_schemas.py`.

The web app reaches it at `/api/preferences`; `entrypoints/wiring/preferences.py` puts it together.
