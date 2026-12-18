"""FastAPI router — Trapper integration."""
from fastapi import APIRouter

from camtrap_verify.entrypoints.api.injection import injected
from camtrap_verify.modules.trapper.domain.ports import TrapperService
from camtrap_verify.modules.trapper.infrastructure.api_schemas import (
    GenerationStartedAnswer,
    GenerationStatusAnswer,
    TrapperGenerateRequest,
    TrapperLoginAnswer,
    TrapperLoginRequest,
    TrapperProjectsAnswer,
)


router = APIRouter(prefix="/api/trapper", tags=["trapper"])


@router.post("/login", response_model=TrapperLoginAnswer,
            response_model_exclude_unset=True)
async def login(req: TrapperLoginRequest, trapper: injected(TrapperService)) -> dict:
    """Verify credentials against a Trapper instance and open a session."""
    return await trapper.login(req.url, req.username, req.password, req.verify_ssl)


@router.get("/research-projects", response_model=TrapperProjectsAnswer,
            response_model_exclude_unset=True)
async def research_projects(trapper: injected(TrapperService)) -> dict:
    """List research projects accessible to the logged-in user."""
    return {"results": await trapper.research_projects()}


@router.get("/classification-projects/{research_project_pk}", response_model=TrapperProjectsAnswer,
            response_model_exclude_unset=True)
async def classification_projects(research_project_pk: int, trapper: injected(TrapperService)) -> dict:
    """List classification projects for a given research project."""
    return {"results": await trapper.classification_projects(research_project_pk)}


@router.post("/generate", response_model=GenerationStartedAnswer,
            response_model_exclude_unset=True)
async def generate(req: TrapperGenerateRequest, trapper: injected(TrapperService)) -> dict:
    """
    Start asynchronous CamtrapDP package generation.
    Returns a task_id; poll GET /api/trapper/generate/{task_id} for status.
    """
    task_id = await trapper.generate(req.classification_project_pk, req.output_dir, req.clear_cache)
    return {"task_id": task_id}


@router.get("/generate/{task_id}", response_model=GenerationStatusAnswer,
            response_model_exclude_unset=True)
async def generation_status(task_id: str, trapper: injected(TrapperService)) -> dict:
    """Poll the status of a CamtrapDP generation task."""
    return trapper.task(task_id)
