"""The cards of the gallery."""
from typing import Optional, cast

import pandas as pd

from camtrap_verify.shared.tables import Tables
from camtrap_verify.modules.media.domain.paths import count_boxes
from camtrap_verify.modules.media.domain.urls import gallery_frame_img_url
from camtrap_verify.modules.media.domain.ports import MediaLocator
from camtrap_verify.modules.review.domain.decisions import (
    cell_states,
    confirmed_keys_set,
    confirmed_observations,
    pending_queue,
    rounds_completed,
)
from camtrap_verify.modules.review.domain.frames import _frame_time, _frame_times, _sort_frames


def species_stats(
    candidates: pd.DataFrame,
    decisions: Tables,
    total_iterations: int,
) -> list[dict]:
    """Compute per-species progress statistics for the index page.

    A cell is *resolved* when it is confirmed OR all of its available ranks have been reviewed
    (``max_rank <= rounds_done``) without any of them marked unsure. Exhausted cells with an unsure
    event are counted in ``n_pending`` instead (pending expert review). ``n_resolved`` drives the
    progress bar and the "Complete" badge.

    ``phase`` tells the gallery what to show: ``rounds`` while some cell still has unreviewed
    events, ``pending`` once only pending cells remain, ``complete`` when everything is settled.

    Args:
        candidates: Full candidate manifest DataFrame.
        decisions: Directory containing decision CSVs.
        total_iterations: Maximum number of rounds configured for the session.

    Returns:
        List of dicts, one per species, with keys ``species_name``,
        ``species_safe``, ``n_total_combos``, ``n_confirmed_combos``,
        ``n_resolved``, ``n_pending``, ``current_iteration`` and ``phase``.
    """
    states = cell_states(candidates, decisions)
    rounds = rounds_completed(decisions)

    result = []
    for sp_safe, grp in states.groupby("species_safe", sort=True):
        counts = grp["status"].value_counts()
        n_conf = int(counts.get("confirmed", 0))
        n_rej = int(counts.get("rejected", 0))
        n_pending = int(counts.get("pending", 0))
        n_open = int(counts.get("unverified", 0))
        phase = "rounds" if n_open else ("pending" if n_pending else "complete")
        result.append({
            "species_name": grp["scientificName"].iloc[0],
            "species_safe": str(sp_safe),
            "n_total_combos": len(grp),
            "n_confirmed_combos": n_conf,
            "n_resolved": n_conf + n_rej,
            "n_pending": n_pending,
            "current_iteration": rounds.get(str(sp_safe), 0) + 1,
            "phase": phase,
        })
    return result


def _build_events(
    sp_cands: pd.DataFrame,
    total_seqs_by_key: dict,
    image_base_dir: str,
    with_burst_reps: bool = False,
    resolver: Optional[MediaLocator] = None,
) -> list[dict]:
    """Gallery event dicts (one per cell) from candidate frames already sorted for display.

    With ``with_burst_reps`` every frame also carries ``burstRepObsId``, the observation that
    represents the detection event the frame belongs to, so a decision taken while looking at a
    given event of a cell holding several of them records that event (pending expert review).
    """
    # Per-frame display values for the whole selection at once (not row by row).
    sp_cands = sp_cands.copy()
    sp_cands["_ts_shown"] = _frame_times(sp_cands)
    sp_cands["_p"] = pd.to_numeric(sp_cands["classificationProbability"], errors="coerce")
    sp_cands["_ctx"] = (sp_cands["is_context"].fillna(False).astype(bool)
                        if "is_context" in sp_cands.columns else False)
    has_deployment = "deploymentID" in sp_cands.columns
    has_file_name = "fileName" in sp_cands.columns
    has_boxes = "bboxes" in sp_cands.columns
    has_rank = "rank" in sp_cands.columns

    burst_rep: dict = {}
    if with_burst_reps:
        real = sp_cands[~sp_cands["_ctx"]]
        pr = pd.to_numeric(real["classificationProbability"], errors="coerce").fillna(0)
        rep_rows = real.assign(_pr=pr).sort_values("_pr", ascending=False, kind="stable").drop_duplicates(["site_occasion_key", "burst_id"])
        burst_rep = {(k, b): o for k, b, o in zip(rep_rows["site_occasion_key"], rep_rows["burst_id"], rep_rows["observationID"])}

    events = []
    for key, group in sp_cands.groupby("site_occasion_key", sort=False):
        # (``group`` keeps the order of the frames sorted above.)
        # Context frames (is_context=True) are not used for repObsId / maxProb
        decision_rows = group[~group["_ctx"]]

        prob_col = pd.to_numeric(
            decision_rows["classificationProbability"], errors="coerce"
        ).fillna(0)
        rep_idx = prob_col.idxmax()
        rep_obs = decision_rows.loc[cast(int, rep_idx), "observationID"]
        max_prob = float(prob_col.max())

        frames = []
        for obs_id, media_id, fp, dep_id, fname, ts_shown, prob, is_ctx_row, bboxes, burst, frame_rank in zip(
            group["observationID"], group["mediaID"], group["filePath"],
            group["deploymentID"] if has_deployment else [""] * len(group),
            group["fileName"] if has_file_name else [""] * len(group),
            group["_ts_shown"], group["_p"], group["_ctx"],
            group["bboxes"] if has_boxes else [None] * len(group),
            group["burst_id"],
            group["rank"] if has_rank else [None] * len(group),
        ):
            img_url = gallery_frame_img_url(
                str(fp), str(media_id), str(dep_id), str(fname),
                image_base_dir,
                resolver=resolver,
            )
            frame = {
                "obsId":     obs_id,
                "mediaId":   str(media_id),
                "img":       img_url,
                "ts":        ts_shown,
                "prob":      round(float(prob), 3) if pd.notna(prob) else None,
                "isContext": bool(is_ctx_row),
                # Boxes can only be drawn on images the app serves itself, not on remote ones.
                "boxes":     count_boxes(bboxes) if img_url.startswith("/api/image/") else 0,
            }
            if frame_rank is not None:
                frame["rank"] = int(frame_rank)         # the round this frame's detection event belongs to
            if with_burst_reps:
                frame["burstRepObsId"] = burst_rep.get((key, burst), obs_id)
            frames.append(frame)

        events.append({
            "key":       key,
            "siteId":    str(group["siteID"].iloc[0]),
            "occasion":  int(group["occasion"].iloc[0]),
            "rank":      int(group["rank"].iloc[0]),
            "totalSeqs": int(total_seqs_by_key.get(key, 1)),
            "repObsId":  rep_obs,
            "maxProb":   max_prob,
            "frames":    frames,
        })

    return events


def get_events(
    candidates: pd.DataFrame,
    decisions: Tables,
    rejected_media: set[str],
    species_safe: str,
    iteration: int,
    image_base_dir: str = "",
    resolver: Optional[MediaLocator] = None,
) -> list[dict]:
    """Return pending gallery events for a species in a given verification round.

    Only returns cells at the requested rank that are not yet confirmed and whose
    media have not been manually rejected. Each event carries all frames of the
    representative burst plus metadata for the UI card.

    Args:
        candidates: Full candidate manifest DataFrame.
        decisions: Directory containing decision CSVs.
        rejected_media: Set of ``mediaID`` values excluded from the gallery.
        species_safe: Sanitized species name to filter by.
        iteration: Round number (equals the burst rank to show).
        image_base_dir: User-supplied image root, forwarded to
            :func:`gallery_frame_img_url` so a remote ``filePath`` already
            downloaded locally is served from disk instead of the network.
        resolver: Finds photos downloaded to this computer; without it remote ones are proxied.

    Returns:
        List of event dicts with keys ``key``, ``siteId``, ``occasion``,
        ``rank``, ``totalSeqs``, ``repObsId``, ``maxProb`` and ``frames``
        (list of frame dicts with ``obsId``, ``mediaId``, ``img``, ``ts``,
        ``prob``).
    """
    conf_keys = confirmed_keys_set(decisions)

    sp_cands = candidates[
        (candidates["species_safe"] == species_safe)
        & (candidates["rank"] == iteration)
        & (~candidates["site_occasion_key"].isin(conf_keys))
        & (~candidates["mediaID"].isin(rejected_media))
    ].copy()

    # Total de secuencias disponibles por período (sin filtrar por ronda)
    all_sp = candidates[candidates["species_safe"] == species_safe]
    total_seqs_by_key = all_sp.groupby("site_occasion_key")["rank"].max().to_dict()

    sp_cands = _sort_frames(sp_cands, ["burst_id", "ts"])
    return _build_events(sp_cands, total_seqs_by_key, image_base_dir, resolver=resolver)


def get_pending_events(
    species_cands: pd.DataFrame,
    decisions: Tables,
    image_base_dir: str = "",
    resolver: Optional[MediaLocator] = None,
) -> list[dict]:
    """The cells of a species that are pending expert review, as gallery events.

    The pending review goes in rounds (see :func:`pending_queue`): each card is the next unsure
    detection event of its cell not yet rejected in this review, with ``pendingIndex`` (its position
    among the cell's unsure events, 1-based) and ``pendingTotal``. Every frame has ``burstRepObsId``
    (the event's representative observation), which is what a confirmation records.

    Returns event dicts (as :func:`get_events`) with ``status='pending'``, sorted by site, occasion.
    """
    states = cell_states(species_cands, decisions)
    pending = set(states.loc[states["status"] == "pending", "site_occasion_key"])
    if not pending:
        return []
    sp_safe = str(species_cands["species_safe"].iloc[0])
    queue = pending_queue(decisions, sp_safe, pending)
    current = {k: ranks[0] for k, (ranks, _total) in queue.items() if ranks}
    if not current:
        return []
    rank_num = pd.to_numeric(species_cands["rank"], errors="coerce")
    rows = species_cands[rank_num.eq(species_cands["site_occasion_key"].map(current))]
    total_seqs_by_key = species_cands.groupby("site_occasion_key")["rank"].max().to_dict()
    events = _build_events(
        _sort_frames(rows, ["rank", "burst_id", "ts"]), total_seqs_by_key, image_base_dir,
        with_burst_reps=True, resolver=resolver,
    )
    for e in events:
        e["status"] = "pending"
        ranks, total = queue[e["key"]]
        e["pendingIndex"] = total - len(ranks) + 1
        e["pendingTotal"] = total
    events.sort(key=lambda e: (e["siteId"], e["occasion"]))
    return events


def get_review_events(
    species_cands: pd.DataFrame,
    decisions: Tables,
    image_base_dir: str = "",
    resolver: Optional[MediaLocator] = None,
) -> list[dict]:
    """Return all cells for a completed species with their decision status.

    A confirmed cell is shown with the detection event that was confirmed (which
    may come from a later round); an unconfirmed one with its rank-1 event
    (highest-confidence burst). Each event includes a ``status`` field so the
    review screen can pre-mark cards as confirmed or not confirmed without
    reloading decisions separately.

    Used by the locked review screen so the expert can audit or correct
    decisions without starting a new session.

    Args:
        species_cands: Candidate manifest already filtered to a single species.
        decisions: Directory containing decision CSVs.
        image_base_dir: User-supplied image root, forwarded to
            :func:`gallery_frame_img_url` so a remote ``filePath`` already
            downloaded locally is served from disk instead of the network.
        resolver: Finds photos downloaded to this computer; without it remote ones are proxied.
        extra_bases: Other folders searched by the end of ``filePath`` (see
            :func:`media_extra_bases`).

    Returns:
        List of event dicts (same structure as :func:`get_events`) with an
        additional ``status`` key: ``'confirmed'`` or ``'not_confirmed'``.
        Sorted by ``siteId`` then ``occasion``.
    """
    conf_keys = confirmed_keys_set(decisions)
    total_seqs_by_key = species_cands.groupby("site_occasion_key")["rank"].max().to_dict()

    # Confirmed cells show the confirmed event; the others their rank-1 event.
    confirmed_obs = confirmed_observations(decisions, species_cands)
    conf_bursts = (
        species_cands[species_cands["observationID"].astype(str).isin(set(confirmed_obs.values()))]
        [["site_occasion_key", "burst_id"]].drop_duplicates("site_occasion_key")
    )
    rank1_bursts = species_cands.loc[species_cands["rank"] == 1, ["site_occasion_key", "burst_id"]] \
        .drop_duplicates("site_occasion_key")
    rank1_bursts = rank1_bursts[~rank1_bursts["site_occasion_key"].isin(set(conf_bursts["site_occasion_key"]))]
    bursts = pd.concat([conf_bursts, rank1_bursts], ignore_index=True)
    shown = species_cands.merge(bursts, on=["site_occasion_key", "burst_id"])

    events = []
    for key, group in _sort_frames(shown, ["burst_id", "ts"]).groupby(
        "site_occasion_key", sort=False
    ):
        # (already sorted above; ``group`` keeps that order)

        is_ctx = group.get("is_context", pd.Series(False, index=group.index)).fillna(False)
        decision_rows = group[~is_ctx]

        prob_col = pd.to_numeric(
            decision_rows["classificationProbability"], errors="coerce"
        ).fillna(0)
        rep_idx = prob_col.idxmax()
        rep_obs = decision_rows.loc[cast(int, rep_idx), "observationID"]
        max_prob = float(prob_col.max())

        frames = []
        for _, row in group.iterrows():
            fp = str(row["filePath"])
            img_url = gallery_frame_img_url(
                fp, str(row["mediaID"]), str(row.get("deploymentID", "")), str(row.get("fileName", "")),
                image_base_dir,
                resolver=resolver,
            )
            row_is_ctx = bool(row.get("is_context", False))
            row_prob = pd.to_numeric(cast("float | str", row.get("classificationProbability")), errors="coerce")
            frames.append({
                "obsId":     row["observationID"],
                "mediaId":   str(row["mediaID"]),
                "img":       img_url,
                "ts":        _frame_time(row),
                "prob":      round(float(row_prob), 3) if pd.notna(row_prob) else None,
                "isContext": row_is_ctx,
                # Boxes can only be drawn on images the app serves itself, not on remote ones.
                "boxes":     count_boxes(row.get("bboxes")) if img_url.startswith("/api/image/") else 0,
            })

        events.append({
            "key": key,
            "siteId": str(group["siteID"].iloc[0]),
            "occasion": int(group["occasion"].iloc[0]),
            "rank": int(group["rank"].iloc[0]),
            "totalSeqs": int(total_seqs_by_key.get(key, 1)),
            "repObsId": confirmed_obs[str(key)] if confirmed_obs.get(str(key), "") in {str(f["obsId"]) for f in frames} else rep_obs,
            "maxProb": max_prob,
            "frames": frames,
            "status": "confirmed" if key in conf_keys else "not_confirmed",
        })

    events.sort(key=lambda e: (e["siteId"], e["occasion"]))
    return events
