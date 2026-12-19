from dishka.integrations.fastapi import DishkaSyncRoute, FromDishka
from fastapi import APIRouter
from fastapi.responses import FileResponse

from camtrap_verify.modules.preferences.domain.ports import PreferencesService
from camtrap_verify.modules.preferences.infrastructure.api_schemas import (
    ConfigAnswer, NewConfigRequest, PreferencesAnswer, PreferencesRequest, ShowWelcomeRequest,
)
from camtrap_verify.shared.infrastructure import logging_setup

router = APIRouter(prefix="/api/preferences", tags=["preferences"], route_class=DishkaSyncRoute)


@router.get("", response_model=PreferencesAnswer, response_model_exclude_unset=True)
def get_preferences(preferences: FromDishka[PreferencesService]) -> dict:
    return preferences.get()


@router.post("/show-welcome", response_model=PreferencesAnswer, response_model_exclude_unset=True)
def set_show_welcome(req: ShowWelcomeRequest, preferences: FromDishka[PreferencesService]) -> dict:
    return preferences.set_show_welcome(req.show_welcome)


@router.post("", response_model=PreferencesAnswer, response_model_exclude_unset=True)
def update_preferences(req: PreferencesRequest, preferences: FromDishka[PreferencesService]) -> dict:
    changes = req.model_dump(exclude_unset=True, exclude_none=True)
    answer = preferences.update(changes)
    if "log_level" in changes:
        logging_setup.apply_level(logging_setup.effective_level())      # it applies right away, as the page says
    return answer


@router.get("/configs", response_model=list[ConfigAnswer], response_model_exclude_unset=True)
def get_configs(preferences: FromDishka[PreferencesService]) -> list[dict]:
    """Every config the user can switch to, the one in use flagged."""
    return preferences.configs()


@router.post("/configs", response_model=list[ConfigAnswer], response_model_exclude_unset=True)
def add_config(req: NewConfigRequest, preferences: FromDishka[PreferencesService]) -> list[dict]:
    """Writes a new config with the default values; it does not become the active one."""
    return preferences.create_config(req.name)


@router.post("/configs/{config_id}/activate", response_model=list[ConfigAnswer], response_model_exclude_unset=True)
def activate_config(config_id: str, preferences: FromDishka[PreferencesService]) -> list[dict]:
    """Makes it the config the whole app reads and saves; the log level it holds applies at once."""
    answer = preferences.activate_config(config_id)
    logging_setup.apply_level(logging_setup.effective_level())
    return answer


@router.get("/configs/{config_id}/download")
def download_config(config_id: str, preferences: FromDishka[PreferencesService]) -> FileResponse:
    """The file of the config, as saved."""
    path = preferences.config_file(config_id)
    return FileResponse(path, media_type="application/json", filename=f"camtrap-verify-{config_id}.json")
