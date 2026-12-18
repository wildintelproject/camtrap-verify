"""
CamTrap Verify — FastAPI backend entry point.

Creates the app, registers middleware and routers, mounts static files.
"""
import sys
from contextlib import asynccontextmanager
from pathlib import Path

from dishka import Container
from dishka.integrations.fastapi import setup_dishka
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from camtrap_verify.entrypoints.api import (
    backup, convert, cross, decisions, fs, health, log, media, multiclassifier, preferences, results, session, species, trapper,
)
from camtrap_verify.entrypoints.wiring.container import app_container
from camtrap_verify.entrypoints.wiring.preferences import configure_logging
from camtrap_verify.modules.sessions.domain.ports import SessionService
from camtrap_verify.shared.errors import AppError
from camtrap_verify.shared.infrastructure.settings import settings
from camtrap_verify.web.access import LocalAccess

_ROOT_DIR = Path(__file__).resolve().parents[3]


def _static_dir() -> Path | None:
    if getattr(sys, "frozen", False):
        return Path(sys._MEIPASS) / "static"  # type: ignore[attr-defined]
    # In development the Vite server serves the frontend; the API serves it only in the packaged app.
    return None


async def _app_error(_request: Request, exc: AppError) -> JSONResponse:
    body = {"detail": exc.detail, **({"code": exc.code} if exc.code else {})}
    return JSONResponse(body, status_code=exc.status_code)


def create_app(container: Container) -> FastAPI:
    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        container.get(SessionService).reload()     # the last session, as it was left
        yield

    app = FastAPI(title="Camera Trap Verification API", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    # Added last, so it runs first: only this computer's names and, when the app was started with a token, only who has its
    # cookie (#156). The CORS middleware is added before it, so a refusal carries no CORS headers.
    app.add_exception_handler(AppError, _app_error)
    app.add_middleware(LocalAccess, allowed_hosts=settings.allowed_hosts)
    for module in (health, fs, session, species, decisions, media, results, trapper, convert, multiclassifier, cross, preferences, log, backup):
        app.include_router(module.router)
    setup_dishka(container, app)

    docs_dir = _ROOT_DIR / "site"
    if docs_dir.exists():
        app.mount("/docs", StaticFiles(directory=str(docs_dir), html=True), name="docs")
    static_dir = _static_dir()
    if static_dir is not None:
        app.mount("/", StaticFiles(directory=str(static_dir), html=True), name="static")
    return app


configure_logging()
app = create_app(app_container())
