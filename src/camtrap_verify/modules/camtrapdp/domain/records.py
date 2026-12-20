"""Columns, identifiers and labels of a Camtrap DP."""

import pandas as pd


DEEPFAUNE_LABEL_MAP: dict[str, str] = {
    "red deer": "Cervus elaphus",
    "fallow deer": "Dama dama",
    "wild boar": "Sus scrofa",
    "fox": "Vulpes vulpes",
    "badger": "Meles meles",
    "dog": "Canis familiaris",
    "cat": "Felis catus",
    "genet": "Genetta genetta",
    "lynx": "Lynx pardinus",
    "mongoose": "Herpestes ichneumon",
    "lagomorph": "Lepus granatensis",
    "micromammal": "Rodentia",
    "mustelid": "Mustelidae",
    "equid": "Equus",
    "cow": "Bos taurus",
    "bird": "Aves",
    "squirrel": "Sciurus vulgaris",
    "nutria": "Myocastor coypus",
    "wolf": "Canis lupus",
    "bear": "Ursus arctos",
    "chamois": "Rupicapra rupicapra",
    "ibex": "Capra pyrenaica",
    "roe deer": "Capreolus capreolus",
    "mouflon": "Ovis gmelini musimon",
    "rabbit": "Oryctolagus cuniculus",
    "hare": "Lepus europaeus",
    "marten": "Martes martes",
    "polecat": "Mustela putorius",
    "otter": "Lutra lutra",
    "mink": "Neovison vison",
    "raccoon": "Procyon lotor",
    "sheep": "Ovis aries",
    "goat": "Capra hircus",
    "pig": "Sus domesticus",
    "deer": "Cervidae",
}


# Columns the review workflow needs from the two big tables. Creating a session reads only these
# (instead of every column as ``str``), which cuts load time and memory on large exports (e.g.
# 1.4 M observations / 550 k media rows). The verified CamtrapDP is written from a full read.
WORKFLOW_MEDIA_COLUMNS = frozenset(("mediaID", "deploymentID", "timestamp", "filePath", "fileName"))


WORKFLOW_OBS_COLUMNS = frozenset((
    "observationID", "deploymentID", "mediaID", "observationLevel", "observationType", "scientificName",
    "classificationProbability", "observationTags", "bboxX", "bboxY", "bboxWidth", "bboxHeight",
))


# Column that keeps the original ``observationID`` when it had to be made unique.
ORIG_OBSERVATION_ID = "_observationID_original"


def dedupe_observation_ids(obs: pd.DataFrame) -> pd.DataFrame:
    """Make ``observationID`` unique, as CamtrapDP requires but some exports break.

    Decisions, *unsure* marks, tags and the verified export all look observations up by
    ``observationID``. Some exports reuse the same ID for different observations (e.g. a Trapper
    export where detector and classifier rows, of different photos and species, share numbers):
    a decision on one event then also landed on the cells of the others. Repeated IDs get the
    ``mediaID`` appended (``"165960#8896728"``), plus a counter if that is still not unique. The
    rule is deterministic, so a reopened session finds the same IDs. The original value is kept in
    :data:`ORIG_OBSERVATION_ID` and put back by :func:`restore_observation_ids` before a CamtrapDP
    is written. Archives with unique IDs are returned unchanged.
    """
    if "observationID" not in obs.columns:
        return obs
    ids = obs["observationID"]
    dup = ids.duplicated(keep=False) & ids.notna()
    if not dup.any():
        return obs
    obs = obs.copy()
    media = obs["mediaID"].fillna("") if "mediaID" in obs.columns else pd.Series("", index=obs.index)
    new = ids.where(~dup, ids + "#" + media)
    still = new.duplicated(keep=False) & new.notna()
    if still.any():
        n = new[still].groupby(new[still]).cumcount().add(1).astype(str)
        new.loc[still] = new[still] + "#" + n
    obs[ORIG_OBSERVATION_ID] = ids
    obs["observationID"] = new
    return obs


def restore_observation_ids(obs: pd.DataFrame) -> pd.DataFrame:
    """Undo :func:`dedupe_observation_ids` before writing ``observations.csv``."""
    if ORIG_OBSERVATION_ID not in obs.columns:
        return obs
    obs = obs.copy()
    keep = obs[ORIG_OBSERVATION_ID].notna()
    obs.loc[keep, "observationID"] = obs.loc[keep, ORIG_OBSERVATION_ID]
    return obs.drop(columns=[ORIG_OBSERVATION_ID])


def detect_site_col(dep: pd.DataFrame) -> str:
    """Detect the site identifier column in a deployments DataFrame.

    Prefers ``locationID`` when the column exists and contains at least one
    non-empty value; otherwise falls back to ``deploymentID``.

    Args:
        dep: Deployments DataFrame as read from ``deployments.csv``.

    Returns:
        Column name: ``'locationID'`` or ``'deploymentID'``.
    """
    if "locationID" in dep.columns:
        valid = dep["locationID"].dropna()
        valid = valid[valid != ""]
        if len(valid) > 0:
            return "locationID"
    return "deploymentID"


BOX_COLS = ["bboxX", "bboxY", "bboxWidth", "bboxHeight"]


def compute_archive_stats(obs: pd.DataFrame, target_species: list[str]) -> dict:
    """Size of the classified archive, for the percentages of ``review_effort.csv``."""
    names = obs["scientificName"] if "scientificName" in obs.columns else pd.Series(dtype=str)
    return {"total_observations": int(len(obs)), "target_assigned": int(names.isin(target_species).sum())}
