"""The shapes the camtrapdp ports answer with: the keys of each dict and the kind of each."""
from typing import TypedDict


class Inspection(TypedDict):
    """What a Camtrap DP folder holds."""

    species: list[str]
    study_start: str | None
    study_end: str | None
    datapackage_errors: list[str] | None
    vernacular_names: dict[str, dict[str, str]]


class ConvertedCsv(TypedDict):
    """Where a converted CSV was written."""

    camtrap_dir: str


class ConvertedDeepfaune(ConvertedCsv):
    """A converted DeepFaune CSV and the columns it was read from."""

    label_col: str
    score_col: str

# The size of the classified archive (``total_observations``, ``target_assigned``), or nothing when it cannot be read.
ArchiveStats = dict[str, object]

# The configuration of a session, of which ``camtrap_dir``, ``target_species`` and ``archive_stats`` are read here.
StatsConfig = dict[str, object]
