# updates

The running version and whether a newer release exists.

## Its contract

`UpdatesService` (`domain/ports.py`): `version`.

It needs `Releases` from outside.

## How it is made

- `domain/` — the contract and the port.
- `application/use_cases.py` — compares the versions.
- `infrastructure/github.py` — the releases published on GitHub.

The web app reaches it at `/api/version`; `entrypoints/wiring/updates.py` puts it together.
