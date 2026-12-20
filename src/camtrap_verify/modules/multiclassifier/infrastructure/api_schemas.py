"""What the multiclassifier routes are asked and answer."""
from typing import Literal, Optional

from pydantic import BaseModel, Field

from camtrap_verify.shared.answers import Document, ExactAnswer, Number, Scalar


class ClassifierIn(BaseModel):
    name: str
    path: str
    role: Literal["ai", "reference"] = "ai"


class LabelsRequest(BaseModel):
    classifiers: list[ClassifierIn]
    date_start: Optional[str] = None
    date_end: Optional[str] = None


class GroupsRequest(BaseModel):
    species: list[str]
    labels: list[str]


class RunRequest(BaseModel):
    classifiers: list[ClassifierIn]
    groups: dict[str, list[str]]
    date_start: str
    date_end: str
    occasion_days: int = Field(5, ge=1)
    occasion_hours: int = Field(0, ge=0)
    gap_seconds: int = 60
    filter_mode: Literal["cells", "events", "none"] = "cells"
    retention: float = Field(0.99, gt=0, le=1)
    tie_break: Literal["ambiguous", "simple", "none"] = "ambiguous"
    use_reference_in_output: bool = True
    # Labels that are not a target species -> the group or species they mean
    # (e.g. "deer" -> "Cervidae"); "" = not a target (remembered as such).
    aliases: dict[str, str] = Field(default_factory=dict)
    strict_taxonomy: bool = False
    media_source: Optional[str] = None
    # Folder where the dataset's own folder is created (default
    # CONVERSIONS_DIR) and that folder's name (default multiclassifier_<time>).
    output_dir: Optional[str] = None
    output_name: Optional[str] = None


class DefaultsAnswer(ExactAnswer):
    output_dir: str


class LabelsAnswer(ExactAnswer):
    labels: list[Document]
    families: list[object]
    n_photos: int
    date_min: Scalar
    date_max: Scalar
    remote_paths: Number


class GroupsAnswer(ExactAnswer):
    groups: Document
    aliases: dict[str, str]


class JobStartedAnswer(ExactAnswer):
    job_id: str
    out_dir: str


class JobAnswer(ExactAnswer):
    status: Literal["running", "done", "error"]
    log: list[str]
    out_dir: str
    result: Document | None = None
    error: str | None = None
    unmapped: list[str] | None = None
