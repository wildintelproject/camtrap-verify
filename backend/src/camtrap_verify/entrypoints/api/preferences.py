from fastapi import APIRouter
from fastapi.responses import FileResponse

from camtrap_verify.entrypoints.api.injection import injected
from camtrap_verify.modules.preferences.domain.ports import PreferencesService
from camtrap_verify.modules.preferences.infrastructure.api_schemas import (
    ConfigAnswer, NewConfigRequest, PreferencesAnswer, PreferencesRequest, ShowWelcomeRequest,
)
from camtrap_verify.shared.infrastructure import logging_setup

router = APIRouter(prefix="/api/preferences", tags=["preferences"])


@router.get("", response_model=PreferencesAnswer, response_model_exclude_unset=True)
async def get_preferences(preferences: injected(PreferencesService)) -> dict:
    return preferences.get()


@router.post("/show-welcome", response_model=PreferencesAnswer, response_model_exclude_unset=True)
async def set_show_welcome(req: ShowWelcomeRequest, preferences: injected(PreferencesService)) -> dict:
    return preferences.set_show_welcome(req.show_welcome)


@router.post("", response_model=PreferencesAnswer, response_model_exclude_unset=True)
async def update_preferences(req: PreferencesRequest, preferences: injected(PreferencesService)) -> dict:
    changes = req.model_dump(exclude_unset=True, exclude_none=True)
    answer = preferences.update(changes)
    if "log_level" in changes:
        logging_setup.apply_level(logging_setup.effective_level())      # it applies right away, as the page says
    return answer


@router.get("/configs", response_model=list[ConfigAnswer], response_model_exclude_unset=True)
async def get_configs(preferences: injected(PreferencesService)) -> list[dict]:
    """Every config the user can switch to, the one in use flagged."""
    return preferences.configs()


@router.post("/configs", response_model=list[ConfigAnswer], response_model_exclude_unset=True)
async def add_config(req: NewConfigRequest, preferences: injected(PreferencesService)) -> list[dict]:
    """Writes a new config with the default values; it does not become the active one."""
    return preferences.create_config(req.name)


@router.post("/configs/{config_id}/activate", response_model=list[ConfigAnswer], response_model_exclude_unset=True)
async def activate_config(config_id: str, preferences: injected(PreferencesService)) -> list[dict]:
    """Makes it the config the whole app reads and saves; the log level it holds applies at once."""
    answer = preferences.activate_config(config_id)
    logging_setup.apply_level(logging_setup.effective_level())
    return answer


@router.get("/configs/{config_id}/download")
async def download_config(config_id: str, preferences: injected(PreferencesService)) -> FileResponse:
    """The file of the config, as saved."""
    path = preferences.config_file(config_id)
    return FileResponse(path, media_type="application/json", filename=f"camtrap-verify-{config_id}.json")
