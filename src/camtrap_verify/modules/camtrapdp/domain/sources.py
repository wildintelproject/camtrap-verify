"""What a user's folder or classifier CSV holds."""
from typing import Optional

import pandas as pd

from camtrap_verify.shared.timestamps import normalise_ts


def animal_species(obs: pd.DataFrame) -> list[str]:
    return sorted(
        obs.loc[
            (obs.get("observationType", pd.Series()) == "animal")
            & obs["scientificName"].notna()
            & (obs["scientificName"] != ""),
            "scientificName",
        ].unique().tolist()
    )


def date_range(media: pd.DataFrame) -> tuple[Optional[str], Optional[str]]:
    ts = pd.to_datetime(media["timestamp"].apply(normalise_ts), errors="coerce", utc=False).dropna()
    if ts.empty:
        return None, None
    return ts.min().date().isoformat(), ts.max().date().isoformat()


def detect_deepfaune_columns(df: pd.DataFrame) -> tuple[str, str]:
    """Return (label_col, score_col) by inspecting the CSV headers.

    predictionbase/scorebase (DeepFaune's per-image base classifier) takes
    priority over top1/score when both are present, matching the reference
    R tool: it is the confident per-image call, not the detection-event-aggregated
    "prediction".
    """
    cols = set(df.columns)
    if "predictionbase" in cols:
        return "predictionbase", "scorebase" if "scorebase" in cols else "predictionbase"
    if "top1" in cols:
        return "top1", "score" if "score" in cols else "top1"
    # Fallback: look for any column that might be a label
    for c in ("label", "species", "class", "prediction"):
        if c in cols:
            for s in ("score", "confidence", "prob"):
                if s in cols:
                    return c, s
            return c, c
    raise ValueError(
        f"No se reconoce el formato DeepFaune. Columnas encontradas: {sorted(cols)}"
    )


def vernacular_names(descriptor: object) -> dict[str, dict[str, str]]:
    """Common names of the species, by scientific name and language, as the ``taxonomic`` list of a
    ``datapackage.json`` says them; whatever is not written that way is left out."""
    taxa = descriptor.get("taxonomic") if isinstance(descriptor, dict) else None
    names: dict[str, dict[str, str]] = {}
    for taxon in taxa if isinstance(taxa, list) else []:
        if not isinstance(taxon, dict) or not isinstance(taxon.get("vernacularNames"), dict):
            continue
        said = {lang: name for lang, name in taxon["vernacularNames"].items() if isinstance(name, str) and name}
        if said and isinstance(taxon.get("scientificName"), str):
            names[taxon["scientificName"]] = said
    return names
