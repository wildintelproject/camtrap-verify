# workflow

The actions that change what has been decided: each saves it and brings the derived files up to date, or marks them stale. It puts the other modules together, so none of them needs the others both ways.

## Its contract

`WorkflowService` (`domain/ports.py`): `setup`, `save_round`, `replace_species_decisions`, `settle_pending`, `reopen_last_round`, `cross_status`, `add_cross`, `remove_cross`, `set_classified_by`, `load_session`, `import_session`, `relink_session`.

## How it is made

- `domain/` — the contract and what the user chooses.
- `application/use_cases.py` — the actions.
- `infrastructure/api_schemas.py` — what its routes are asked.

The web app reaches it at `/api/setup`, `/api/decisions`, `/api/cross` and `/api/session`; `entrypoints/wiring/workflow.py` puts it together.
