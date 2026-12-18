"""Confirmed, rejected and unverified counts, by period (site x occasion) and by detection event."""
import json
import logging

import pandas as pd

from camtrap_verify.modules.results.domain.effort import build_false_positive_sources, build_species_effort
from camtrap_verify.modules.review.domain.decisions import (
    added_cross_keys,
    cell_states,
    confirmed_keys_set,
    load_cross,
    rounds_completed,
)
from camtrap_verify.modules.review.domain.log import load_review_log
from camtrap_verify.shared.tables import Tables

logger = logging.getLogger(__name__)


def summarize(candidates: pd.DataFrame, config: dict, session: Tables, decisions: Tables, outputs: Tables) -> dict:
    """Global counts and per-species breakdowns at both granularities, with the effort report.

    ``config`` is the session configuration; ``session``, ``decisions`` and ``outputs`` are the tables
    of the session folder, its decisions and its derived files.
    """
    # ── Rounds completed per species ──────────────────────────────────────────
    iter_by_sp = rounds_completed(decisions)

    # ── Confirmed keys and burst mapping ─────────────────────────────────────
    conf_keys = confirmed_keys_set(decisions) if decisions.exists() else set()
    confirmed_obs_ids: set[str] = set()
    if decisions.exists():
        for f in decisions.glob("decisions_*_iter*.csv"):
            df_dec = decisions.read(f)
            if "observationID" in df_dec.columns:
                confirmed_obs_ids.update(df_dec["observationID"].dropna())

    # key → (confirmed_burst_id, confirmed_rank)
    conf_burst_by_key: dict[str, tuple[int, int]] = {}
    if confirmed_obs_ids:
        conf_rows = (
            candidates[candidates["observationID"].isin(confirmed_obs_ids)][
                ["site_occasion_key", "burst_id", "rank"]
            ]
            .drop_duplicates("site_occasion_key")
        )
        for _, r in conf_rows.iterrows():
            conf_burst_by_key[r["site_occasion_key"]] = (int(r["burst_id"]), int(r["rank"]))

    # ── Period-level stats (one row per site × occasion × species cell) ───────
    periods = cell_states(candidates, decisions)
    p_counts = periods["status"].value_counts().to_dict()

    by_species: list[dict] = [
        {
            "species":    grp["scientificName"].iloc[0],
            "confirmed":  int(c.get("confirmed", 0)),
            "rejected":   int(c.get("rejected", 0)),
            "pending":    int(c.get("pending", 0)),
            "unverified": int(c.get("unverified", 0)),
        }
        for _, grp in periods.groupby("species_safe", sort=True)
        for c in [grp["status"].value_counts().to_dict()]
    ]

    # ── Detection event-level stats ─────────────────────────────────────────────
    seqs = (
        candidates
        .groupby(["site_occasion_key", "species_safe", "burst_id"])
        .agg(scientificName=("scientificName", "first"), rank=("rank", "first"))
        .reset_index()
    )

    def _seq_status(row) -> str:
        key = row["site_occasion_key"]
        bid, rank, sp = int(row["burst_id"]), int(row["rank"]), row["species_safe"]
        if key in conf_burst_by_key:
            conf_bid, conf_rank = conf_burst_by_key[key]
            if bid == conf_bid:
                return "confirmed"
            return "rejected" if rank < conf_rank else "unverified"
        return "rejected" if rank <= iter_by_sp.get(sp, 0) else "unverified"

    seqs["status"] = seqs.apply(_seq_status, axis=1)
    s_counts = seqs["status"].value_counts().to_dict()

    by_species_seqs: list[dict] = [
        {
            "species":    grp["scientificName"].iloc[0],
            "confirmed":  int(c.get("confirmed", 0)),
            "rejected":   int(c.get("rejected", 0)),
            "unverified": int(c.get("unverified", 0)),
        }
        for _, grp in seqs.groupby("species_safe", sort=True)
        for c in [grp["status"].value_counts().to_dict()]
    ]

    logger.info(
        "Results: %d periods (confirmed=%d rejected=%d pending=%d unverified=%d)",
        len(periods),
        int(p_counts.get("confirmed", 0)),
        int(p_counts.get("rejected", 0)),
        int(p_counts.get("pending", 0)),
        int(p_counts.get("unverified", 0)),
    )

    exclusions = session.read("min_score_exclusions.csv", dtype=None) if session.has("min_score_exclusions.csv") else None
    effort_df = build_species_effort(
        candidates, decisions, outputs, iter_by_sp, exclusions=exclusions,
        review_log=load_review_log(session),
        idle_seconds=int(config.get("review_idle_seconds", 120)),
    )
    effort_by_species = json.loads(effort_df.to_json(orient="records"))
    fp_df = build_false_positive_sources(effort_df, decisions, session, outputs)
    false_positive_sources = json.loads(fp_df.to_json(orient="records")) if fp_df is not None else []

    # Confirmations from another species' photo where the classifier had not
    # flagged that species: kept out of the verified histories (added_cross_keys).
    added_keys = added_cross_keys(decisions, candidates) if decisions.exists() else set()
    cross = load_cross(decisions) if added_keys else pd.DataFrame()
    added_by_species: dict[str, int] = {}
    if added_keys:
        rows = cross[cross["site_occasion_key"].isin(added_keys)].drop_duplicates("site_occasion_key")
        added_by_species = {str(k): int(v) for k, v in rows["scientificName"].value_counts().items()}

    return {
        "total":           len(periods),
        "confirmed":       int(p_counts.get("confirmed", 0)),
        "rejected":        int(p_counts.get("rejected", 0)),
        "unverified":      int(p_counts.get("unverified", 0)),
        "pending":         int(p_counts.get("pending", 0)),
        "by_species":      by_species,
        "added":           len(added_keys),
        "added_by_species": added_by_species,
        "seq_total":       len(seqs),
        "seq_confirmed":   int(s_counts.get("confirmed", 0)),
        "seq_rejected":    int(s_counts.get("rejected", 0)),
        "seq_unverified":  int(s_counts.get("unverified", 0)),
        "by_species_seqs": by_species_seqs,
        "effort_by_species": effort_by_species,
        "occasion_hours": int(config.get("occasion_hours", 0) or 0),
        "review_idle_seconds": int(config.get("review_idle_seconds", 120)),
        "record_rejection_species": bool(config.get("record_rejection_species", False)),
        "false_positive_sources": false_positive_sources,
        "min_score":       float(config.get("min_score", 0) or 0),
        "min_score_by_species": {
            sp: float(v) for sp, v in (config.get("min_score_by_species") or {}).items()
        },
    }
