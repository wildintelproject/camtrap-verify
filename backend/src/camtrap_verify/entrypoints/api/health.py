from fastapi import APIRouter

from camtrap_verify.entrypoints.api.injection import injected
from camtrap_verify.modules.updates.domain.ports import UpdatesService


router = APIRouter(tags=["health"])


@router.get("/api/health")
def health() -> dict:
    return {"status": "ok"}


@router.get("/api/version")
async def version_check(updates: injected(UpdatesService)) -> dict:
    return await updates.version()
