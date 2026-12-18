"""The observationTags of a review."""
import re

import pandas as pd


TAG_FILTERED = "camtrapverify:filtered"    # removed by "Classifiers and reference": not reviewed


TAG_REFERENCE = "camtrapverify:reference"  # the reference (e.g. Zooniverse) confirmed it


TAG_CONFIRMED = "camtrapverify:confirmed"


TAG_REJECTED = "camtrapverify:rejected"


TAG_UNSURE = "camtrapverify:unsure"


# Confirmed from a photo reviewed for another species, in a cell where the
# classifier had not flagged this species: kept apart from the verified history.
TAG_ADDED = "camtrapverify:added"


TAG_ACTUAL_SPECIES = "camtrapverify-actual-species:"


def has_tag(tags: pd.Series, tag: str) -> pd.Series:
    """True where the ``|``-separated ``observationTags`` contain ``tag``."""
    pattern = r"(?:^|\|)\s*" + re.escape(tag) + r"\s*(?:\||$)"
    return tags.fillna("").astype(str).str.contains(pattern, regex=True)
