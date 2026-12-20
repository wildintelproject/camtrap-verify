# sessions

The review of one dataset, kept in its folder so it can be resumed, moved to another computer and relinked.

## Its contract

`SessionService` (`domain/ports.py`): `session_dir`, `revision`, `config`, `candidates`, `loaded_config`, `loaded_candidates` (the two that refuse with a 400 when no session is loaded), `rejected_media`, `paths`, `tables`, `decisions`, `outputs`, `has_outputs`, `mark`, `unmark`, `marked`, `state_summary`, `default_output_dir`, `create`, `open`, `open_existing`, `reload`, `recent`, `rename`, `set_classified_by`, `save_config`, `relink`, `relink_status`, `auto_relink`, `add_rejected_media`, `discard_rejected_media`, `export_zip`, `import_zip`, `export_recent`, `check_zip`, `session_folder_state`, `restore_session`, `remember_restored` (the last five are for the backup: the review state of the recent sessions, and putting one back by the name of its folder).

`PhotoService`: `resolver`, `resolve_image_path`, `photo`, `remote_photo`, `media_lookup`, `observation_boxes`, `image_token`. The photos of the active session.

It needs `SessionStore` from outside.

## How it is made

- `domain/` — the names in a session folder, the contract and the port.
- `application/use_cases.py` — the state of the active session.
- `infrastructure/` — `folders.py` (the port), `transfer.py` (export and import ZIP), `api_schemas.py`.

The web app reaches it at `/api/session`, `/api/state` and `/api/image`; `entrypoints/wiring/sessions.py` puts it together.
