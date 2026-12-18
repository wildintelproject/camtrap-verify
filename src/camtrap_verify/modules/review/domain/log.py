"""Actual species of rejected events, and the review log."""

import pandas as pd

from camtrap_verify.shared.tables import Tables


CORRECTIONS_FILE = "rejection_corrections.csv"
REVIEW_LOG_FILE = "review_log.csv"


NO_ANIMAL_LABEL = "No animal / empty"


CORRECTION_COLS = ["observationID", "site_occasion_key", "mediaID", "scientificName",
                   "species_safe", "iteration", "actual_species"]


def save_rejection_corrections(
    session: Tables,
    candidates: pd.DataFrame,
    species_safe: str,
    iteration: int,
    corrections: dict[str, str],
) -> pd.DataFrame:
    """Record the "actual species" typed for rejected events of one round.

    Writes ``rejection_corrections.csv``. The rows of this species and round are
    replaced (so editing a round leaves no stale entries) and the rest are kept.
    Purely informational: nothing here feeds decisions, detection histories or
    cell status. Empty values and unknown observation IDs are ignored.

    Args:
        session: The tables of the session folder.
        candidates: Full candidate manifest (used to look up metadata by ID).
        species_safe: Sanitized species name of the reviewed species.
        iteration: Round number.
        corrections: ``observationID`` -> actual species (free text).

    Returns:
        The full contents of the file after the update.
    """
    clean = {k: str(v).strip() for k, v in corrections.items() if str(v).strip()}
    meta = candidates[candidates["observationID"].isin(clean)].drop_duplicates("observationID")
    new = meta[["observationID", "site_occasion_key", "mediaID", "scientificName", "species_safe"]].copy()
    new["iteration"] = iteration
    new["actual_species"] = new["observationID"].map(clean)
    old = load_rejection_corrections(session)
    if not old.empty:
        same = (old["species_safe"] == species_safe) & (old["iteration"].astype(int) == iteration)
        old = old[~same]
    out = pd.concat([old, new[CORRECTION_COLS]], ignore_index=True)
    session.write(CORRECTIONS_FILE, out)
    return out


def load_rejection_corrections(session: Tables) -> pd.DataFrame:
    """Read ``rejection_corrections.csv`` (empty frame with the columns if absent)."""
    if not session.has(CORRECTIONS_FILE):
        return pd.DataFrame(columns=CORRECTION_COLS)
    return session.read(CORRECTIONS_FILE).fillna("")


REVIEW_LOG_COLS = ["observationID", "site_occasion_key", "species_safe", "scientificName",
                   "iteration", "decision", "decided_at"]


def save_review_log(
    session: Tables,
    candidates: pd.DataFrame,
    species_safe: str,
    iteration: int,
    confirmed: list[str],
    unsure: list[str],
    times_ms: dict[str, int],
) -> pd.DataFrame:
    """Record when each decision of a round was made, in ``review_log.csv``.

    ``times_ms`` maps ``observationID`` -> epoch milliseconds taken in the browser
    when the reviewer clicked. The decision is ``confirmed`` or ``unsure`` when
    the ID is in those lists and ``rejected`` otherwise. Rows of this species and
    round are replaced; an event that has no new time (it was restored from an
    earlier save and not touched) keeps its previous timestamp. Purely
    informational: nothing here feeds decisions, histories or cell status.

    Returns:
        The full contents of the file after the update.
    """
    old = load_review_log(session)
    prev = {}
    if not old.empty:
        same = (old["species_safe"] == species_safe) & (old["iteration"].astype(int) == iteration)
        prev = dict(zip(old.loc[same, "observationID"], old.loc[same, "decided_at"]))
        old = old[~same]
    conf, unc = set(confirmed), set(unsure)
    meta = candidates[candidates["observationID"].isin(set(times_ms) | set(prev))] \
        .drop_duplicates("observationID")
    rows = []
    for _, r in meta.iterrows():
        oid = r["observationID"]
        if oid in times_ms:
            at = pd.Timestamp(int(times_ms[oid]), unit="ms", tz="UTC").strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
        else:
            at = prev[oid]
        rows.append({
            "observationID": oid, "site_occasion_key": r["site_occasion_key"],
            "species_safe": species_safe, "scientificName": r["scientificName"],
            "iteration": iteration,
            "decision": "confirmed" if oid in conf else "unsure" if oid in unc else "rejected",
            "decided_at": at,
        })
    out = pd.concat([old, pd.DataFrame(rows, columns=REVIEW_LOG_COLS)], ignore_index=True)
    session.write(REVIEW_LOG_FILE, out)
    return out


def load_review_log(session: Tables) -> pd.DataFrame:
    """Read ``review_log.csv`` (empty frame with the columns if absent: older sessions)."""
    if not session.has(REVIEW_LOG_FILE):
        return pd.DataFrame(columns=REVIEW_LOG_COLS)
    return session.read(REVIEW_LOG_FILE).fillna("")
