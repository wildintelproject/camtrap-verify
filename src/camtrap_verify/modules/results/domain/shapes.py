"""The shapes the results ports answer with: the keys of each dict and the kind of each."""
from typing import TypedDict


class SpeciesCounts(TypedDict):
    """The cells of a species by their state."""

    species: str
    confirmed: int
    rejected: int
    pending: int
    unverified: int


# A row of the effort report; its columns are those of ``review_effort.csv``.
EffortRow = dict[str, object]


# A row of the sources of false positives.
FalsePositiveRow = dict[str, object]


# The naive and verified occupancy of a species, as ``occupancy_fit.csv`` holds it.
OccupancyFit = dict[str, object]


# The totals and the breakdowns by species of the results page (the keys are those of ``ResultsAnswer``).
ResultsSummary = dict[str, object]


class OpenedFolder(TypedDict):
    """The folder shown in the file manager."""

    ok: bool
    path: str
