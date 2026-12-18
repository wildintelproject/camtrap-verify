# multiclassifier

Several classifiers combined into one scored Camtrap DP, run in the background.

## Its contract

`MulticlassifierService` (`domain/ports.py`): `defaults`, `labels`, `groups`, `start`, `job`.

It needs `Combiner` from outside.

## How it is made

- `domain/` — configuration, models, evaluation and taxonomy.
- `application/use_cases.py` — checks the request, keeps the jobs.
- `infrastructure/` — `ingest.py` and `pipeline.py` (read and write the datasets), `combiner.py` (the port), `api_schemas.py`.

The web app reaches it at `/api/multiclassifier`; `entrypoints/wiring/multiclassifier.py` puts it together.
