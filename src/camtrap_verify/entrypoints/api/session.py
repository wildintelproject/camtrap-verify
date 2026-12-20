import logging

from fastapi import APIRouter
from fastapi.responses import Response
from dishka.integrations.fastapi import DishkaSyncRoute, FromDishka

from camtrap_verify.modules.sessions.domain.shapes import RecentSession as RecentSessionShape
from camtrap_verify.modules.sessions.domain.ports import SessionLibraryService, SessionService
from camtrap_verify.modules.sessions.infrastructure.api_schemas import (
    ClassifiedByRequest,
    ImportSessionRequest,
    LoadSessionRequest,
    RecentSession,
    RelinkRequest,
    RenameSessionRequest,
    SessionNameAnswer,
    StateAnswer,
)
from camtrap_verify.modules.workflow.domain.ports import SetupParams, WorkflowService
from camtrap_verify.modules.workflow.infrastructure.api_schemas import (
    ClassifiedByAnswer,
    OpenedSessionAnswer,
    RelinkedAnswer,
    SetupAnswer,
    SetupRequest,
)
from camtrap_verify.modules.sessions.domain.shapes import AppState, SessionName
from camtrap_verify.modules.workflow.domain.shapes import OpenedSession, Relinked, SetUp


router = APIRouter(prefix="/api", tags=["session"], route_class=DishkaSyncRoute)
logger = logging.getLogger(__name__)


@router.get("/state", response_model=StateAnswer,
            response_model_exclude_unset=True)
def get_state(sessions: FromDishka[SessionService]) -> AppState:
    """Return the current session state."""
    return sessions.state_summary()


@router.put("/session/name", response_model=SessionNameAnswer,
            response_model_exclude_unset=True)
def rename_session(req: RenameSessionRequest, sessions: FromDishka[SessionLibraryService]) -> SessionName:
    """Name (or rename) a session; an empty name clears it."""
    return sessions.rename(req.session_dir, req.name)


@router.put("/session/classified-by", response_model=ClassifiedByAnswer,
            response_model_exclude_unset=True)
def set_classified_by(req: ClassifiedByRequest, workflow: FromDishka[WorkflowService]) -> dict:
    """Change the classifiedBy value of the active session; the verified CamtrapDP is rebuilt."""
    return {"classified_by": workflow.set_classified_by(req.classified_by)}


@router.get("/session/recent", response_model=list[RecentSession],
            response_model_exclude_unset=True)
def recent_sessions(sessions: FromDishka[SessionLibraryService]) -> list[RecentSessionShape]:
    """List recently opened sessions still present on disk, most recent first."""
    return sessions.recent()


@router.post("/session/load", response_model=OpenedSessionAnswer,
            response_model_exclude_unset=True)
def load_session(req: LoadSessionRequest, workflow: FromDishka[WorkflowService]) -> OpenedSession:
    """Load an existing session directory into memory."""
    return workflow.load_session(req.session_dir)


@router.get("/session/export")
def export_session(sessions: FromDishka[SessionLibraryService]) -> Response:
    """Download the active session as a ZIP (review state only, no photos)."""
    name, content = sessions.export_zip()
    return Response(
        content,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


@router.post("/session/import", response_model=OpenedSessionAnswer,
            response_model_exclude_unset=True)
def import_session(req: ImportSessionRequest, workflow: FromDishka[WorkflowService]) -> OpenedSession:
    """Import a session ZIP exported on another computer and open it."""
    return workflow.import_session(req.zip_path)


@router.post("/session/relink", response_model=RelinkedAnswer,
            response_model_exclude_unset=True)
def relink_session(req: RelinkRequest, workflow: FromDishka[WorkflowService]) -> Relinked:
    """Point the active session at its data/image folders on this computer."""
    return workflow.relink_session(req.camtrap_dir, req.image_base_dir, req.flat_search)


@router.post("/setup", response_model=SetupAnswer,
            response_model_exclude_unset=True)
def setup(req: SetupRequest, workflow: FromDishka[WorkflowService]) -> SetUp:
    """Create a new verification session."""
    logger.info("Setup requested: camtrap_dir=%s", req.camtrap_dir)
    return workflow.setup(SetupParams(**req.model_dump()))
