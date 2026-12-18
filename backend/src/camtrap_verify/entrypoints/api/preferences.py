from fastapi import APIRouter

from camtrap_verify.entrypoints.api.injection import injected
from camtrap_verify.modules.preferences.domain.ports import PreferencesService
from camtrap_verify.modules.preferences.infrastructure.api_schemas import (
    PreferencesAnswer, PreferencesRequest, ShowWelcomeRequest,
)

router = APIRouter(prefix="/api/preferences", tags=["preferences"])


@router.get("", response_model=PreferencesAnswer, response_model_exclude_unset=True)
async def get_preferences(preferences: injected(PreferencesService)) -> dict:
    return preferences.get()


@router.post("/show-welcome", response_model=PreferencesAnswer, response_model_exclude_unset=True)
async def set_show_welcome(req: ShowWelcomeRequest, preferences: injected(PreferencesService)) -> dict:
    return preferences.set_show_welcome(req.show_welcome)


@router.post("", response_model=PreferencesAnswer, response_model_exclude_unset=True)
async def update_preferences(req: PreferencesRequest, preferences: injected(PreferencesService)) -> dict:
    return preferences.update(req.model_dump(exclude_unset=True, exclude_none=True))
