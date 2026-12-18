# media

The photos of the data: where they are on this computer, their boxes and the remote ones.

## Its contract

`MediaService` (`domain/ports.py`): `locator`, `check`, `remote`, `ambiguities`, `extra_bases`, `forget`, `with_boxes`.

It needs `MediaFiles` and `RemoteImages` from outside.

## How it is made

- `domain/` — paths, gallery URLs, the placeholder image and the contract.
- `application/use_cases.py` — the contract over the ports.
- `infrastructure/` — `resolver.py` (finding photos), `boxes.py` (drawing), `remote.py` (fetching).

The web app reaches it at `/api/proxy-image` and `/api/fs/check-images`; `entrypoints/wiring/media.py` puts it together.
