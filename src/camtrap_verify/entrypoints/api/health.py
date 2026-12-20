from dishka.integrations.fastapi import DishkaSyncRoute, FromDishka
from fastapi import APIRouter

from camtrap_verify.modules.updates.domain.ports import UpdatesService
from camtrap_verify.entrypoints.api.api_schemas import HealthAnswer
from camtrap_verify.modules.updates.infrastructure.api_schemas import VersionAnswer
from camtrap_verify.modules.updates.domain.shapes import Version


router = APIRouter(tags=["health"], route_class=DishkaSyncRoute)


@router.get("/api/health", response_model=HealthAnswer,
            response_model_exclude_unset=True)
def health() -> dict:
    return {"status": "ok"}


@router.get("/api/version", response_model=VersionAnswer,
            response_model_exclude_unset=True)
def version_check(updates: FromDishka[UpdatesService]) -> Version:
    return updates.version()
