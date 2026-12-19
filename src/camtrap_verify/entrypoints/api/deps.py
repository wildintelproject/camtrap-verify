"""Shared FastAPI dependencies."""
from dishka.integrations.fastapi import FromDishka, inject_sync

from camtrap_verify.modules.sessions.domain.ports import SessionService
from camtrap_verify.shared.errors import AppError


@inject_sync
def require_candidates(sessions: FromDishka[SessionService]) -> None:
    """FastAPI dependency — raises 400 if no active session with candidates loaded."""
    if sessions.candidates() is None:
        raise AppError(400, "Workflow not initialized. POST /api/setup first.")
