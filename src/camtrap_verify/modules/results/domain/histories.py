"""Camera operation, detection histories and time to detection."""
import math
from datetime import date, datetime, timedelta
from typing import Optional

import pandas as pd

from camtrap_verify.shared.tables import Tables
from camtrap_verify.modules.camtrapdp.domain.records import detect_site_col
from camtrap_verify.modules.review.domain.candidates import config_occasion_hours, occasion_windows_dt
from camtrap_verify.modules.review.domain.decisions import (
    added_cross_keys,
    cell_states,
    cross_keys_set,
    load_all_decisions,
    load_cross,
    rounds_completed,
)
from camtrap_verify.shared.text import sanitize
from camtrap_verify.shared.timestamps import normalise_ts


def _occasion_windows(
    study_start: date, study_end: date, occasion_days: int
) -> list[tuple[date, date]]:
    """Split the study period into consecutive fixed-width windows.

    Args:
        study_start: First day of the study period.
        study_end: Last day of the study period (inclusive).
        occasion_days: Width of each window in days.

    Returns:
        List of ``(lo, hi)`` date tuples. The last window is clipped to
        ``study_end`` so it may be shorter than ``occasion_days``.
    """
    if occasion_days < 1:
        raise ValueError(f"A sampling occasion needs at least one day, not {occasion_days}")
    windows: list[tuple[date, date]] = []
    d = study_start
    while d <= study_end:
        hi = min(d + timedelta(days=occasion_days - 1), study_end)
        windows.append((d, hi))
        d += timedelta(days=occasion_days)
    return windows


def _deployment_interval(start, end) -> tuple[Optional[datetime], Optional[datetime]]:
    """Operating interval of a deployment as datetimes, or ``(None, None)`` if it cannot be read.

    A date without a time covers the whole day: the interval starts at 00:00 of the
    start date and ends at the end of the end date.
    """
    try:
        s, e = str(start).strip(), str(end).strip()
        start_dt = pd.Timestamp(normalise_ts(s)).to_pydatetime()
        end_dt = pd.Timestamp(normalise_ts(e)).to_pydatetime()
    except Exception:
        return None, None
    if len(e) <= 10:
        end_dt += timedelta(days=1)
    return start_dt, end_dt


def _ttd_to_df(y, sites: list[str], occ_cols: list[str]) -> pd.DataFrame:
    """A sites x occasions matrix of hours (NaN = NA) as a table with a ``siteID`` column."""
    df = pd.DataFrame(y, columns=occ_cols).round(3)
    df.insert(0, "siteID", sites)
    return df


def _time_to_detection(
    sp_cands: pd.DataFrame,
    dec: pd.DataFrame,
    sp: str,
    sp_safe: str,
    sites: list[str],
    windows_dt: list[tuple[datetime, datetime]],
    op,
    naive_keys: set,
    verif_keys: set,
    rounds_done: int,
    pending_keys: Optional[set] = None,
    cross: Optional[pd.DataFrame] = None,
    media_ts: Optional[dict] = None,
):
    """Time to first detection per site x occasion, in hours from the start of the occasion.

    This is what ``unmarked::occuTTD`` expects: the **naive** matrix uses the earliest photo the
    classifier assigned to the species in the cell, the **verified** one the earliest photo of the
    confirmed event. A cell with no detection is *censored* at the length of its occasion (the last
    occasion may be shorter). ``NaN`` (NA) where the camera was not operating, and, in the verified
    matrix, where the cell is still pending (no confirmation and events left to review).

    The verified time is the **first true detection only when the events were reviewed in time
    order** (``review_order="time"``); in score order it is the time of the confirmed event, which
    may be later than an earlier detection that was never looked at.
    """
    import numpy as np

    n_sites, n_occ = op.shape
    tN = np.full((n_sites, n_occ), np.nan)
    tV = np.full((n_sites, n_occ), np.nan)
    real = sp_cands
    if "is_context" in real.columns:
        real = real[~real["is_context"].fillna(False).astype(bool)]
    first_naive = real.groupby("site_occasion_key")["ts"].min().to_dict()
    max_rank = sp_cands.groupby("site_occasion_key")["rank"].max().to_dict()
    # earliest photo of each confirmed event (a cell holds one confirmed event; take the earliest)
    first_verified: dict[str, "pd.Timestamp"] = {}
    if not dec.empty and verif_keys:
        conf_ids = set(dec["observationID"].dropna())
        conf_rows = real[real["observationID"].isin(conf_ids)][["site_occasion_key", "burst_id"]].drop_duplicates()
        events = real.groupby(["site_occasion_key", "burst_id"])["ts"].min()
        for key, burst in zip(conf_rows["site_occasion_key"], conf_rows["burst_id"]):
            t = events.get((key, burst))
            if t is not None and (key not in first_verified or t < first_verified[key]):
                first_verified[key] = t

    # confirmed from another species' photo: the time of that photo
    if cross is not None and not cross.empty:
        for key, mid in zip(cross["site_occasion_key"], cross["mediaID"]):
            t = (media_ts or {}).get(mid)
            if key and t is not None and pd.notna(t) and (key not in first_verified or t < first_verified[key]):
                first_verified[key] = t

    for i, site in enumerate(sites):
        for j, (lo, hi) in enumerate(windows_dt):
            if op[i, j] == 0:
                continue
            length = (hi - lo).total_seconds() / 3600
            key = f"{site}_occ{j + 1}_{sp_safe}"

            def hours(t) -> float:
                return float(min(max((t - lo).total_seconds() / 3600, 0.0), length))

            tN[i, j] = hours(first_naive[key]) if key in first_naive else length
            if key in verif_keys:
                tV[i, j] = hours(first_verified[key]) if key in first_verified else np.nan
            elif key in (pending_keys or ()) or (key in naive_keys and max_rank.get(key, 0) > rounds_done):
                tV[i, j] = np.nan                                   # pending expert review, or events left to review
            else:
                tV[i, j] = length                                   # all inspected and rejected, or no candidate
    return tN, tV


def build_occupancy_inputs(
    candidates: pd.DataFrame,
    decisions: Tables,
    config: dict,
    deployments: Optional[pd.DataFrame],
    out: Tables,
) -> None:
    """Generate occupancy-model input files, replicating R's ``build_occupancy_inputs()``.

    Outputs written to ``out``:

    * ``camera_operation.csv`` — days active per site × occasion (**hours** active
      when the session uses ``occasion_hours``), computed from
      ``deploymentStart``/``deploymentEnd`` in ``deployments.csv`` when available;
      falls back to the full occasion length otherwise.
    * ``dethist_naive_<sp>.csv`` — 1/0/NA detection history trusting the classifier.
    * ``dethist_verified_<sp>.csv`` — 1/0/NA detection history using only
      human-confirmed detections. Cells pending expert review are NA too.
    * ``cell_status_<sp>.csv`` — same shape, telling the NA cells apart: ``1``, ``0``,
      ``pending`` (pending expert review), ``unreviewed`` (rounds not finished; written as 0 in the
      verified history), ``added`` (confirmed from a photo reviewed for another species where the
      classifier had not flagged this one; 0 in the verified history, see :func:`added_cross_keys`)
      or ``inactive`` (camera not operating).
    * ``dethist_verified_with_additions_<sp>.csv`` — only when there are ``added`` cells: the
      verified history with those cells as 1.
    * ``verification_summary.csv`` — per-species summary with ``psi_obs`` naive
      vs. verified, plus ``pending_cells``, ``unreviewed_cells`` and ``added_cells``.

    Args:
        candidates: Full candidate manifest DataFrame.
        decisions: Directory containing decision CSVs.
        config: Session configuration dict (requires keys ``study_start``,
            ``study_end``, ``occasion_days``, ``target_species``,
            ``camtrap_dir``; optional ``occasion_hours`` for occasions shorter
            than a day).
        deployments: The deployments table of the data, or None when it cannot be found.
        out: Destination tables (created if absent).
    """
    import numpy as np

    out.ensure()

    study_start    = date.fromisoformat(config["study_start"])
    study_end      = date.fromisoformat(config["study_end"])
    occasion_days  = int(config["occasion_days"])
    target_species = config["target_species"]
    # Occasions in hours (occasion_hours): windows to the hour and camera operation in hours.
    hours_mode     = bool(config.get("occasion_hours"))

    windows   = _occasion_windows(study_start, study_end, occasion_days)
    windows_dt = occasion_windows_dt(study_start, study_end, config_occasion_hours(config)) if hours_mode else []
    n_occ     = len(windows_dt) if hours_mode else len(windows)
    occ_cols  = [f"occ{j + 1}" for j in range(n_occ)]

    # Universo de sitios: todo despliegue CLASIFICADO (presente en deployments.csv),
    # incluyendo cámaras sin ninguna detección del target (ceros verdaderos). Usar
    # solo los siteID de candidates infla psi_obs porque excluye esas cámaras.
    dep = deployments
    if dep is not None:
        site_col = detect_site_col(dep)
        sites = sorted(dep[site_col].astype(str).unique())
    else:
        sites = sorted(candidates["siteID"].astype(str).unique())
    n_sites   = len(sites)

    # ── Camera operation matrix (días activos por sitio × ocasión) ──────────
    op = np.zeros((n_sites, n_occ), dtype=int)

    activity: dict[str, list[tuple[date, date]]] = {}
    activity_dt: dict[str, list[tuple[datetime, datetime]]] = {}
    if dep is not None:
        if "deploymentStart" in dep.columns and "deploymentEnd" in dep.columns:
            for _, row in dep.iterrows():
                s = str(row[site_col])
                try:
                    s_d = date.fromisoformat(str(row["deploymentStart"])[:10])
                    e_d = date.fromisoformat(str(row["deploymentEnd"])[:10])
                    activity.setdefault(s, []).append((s_d, e_d))
                except Exception:
                    pass
                if hours_mode:
                    start_dt, end_dt = _deployment_interval(row["deploymentStart"], row["deploymentEnd"])
                    if start_dt is not None and end_dt is not None:
                        activity_dt.setdefault(s, []).append((start_dt, end_dt))

    if hours_mode:
        # Hours of operation per window, from deploymentStart/End. A date without a time
        # means the whole day: the start at 00:00 and the end at the end of that day.
        for i, site in enumerate(sites):
            periods_dt = activity_dt.get(site, [])
            for j, (lo, hi) in enumerate(windows_dt):
                full = (hi - lo).total_seconds() / 3600
                if not periods_dt:
                    op[i, j] = math.ceil(full)
                else:
                    active = sum(
                        max(0.0, (min(hi, pe) - max(lo, ps)).total_seconds()) for ps, pe in periods_dt
                    ) / 3600
                    op[i, j] = math.ceil(min(active, full))      # any operation in the window counts
    for i, site in enumerate(sites) if not hours_mode else ():
        periods = activity.get(site, [])
        for j, (first_day, last_day) in enumerate(windows):
            full = (last_day - first_day).days + 1
            if not periods:
                op[i, j] = full
            else:
                active = 0
                for ps, pe in periods:
                    a = max(first_day, ps)
                    b = min(last_day, pe)
                    if b >= a:
                        active += (b - a).days + 1
                op[i, j] = min(active, full)

    op_df = pd.DataFrame(op, columns=occ_cols)
    op_df.insert(0, "siteID", sites)
    out.write("camera_operation.csv", op_df)

    # ── Cargar decisiones ────────────────────────────────────────────────────
    dec = load_all_decisions(decisions) if decisions.exists() else pd.DataFrame(
        columns=["observationID", "site_occasion_key", "scientificName"]
    )

    # ── Historiales de detección por especie ─────────────────────────────────
    summary_rows = []
    states = cell_states(candidates, decisions)
    status_by_key = dict(zip(states["site_occasion_key"], states["status"]))
    # Cells confirmed from another species' gallery are detections where the classifier had flagged
    # the species; elsewhere they are "added" (see added_cross_keys) and kept out of dethist_verified.
    cross_all = cross_keys_set(decisions)
    added_keys = added_cross_keys(decisions, candidates)
    for key in cross_all:
        status_by_key[key] = "added" if key in added_keys else "confirmed"
    cross_media_ts: dict = {}
    if cross_all:
        real_all = candidates[~candidates["is_context"].fillna(False).astype(bool)] if "is_context" in candidates.columns else candidates
        cross_media_ts = real_all.drop_duplicates("mediaID").set_index("mediaID")["ts"].to_dict()

    for sp in target_species:
        sp_safe   = sanitize(sp)
        sp_cands  = candidates[candidates["scientificName"] == sp]
        naive_keys = set(sp_cands["site_occasion_key"].unique())

        if not dec.empty and "scientificName" in dec.columns:
            verif_keys: set[str] = set(
                dec[dec["scientificName"] == sp]["site_occasion_key"].dropna()
            )
        else:
            verif_keys = {k for k in (dec["site_occasion_key"].dropna() if not dec.empty else [])
                          if k.endswith(f"_{sp_safe}")}
        verif_keys |= {k for k in cross_all - added_keys if k.endswith(f"_{sp_safe}")}   # confirmed from another species' photo

        # Verified history: 1 confirmed; NA where the camera was inactive OR the cell is pending
        # expert review (unknown, not a true zero); 0 otherwise. cell_status_<sp>.csv keeps those
        # two kinds of NA apart.
        yN = np.full((n_sites, n_occ), np.nan)
        yV = np.full((n_sites, n_occ), np.nan)
        status = np.full((n_sites, n_occ), "inactive", dtype=object)
        n_pending = 0
        n_unverified = 0
        n_added = 0
        for i, site in enumerate(sites):
            for j in range(n_occ):
                if op[i, j] == 0:
                    continue
                key = f"{site}_occ{j + 1}_{sp_safe}"
                yN[i, j] = 1.0 if key in naive_keys else 0.0
                cell = "confirmed" if key in verif_keys else status_by_key.get(key)
                if cell == "confirmed":
                    yV[i, j] = 1.0
                    status[i, j] = "1"
                elif cell == "added":
                    # No candidate of the species: 0 in the verified history,
                    # 1 only in dethist_verified_with_additions_<sp>.csv.
                    yV[i, j] = 0.0
                    status[i, j] = "added"
                    n_added += 1
                elif cell == "pending":
                    status[i, j] = "pending"
                    n_pending += 1
                elif cell == "unverified":
                    yV[i, j] = 0.0
                    status[i, j] = "unreviewed"
                    n_unverified += 1
                else:                                            # rejected, or no candidate at all
                    yV[i, j] = 0.0
                    status[i, j] = "0"

        def _to_df(y: "np.ndarray") -> pd.DataFrame:
            rows = []
            for si, sname in enumerate(sites):
                r: dict = {"siteID": sname}
                for j, col in enumerate(occ_cols):
                    v = y[si, j]
                    r[col] = "" if np.isnan(v) else int(v)
                rows.append(r)
            return pd.DataFrame(rows)

        out.write(f"dethist_naive_{sp_safe}.csv", _to_df(yN))
        out.write(f"dethist_verified_{sp_safe}.csv", _to_df(yV))
        with_additions = f"dethist_verified_with_additions_{sp_safe}.csv"
        if n_added:
            yA = yV.copy()
            yA[status == "added"] = 1.0
            out.write(with_additions, _to_df(yA))
        else:
            out.delete(with_additions)

        # Time to detection (hours from the start of each occasion to its first detection)
        tN, tV = _time_to_detection(
            sp_cands, dec, sp, sp_safe, sites, occasion_windows_dt(
                study_start, study_end, config_occasion_hours(config)), op, naive_keys, verif_keys,
            rounds_completed(decisions).get(sp_safe, 0),
            pending_keys={k for k, v in status_by_key.items() if v == "pending"},
            cross=load_cross(decisions, sp_safe), media_ts=cross_media_ts,
        )
        status_df = pd.DataFrame(status, columns=occ_cols)
        status_df.insert(0, "siteID", sites)
        out.write(f"cell_status_{sp_safe}.csv", status_df)
        out.write(f"ttd_naive_{sp_safe}.csv", _ttd_to_df(tN, sites, occ_cols))
        # The verified time is the first true detection only when the events were reviewed in time
        # order; in score order the earliest detection may never have been looked at, so the file
        # would look right and overestimate. It is not written then (and an old one is removed).
        verified_ttd = f"ttd_verified_{sp_safe}.csv"
        if config.get("review_order") == "time":
            out.write(verified_ttd, _ttd_to_df(tV, sites, occ_cols))
        else:
            out.delete(verified_ttd)

        naive_det = int(np.nansum(yN == 1))
        verif_det = int(np.nansum(yV == 1))
        fp_cells  = int(np.nansum((yN == 1) & (yV == 0)))
        psi_naive = float(np.mean(
            [any(yN[i, j] == 1 for j in range(n_occ) if not np.isnan(yN[i, j]))
             for i in range(n_sites)]
        )) if n_sites else 0.0
        psi_verif = float(np.mean(
            [any(yV[i, j] == 1 for j in range(n_occ) if not np.isnan(yV[i, j]))
             for i in range(n_sites)]
        )) if n_sites else 0.0

        summary_rows.append({
            "species":              sp,
            "candidate_frames":     len(sp_cands),
            "candidate_combos":     len(naive_keys),
            "naive_detections":     naive_det,
            "verified_detections":  verif_det,
            "false_positive_cells": fp_cells,
            "added_cells":          n_added,
            "pending_cells":        n_pending,
            "unreviewed_cells":     n_unverified,
            "psi_obs_naive":        round(psi_naive, 3),
            "psi_obs_verified":     round(psi_verif, 3),
        })

    out.write("verification_summary.csv", pd.DataFrame(summary_rows))
