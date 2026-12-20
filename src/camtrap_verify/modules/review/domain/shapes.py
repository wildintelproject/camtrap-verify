"""The shapes the review ports answer with: the keys of each dict and the kind of each."""
from typing import NotRequired, TypedDict


class SpeciesProgress(TypedDict):
    """How far the review of a species is."""

    species_name: str
    species_safe: str
    n_total_combos: int
    n_confirmed_combos: int
    n_resolved: int
    n_pending: int
    current_iteration: int
    phase: str
    thumbnails: NotRequired[list[str]]


class Frame(TypedDict):
    """A photo of an event."""

    obsId: str
    mediaId: str
    img: str
    ts: str
    prob: float | None
    isContext: bool
    boxes: int
    rank: NotRequired[int]
    burstRepObsId: NotRequired[str]


class GalleryEvent(TypedDict):
    """A cell to review, with its photos."""

    key: str
    siteId: str
    occasion: int
    rank: int
    totalSeqs: int
    repObsId: str
    maxProb: float
    frames: list[Frame]
    status: NotRequired[str]
    pendingIndex: NotRequired[int]
    pendingTotal: NotRequired[int]


class RoundVerdicts(TypedDict):
    """What was decided in a round."""

    confirmed: list[str]
    unsure: list[str]
    corrections: dict[str, str]


class Taxa(TypedDict):
    """Names to choose the real species from."""

    taxa: list[str]
    extra: list[str]


class SavedProgress(TypedDict):
    """Unfinished work of a species."""

    mode: str
    iteration: int
    saved_at: str
    decisions: dict[str, str]
    chosen_rep: dict[str, str]
    corrections: dict[str, str]
    decision_times: dict[str, int]
