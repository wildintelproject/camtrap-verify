"""The contract of the web API: every JSON route says what it answers with a schema of an ``api_schemas``, and the
OpenAPI kept for the frontend is the one of the routes."""
import importlib
import pkgutil
import typing

from fastapi import APIRouter
from fastapi.routing import APIRoute
from pydantic import BaseModel

import camtrap_verify.entrypoints.api as api
from camtrap_verify.web import openapi

# files, not JSON
FILES = {"/api/image/{media_id}", "/api/proxy-image", "/api/results/download", "/api/session/export", "/api/log", "/api/backup",
         "/api/preferences/configs/{config_id}/download"}


def _routes() -> list[APIRoute]:
    found = []
    for module in pkgutil.iter_modules(api.__path__):
        loaded = importlib.import_module(f"{api.__name__}.{module.name}")
        for router in {id(v): v for v in vars(loaded).values() if isinstance(v, APIRouter)}.values():
            found += [route for route in router.routes if isinstance(route, APIRoute)]
    return found


def _said_by_a_schema(kind) -> bool:
    if isinstance(kind, type) and issubclass(kind, BaseModel):
        return kind.__module__.endswith(".api_schemas")
    args = typing.get_args(kind)
    return typing.get_origin(kind) is list and bool(args) and all(_said_by_a_schema(a) for a in args)


def test_every_json_route_says_what_it_answers_with_a_schema():
    routes = _routes()
    assert len(routes) > 40
    undeclared = sorted(r.path for r in routes if r.path not in FILES and not _said_by_a_schema(r.response_model))
    assert not undeclared, f"Routes that answer without a schema of an api_schemas: {undeclared}"


def test_the_openapi_of_the_frontend_is_the_one_of_the_routes():
    assert openapi.FILE.read_text(encoding="utf-8") == openapi.schema_text(), (
        "frontend/openapi.json is out of date: run `uv run python -m camtrap_verify.web.openapi` from backend/src, "
        "then `npm run api:types` in frontend/")
