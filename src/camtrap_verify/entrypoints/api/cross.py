"""Confirming another target species from a photo of the species being reviewed."""
from fastapi import APIRouter, Depends
from dishka.integrations.fastapi import DishkaSyncRoute, FromDishka

from camtrap_verify.entrypoints.api.deps import require_candidates
from camtrap_verify.modules.workflow.domain.ports import WorkflowService
from camtrap_verify.modules.workflow.infrastructure.api_schemas import (
    CrossAddedAnswer,
    CrossRemovedAnswer,
    CrossRequest,
    CrossStatusAnswer,
)
from camtrap_verify.modules.workflow.domain.shapes import CrossAdded, CrossRemoved


router = APIRouter(prefix="/api/cross", tags=["cross"], dependencies=[Depends(require_candidates)],
                   route_class=DishkaSyncRoute)


@router.get("", response_model=CrossStatusAnswer,
            response_model_exclude_unset=True)
def get_cross(site_id: str, occasion: int, workflow: FromDishka[WorkflowService]) -> dict:
    """State of every target species at one site and sampling occasion."""
    return {"species": workflow.cross_status(site_id, occasion)}


@router.post("", response_model=CrossAddedAnswer,
            response_model_exclude_unset=True)
def post_cross(req: CrossRequest, workflow: FromDishka[WorkflowService]) -> CrossAdded:
    """The photo confirms ``species`` at this site and occasion."""
    return workflow.add_cross(
        req.species, req.site_id, req.occasion, req.media_id, req.observation_id, req.source_species,
    )


@router.delete("", response_model=CrossRemovedAnswer,
            response_model_exclude_unset=True)
def delete_cross(species: str, site_id: str, occasion: int, workflow: FromDishka[WorkflowService]) -> CrossRemoved:
    """Undo a confirmation made from another species' photo."""
    return workflow.remove_cross(species, site_id, occasion)
