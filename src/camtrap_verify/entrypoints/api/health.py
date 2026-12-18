from fastapi import APIRouter

from camtrap_verify.entrypoints.api.injection import injected
from camtrap_verify.modules.updates.domain.ports import UpdatesService
from camtrap_verify.entrypoints.api.api_schemas import HealthAnswer
from camtrap_verify.modules.updates.infrastructure.api_schemas import VersionAnswer


router = APIRouter(tags=["health"])


@router.get("/api/health", response_model=HealthAnswer,
            response_model_exclude_unset=True)
def health() -> dict:
    return {"status": "ok"}


@router.get("/api/version", response_model=VersionAnswer,
            response_model_exclude_unset=True)
async def version_check(updates: injected(UpdatesService)) -> dict:
    return await updates.version()
