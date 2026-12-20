"""Classifier CSVs written as Camtrap DP folders."""
import re
from pathlib import Path
from typing import Optional

import pandas as pd

from camtrap_verify.modules.camtrapdp.domain.records import BOX_COLS
from camtrap_verify.shared.timestamps import normalise_ts


def deepfaune_to_camtrapdp(
    df: pd.DataFrame,
    species_map: dict,
    out_dir: Path,
    label_col: str = "top1",
    score_col: str = "score",
    min_score: float = 0.0,
) -> Path:
    """Convert a DeepFaune results CSV to CamtrapDP format.

    Writes ``deployments.csv``, ``media.csv`` and ``observations.csv`` to
    ``out_dir``. Non-animal labels (empty, human, undefined) are mapped to the
    appropriate CamtrapDP ``observationType`` values. Rows below ``min_score``
    are included but with ``scientificName=None``.

    ``filePath`` is written as the ``filename`` column value as-is (only
    backslashes normalised to forward slashes) -- it is not resolved or
    made absolute here. Locating the actual image files is left entirely to
    ``resolve_media_path()``, exactly like a CamtrapDP directory picked
    directly in Step 1: the caller sets ``image_base_dir`` on the session
    (structured ``image_base_dir/deploymentID/fileName`` lookup, or flat
    search by ``fileName``), rather than this conversion baking a base
    directory into the CSV once and for all.

    Args:
        df: DeepFaune results DataFrame (one row per image).
        species_map: Mapping from DeepFaune label (lowercase) to scientific name.
        out_dir: Destination directory for the CamtrapDP files.
        label_col: Column in ``df`` holding the predicted label. Defaults to
            ``'top1'``.
        score_col: Column in ``df`` holding the confidence score. Defaults to
            ``'score'``.
        min_score: Minimum confidence score to assign a scientific name.
            Rows below this threshold get ``scientificName=None``.

    Returns:
        Path to ``out_dir`` (the written CamtrapDP directory).
    """
    out_dir.mkdir(parents=True, exist_ok=True)

    nonanimal = {
        "empty": "blank", "vide": "blank", "human": "human",
        "humain": "human", "undefined": "unclassified",
    }

    def site_from_path(p: str) -> str:
        return re.sub(r"^R\d+-", "", Path(p).parent.name)

    paths = df["filename"].astype(str).str.replace("\\", "/", regex=False)
    file_names = paths.apply(lambda p: Path(p).name)
    sites = df["site"].astype(str) if "site" in df.columns else paths.apply(site_from_path)
    labels = df[label_col].astype(str).str.lower().str.strip()
    scores = pd.to_numeric(df.get(score_col, pd.Series([None] * len(df))), errors="coerce")
    timestamps = df["date"].astype(str).apply(normalise_ts)

    n = len(df)
    media_ids = [f"m{i:07d}" for i in range(1, n + 1)]
    obs_ids = [f"o{i:07d}" for i in range(1, n + 1)]

    sci_names: list[str | None] = []
    obs_types: list[str] = []
    for label, score in zip(labels, scores):
        if label in nonanimal:
            sci_names.append(None)
            obs_types.append(nonanimal[label])
        else:
            sn = species_map.get(label, label)
            obs_types.append("animal")
            if min_score > 0 and (pd.isna(score) or score < min_score):
                sci_names.append(None)
            else:
                sci_names.append(sn)

    unique_sites = sorted(set(sites))
    pd.DataFrame({"deploymentID": unique_sites, "locationID": unique_sites,
                  "locationName": unique_sites}).to_csv(out_dir / "deployments.csv", index=False)
    pd.DataFrame({"mediaID": media_ids, "deploymentID": list(sites),
                  "timestamp": list(timestamps), "filePath": list(paths),
                  "fileName": list(file_names)}).to_csv(
        out_dir / "media.csv", index=False)
    pd.DataFrame({
        "observationID": obs_ids, "deploymentID": list(sites), "mediaID": media_ids,
        "observationLevel": "media", "observationType": obs_types,
        "scientificName": sci_names, "classificationProbability": list(scores),
        "classificationMethod": "machine", "classifiedBy": "DeepFaune",
        "classificationTimestamp": None,
    }).to_csv(out_dir / "observations.csv", index=False)
    return out_dir


def generic_csv_to_camtrapdp(
    df: pd.DataFrame,
    out_dir: Path,
    col_filename: str,
    col_datetime: str,
    col_label: str,
    col_score: Optional[str] = None,
    col_site: Optional[str] = None,
    species_map: Optional[dict] = None,
) -> Path:
    """Convert any classifier CSV to CamtrapDP using user-defined column mapping.

    ``filePath`` is written as the ``col_filename`` column value as-is (only
    backslashes normalised to forward slashes) -- see ``deepfaune_to_camtrapdp``
    for why: locating the images is ``resolve_media_path()``'s job at review
    time via ``image_base_dir``, same as any other CamtrapDP directory, not
    something this conversion bakes in once and for all.

    If the CSV has the CamtrapDP columns ``bboxX``, ``bboxY``, ``bboxWidth`` and
    ``bboxHeight`` (relative 0-1 coordinates), they are kept in ``observations.csv``.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    if species_map is None:
        species_map = {}

    nonanimal = {
        "empty": "blank", "vide": "blank", "blank": "blank",
        "human": "human", "humain": "human", "person": "human",
        "undefined": "unclassified", "unknown": "unclassified",
    }

    def site_from_path(p: str) -> str:
        return re.sub(r"^R\d+-", "", Path(p).parent.name)

    paths = df[col_filename].astype(str).str.replace("\\", "/", regex=False)
    file_names = paths.apply(lambda p: Path(p).name)
    sites = (
        df[col_site].astype(str)
        if col_site and col_site in df.columns
        else paths.apply(site_from_path)
    )
    labels = df[col_label].astype(str).str.lower().str.strip()
    scores = (
        pd.to_numeric(df[col_score], errors="coerce")
        if col_score and col_score in df.columns
        else pd.Series([None] * len(df))
    )
    timestamps = df[col_datetime].astype(str).apply(normalise_ts)

    n = len(df)
    media_ids = [f"m{i:07d}" for i in range(1, n + 1)]
    obs_ids   = [f"o{i:07d}" for i in range(1, n + 1)]

    sci_names: list[str | None] = []
    obs_types: list[str] = []
    for label in labels:
        if label in nonanimal:
            sci_names.append(None)
            obs_types.append(nonanimal[label])
        else:
            sn = species_map.get(label, label)
            obs_types.append("animal")
            sci_names.append(sn if sn else label)

    unique_sites = sorted(set(sites))
    pd.DataFrame({
        "deploymentID": unique_sites,
        "locationID":   unique_sites,
        "locationName": unique_sites,
    }).to_csv(out_dir / "deployments.csv", index=False)
    pd.DataFrame({
        "mediaID":      media_ids,
        "deploymentID": list(sites),
        "timestamp":    list(timestamps),
        "filePath":     list(paths),
        "fileName":     list(file_names),
    }).to_csv(out_dir / "media.csv", index=False)
    pd.DataFrame({
        "observationID":             obs_ids,
        "deploymentID":              list(sites),
        "mediaID":                   media_ids,
        "observationLevel":          "media",
        "observationType":           obs_types,
        "scientificName":            sci_names,
        "classificationProbability": list(scores),
        "classificationMethod":      "machine",
        "classifiedBy":              "custom",
        "classificationTimestamp":   None,
        # CamtrapDP bounding box columns, kept when the CSV has them (relative 0-1 coordinates
        # of the top-left corner and size); the review draws them on the photo.
        **{c: list(df[c]) for c in BOX_COLS if c in df.columns},
    }).to_csv(out_dir / "observations.csv", index=False)
    return out_dir
