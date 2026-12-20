from fastapi import APIRouter
from fastapi.responses import Response
from dishka.integrations.fastapi import DishkaSyncRoute, FromDishka

from camtrap_verify.modules.backup.domain.ports import BackupService
from camtrap_verify.modules.backup.infrastructure.api_schemas import (
    BackupContentsAnswer, BackupFileRequest, BackupPlanAnswer, RestorationAnswer, RestoreBackupRequest,
)
from camtrap_verify.modules.backup.domain.shapes import BackupContents, BackupPlan, Restoration

router = APIRouter(prefix="/api/backup", tags=["backup"], route_class=DishkaSyncRoute)


@router.get("")
def make_backup(backup: FromDishka[BackupService], sessions: bool = False) -> Response:
    """Download a backup: the settings and, with ``sessions``, the review state of the recent sessions."""
    name, content = backup.make(sessions)
    return Response(content, media_type="application/zip", headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.get("/plan", response_model=BackupPlanAnswer, response_model_exclude_unset=True)
def plan_backup(backup: FromDishka[BackupService], sessions: bool = False) -> BackupPlan:
    """What a backup made now would hold of the sessions and what it would leave out, and why. Nothing is written."""
    return backup.plan(sessions)


@router.post("/read", response_model=BackupContentsAnswer, response_model_exclude_unset=True)
def read_backup(req: BackupFileRequest, backup: FromDishka[BackupService]) -> BackupContents:
    """What a backup file holds and how much of it is already here. Nothing is written."""
    return backup.read(req.zip_path)


@router.post("/restore", response_model=RestorationAnswer, response_model_exclude_unset=True)
def restore_backup(req: RestoreBackupRequest, backup: FromDishka[BackupService]) -> Restoration:
    """Put a backup back: what is missing is added, what is here is replaced only when asked."""
    return backup.restore(req.zip_path, req.replace)
