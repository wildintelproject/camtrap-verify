"""The observations of the verified package."""
from datetime import datetime, timezone
from typing import Optional, cast

import pandas as pd

from camtrap_verify.modules.review.domain.decisions import (
    added_cross_keys,
    cleared_keys_set,
    load_all_unsure,
    load_cross,
    load_pending_rejected,
    rounds_completed,
)
from camtrap_verify.modules.camtrapdp.domain.records import (
    restore_observation_ids,
)
from camtrap_verify.shared.tables import Tables
from camtrap_verify.modules.camtrapdp.domain.tags import (
    TAG_ACTUAL_SPECIES,
    TAG_ADDED,
    TAG_CONFIRMED,
    TAG_REJECTED,
    TAG_UNSURE,
)
from camtrap_verify.shared.text import sanitize


def _cross_observations(
    obs: pd.DataFrame, med: pd.DataFrame, cross: pd.DataFrame,
    classified_by_label: str, now_ts: str,
) -> tuple[pd.Series, pd.DataFrame]:
    """Observations for the cross-species confirmations of the verified export.

    When the photo already has an observation of the confirmed species, that
    observation is marked as human-confirmed (returned mask). Otherwise a new
    observation is added (returned rows), copied from another observation of
    the same photo (or built from media.csv) with the confirmed species, no
    bounding box and the human classification fields.
    """
    mask = pd.Series(False, index=obs.index)
    new_rows = []
    if cross.empty:
        return mask, pd.DataFrame(columns=obs.columns)
    pair_index = pd.Series(list(zip(obs["mediaID"].astype(str), obs["scientificName"].astype(str))), index=obs.index)
    med_by_id = med.drop_duplicates("mediaID").set_index("mediaID") if "mediaID" in med.columns else pd.DataFrame()
    for row in cross.itertuples(index=False):
        media_id, species = str(row.mediaID), str(row.scientificName)
        same = pair_index == (media_id, species)
        if same.any():
            mask |= same
            continue
        template = obs[obs["mediaID"].astype(str) == media_id]
        if not template.empty:
            new = template.iloc[0].copy()
        else:
            new = pd.Series({c: "" for c in obs.columns})
            new["mediaID"] = media_id
            if media_id in med_by_id.index:
                m = med_by_id.loc[media_id]
                for col in ("deploymentID",):
                    if col in m.index and col in obs.columns:
                        new[col] = m[col]
                ts = m.get("timestamp", "")
                for col in ("eventStart", "eventEnd"):
                    if col in obs.columns:
                        new[col] = ts
            if "observationLevel" in obs.columns:
                new["observationLevel"] = "media"
        for col in ("bboxX", "bboxY", "bboxWidth", "bboxHeight", "count", "lifeStage",
                    "sex", "behavior", "individualID", "individualPositionRadius",
                    "individualPositionAngle", "individualSpeed", "taxonID"):
            if col in new.index:
                new[col] = ""
        sp_safe = sanitize(species)
        new["observationID"] = f"{media_id}_{sp_safe}_expert"
        new["scientificName"] = species
        if "observationType" in obs.columns:
            new["observationType"] = "animal"
        if "observationComments" in obs.columns:
            new["observationComments"] = (
                f"Added by expert review (photo classified as {row.source_scientificName})"
            )
        new["classificationMethod"] = "human"
        new["classificationProbability"] = "1.0"
        new["classifiedBy"] = classified_by_label
        new["classificationTimestamp"] = now_ts
        new_rows.append(new)
    added = pd.DataFrame(new_rows, columns=obs.columns) if new_rows else pd.DataFrame(columns=obs.columns)
    return mask, added


def _confirmed_tags(tags: pd.Series) -> pd.Series:
    """``observationTags`` with this review's rejected / unsure / actual-species tags replaced by
    ``camtrapverify:confirmed`` (other tags are kept)."""
    def fix(t: str) -> str:
        keep = [x for x in str(t).split("|")
                if x.strip() and x.strip() not in (TAG_REJECTED, TAG_UNSURE) and not x.strip().startswith(TAG_ACTUAL_SPECIES)
                and x.strip() != TAG_CONFIRMED]
        return "|".join([*keep, TAG_CONFIRMED])
    return tags.fillna("").astype(str).map(fix)


def _rep_confirmed(decisions: Tables) -> set:
    """``observationID`` of the confirmed representative of every confirmed event (decision files)."""
    ids: set = set()
    if decisions.exists():
        for f in decisions.glob("decisions_*.csv"):
            df = decisions.read(f)
            if "observationID" in df.columns:
                ids.update(df["observationID"].dropna())
    return ids


def reviewed_event_tags(
    candidates: pd.DataFrame,
    conf_ids: set,
    unc_ids: set,
    rounds_done: dict[str, int],
    corrections: Optional[dict[str, str]] = None,
    cleared: Optional[set] = None,
    pending_rejected: Optional[set] = None,
) -> dict[tuple, list[str]]:
    """Tags for the events the reviewer rejected, for **every photo** of each event, keyed by ``(mediaID, scientificName)``.

    An event was *inspected and not confirmed* when its cell has a confirmation at a later rank,
    or has none and the species finished a round at that rank or later. Such an event is tagged
    ``camtrapverify:rejected``, or ``camtrapverify:unsure`` when it was marked unsure and its cell
    is still pending expert review (an expert who settled the cell as not detected makes it a
    rejection; ``cleared`` holds those cells, and ``pending_rejected`` the ``(cell, rank)`` events
    rejected in the pending review). With a recorded actual species (typed for the photo that
    represents the event) every photo of the event also gets ``camtrapverify-actual-species:<name>``.
    Events never inspected get no tag. Context frames are not part of the event.
    """
    cand = candidates
    if "is_context" in cand.columns:
        cand = cand[~cand["is_context"].fillna(False).astype(bool)]
    if cand.empty:
        return {}
    cell, burst = "site_occasion_key", "burst_id"
    cr = cand.loc[cand["observationID"].isin(conf_ids)].groupby(cell)["rank"].min()
    rows = cand.assign(
        _p=pd.to_numeric(cand["classificationProbability"], errors="coerce").fillna(0),
        _cr=cand[cell].map(cr),
        _done=cand["species_safe"].map(rounds_done).fillna(0),
    ).sort_values([cell, burst, "ts"], kind="stable")
    limit = rows["_cr"].where(rows["_cr"].notna(), rows["_done"] + 1)       # exclusive: ranks below it were inspected
    rows = rows[rows["rank"] < limit]
    if rows.empty:
        return {}
    reps = rows.loc[rows.groupby([cell, burst], sort=False)["_p"].idxmax()]
    event_tags: dict[tuple, list[str]] = {}
    for oid, key, b, rk in zip(reps["observationID"], reps[cell], reps[burst], reps["rank"]):
        unsure = (oid in unc_ids and oid not in conf_ids and key not in (cleared or ())
                  and (key, int(rk)) not in (pending_rejected or ()))
        t = [TAG_UNSURE if unsure else TAG_REJECTED]
        actual = (corrections or {}).get(oid, "").strip().replace("|", " ")
        if actual:
            t.append(TAG_ACTUAL_SPECIES + actual)
        event_tags[(key, b)] = t
    tags: dict[tuple, list[str]] = {}
    for key, b, media, species in zip(rows[cell], rows[burst], rows["mediaID"], rows["scientificName"]):
        tags[(media, species)] = event_tags[(key, b)]
    return tags


def verified_observations(
    obs: pd.DataFrame,
    med: pd.DataFrame,
    decisions: Tables,
    classified_by_label: str = "expert_review",
    extended_confirmation: bool = False,
    candidates: Optional[pd.DataFrame] = None,
    corrections: Optional[dict[str, str]] = None,
) -> pd.DataFrame:
    """The observations of the source package with the review recorded in them (see
    ``export_verified_camtrapdp``). ``obs`` is changed in place and also returned."""
    # IDs de observaciones confirmadas (repObsId de cada decisión), also those an expert confirmed
    # in the pending review (decisions_<sp>_pending.csv)
    confirmed_ids: set[str] = set()
    if decisions.exists():
        for f in decisions.glob("decisions_*.csv"):
            df = decisions.read(f)
            if "observationID" in df.columns:
                confirmed_ids.update(df["observationID"].dropna().tolist())

    # Modo extendido: expande al resto de observaciones del mismo burst
    if extended_confirmation and candidates is not None and confirmed_ids:
        real_cands = candidates[~candidates.get("is_context", pd.Series(False, index=candidates.index)).fillna(False)]
        rep_rows = real_cands[real_cands["observationID"].isin(confirmed_ids)]
        burst_keys = rep_rows[["site_occasion_key", "burst_id"]].drop_duplicates()
        burst_mates = real_cands.merge(burst_keys, on=["site_occasion_key", "burst_id"])
        confirmed_ids = set(burst_mates["observationID"].dropna().tolist())

    if confirmed_ids:
        # build_candidates() collapses duplicate observation rows for the same
        # (mediaID, scientificName) to one representative, so confirmed_ids
        # only names that representative's observationID. Expand back to every
        # sibling row sharing that (mediaID, scientificName) here, against the
        # original observations.csv, so all of them get marked confirmed too.
        conf_rows = obs[obs["observationID"].isin(confirmed_ids)]
        conf_pairs = set(zip(conf_rows["mediaID"], conf_rows["scientificName"]))
        pairs = pd.Series(list(zip(obs["mediaID"], obs["scientificName"])), index=obs.index)
        mask = pairs.isin(conf_pairs)

        now_ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S+00:00")
        obs.loc[mask, "classificationMethod"] = "human"
        obs.loc[mask, "classificationProbability"] = "1.0"
        obs.loc[mask, "classifiedBy"] = classified_by_label
        obs.loc[mask, "classificationTimestamp"] = now_ts
    else:
        mask = pd.Series(False, index=obs.index)

    # Record the review in observationTags (``key:value`` pairs separated by ``|``): confirmed,
    # rejected, unsure (a rejection that is counted apart) and, when recorded, the actual species.
    # Only the observations the reviewer looked at get a tag; existing tags are kept.
    tag_by_row: dict[int, list[str]] = {}
    if mask.any():
        for i in obs.index[mask]:
            tag_by_row[i] = [TAG_CONFIRMED]
    if candidates is not None and not candidates.empty:
        unc = load_all_unsure(decisions) if decisions.exists() else pd.DataFrame()
        unc_ids = set(unc["observationID"].dropna()) if not unc.empty else set()
        rev = reviewed_event_tags(candidates, _rep_confirmed(decisions), unc_ids, rounds_completed(decisions), corrections,
                                  cleared_keys_set(decisions), load_pending_rejected(decisions))
        if rev:
            pairs = pd.Series(list(zip(obs["mediaID"], obs["scientificName"])), index=obs.index)
            for i, pair in pairs[pairs.isin(rev)].items():
                if i not in tag_by_row:                       # a confirmed photo is not also "rejected"
                    tag_by_row[cast(int, i)] = rev[pair]
    if tag_by_row:
        if "observationTags" not in obs.columns:
            obs["observationTags"] = ""
        # A package that is verified again may already carry this review's tags: the new ones replace
        # them (never twice, never "rejected" beside "confirmed"); every other tag is kept.
        mine = (TAG_CONFIRMED, TAG_REJECTED, TAG_UNSURE, TAG_ADDED)

        def merge(old_tags: str, new_tags: list[str]) -> str:
            keep = [x.strip() for x in str(old_tags).split("|")
                    if x.strip() and x.strip() not in mine and not x.strip().startswith(TAG_ACTUAL_SPECIES)]
            return "|".join([*keep, *new_tags])

        idx = list(tag_by_row)
        obs.loc[idx, "observationTags"] = [
            merge(o, tag_by_row[i]) for i, o in zip(idx, obs.loc[idx, "observationTags"].fillna("").astype(str))
        ]

    # Species confirmed from another species' photo (see load_cross): that photo's observation of the
    # species is marked human-confirmed, or one is added when the classifier never assigned it.
    cross = load_cross(decisions) if decisions.exists() else pd.DataFrame()
    if not cross.empty:
        now_ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S+00:00")
        for col in ("classificationMethod", "classificationProbability", "classifiedBy", "classificationTimestamp", "observationTags"):
            if col not in obs.columns:
                obs[col] = ""
        cmask, added = _cross_observations(obs, med, cross, classified_by_label, now_ts)
        obs.loc[cmask, "classificationMethod"] = "human"
        obs.loc[cmask, "classificationProbability"] = "1.0"
        obs.loc[cmask, "classifiedBy"] = classified_by_label
        obs.loc[cmask, "classificationTimestamp"] = now_ts
        obs.loc[cmask, "observationTags"] = _confirmed_tags(obs.loc[cmask, "observationTags"])
        if not added.empty:
            added = added.copy()
            added["observationTags"] = TAG_CONFIRMED
            obs = pd.concat([obs, added], ignore_index=True)
        # Confirmations in cells the classifier never flagged for that species
        # are tagged apart (they are not in the verified history).
        if candidates is not None:
            outside = added_cross_keys(decisions, candidates)
            if outside:
                rows = cross[cross["site_occasion_key"].isin(outside)]
                added_pairs = set(zip(rows["mediaID"].astype(str), rows["scientificName"].astype(str)))
                is_pair = pd.Series(list(zip(obs["mediaID"].astype(str), obs["scientificName"].astype(str))),
                                    index=obs.index).isin(added_pairs)
                obs.loc[is_pair, "observationTags"] = obs.loc[is_pair, "observationTags"].fillna("").astype(str).map(
                    lambda t: t if TAG_ADDED in t.split("|") else "|".join([x for x in (t, TAG_ADDED) if x]))

    obs = restore_observation_ids(obs)
    return obs
