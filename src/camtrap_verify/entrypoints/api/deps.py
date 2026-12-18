"""Shared FastAPI dependencies."""
from fastapi import Request

from camtrap_verify.modules.sessions.domain.ports import SessionService
from camtrap_verify.shared.errors import NO_SESSION, AppError


def require_candidates(request: Request) -> None:
    """FastAPI dependency — raises 400 if no active session with candidates loaded."""
    if request.state.dishka_container.get(SessionService).candidates() is None:
        raise AppError(400, "Workflow not initialized. POST /api/setup first.", NO_SESSION)
