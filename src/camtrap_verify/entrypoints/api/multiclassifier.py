"""Combine several classifiers into one scored CamtrapDP (``multiclassifier`` package).

The run takes minutes on large archives, so it goes to a background thread:
``POST /run`` returns a job id and ``GET /jobs/{id}`` reports progress and,
at the end, the output folder, which the setup screen then opens as a
normal CamtrapDP.
"""
from fastapi import APIRouter
from dishka.integrations.fastapi import DishkaSyncRoute, FromDishka

from camtrap_verify.modules.multiclassifier.domain.config import ClassifierSource
from camtrap_verify.modules.multiclassifier.domain.ports import MulticlassifierService, RunOptions
from camtrap_verify.modules.multiclassifier.infrastructure.api_schemas import (
    DefaultsAnswer,
    GroupsAnswer,
    GroupsRequest,
    JobAnswer,
    JobStartedAnswer,
    LabelsAnswer,
    LabelsRequest,
    RunRequest,
)
from camtrap_verify.modules.multiclassifier.domain.shapes import Defaults, GroupProposal, Inventory, Job, JobStarted


router = APIRouter(prefix="/api/multiclassifier", tags=["multiclassifier"], route_class=DishkaSyncRoute)


def _sources(items) -> list[ClassifierSource]:
    return [ClassifierSource(name=c.name, path=c.path, role=c.role) for c in items]


@router.get("/defaults", response_model=DefaultsAnswer,
            response_model_exclude_unset=True)
def defaults(multiclassifier: FromDishka[MulticlassifierService]) -> Defaults:
    """Default output folder, shown in the form."""
    return multiclassifier.defaults()


@router.post("/labels", response_model=LabelsAnswer,
            response_model_exclude_unset=True)
def labels(req: LabelsRequest, multiclassifier: FromDishka[MulticlassifierService]) -> Inventory:
    """Animal labels of each classifier on the study photos and the data's date range."""
    return multiclassifier.labels(_sources(req.classifiers), req.date_start, req.date_end)


@router.post("/groups", response_model=GroupsAnswer,
            response_model_exclude_unset=True)
def groups(req: GroupsRequest, multiclassifier: FromDishka[MulticlassifierService]) -> GroupProposal:
    """Proposed groups for the chosen target species, and what the other
    labels meant the last time they were mapped."""
    return multiclassifier.groups(req.species, req.labels)


@router.post("/run", response_model=JobStartedAnswer,
            response_model_exclude_unset=True)
def start(req: RunRequest, multiclassifier: FromDishka[MulticlassifierService]) -> JobStarted:
    options = RunOptions(
        date_start=req.date_start, date_end=req.date_end,
        occasion_days=req.occasion_days, occasion_hours=req.occasion_hours, gap_seconds=req.gap_seconds,
        filter_mode=req.filter_mode, cell_retention=req.retention, event_retention=req.retention,
        tie_break=req.tie_break, use_reference_in_output=req.use_reference_in_output,
        strict_taxonomy=req.strict_taxonomy,
    )
    return multiclassifier.start(options, _sources(req.classifiers), req.groups, req.aliases, req.media_source,
                                 req.output_dir, req.output_name)


@router.get("/jobs/{job_id}", response_model=JobAnswer,
            response_model_exclude_unset=True)
def job(job_id: str, multiclassifier: FromDishka[MulticlassifierService]) -> Job:
    return multiclassifier.job(job_id)
