"""What the review routes are asked and answer."""
from typing import Literal

from pydantic import BaseModel

from camtrap_verify.shared.answers import Answer, Document, Number, Scalar


class ProgressRequest(BaseModel):
    """Unfinished decisions of a round (``mode="rounds"``) or of the pending-review view (``"pending"``, iteration 0)."""
    mode: str = "rounds"
    iteration: int
    # cell key (``site_occasion_key``) -> confirmed | rejected | unsure
    decisions: dict[str, str] = {}
    # cell key -> the event confirmed in the pending view (the photo being looked at)
    chosen_rep: dict[str, str] = {}
    # cell key -> actual species typed for a rejection; cell key -> epoch ms of the click
    corrections: dict[str, str] = {}
    decision_times: dict[str, int] = {}


class RejectRequest(BaseModel):
    mediaId: str


class UnrejectRequest(BaseModel):
    media: list[str]


class SpeciesStats(Answer):
    species_name: str
    species_safe: str
    n_total_combos: int
    n_confirmed_combos: int
    n_resolved: int
    n_pending: int
    current_iteration: int
    phase: Literal["rounds", "pending", "complete"]
    thumbnails: list[str]


class Frame(Answer):
    obsId: Scalar
    mediaId: str
    img: str
    ts: Scalar
    prob: Number | None
    isContext: bool
    boxes: int
    rank: int | None = None
    burstRepObsId: Scalar = None


class GalleryEvent(Answer):
    key: str
    siteId: str
    occasion: int
    rank: int
    totalSeqs: int
    repObsId: Scalar
    maxProb: Number
    status: Literal["confirmed", "not_confirmed", "pending"] | None = None
    frames: list[Frame]
    pendingIndex: int | None = None     # only the pending review says where the event stands
    pendingTotal: int | None = None


class RoundDecisionsAnswer(Answer):
    confirmed: list[Scalar]
    unsure: list[Scalar]
    corrections: Document


class TaxaAnswer(Answer):
    taxa: list[str]
    extra: list[str]


class RejectedAnswer(Answer):
    rejected: list[str]


class BurstRejectedAnswer(Answer):
    success: bool
    removed: list[str]


class UnrejectedAnswer(Answer):
    success: bool


class SavedProgress(Answer):
    mode: Literal["rounds", "pending"]
    iteration: int
    saved_at: Scalar
    decisions: dict[str, Literal["confirmed", "rejected", "unsure"]]
    chosen_rep: dict[str, str]
    corrections: dict[str, str]
    decision_times: dict[str, int]


class ProgressAnswer(Answer):
    progress: SavedProgress | None


class ProgressSavedAnswer(Answer):
    success: bool
    saved_at: str
    n: int
