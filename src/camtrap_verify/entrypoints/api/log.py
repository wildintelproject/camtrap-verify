from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from camtrap_verify.entrypoints.api.api_schemas import ClearedLogAnswer, LogInfoAnswer
from camtrap_verify.shared.infrastructure import logging_setup

router = APIRouter(prefix="/api/log", tags=["log"])


@router.get("/info", response_model=LogInfoAnswer, response_model_exclude_unset=True)
def log_info() -> dict:
    path = logging_setup.log_file()
    return {"file": str(path), "exists": path.is_file(), "level_override": logging_setup.env_override()}


@router.get("")
def download_log() -> FileResponse:
    """The current log file, to attach to a bug report."""
    path = logging_setup.log_file()
    if not path.is_file():
        raise HTTPException(404, "There is no log file yet.")
    return FileResponse(path, media_type="text/plain", filename=path.name)


@router.delete("", response_model=ClearedLogAnswer, response_model_exclude_unset=True)
def clear_log() -> dict:
    """Deletes the log file and its rotated copies; the logging goes on, into a new one."""
    return {"deleted": logging_setup.clear_log()}
