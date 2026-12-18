"""What the workflow routes are asked."""
from typing import Literal

from pydantic import BaseModel, Field


class SetupRequest(BaseModel):
    camtrap_dir: str
    image_base_dir: str = ""
    flat_search: bool = False
    output_dir: str = ""
    target_species: list[str]
    study_start: str
    study_end: str
    occasion_days: int = 5
    # Sampling occasion length in hours, for occasions shorter than a day (e.g. 1 for activity
    # patterns). 0 (the default) means use occasion_days. Older sessions only have occasion_days.
    occasion_hours: int = Field(0, ge=0)
    total_iterations: int = 100000
    gap_seconds: int = 60
    min_score: float = 0.5
    # Optional name to tell sessions apart in the recent-sessions list and the species index.
    session_name: str = Field("", max_length=120)
    # Per-species cut-offs that replace min_score (scientificName -> threshold; <= 0 means none).
    min_score_by_species: dict[str, float] = {}
    # Order in which the detection events of each occasion are reviewed: from the most confident one
    # ("score", the default) or from the earliest one ("time"; needed for time-to-detection analyses).
    review_order: Literal["score", "time"] = "score"
    include_burst_context: bool = False
    classified_by: str = "expert_review"
    extended_confirmation: bool = False
    # Optional "actual species" field when rejecting; off by default. Never affects presence logic.
    record_rejection_species: bool = False
    # Pauses longer than this (seconds) between two decisions are idle time, not review time.
    review_idle_seconds: int = 120


class CrossRequest(BaseModel):
    """A photo shown while reviewing ``source_species`` that confirms ``species`` at the same cell."""
    species: str
    site_id: str
    occasion: int
    media_id: str = ""
    observation_id: str = ""
    source_species: str = ""


class PendingDecisionsRequest(BaseModel):
    """An expert's verdict on cells pending expert review; cells not mentioned stay pending."""
    confirmed: list[str] = []          # observationID of the detection event confirmed for each cell
    rejected_keys: list[str] = []      # cells settled as not detected


class DecisionsRequest(BaseModel):
    species: str
    iteration: int
    confirmed: list[str]
    # Events marked "unsure": counted as rejections, only recorded for reporting.
    unsure: list[str] = []
    # observationID -> actual species typed for a rejected event (only used when the
    # session has record_rejection_species on). Never affects presence logic.
    corrections: dict[str, str] = {}
    # observationID -> epoch milliseconds when the reviewer made the decision in the browser.
    decision_times: dict[str, int] = {}


class ReviewDecisionsRequest(BaseModel):
    confirmed_keys: list[str]
