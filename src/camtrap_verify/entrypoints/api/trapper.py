"""FastAPI router — Trapper integration."""
from dishka.integrations.fastapi import DishkaSyncRoute, FromDishka
from fastapi import APIRouter

from camtrap_verify.modules.trapper.domain.ports import TrapperService
from camtrap_verify.modules.trapper.infrastructure.api_schemas import (
    GenerationStartedAnswer,
    GenerationStatusAnswer,
    TrapperGenerateRequest,
    TrapperLoginAnswer,
    TrapperLoginRequest,
    TrapperProjectsAnswer,
)
from camtrap_verify.modules.trapper.domain.shapes import GenerationStatus, Login


router = APIRouter(prefix="/api/trapper", tags=["trapper"], route_class=DishkaSyncRoute)


@router.post("/login", response_model=TrapperLoginAnswer,
            response_model_exclude_unset=True)
def login(req: TrapperLoginRequest, trapper: FromDishka[TrapperService]) -> Login:
    """Verify credentials against a Trapper instance and open a session."""
    return trapper.login(req.url, req.username, req.password, req.verify_ssl)


@router.get("/research-projects", response_model=TrapperProjectsAnswer,
            response_model_exclude_unset=True)
def research_projects(trapper: FromDishka[TrapperService]) -> dict:
    """List research projects accessible to the logged-in user."""
    return {"results": trapper.research_projects()}


@router.get("/classification-projects/{research_project_pk}", response_model=TrapperProjectsAnswer,
            response_model_exclude_unset=True)
def classification_projects(research_project_pk: int, trapper: FromDishka[TrapperService]) -> dict:
    """List classification projects for a given research project."""
    return {"results": trapper.classification_projects(research_project_pk)}


@router.post("/generate", response_model=GenerationStartedAnswer,
            response_model_exclude_unset=True)
def generate(req: TrapperGenerateRequest, trapper: FromDishka[TrapperService]) -> dict:
    """
    Start asynchronous CamtrapDP package generation.
    Returns a task_id; poll GET /api/trapper/generate/{task_id} for status.
    """
    task_id = trapper.generate(req.classification_project_pk, req.output_dir, req.clear_cache)
    return {"task_id": task_id}


@router.get("/generate/{task_id}", response_model=GenerationStatusAnswer,
            response_model_exclude_unset=True)
def generation_status(task_id: str, trapper: FromDishka[TrapperService]) -> GenerationStatus:
    """Poll the status of a CamtrapDP generation task."""
    return trapper.task(task_id)
