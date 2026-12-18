"""What the review routes are asked."""
from pydantic import BaseModel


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
