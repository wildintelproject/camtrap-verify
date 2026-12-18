"""Review effort and false-positive sources."""
from typing import Optional

import pandas as pd

from camtrap_verify.shared.tables import Tables
from camtrap_verify.modules.review.domain.decisions import (
    cell_states,
    cleared_keys_set,
    cross_keys_set,
    load_all_decisions,
    load_all_unsure,
)
from camtrap_verify.modules.review.domain.log import CORRECTIONS_FILE, load_rejection_corrections


def build_false_positive_sources(
    effort: pd.DataFrame,
    decisions: Tables,
    session: Tables,
    out: Tables,
) -> Optional[pd.DataFrame]:
    """Write ``false_positive_sources.csv``: what rejected events actually were, per species.

    One row per (species, actual species) with the number of rejected events and
    their share of **all** the rejected events of that species, plus a
    ``(not recorded)`` row for rejected events with no correction, so the shares
    add up to 100 % and the coverage of the recording is visible. A rejected
    event is any inspected event that was not confirmed (unsure events
    included, since they behave as rejections).

    Args:
        effort: Per-species rows of :func:`build_species_effort` (``TOTAL`` is ignored).
        decisions: Directory with the decision CSVs (to drop corrections of
            events that were confirmed afterwards).
        session: The tables of the session folder.
        archive: Size of the classified archive (``total_observations``, ``target_assigned``), {} if unknown.
        out: Destination tables.

    Returns:
        The table, or ``None`` when no corrections file exists (feature never used).
    """
    if not session.has(CORRECTIONS_FILE):
        return None
    corr = load_rejection_corrections(session)
    dec = load_all_decisions(decisions) if decisions.exists() else pd.DataFrame()
    if not dec.empty and not corr.empty:
        corr = corr[~corr["observationID"].isin(set(dec["observationID"].dropna()))]
    rows = []
    for _, e in effort[effort["species"] != "TOTAL"].iterrows():
        rejected = int(e["events_inspected"] - e["cells_detection"])
        sub = corr[corr["scientificName"] == e["species"]]
        counts = sub["actual_species"].value_counts()
        for actual, n in counts.items():
            rows.append({"species": e["species"], "actual_species": actual, "rejected_events": int(n),
                         "pct_of_rejected_events": round(100 * int(n) / rejected, 1) if rejected else None})
        missing = max(rejected - int(counts.sum()), 0)
        if rejected:
            rows.append({"species": e["species"], "actual_species": "(not recorded)",
                         "rejected_events": missing,
                         "pct_of_rejected_events": round(100 * missing / rejected, 1)})
    df = pd.DataFrame(rows, columns=["species", "actual_species", "rejected_events", "pct_of_rejected_events"])
    out.ensure()
    out.write("false_positive_sources.csv", df)
    return df


def review_time_by_species(log: pd.DataFrame, idle_seconds: int = 120) -> dict:
    """Active review time from the decision timestamps, per species and in total.

    Decisions of the whole session are put in time order. Each decision is
    credited with the time since the previous one **if that gap is at most
    ``idle_seconds``**; a longer gap is idle time (a break) and is not counted.
    The time before the first decision of each work block is not observable, so
    the result is a slight underestimate (about one decision per block).

    Returns:
        ``{"by_species": {scientificName: {"seconds", "credited", "timed"}},
        "seconds", "credited", "timed", "idle_seconds"}``; ``timed`` is the number of
        decisions with a timestamp and ``credited`` those that received time.
        Empty ``by_species`` and zeros when there is no log (sessions made
        before this was recorded).
    """
    out = {"by_species": {}, "seconds": 0.0, "credited": 0, "timed": 0, "idle_seconds": idle_seconds}
    if log.empty:
        return out
    t = pd.to_datetime(log["decided_at"], errors="coerce", utc=True)
    df = log.assign(_t=t).dropna(subset=["_t"]).sort_values("_t")
    if df.empty:
        return out
    gap = df["_t"].diff().dt.total_seconds()
    df["_credit"] = gap.where((gap >= 0) & (gap <= idle_seconds))
    for sp, g in df.groupby("scientificName"):
        out["by_species"][sp] = {"seconds": float(g["_credit"].fillna(0).sum()),
                                 "credited": int(g["_credit"].notna().sum()), "timed": int(len(g))}
    out["seconds"] = float(df["_credit"].fillna(0).sum())
    out["credited"] = int(df["_credit"].notna().sum())
    out["timed"] = int(len(df))
    return out


def build_review_effort(
    candidates: pd.DataFrame,
    decisions: Tables,
    config: dict,
    archive: dict,
    out: Tables,
) -> None:
    """Generate ``review_effort.csv``, replicating R's ``review_effort()``.

    Measures how many detection events the expert actually inspected:

    * **Confirmed cells**: cost = rank of the confirmed detection event (expert stopped
      at the first "yes").
    * **Rejected cells**: cost = maximum rank available (expert exhausted all
      detection events without confirming).

    Also reports percentages relative to the full candidate set and the original
    classified archive.

    Args:
        candidates: Full candidate manifest DataFrame.
        decisions: Directory containing decision CSVs.
        config: Session configuration dict (requires keys ``camtrap_dir`` and
            ``target_species``).
        out: Destination tables (created if absent).
    """
    out.ensure()

    dec = load_all_decisions(decisions) if decisions.exists() else pd.DataFrame()

    keys = candidates["site_occasion_key"].unique()
    rank = pd.to_numeric(candidates["rank"], errors="coerce")
    key_str = candidates["site_occasion_key"].astype(str)
    conf_pairs = pd.DataFrame(columns=["_key", "observationID"])
    if not dec.empty and "site_occasion_key" in dec.columns:
        conf_pairs = (dec[["site_occasion_key", "observationID"]].dropna(subset=["observationID"])
                      .assign(_key=lambda d: d["site_occasion_key"].astype(str))[["_key", "observationID"]]
                      .drop_duplicates())
    conf_keys = set(conf_pairs["_key"])                    # cells with at least one confirmed event
    key_set = set(key_str)
    is_conf_cell = key_str.isin(conf_keys)
    n_conf = len(conf_keys & key_set)
    n_rej = len(key_set) - n_conf
    # a confirmed cell costs the rank of its confirmed event (1 when that event is not in the candidates)
    hit = pd.DataFrame({"_key": key_str, "observationID": candidates["observationID"], "rank": rank})
    hit = hit.merge(conf_pairs, on=["_key", "observationID"])
    ranks_of_conf = hit.groupby("_key")["rank"].min()
    conf_cells_present = sorted(conf_keys & key_set)
    ins_conf = int(ranks_of_conf.reindex(conf_cells_present).fillna(1).sum())
    # cells confirmed from another species' gallery: none of this species' events had to be inspected
    cross_only = (cross_keys_set(decisions) & key_set) - conf_keys
    n_conf += len(cross_only)
    n_rej -= len(cross_only)
    is_conf_cell = is_conf_cell | key_str.isin(cross_only)
    # a cell with no confirmation costs its highest rank (every event was inspected)
    ins_rej = int(rank[~is_conf_cell].groupby(key_str[~is_conf_cell]).max().sum())

    states = cell_states(candidates, decisions)
    n_pending = int((states["status"] == "pending").sum())

    inspected = ins_conf + ins_rej
    n_candidates = len(candidates)
    n_cells = len(keys)

    total_media: Optional[int] = archive.get("total_observations")
    target_assigned: Optional[int] = archive.get("target_assigned")

    def pct(x: int, d: Optional[int]) -> Optional[float]:
        return round(100 * x / d, 1) if d else None

    row = {
        "candidate_cells":         n_cells,
        "confirmed_cells":         n_conf,
        "rejected_cells":          n_rej,
        "pending_cells":           n_pending,
        "candidate_images":        n_candidates,
        "images_inspected":        inspected,
        "inspected_in_confirmed":  ins_conf,
        "inspected_in_rejected":   ins_rej,
        "mean_per_confirmed":      round(ins_conf / n_conf, 2) if n_conf else None,
        "mean_per_rejected":       round(ins_rej  / n_rej,  2) if n_rej  else None,
        "target_assigned_images":  target_assigned,
        "total_classified_images": total_media,
        "pct_of_candidates":       pct(inspected, n_candidates),
        "pct_of_target_assigned":  pct(inspected, target_assigned),
        "pct_of_archive":          pct(inspected, total_media),
    }
    out.write("review_effort.csv", pd.DataFrame([row]))


def _effort_accumulate(
    sp_df: pd.DataFrame, conf_ids: set, unc_ids: set, done: Optional[int], acc: dict, cleared: Optional[set] = None,
    cross_cells: Optional[set] = None,
) -> dict:
    """Effort counters of one species, computed for all its cells at once (no per-cell loop).

    ``sp_df`` holds the species' candidate rows (context frames already removed) with a numeric
    ``_score``. A cell is a *detection* when one of its photos is in ``conf_ids`` (its events up
    to the confirmed rank were inspected), otherwise every event up to round ``done`` was
    inspected (all of them when ``done`` is None). A cell whose events ran out without a confirmation
    but holds an unsure event (and no expert has settled it: ``cleared``) is *pending* expert review,
    not a non-detection. Same results as walking the cells one by one.
    """
    cell, burst = "site_occasion_key", "burst_id"
    ev = sp_df.groupby([cell, burst], sort=False).agg(rank=("rank", "first"), score=("_score", "max")).reset_index()
    cr = sp_df.loc[sp_df["observationID"].isin(conf_ids)].groupby(cell)["rank"].min()
    # confirmed from another species' gallery: a detection that cost none of this species' events
    cross_only = (set(cross_cells or ()) & set(sp_df[cell])) - set(cr.index)
    if cross_only:
        cr = pd.concat([cr, pd.Series(0, index=sorted(cross_only))])
    n_unc = sp_df.loc[sp_df["observationID"].isin(unc_ids)].groupby(cell)[burst].nunique()

    ev["cr"] = ev[cell].map(cr)
    det_ev = ev["cr"].notna()
    limit = ev["cr"].where(det_ev, float("inf") if done is None else float(done))
    ev["seen"] = ev["rank"] <= limit

    per_cell = ev.groupby(cell, sort=False).agg(n_ev=("rank", "size"), n_seen=("seen", "sum"))
    det_cells = pd.Series(per_cell.index.isin(cr.index), index=per_cell.index)
    unv_cells = ~det_cells & (per_cell["n_seen"] < per_cell["n_ev"])
    exhausted_cells = ~det_cells & ~unv_cells
    unc_per_cell = n_unc.reindex(per_cell.index).fillna(0)
    pend_cells = exhausted_cells & (unc_per_cell > 0) & ~per_cell.index.isin(cleared or ())
    non_cells = exhausted_cells & ~pend_cells
    pend_keys = set(per_cell.index[pend_cells])
    in_pend = ev[cell].isin(pend_keys)

    acc["events"] += len(ev)
    acc["photos"] += len(sp_df)
    acc["unc"] += int(unc_per_cell.sum())
    acc["det"] += int(det_cells.sum())
    acc["unv"] += int(unv_cells.sum())
    acc["non"] += int(non_cells.sum())
    acc["pend"] += int(pend_cells.sum())
    acc["insp"] += int(ev["seen"].sum())
    acc["insp_det"] += int((ev["seen"] & det_ev).sum())
    acc["insp_pend"] += int((ev["seen"] & in_pend).sum())
    acc["insp_non"] += int((ev["seen"] & ~det_ev & ~in_pend).sum())

    before = det_ev & (ev["rank"] < ev["cr"])
    acc["before"] += ev.loc[before].groupby(cell).size().reindex(per_cell.index[det_cells], fill_value=0).tolist()
    acc["rej_scores"] += ev.loc[before | (~det_ev & ev["seen"]), "score"].dropna().tolist()
    acc["conf_scores"] += ev.loc[det_ev & (ev["rank"] == ev["cr"]), "score"].dropna().tolist()

    # photos of the inspected events: rows whose burst holds a photo at an inspected rank of its cell
    seen_ranks = ev.loc[ev["seen"], [cell, "rank"]].drop_duplicates().assign(_hit=True)
    rows = sp_df[[cell, burst, "rank"]].merge(seen_ranks, on=[cell, "rank"], how="left")
    rows["_hit"] = rows["_hit"].fillna(False).astype(bool)
    in_seen_burst = rows.groupby([cell, burst], sort=False)["_hit"].transform("max")
    acc["photos_insp"] += int(in_seen_burst.sum())
    return acc


def build_species_effort(
    candidates: pd.DataFrame,
    decisions: Tables,
    out: Tables,
    rounds_done: Optional[dict[str, int]] = None,
    exclusions: Optional[pd.DataFrame] = None,
    review_log: Optional[pd.DataFrame] = None,
    idle_seconds: int = 120,
) -> pd.DataFrame:
    """Generate ``effort_report.csv``: verification effort per species plus a total row.

    "Inspecting" a detection event means viewing its top-scoring photo, so
    ``photos_inspected`` equals ``events_inspected``; ``photos_in_inspected_events``
    counts every photo of those events for readers who review whole events.

    Columns (one row per species, then ``TOTAL``):

    * ``candidate_cells``, ``cells_detection``, ``cells_non_detection``,
      ``cells_unverified``: cells = site x occasion. A cell is a detection when
      any of its events was confirmed, a non-detection when all its events were
      inspected and rejected, unverified while rounds remain.
    * ``candidate_events``, ``events_inspected``, ``pct_events_inspected``:
      the event-level baseline is a full review of ``candidate_events``.
    * ``candidate_photos``, ``photos_inspected``, ``photos_in_inspected_events``.
    * ``events_inspected_in_detection_cells`` / ``events_inspected_in_non_detection_cells``:
      effort split by cell outcome (``events_inspected_in_pending_cells`` for the pending ones).
    * ``rejections_before_confirm_{mean,median,max}``: rejected events before
      the confirmed one, over detection cells.
    * ``rejected_score_{min,median,max}``: score of every rejected event.
    * ``confirmed_score_{min,median,max}``: score of the confirmed event.
    * ``unsure_events``: events the reviewer marked *unsure* (not counting any
      later confirmed). During the rounds an unsure event counts as not confirmed, so the next event
      of its occasion is shown.
      ``cells_pending``: cells whose events ran out without a confirmation but hold an unsure event
      that no expert has settled: *pending expert review*, neither detections nor non-detections.
    * ``review_active_seconds``, ``review_decisions_timed``,
      ``review_seconds_per_decision``, ``review_est_full_seconds``,
      ``review_est_saved_seconds``: active review time from the decision timestamps
      (see :func:`review_time_by_species`; pauses over ``idle_seconds`` are not
      counted) and an **estimate** of a full event-level review (candidate events
      x the session's mean seconds per decision) and of the time saved. Empty for
      sessions without timestamps.
    * ``excluded_photos`` / ``excluded_events`` / ``excluded_cells``: what the
      ``min_score`` cut-off removed before review (see
      :func:`compute_min_score_exclusions`); empty when ``exclusions`` is not given.

    Args:
        candidates: Full candidate manifest DataFrame.
        decisions: Directory containing decision CSVs.
        out: Destination tables (created if absent).
        exclusions: Optional per-species output of
            :func:`compute_min_score_exclusions` to include in the report.
        review_log: Optional ``review_log.csv`` contents for the review-time columns.
        idle_seconds: Pause length (s) above which time between decisions is idle.
        rounds_done: Optional ``species_safe`` -> completed rounds. When given,
            a cell with no confirmation whose events are not all inspected yet
            is ``cells_unverified`` and only events of rank <= rounds count as
            effort. When omitted every non-confirmed cell is a non-detection.

    Returns:
        The DataFrame written to disk.
    """
    out.ensure()
    dec = load_all_decisions(decisions) if decisions.exists() else pd.DataFrame()
    conf_ids = set(dec["observationID"].dropna()) if not dec.empty else set()

    unc = load_all_unsure(decisions)
    unc_ids = set(unc["observationID"].dropna()) - conf_ids
    cleared = cleared_keys_set(decisions)

    cand = candidates.copy()
    if "is_context" in cand.columns:
        cand = cand[~cand["is_context"].astype(bool)]
    cand["_score"] = pd.to_numeric(cand["classificationProbability"], errors="coerce")

    def stats(values: list[float], prefix: str, names=("min", "median", "max")) -> dict:
        s_ = pd.Series(values, dtype=float).dropna()
        fn = {"min": s_.min, "median": s_.median, "max": s_.max, "mean": s_.mean}
        return {f"{prefix}_{n}": (round(float(fn[n]()), 3) if not s_.empty else None) for n in names}

    def build_row(label: str, acc: dict) -> dict:
        n_cells = acc["det"] + acc["non"] + acc["pend"] + acc["unv"]
        row = {
            "species": label,
            "candidate_cells": n_cells,
            "cells_detection": acc["det"],
            "cells_non_detection": acc["non"],
            "cells_pending": acc["pend"],
            "cells_unverified": acc["unv"],
            "candidate_events": acc["events"],
            "events_inspected": acc["insp"],
            "pct_events_inspected": round(100 * acc["insp"] / acc["events"], 1) if acc["events"] else None,
            "candidate_photos": acc["photos"],
            "photos_inspected": acc["insp"],
            "unsure_events": acc["unc"],
            "photos_in_inspected_events": acc["photos_insp"],
            "events_inspected_in_detection_cells": acc["insp_det"],
            "events_inspected_in_non_detection_cells": acc["insp_non"],
            "events_inspected_in_pending_cells": acc["insp_pend"],
        }
        row.update(stats(acc["before"], "rejections_before_confirm", ("mean", "median", "max")))
        row.update(stats(acc["rej_scores"], "rejected_score"))
        row.update(stats(acc["conf_scores"], "confirmed_score"))
        return row

    def new_acc() -> dict:
        return {"det": 0, "non": 0, "unv": 0, "events": 0, "insp": 0, "photos": 0,
                "unc": 0, "pend": 0,
                "photos_insp": 0, "insp_det": 0, "insp_non": 0, "insp_pend": 0,
                "before": [], "rej_scores": [], "conf_scores": []}

    total = new_acc()
    rows = []
    for sp_safe, sp_df in cand.groupby("species_safe", sort=True):
        done = None if rounds_done is None else rounds_done.get(str(sp_safe), 0)
        acc = _effort_accumulate(sp_df, conf_ids, unc_ids, done, new_acc(), cleared, cross_keys_set(decisions))
        rows.append(build_row(sp_df["scientificName"].iloc[0], acc))
        for k, v in acc.items():
            total[k] = total[k] + v
    if exclusions is not None:
        # A species whose photos were all removed by the cut-off has no candidates, but it must
        # still appear (with its excluded counts) instead of vanishing from the report.
        present = {r["species"] for r in rows}
        for sp in exclusions["species"]:
            if sp not in present:
                rows.append(build_row(sp, new_acc()))
        rows.sort(key=lambda r: str(r["species"]))
    if rows:
        rows.append(build_row("TOTAL", total))
    df = pd.DataFrame(rows)
    rt = review_time_by_species(review_log if review_log is not None else pd.DataFrame(), idle_seconds)
    rate = rt["seconds"] / rt["credited"] if rt["credited"] else None
    tcols = ["review_active_seconds", "review_decisions_timed", "review_seconds_per_decision",
             "review_est_full_seconds", "review_est_saved_seconds"]
    for c in tcols:
        df[c] = None
    if rt["timed"] and not df.empty:
        for i, r in df.iterrows():
            tot = r["species"] == "TOTAL"
            d = {"seconds": rt["seconds"], "timed": rt["timed"]} if tot else rt["by_species"].get(r["species"])
            if d is None:
                continue
            est = round(rate * r["candidate_events"]) if rate is not None else None
            df.loc[i, "review_active_seconds"] = round(d["seconds"])
            df.loc[i, "review_decisions_timed"] = d["timed"]
            df.loc[i, "review_seconds_per_decision"] = round(rate, 1) if rate is not None else None
            df.loc[i, "review_est_full_seconds"] = est
            df.loc[i, "review_est_saved_seconds"] = round(est - d["seconds"]) if est is not None else None
    cols = ["excluded_photos", "excluded_events", "excluded_cells"]
    df["min_score"] = None
    if exclusions is not None and not df.empty:
        ex = exclusions.set_index("species")
        for c in cols:
            df[c] = df["species"].map(ex[c])
            df.loc[df["species"] == "TOTAL", c] = int(ex[c].sum())
        if "min_score" in ex.columns:                       # absent in sessions made before the report had it
            df["min_score"] = df["species"].map(ex["min_score"])
    else:
        for c in cols:
            df[c] = None
    out.write("effort_report.csv", df)
    return df
