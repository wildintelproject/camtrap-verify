"""The candidate manifest: every detection event that may be reviewed."""
import json
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Optional, cast

import pandas as pd

from camtrap_verify.modules.camtrapdp.domain.records import BOX_COLS, detect_site_col
from camtrap_verify.modules.camtrapdp.domain.tags import TAG_FILTERED, has_tag
from camtrap_verify.modules.review.domain.frames import _sort_frames
from camtrap_verify.shared.text import sanitize
from camtrap_verify.shared.timestamps import parse_timestamps


def species_min_scores(
    target_species: list[str],
    min_score: float,
    min_score_by_species: Optional[dict[str, float]] = None,
) -> dict[str, float]:
    """Cut-off that applies to each target species: its own value if it has one, else ``min_score``.

    A value ``<= 0`` means no cut-off for that species (also when the general one is higher).
    """
    own = {sp: float(v) for sp, v in (min_score_by_species or {}).items() if v is not None}
    return {sp: own.get(sp, float(min_score)) for sp in target_species}


def occasion_length_hours(occasion_days: int, occasion_hours: Optional[int] = None) -> int:
    """Length of a sampling occasion in hours.

    ``occasion_hours`` when it is set (occasions shorter than a day, e.g. 1 hour
    for activity patterns); otherwise ``occasion_days`` x 24. Sessions made
    before ``occasion_hours`` existed only have ``occasion_days``.
    """
    return int(occasion_hours) if occasion_hours else int(occasion_days) * 24


def config_occasion_hours(config: dict) -> int:
    """Occasion length in hours of a session ``config`` (older ones: days only)."""
    return occasion_length_hours(int(config.get("occasion_days") or 1), config.get("occasion_hours"))


def occasion_windows_dt(study_start: date, study_end: date, hours: int) -> list[tuple[datetime, datetime]]:
    """Consecutive ``[lo, hi)`` windows of ``hours`` from ``study_start`` 00:00 to the end of ``study_end``.

    The last window is clipped to the end of the study period, so it may be shorter.
    """
    if hours < 1:
        raise ValueError(f"A sampling occasion needs at least one hour, not {hours}")
    lo = datetime.combine(study_start, datetime.min.time())
    end = datetime.combine(study_end, datetime.min.time()) + timedelta(days=1)
    step = timedelta(hours=hours)
    out: list[tuple[datetime, datetime]] = []
    while lo < end:
        out.append((lo, min(lo + step, end)))
        lo += step
    return out


def collect_boxes(obs: pd.DataFrame) -> dict[tuple[str, str], str]:
    """Bounding boxes of each (mediaID, scientificName), as JSON ``[[x, y, w, h], ...]``.

    Uses the CamtrapDP columns ``bboxX``, ``bboxY``, ``bboxWidth`` and ``bboxHeight``:
    the top-left corner and size of the box, **relative to the image** (0 to 1).
    Boxes that are missing, not numeric, empty or outside the image are ignored.
    The boxes of a photo and species are listed best first (highest
    ``classificationProbability``), so the first one is the one of the
    representative observation. Returns ``{}`` when the box columns are absent.
    """
    if not all(c in obs.columns for c in BOX_COLS):
        return {}
    b = obs[BOX_COLS].apply(pd.to_numeric, errors="coerce")
    eps = 1e-3
    ok = (
        b.notna().all(axis=1)
        & (b["bboxWidth"] > 0) & (b["bboxHeight"] > 0)
        & (b["bboxX"] >= -eps) & (b["bboxY"] >= -eps)
        & (b["bboxX"] + b["bboxWidth"] <= 1 + eps) & (b["bboxY"] + b["bboxHeight"] <= 1 + eps)
    )
    if not ok.any():
        return {}
    sub = obs.loc[ok, ["mediaID", "scientificName"]].copy()
    sub["_p"] = pd.to_numeric(obs.loc[ok, "classificationProbability"], errors="coerce").fillna(-1)
    sub["_box"] = [
        [round(float(max(x, 0)), 5), round(float(max(y, 0)), 5), round(float(w), 5), round(float(h), 5)]
        for x, y, w, h in zip(b.loc[ok, "bboxX"], b.loc[ok, "bboxY"], b.loc[ok, "bboxWidth"], b.loc[ok, "bboxHeight"])
    ]
    sub = sub.sort_values("_p", ascending=False, kind="stable")
    grouped = sub.groupby(["mediaID", "scientificName"], sort=False)["_box"].agg(list)
    return {(str(m), str(sp)): json.dumps(boxes) for (m, sp), boxes in grouped.items()}


def _assign_burst_ids(joined: pd.DataFrame, gap_seconds: int) -> pd.DataFrame:
    """Add ``burst_id``: within each ``site_occasion_key`` (rows sorted by time), a new burst
    starts at every gap longer than ``gap_seconds`` (or around a missing time)."""
    if joined.empty:
        return joined
    joined = joined.reset_index(drop=True)
    key = joined["site_occasion_key"]
    ts = joined["ts"]
    gap = ts.groupby(key, sort=False).diff()
    same_cell = key.eq(key.shift())
    new_burst = ~same_cell | ts.isna() | ts.shift().isna() | gap.gt(pd.Timedelta(seconds=gap_seconds))
    # the first row of a cell starts burst 0, so only later rows count as a new burst
    joined["burst_id"] = (new_burst & same_cell).groupby(key, sort=False).cumsum().astype(int)
    return joined


def build_candidates(
    dep: pd.DataFrame,
    med: pd.DataFrame,
    obs: pd.DataFrame,
    target_species: list[str],
    study_start: date,
    study_end: date,
    occasion_days: int,
    total_iterations: int,
    gap_seconds: int = 60,
    include_burst_context: bool = False,
    min_score: float = 0.0,
    occasion_hours: Optional[int] = None,
    min_score_by_species: Optional[dict[str, float]] = None,
    review_order: str = "score",
) -> pd.DataFrame:
    """Build the verification candidate manifest from CamtrapDP tables.

    Filters observations to ``target_species`` within the study window, demotes
    (excludes) any individual frame whose own classification probability falls
    below ``min_score`` -- mirroring ``to_camtrapdp()``'s per-frame threshold --
    assigns each surviving frame to a sampling occasion (fixed-width breaks of
    ``occasion_days``), groups frames into detection events (bursts separated by more
    than ``gap_seconds``), and ranks bursts by maximum classification
    probability within each site × occasion × species cell (rank 1 = highest
    confidence).

    When ``include_burst_context`` is True, neighbouring frames from ``media.csv``
    (same deployment, within ``gap_seconds`` of each burst boundary) are appended
    as context-only rows (``is_context=True``). Context frames share the
    ``site_occasion_key``, ``burst_id`` and ``rank`` of their parent burst but
    are never used as the representative observation for decisions.

    Args:
        dep: Deployments DataFrame (from ``load_camtrapdp``).
        med: Media DataFrame (from ``load_camtrapdp``).
        obs: Observations DataFrame (from ``load_camtrapdp``).
        target_species: Scientific names to include.
        study_start: First date of the study period (inclusive).
        study_end: Last date of the study period (inclusive).
        occasion_days: Width of each sampling occasion in days.
        total_iterations: Maximum number of bursts to keep per cell (caps rank).
        gap_seconds: Maximum gap in seconds between frames of the same burst.
            Defaults to 60.
        include_burst_context: If True, adds neighbouring frames around each burst
            as context (``is_context=True``). Defaults to False.
        min_score: Minimum classification probability an individual frame must
            reach to remain a candidate. A frame with no score at all is never
            demoted -- only a known score below this excludes it. Defaults to
            0.0 (no filtering).
        occasion_hours: Width of each sampling occasion in hours instead of days
            (e.g. 1 for activity patterns). ``None`` or 0 uses ``occasion_days``.
        min_score_by_species: Optional ``scientificName`` -> cut-off that replaces
            ``min_score`` for that species (``<= 0`` for no cut-off). Species not
            listed use ``min_score``.
        review_order: ``"score"`` (default) ranks the events of a cell from the most
            confident one; ``"time"`` ranks them from the earliest one, so the first
            confirmed event is the first true detection (needed for time-to-detection).
            Detection histories are the same either way.

    Returns:
        DataFrame with one row per candidate frame, including columns
        ``site_occasion_key``, ``rank``, ``burst_id``, ``burst_seq``,
        ``observationID``, ``mediaID``, ``filePath``, ``fileName``, ``classificationProbability``,
        ``scientificName``, ``siteID``, ``occasion``, ``species_safe``,
        ``ts``, ``timestamp_display`` and ``is_context``.
        Returns an empty DataFrame if no candidates match the filters.
    """
    site_col = detect_site_col(dep)

    med = med.copy()
    med["ts"] = parse_timestamps(med["timestamp"])
    if "fileName" not in med.columns:
        med["fileName"] = med["filePath"].apply(
            lambda x: Path(str(x)).name if pd.notna(x) else ""
        )

    # Detection events that "Classifiers and reference" removed stay in its observations.csv
    # (tagged) so the dataset is complete, but they are not reviewed.
    not_filtered = ~has_tag(obs["observationTags"], TAG_FILTERED) if "observationTags" in obs \
        else pd.Series(True, index=obs.index)
    target_obs = obs[
        not_filtered
        & (obs["observationLevel"] == "media")
        & (obs["observationType"] == "animal")
        & (obs["scientificName"].isin(target_species))
    ].copy()

    # Keep the bounding boxes of every (mediaID, scientificName) before the collapse
    # below, so the review can show which animal(s) of the species is being verified.
    boxes_by_key = collect_boxes(target_obs)

    # Collapse multiple observation rows for the same (mediaID, scientificName)
    # -- e.g. several bounding boxes for the same species in one frame -- to a
    # single representative row (highest classificationProbability), mirroring
    # R's prepare_camtrapdp_dir(). Otherwise the same photo would show up
    # twice as separate candidates.
    target_obs["_prob_sort"] = pd.to_numeric(
        target_obs["classificationProbability"], errors="coerce"
    ).fillna(-1)
    target_obs = (
        target_obs.sort_values("_prob_sort", ascending=False)
        .drop_duplicates(subset=["mediaID", "scientificName"], keep="first")
        .drop(columns="_prob_sort")
    )
    target_obs["bboxes"] = [
        boxes_by_key.get((str(m), str(sp)), "")
        for m, sp in zip(target_obs["mediaID"], target_obs["scientificName"])
    ]

    # Demote frames whose own classification score falls below min_score, mirroring
    # to_camtrapdp()'s per-frame threshold: a frame with no score at all is never
    # demoted (only a known low score excludes it), and this runs before burst
    # grouping, so a demoted frame no longer counts toward a burst's gap-based grouping.
    overrides = {sp: float(v) for sp, v in (min_score_by_species or {}).items() if v is not None}
    if min_score > 0 or any(v > 0 for v in overrides.values()):
        target_prob = pd.to_numeric(target_obs["classificationProbability"], errors="coerce")
        threshold = target_obs["scientificName"].map(overrides).fillna(float(min_score)).astype(float)
        target_obs = target_obs[~(target_prob.notna() & (threshold > 0) & (target_prob < threshold))]

    joined = (
        target_obs
        .merge(med[["mediaID", "filePath", "fileName", "ts"]], on="mediaID", how="left")
        .merge(
            dep[["deploymentID", site_col]].rename(columns={site_col: "siteID"}),
            on="deploymentID", how="left",
        )
    )

    joined = joined[
        joined["ts"].notna()
        & (joined["ts"].dt.date >= study_start)
        & (joined["ts"].dt.date <= study_end)
    ].copy()

    if joined.empty:
        return pd.DataFrame()

    # Occasion = consecutive fixed-length windows from study_start 00:00 (the last one
    # clipped to the end of study_end). Same windows as the occupancy inputs, so every
    # candidate cell has a matching column there, including a trailing shorter window.
    occ_len = pd.Timedelta(hours=occasion_length_hours(occasion_days, occasion_hours))
    joined["occasion"] = ((joined["ts"] - pd.Timestamp(study_start)) // occ_len + 1).astype(int)
    joined = joined[joined["occasion"] >= 1].copy()

    joined["species_safe"] = joined["scientificName"].apply(sanitize)
    joined["site_occasion_key"] = (
        joined["siteID"].astype(str)
        + "_occ" + joined["occasion"].astype(str)
        + "_" + joined["species_safe"]
    )
    joined["prob"] = pd.to_numeric(
        joined["classificationProbability"], errors="coerce"
    ).fillna(0)
    # Tiebreaker for same-timestamp burst frames: some exports (e.g. Wildlife
    # Insights) only carry second-resolution timestamps, so several frames of
    # the same burst can tie; a trailing numeric suffix in the file name
    # (e.g. "..._1.JPEG" -> 1) recovers true capture order. Matches the
    # reference R tool; unparseable/absent suffixes sort last.
    joined = _sort_frames(joined, ["site_occasion_key", "ts"])

    # Assign burst IDs (consecutive frames within gap_seconds form one burst)
    joined = _assign_burst_ids(joined, gap_seconds)
    if joined.empty:
        return pd.DataFrame()

    # Rank bursts by max prob within each cell (highest prob = rank 1). Bursts with
    # the same score -- all of them when no frame has a score -- keep their
    # chronological order (bursts of a cell are numbered in time order).
    burst_max = (
        joined.groupby(["site_occasion_key", "burst_id"])["prob"]
        .max()
        .reset_index(name="burst_max_prob")
    )
    if review_order == "time":
        # Earliest event first. Bursts of a cell are numbered in time order, so burst_id breaks any tie.
        burst_max = burst_max.sort_values(["site_occasion_key", "burst_id"])
    else:
        burst_max = burst_max.sort_values(
            ["site_occasion_key", "burst_max_prob", "burst_id"], ascending=[True, False, True]
        )
    burst_max["rank"] = burst_max.groupby("site_occasion_key").cumcount() + 1

    joined = joined.merge(burst_max[["site_occasion_key", "burst_id", "rank"]],
                          on=["site_occasion_key", "burst_id"])
    joined["burst_seq"] = (
        joined.groupby(["site_occasion_key", "burst_id"]).cumcount() + 1
    )

    candidates = joined[joined["rank"] <= total_iterations].copy()
    candidates["timestamp_display"] = candidates["ts"].dt.strftime("%Y-%m-%d %H:%M:%S")
    candidates["is_context"] = False

    if include_burst_context and not candidates.empty:
        candidate_media_ids = set(candidates["mediaID"].astype(str))
        context_rows: list[dict] = []

        # Pre-split the non-candidate media by deployment, sorted by time, so each burst's
        # neighbours are found with a binary search instead of a scan over the whole media table
        # (and a ``isin`` over every candidate id) for every burst.
        pool = med[med["ts"].notna() & ~med["mediaID"].astype(str).isin(candidate_media_ids)]
        pool = pool.assign(_dep=pool["deploymentID"].astype(str)).sort_values("ts", kind="stable")
        pool_by_dep = {d: g for d, g in pool.groupby("_dep", sort=False)}

        for (key, burst_id_val), burst in candidates.groupby(
            ["site_occasion_key", "burst_id"], sort=False
        ):
            dep_id = str(burst["deploymentID"].iloc[0])
            # Pad by gap_seconds on each side so a burst with a single detection
            # (min == max) still gets a real window instead of collapsing to a
            # zero-width instant, while frames from adjacent visits (further away
            # than gap_seconds) stay excluded. Matches the reference R tool.
            pad = pd.Timedelta(seconds=gap_seconds)
            t0 = burst["ts"].min() - pad
            t1 = burst["ts"].max() + pad

            dep_pool = pool_by_dep.get(dep_id)
            if dep_pool is None:
                continue
            lo = dep_pool["ts"].searchsorted(t0, side="left")
            hi = dep_pool["ts"].searchsorted(t1, side="right")
            neighbors = dep_pool.iloc[lo:hi]

            for _, row in neighbors.iterrows():
                ts_val: pd.Timestamp = row["ts"]
                context_rows.append({
                    "site_occasion_key":         key,
                    "rank":                      int(burst["rank"].iloc[0]),
                    "burst_id":                  int(cast(int, burst_id_val)),
                    "burst_seq":                 None,
                    "observationID":             f"ctx_{row['mediaID']}",
                    "mediaID":                   str(row["mediaID"]),
                    "filePath":                  str(row["filePath"]),
                    "fileName":                  str(row["fileName"]),
                    "classificationProbability": None,
                    "scientificName":            burst["scientificName"].iloc[0],
                    "deploymentID":              dep_id,
                    "siteID":                    str(burst["siteID"].iloc[0]),
                    "occasion":                  int(burst["occasion"].iloc[0]),
                    "species_safe":              burst["species_safe"].iloc[0],
                    "ts":                        ts_val,
                    "timestamp_display":         ts_val.strftime("%Y-%m-%d %H:%M:%S") if pd.notna(ts_val) else "",
                    "is_context":                True,
                })

        if context_rows:
            ctx_df = pd.DataFrame(context_rows)
            candidates = pd.concat([candidates, ctx_df], ignore_index=True)
            candidates = _sort_frames(
                candidates, ["site_occasion_key", "burst_id", "ts"]
            ).reset_index(drop=True)

    return candidates[[
        "site_occasion_key", "rank", "burst_id", "burst_seq",
        "observationID", "mediaID", "filePath", "fileName",
        "classificationProbability", "scientificName", "deploymentID",
        "siteID", "occasion", "species_safe", "ts", "timestamp_display",
        "is_context", "bboxes",
    ]]


def compute_min_score_exclusions(
    candidates: pd.DataFrame,
    dep: pd.DataFrame,
    med: pd.DataFrame,
    obs: pd.DataFrame,
    target_species: list[str],
    study_start: date,
    study_end: date,
    occasion_days: int,
    total_iterations: int,
    gap_seconds: int,
    min_score: float,
    occasion_hours: Optional[int] = None,
    min_score_by_species: Optional[dict[str, float]] = None,
    review_order: str = "score",
) -> pd.DataFrame:
    """Count what the ``min_score`` cut-off removed from the review, per species.

    ``build_candidates`` drops frames whose classification probability is
    strictly below ``min_score`` (a frame scoring exactly ``min_score`` or with
    no score is kept), so those photos can never reach the reviewer. This
    rebuilds the candidates without the cut-off and compares them with the ones
    actually kept (``candidates``):

    * ``excluded_photos``: frames removed by the cut-off.
    * ``excluded_events``: detection events made only of removed frames.
    * ``excluded_cells``: site x occasion cells left with no candidate at all
      (a true detection there cannot be recovered).

    Args:
        candidates: Candidates built *with* the cut-off.
        dep, med, obs: Loaded CamtrapDP tables.
        target_species, study_start, study_end, occasion_days, total_iterations,
            gap_seconds: Same values used to build ``candidates``.
        min_score: The general cut-off. When ``<= 0`` nothing is excluded for the
            species without their own.
        min_score_by_species: Per-species cut-offs that replace ``min_score``.

    Returns:
        One row per target species with ``species``, ``min_score`` (the cut-off that
        applied to it, 0 for none), ``excluded_photos``, ``excluded_events`` and
        ``excluded_cells`` (all 0 without a cut-off).
    """
    cutoffs = species_min_scores(target_species, min_score, min_score_by_species)
    zero = pd.DataFrame({
        "species": list(target_species),
        "min_score": [max(cutoffs[sp], 0.0) for sp in target_species],
        "excluded_photos": 0, "excluded_events": 0, "excluded_cells": 0,
    })
    if not any(v > 0 for v in cutoffs.values()):
        return zero
    full = build_candidates(
        dep, med, obs,
        target_species=target_species, study_start=study_start, study_end=study_end,
        occasion_days=occasion_days, total_iterations=total_iterations,
        gap_seconds=gap_seconds, include_burst_context=False, min_score=0.0,
        occasion_hours=occasion_hours, review_order=review_order,
    )
    if full.empty:
        return zero
    kept = candidates
    if not kept.empty and "is_context" in kept.columns:
        kept = kept[~kept["is_context"].astype(bool)]
    kept_keys = set(zip(kept["species_safe"], kept["mediaID"])) if not kept.empty else set()
    full = full.copy()
    full["_kept"] = [k in kept_keys for k in zip(full["species_safe"], full["mediaID"])]

    rows = []
    for sp in target_species:
        sub = full[full["scientificName"] == sp]
        ev = sub.groupby(["site_occasion_key", "burst_id"])["_kept"].any()
        cell = sub.groupby("site_occasion_key")["_kept"].any()
        rows.append({
            "species": sp,
            "min_score": max(cutoffs[sp], 0.0),
            "excluded_photos": int((~sub["_kept"]).sum()),
            "excluded_events": int((~ev).sum()),
            "excluded_cells":  int((~cell).sum()),
        })
    return pd.DataFrame(rows)
