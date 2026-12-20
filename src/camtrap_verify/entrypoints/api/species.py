import logging

from fastapi import APIRouter, Depends
from dishka.integrations.fastapi import DishkaSyncRoute, FromDishka

from camtrap_verify.modules.review.domain.shapes import GalleryEvent as GalleryEventShape
from camtrap_verify.entrypoints.api.deps import require_candidates
from camtrap_verify.modules.review.domain.ports import ReviewService
from camtrap_verify.modules.review.infrastructure.api_schemas import (
    GalleryEvent,
    ProgressAnswer,
    ProgressRequest,
    ProgressSavedAnswer,
    SpeciesStats,
)
from camtrap_verify.modules.workflow.domain.ports import WorkflowService
from camtrap_verify.modules.workflow.infrastructure.api_schemas import (
    DecisionsReplacedAnswer,
    PendingDecisionsRequest,
    PendingSettledAnswer,
    ReopenedAnswer,
    ReviewDecisionsRequest,
)
from camtrap_verify.modules.review.domain.shapes import SpeciesProgress
from camtrap_verify.modules.workflow.domain.shapes import PendingSettled, Reopened


router = APIRouter(
    prefix="/api/species",
    tags=["species"],
    dependencies=[Depends(require_candidates)],
    route_class=DishkaSyncRoute,
)
logger = logging.getLogger(__name__)


@router.get("", response_model=list[SpeciesStats],
            response_model_exclude_unset=True)
def list_species(review: FromDishka[ReviewService]) -> list[SpeciesProgress]:
    """Return per-species progress statistics and thumbnail URLs."""
    return review.species_list()


@router.get("/{species_safe}/events", response_model=list[GalleryEvent],
            response_model_exclude_unset=True)
def get_species_events(species_safe: str, iteration: int = 1, *, review: FromDishka[ReviewService]) -> list[GalleryEventShape]:
    """Return pending gallery events for a species in a given round."""
    return review.events(species_safe, iteration)


@router.get("/{species_safe}/review", response_model=list[GalleryEvent],
            response_model_exclude_unset=True)
def get_species_review(species_safe: str, review: FromDishka[ReviewService]) -> list[GalleryEventShape]:
    """Return all cells for a completed species with their confirmation status."""
    return review.review_events(species_safe)


@router.get("/{species_safe}/pending", response_model=list[GalleryEvent],
            response_model_exclude_unset=True)
def get_species_pending(species_safe: str, review: FromDishka[ReviewService]) -> list[GalleryEventShape]:
    """The cells of a species that are pending expert review (events marked unsure, no verdict yet)."""
    return review.pending_events(species_safe)


@router.post("/{species_safe}/pending", response_model=PendingSettledAnswer,
            response_model_exclude_unset=True)
def settle_species_pending(species_safe: str, req: PendingDecisionsRequest, workflow: FromDishka[WorkflowService]) -> PendingSettled:
    """Record an expert's verdict on pending cells (confirm / not detected); the rest stay pending."""
    logger.info("Settling pending cells for %s: %d confirmed, %d rejected",
                species_safe, len(req.confirmed), len(req.rejected_keys))
    return workflow.settle_pending(species_safe, req.confirmed, req.rejected_keys)


@router.put("/{species_safe}/decisions", response_model=DecisionsReplacedAnswer,
            response_model_exclude_unset=True)
def update_species_decisions(species_safe: str, req: ReviewDecisionsRequest, workflow: FromDishka[WorkflowService]) -> dict:
    """Replace all decisions for a species with a corrected set, then regenerate outputs."""
    logger.info(
        "Updating decisions for %s: %d confirmed keys", species_safe, len(req.confirmed_keys)
    )
    confirmed = workflow.replace_species_decisions(species_safe, req.confirmed_keys)
    return {"success": True, "confirmed": confirmed}


@router.get("/{species_safe}/progress", response_model=ProgressAnswer,
            response_model_exclude_unset=True)
def get_progress(species_safe: str, mode: str | None = None, iteration: int | None = None, *, review: FromDishka[ReviewService]) -> dict:
    """Saved progress of an unfinished round or of the pending view (``{"progress": null}`` when none)."""
    return {"progress": review.progress(species_safe, mode, iteration)}


@router.put("/{species_safe}/progress", response_model=ProgressSavedAnswer,
            response_model_exclude_unset=True)
def save_progress(species_safe: str, req: ProgressRequest, review: FromDishka[ReviewService]) -> dict:
    """Save the decisions made so far in a round, or in the pending-review view; changes no result."""
    saved_at = review.save_progress(
        species_safe, req.mode, req.iteration, req.decisions, req.chosen_rep, req.corrections, req.decision_times,
    )
    return {"success": True, "saved_at": saved_at, "n": len(req.decisions)}


@router.post("/{species_safe}/reopen", response_model=ReopenedAnswer,
            response_model_exclude_unset=True)
def reopen_round(species_safe: str, workflow: FromDishka[WorkflowService]) -> Reopened:
    """Re-open the last finished round of a species to correct it."""
    return workflow.reopen_last_round(species_safe)
