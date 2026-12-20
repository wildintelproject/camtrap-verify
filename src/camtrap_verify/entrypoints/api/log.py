from dishka.integrations.fastapi import DishkaSyncRoute, FromDishka
from fastapi import APIRouter
from fastapi.responses import FileResponse

from camtrap_verify.entrypoints.api.api_schemas import ClearedLogAnswer, LogInfoAnswer
from camtrap_verify.modules.preferences.domain.ports import PreferencesService
from camtrap_verify.modules.preferences.domain.shapes import LogInfo

router = APIRouter(prefix="/api/log", tags=["log"], route_class=DishkaSyncRoute)


@router.get("/info", response_model=LogInfoAnswer, response_model_exclude_unset=True)
def log_info(preferences: FromDishka[PreferencesService]) -> LogInfo:
    return preferences.log_info()


@router.get("")
def download_log(preferences: FromDishka[PreferencesService]) -> FileResponse:
    """The current log file, to attach to a bug report."""
    path = preferences.log_file()
    return FileResponse(path, media_type="text/plain", filename=path.name)


@router.delete("", response_model=ClearedLogAnswer, response_model_exclude_unset=True)
def clear_log(preferences: FromDishka[PreferencesService]) -> dict:
    """Deletes the log file and its rotated copies; the logging goes on, into a new one."""
    return {"deleted": preferences.clear_log()}
