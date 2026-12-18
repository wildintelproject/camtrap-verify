# trapper

Camtrap DP packages downloaded from a Trapper server. Credentials are only kept in memory. The certificate of the server is verified unless the login says it is self-signed (`verify_ssl=False`, a server the user trusts); a login that fails leaves no connection.

## Its contract

`TrapperService` (`domain/ports.py`): `login`, `research_projects`, `classification_projects`, `generate`, `task`.

It needs `TrapperGateway` from outside.

## How it is made

- `domain/` — the contract and the port.
- `application/use_cases.py` — the downloads in progress.
- `infrastructure/client.py` — `wildintel-trapper-sdk`, and its errors as `AppError`; `api_schemas.py`.

The web app reaches it at `/api/trapper`; `entrypoints/wiring/trapper.py` puts it together.
