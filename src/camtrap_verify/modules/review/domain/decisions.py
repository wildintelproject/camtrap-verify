"""What has been decided, and the state of each cell."""
import re
from typing import Optional

import pandas as pd

from camtrap_verify.shared.tables import Tables
from camtrap_verify.shared.text import sanitize


def load_all_decisions(decisions: Tables) -> pd.DataFrame:
    """Concatenate all ``decisions_*.csv`` files from the decisions directory.

    Args:
        decisions: Directory containing per-species, per-round decision CSVs.

    Returns:
        Single DataFrame with all decisions, or an empty DataFrame with the
        expected columns if no files exist.
    """
    files = decisions.glob("decisions_*.csv")
    if not files:
        return pd.DataFrame(columns=[
            "observationID", "site_occasion_key", "mediaID",
            "scientificName", "siteID", "occasion",
        ])
    return pd.concat([decisions.read(f) for f in files], ignore_index=True)


def confirmed_observations(decisions: Tables, species_cands: pd.DataFrame) -> dict[str, str]:
    """``site_occasion_key`` -> confirmed ``observationID`` for the cells of one species.

    Only confirmations whose observation belongs to ``species_cands`` are returned,
    so a cell can be shown with the detection event that was actually confirmed
    (which may come from a later round), not just with its rank-1 event.
    """
    dec = load_all_decisions(decisions)
    if dec.empty:
        return {}
    keys = set(species_cands["site_occasion_key"])
    obs = set(species_cands["observationID"].astype(str))
    dec = dec[dec["site_occasion_key"].isin(keys) & dec["observationID"].astype(str).isin(obs)]
    dec = dec.drop_duplicates("site_occasion_key", keep="last")
    return dict(zip(dec["site_occasion_key"], dec["observationID"].astype(str)))


CROSS_COLUMNS = [
    "site_occasion_key", "scientificName", "siteID", "occasion",
    "mediaID", "observationID", "source_scientificName", "saved_at",
]


def load_cross(decisions: Tables, species_safe: Optional[str] = None) -> pd.DataFrame:
    """Cross-species confirmations (``cross_*.csv``), optionally for one species."""
    frames = []
    if decisions.exists():
        pattern = f"cross_{species_safe}.csv" if species_safe else "cross_*.csv"
        for f in sorted(decisions.glob(pattern)):
            df = decisions.read(f, keep_default_na=False)
            if "site_occasion_key" in df.columns:
                frames.append(df)
    if not frames:
        return pd.DataFrame(columns=CROSS_COLUMNS)
    return pd.concat(frames, ignore_index=True)


def cross_keys_set(decisions: Tables) -> set[str]:
    """Cells confirmed from another species' gallery."""
    cross = load_cross(decisions)
    return set(cross["site_occasion_key"].replace("", pd.NA).dropna())


def added_cross_keys(decisions: Tables, candidates: "pd.DataFrame") -> set[str]:
    """Cross confirmations in cells where the species had no candidate.

    Confirming another species from a photo is meant to save work in cells the
    classifier already flagged for that species. In a cell it never flagged,
    the confirmation recovers a classifier false negative, and how many of
    those are recovered depends on which other species are being reviewed, not
    on the classifier: counting them would make detection differ among sites.
    They are therefore kept apart ("added"): not 1 in ``dethist_verified``,
    but reported in ``cell_status`` and ``dethist_verified_with_additions``.
    """
    keys = set(candidates["site_occasion_key"].dropna()) if "site_occasion_key" in candidates.columns else set()
    return cross_keys_set(decisions) - keys


def cross_key(site_id: str, occasion: int, species_safe: str) -> str:
    """``site_occasion_key`` of a cell, as built by :func:`build_candidates`."""
    return f"{site_id}_occ{int(occasion)}_{species_safe}"


def set_cross_confirmation(
    decisions: Tables,
    species: str,
    site_id: str,
    occasion: int,
    media_id: str,
    observation_id: str,
    source_species: str,
) -> str:
    """Record that a photo shown for ``source_species`` confirms ``species``.

    One confirmation per cell: a new one replaces the previous one.
    Returns the cell key.
    """
    from datetime import datetime as _dt

    sp_safe = sanitize(species)
    key = cross_key(site_id, occasion, sp_safe)
    existing = load_cross(decisions, sp_safe)
    existing = existing[existing["site_occasion_key"] != key]
    row = pd.DataFrame([{
        "site_occasion_key": key, "scientificName": species, "siteID": site_id,
        "occasion": str(int(occasion)), "mediaID": media_id,
        "observationID": observation_id or "", "source_scientificName": source_species,
        "saved_at": _dt.now().astimezone().isoformat(timespec="seconds"),
    }])
    decisions.ensure()
    decisions.write(f"cross_{sp_safe}.csv", pd.concat([existing, row], ignore_index=True)[CROSS_COLUMNS])
    return key


def remove_cross_confirmations(decisions: Tables, species_safe: str, keys: set[str]) -> int:
    """Forget cross-species confirmations of ``species_safe`` for ``keys``."""
    name = f"cross_{species_safe}.csv"
    if not decisions.has(name) or not keys:
        return 0
    existing = load_cross(decisions, species_safe)
    keep = existing[~existing["site_occasion_key"].isin(keys)]
    removed = len(existing) - len(keep)
    if keep.empty:
        decisions.delete(name)
    elif removed:
        decisions.write(name, keep[CROSS_COLUMNS])
    return removed


def confirmed_keys_set(decisions: Tables) -> set[str]:
    """Return the set of confirmed ``site_occasion_key`` values across all decision files.

    Args:
        decisions: Directory containing decision CSVs.

    Returns:
        Set of confirmed keys, empty if no decisions exist. Cells confirmed from another species'
        gallery (``cross_*.csv``) are confirmed too.
    """
    dec = load_all_decisions(decisions)
    keys = set() if dec.empty else set(dec["site_occasion_key"].dropna().unique())
    return keys | cross_keys_set(decisions)


def save_decisions(
    decisions: Tables,
    candidates: pd.DataFrame,
    species_safe: str,
    iteration: int,
    confirmed_ids: list[str],
) -> pd.DataFrame:
    """Persist confirmed observation IDs to ``decisions_{species_safe}_iter{N}.csv``.

    Writes an empty file when ``confirmed_ids`` is empty so the round is
    recorded and the species does not regress to a previous state.

    Args:
        decisions: Directory where decision CSVs are stored.
        candidates: Full candidate manifest (used to look up metadata by ID).
        species_safe: Sanitized species name used in the filename.
        iteration: Round number used in the filename.
        confirmed_ids: List of ``observationID`` values confirmed by the expert.

    Returns:
        DataFrame of the confirmed rows that was written to disk.
    """
    decisions.ensure()
    cols = ["observationID", "site_occasion_key", "mediaID",
            "scientificName", "siteID", "occasion"]
    # Only this species' rows: an observationID repeated in another species' cells must never
    # confirm those cells.
    if "species_safe" in candidates.columns:
        candidates = candidates[candidates["species_safe"] == species_safe]
    if not confirmed_ids:
        df = candidates.iloc[0:0][cols]
    else:
        df = candidates[candidates["observationID"].isin(confirmed_ids)][cols]
    decisions.write(f"decisions_{species_safe}_iter{iteration}.csv", df)
    return df


def save_unsure(
    decisions: Tables,
    candidates: pd.DataFrame,
    species_safe: str,
    iteration: int,
    unsure_ids: list[str],
) -> pd.DataFrame:
    """Persist the events marked *unsure* in a round to ``unsure_{species}_iter{N}.csv``.

    An unsure event is a rejection as far as occupancy is concerned: nothing
    here feeds ``decisions_*.csv``, detection histories or cell status. The file
    only records the flag so unsure decisions can be counted and restored. It
    is always (over)written, even when empty, so a changed round leaves no stale flags.

    Args:
        decisions: Directory where decision CSVs are stored.
        candidates: Full candidate manifest (used to look up metadata by ID).
        species_safe: Sanitized species name used in the filename.
        iteration: Round number used in the filename.
        unsure_ids: ``observationID`` values of the events marked unsure.

    Returns:
        DataFrame of the rows that was written to disk.
    """
    decisions.ensure()
    cols = ["observationID", "site_occasion_key", "mediaID",
            "scientificName", "siteID", "occasion"]
    if "species_safe" in candidates.columns:                 # see save_decisions
        candidates = candidates[candidates["species_safe"] == species_safe]
    df = candidates[candidates["observationID"].isin(unsure_ids)][cols] \
        if unsure_ids else candidates.iloc[0:0][cols]
    decisions.write(f"unsure_{species_safe}_iter{iteration}.csv", df)
    return df


DECISION_COLUMNS = ["observationID", "site_occasion_key", "mediaID", "scientificName", "siteID", "occasion"]


_UNSURE_FILE_RE = re.compile(r"unsure_(.+)_iter(\d+)\.csv")


def load_all_unsure(decisions: Tables, species_safe: Optional[str] = None) -> pd.DataFrame:
    """Every event marked *unsure* in a round (``unsure_<sp>_iter<N>.csv``), optionally of one species.

    Adds a ``round`` column. Empty frame with the columns when there is none. The files that
    record settled pending cells (``unsure_cleared_<sp>.csv``) are not events and are skipped.
    """
    frames = []
    if decisions.exists():
        for f in sorted(decisions.glob("unsure_*_iter*.csv")):
            m = _UNSURE_FILE_RE.fullmatch(f)
            if m and (species_safe is None or m.group(1) == species_safe):
                df = decisions.read(f)
                df["round"] = int(m.group(2))
                frames.append(df)
    if not frames:
        return pd.DataFrame(columns=[*DECISION_COLUMNS, "round"])
    return pd.concat(frames, ignore_index=True)


def cleared_keys_set(decisions: Tables) -> set[str]:
    """Pending cells an expert later resolved as *not detected*."""
    keys: set[str] = set()
    if decisions.exists():
        for f in decisions.glob("unsure_cleared_*.csv"):
            df = decisions.read(f)
            if "site_occasion_key" in df.columns:
                keys.update(df["site_occasion_key"].dropna())
    return keys


def load_pending_rejected(decisions: Tables, species_safe: Optional[str] = None) -> set[tuple[str, int]]:
    """Unsure events the expert rejected in the pending review, as ``(site_occasion_key, rank)``
    (``pending_rejected_<sp>.csv``)."""
    out: set[tuple[str, int]] = set()
    if decisions.exists():
        pattern = f"pending_rejected_{species_safe}.csv" if species_safe else "pending_rejected_*.csv"
        for f in decisions.glob(pattern):
            df = decisions.read(f)
            if {"site_occasion_key", "rank"} <= set(df.columns):
                out.update(zip(df["site_occasion_key"], df["rank"].astype(int)))
    return out


def pending_queue(decisions: Tables, species_safe: str, keys: set[str]) -> dict[str, tuple[list[int], int]]:
    """For each pending cell in ``keys``: the ranks of its unsure events still to be shown in the
    pending review (lowest first), and how many unsure events it had in total.

    The pending review goes in rounds, like the main review: each round shows one unsure event per
    cell; rejecting it brings the cell's next unsure event in the next round, and rejecting the last
    one settles the cell as not detected.
    """
    unsure = load_all_unsure(decisions, species_safe)
    unsure = unsure[unsure["site_occasion_key"].isin(keys)]
    rejected = load_pending_rejected(decisions, species_safe)
    out: dict[str, tuple[list[int], int]] = {}
    for key, grp in unsure.groupby("site_occasion_key"):
        ranks = sorted(set(grp["round"].astype(int)))
        out[str(key)] = ([r for r in ranks if (key, r) not in rejected], len(ranks))
    return out


def cell_states(candidates: pd.DataFrame, decisions: Tables) -> pd.DataFrame:
    """One row per site x occasion x species cell with its review status.

    * ``confirmed``: an expert confirmed one of its detection events.
    * ``rejected``: every available event was reviewed and none confirmed (a verified 0).
    * ``pending``: like ``rejected``, but at least one event was marked *unsure* and no expert has
      settled it yet ("pending expert review"): it is NA, not 0, in the verified histories.
    * ``unverified``: the rounds have not reached all its events yet.

    Returns a frame with ``site_occasion_key``, ``species_safe``, ``scientificName``, ``siteID``,
    ``occasion``, ``max_rank`` and ``status``.
    """
    cols = ["site_occasion_key", "species_safe", "scientificName", "siteID", "occasion", "max_rank", "status"]
    if candidates is None or candidates.empty:
        return pd.DataFrame(columns=cols)
    cells = (
        candidates.groupby(["site_occasion_key", "species_safe"], sort=True)
        .agg(scientificName=("scientificName", "first"), siteID=("siteID", "first"),
             occasion=("occasion", "first"), max_rank=("rank", "max"))
        .reset_index()
    )
    conf = confirmed_keys_set(decisions) if decisions.exists() else set()
    unsure = set(load_all_unsure(decisions)["site_occasion_key"].dropna()) - cleared_keys_set(decisions)
    rounds = rounds_completed(decisions)
    done = cells["species_safe"].astype(str).map(rounds).fillna(0)
    exhausted = cells["max_rank"].astype(int) <= done
    cells["status"] = "unverified"
    cells.loc[exhausted, "status"] = "rejected"
    cells.loc[exhausted & cells["site_occasion_key"].isin(unsure), "status"] = "pending"
    cells.loc[cells["site_occasion_key"].isin(conf), "status"] = "confirmed"
    return cells[cols]


def resolve_pending(
    decisions: Tables,
    candidates: pd.DataFrame,
    species_safe: str,
    confirmed_ids: list[str],
    rejected_keys: list[str],
) -> tuple[int, int]:
    """Record an expert's verdict on cells that were pending expert review.

    Confirmed representative observations are appended to ``decisions_<sp>_pending.csv`` (read like
    any decision file, without counting as a new round). A rejected cell's current unsure event is
    appended to ``pending_rejected_<sp>.csv``; if it was the cell's last unsure event the cell is
    settled as not detected (``unsure_cleared_<sp>.csv``), otherwise it stays pending and shows its
    next unsure event. Cells left unsure again are not mentioned and stay pending.

    Returns ``(n_confirmed, n_rejected)``: cells confirmed, and cells settled as not detected.
    """
    decisions.ensure()
    sp_cands = candidates[candidates["species_safe"] == species_safe]
    states = cell_states(sp_cands, decisions)
    pending = set(states.loc[states["status"] == "pending", "site_occasion_key"])

    conf_rows = sp_cands[
        sp_cands["observationID"].isin(confirmed_ids) & sp_cands["site_occasion_key"].isin(pending)
    ][DECISION_COLUMNS].drop_duplicates("site_occasion_key")
    if not conf_rows.empty:
        name = f"decisions_{species_safe}_pending.csv"
        if decisions.has(name):
            conf_rows = pd.concat([decisions.read(name), conf_rows.astype(str)])
        decisions.write(name, conf_rows.drop_duplicates("site_occasion_key"))

    confirmed_keys = set(conf_rows["site_occasion_key"]) if not conf_rows.empty else set()
    # Rejecting a pending card rejects the unsure event it shows. The cell is settled as not detected
    # only when that was its last unsure event; otherwise its next unsure event comes in the next round.
    to_reject = (set(rejected_keys) & pending) - confirmed_keys
    queue = pending_queue(decisions, species_safe, to_reject)
    rej_rows = [{"site_occasion_key": k, "rank": queue[k][0][0]} for k in sorted(to_reject) if queue.get(k, ([],))[0]]
    if rej_rows:
        name = f"pending_rejected_{species_safe}.csv"
        new = pd.DataFrame(rej_rows).astype(str)
        if decisions.has(name):
            new = pd.concat([decisions.read(name), new])
        decisions.write(name, new.drop_duplicates())
    cleared = sorted(k for k in to_reject if len(queue.get(k, ([],))[0]) <= 1)
    if cleared:
        name = f"unsure_cleared_{species_safe}.csv"
        existing = decisions.read(name) if decisions.has(name) else pd.DataFrame(columns=["site_occasion_key"])
        settled = pd.concat([existing, pd.DataFrame({"site_occasion_key": cleared})]).drop_duplicates("site_occasion_key")
        decisions.write(name, settled)
    return len(confirmed_keys), len(cleared)


def rounds_completed(decisions: Tables) -> dict[str, int]:
    """Return ``species_safe`` -> highest completed round, from ``decisions_*_iter<N>.csv``."""
    done: dict[str, int] = {}
    if decisions.exists():
        for f in decisions.glob("decisions_*_iter*.csv"):
            m = re.match(r"decisions_(.+)_iter(\d+)\.csv", f)
            if m:
                done[m.group(1)] = max(done.get(m.group(1), 0), int(m.group(2)))
    return done
