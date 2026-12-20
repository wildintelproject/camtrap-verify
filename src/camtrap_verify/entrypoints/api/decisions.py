from fastapi import APIRouter, Depends
from dishka.integrations.fastapi import DishkaSyncRoute, FromDishka

from camtrap_verify.entrypoints.api.deps import require_candidates
from camtrap_verify.modules.review.domain.ports import ReviewService
from camtrap_verify.modules.review.infrastructure.api_schemas import (
    BurstRejectedAnswer,
    RejectRequest,
    RejectedAnswer,
    RoundDecisionsAnswer,
    TaxaAnswer,
    UnrejectRequest,
    UnrejectedAnswer,
)
from camtrap_verify.modules.workflow.domain.ports import RoundDecisions, WorkflowService
from camtrap_verify.modules.workflow.infrastructure.api_schemas import DecisionsRequest, RoundSavedAnswer
from camtrap_verify.modules.review.domain.shapes import RoundVerdicts, Taxa
from camtrap_verify.modules.workflow.domain.shapes import RoundSaved


router = APIRouter(prefix="/api", tags=["decisions"], route_class=DishkaSyncRoute)


@router.get("/decisions", response_model=RoundDecisionsAnswer,
            response_model_exclude_unset=True)
def get_decisions(species: str, iteration: int, review: FromDishka[ReviewService]) -> RoundVerdicts:
    """Return confirmed and unsure observationID values for a species and round."""
    return review.decisions(species, iteration)


@router.post("/decisions", dependencies=[Depends(require_candidates)], response_model=RoundSavedAnswer,
            response_model_exclude_unset=True)
def post_decisions(req: DecisionsRequest, workflow: FromDishka[WorkflowService]) -> RoundSaved:
    """Save confirmed observations for one round and regenerate all output files."""
    return workflow.save_round(RoundDecisions(
        species=req.species, iteration=req.iteration, confirmed=req.confirmed, unsure=req.unsure,
        corrections=req.corrections, decision_times=req.decision_times,
    ))


@router.get("/taxa", response_model=TaxaAnswer,
            response_model_exclude_unset=True)
def get_taxa(review: FromDishka[ReviewService]) -> Taxa:
    """Taxa found in the dataset's observations, for the "actual species" suggestions."""
    return review.taxa()


@router.get("/rejected", response_model=RejectedAnswer,
            response_model_exclude_unset=True)
def get_rejected(review: FromDishka[ReviewService]) -> dict:
    """Return the set of manually rejected mediaID values."""
    return {"rejected": review.rejected()}


@router.post("/reject", dependencies=[Depends(require_candidates)], response_model=BurstRejectedAnswer,
            response_model_exclude_unset=True)
def reject_burst(req: RejectRequest, review: FromDishka[ReviewService]) -> dict:
    """Mark all frames in the same burst as the given mediaID as rejected."""
    return {"success": True, "removed": review.reject_burst(req.mediaId)}


@router.post("/unreject", response_model=UnrejectedAnswer,
            response_model_exclude_unset=True)
def unreject(req: UnrejectRequest, review: FromDishka[ReviewService]) -> dict:
    """Remove mediaID values from the rejected set."""
    review.unreject(req.media)
    return {"success": True}
