"""The shapes the multiclassifier ports answer with: the keys of each dict and the kind of each."""
from typing import Literal, NotRequired, TypedDict


class Defaults(TypedDict):
    """What the form starts with."""

    output_dir: str


# The labels of each classifier and the dates of the study, as the pipeline counts them.
Inventory = dict[str, object]


# Species by the group they are reviewed as.
Groups = dict[str, list[str]]


# Groups and aliases chosen before, as the file holds them.
GroupMemory = dict[str, object]


class GroupProposal(TypedDict):
    """The groups proposed for the chosen species."""

    groups: Groups
    aliases: dict[str, str]


# The figures of a finished combination.
RunSummary = dict[str, object]


class JobStarted(TypedDict):
    """A combination that has been started."""

    job_id: str
    out_dir: str


class Job(TypedDict):
    """Where a combination stands."""

    status: Literal["running", "done", "error"]
    log: list[str]
    out_dir: str
    result: NotRequired[RunSummary | None]
    error: NotRequired[str | None]
    unmapped: NotRequired[list[str] | None]
