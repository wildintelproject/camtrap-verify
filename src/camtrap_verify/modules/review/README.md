# review

What the reviewer sees and records. Saving a decision is in `workflow`, which also brings the results up to date.

## Its contract

`ReviewService` (`domain/ports.py`): `species_list`, `events`, `review_events`, `pending_events`, `decisions`, `taxa`, `rejected`, `reject_burst`, `unreject`, `progress`, `save_progress`.

## How it is made

- `domain/` — candidates, gallery events, decisions, review log and saved progress.
- `application/use_cases.py` — the contract over the active session.
- `infrastructure/api_schemas.py` — what its routes are asked.

The web app reaches it at `/api/species` and `/api/decisions`; `entrypoints/wiring/review.py` puts it together.
