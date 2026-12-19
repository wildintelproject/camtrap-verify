"""The contract of the web API: every JSON route says what it answers with a schema of an ``api_schemas``, in the shape of an answer; the
OpenAPI kept for the frontend is held by test_openapi.py."""
import importlib
import inspect
import pkgutil
import typing

from fastapi import APIRouter, FastAPI
from fastapi.testclient import TestClient
from fastapi.exceptions import ResponseValidationError
from fastapi.routing import APIRoute
from pydantic import BaseModel

import camtrap_verify.entrypoints.api as api
from camtrap_verify.shared.answers import Answer, ExactAnswer
from camtrap_verify.web.main import app

def _routes() -> list[APIRoute]:
    found = []
    for module in pkgutil.iter_modules(api.__path__):
        loaded = importlib.import_module(f"{api.__name__}.{module.name}")
        for router in {id(v): v for v in vars(loaded).values() if isinstance(v, APIRouter)}.values():
            found += [route for route in router.routes if isinstance(route, APIRoute)]
    return found


def _not_json(route: APIRoute) -> bool:
    """A file or an image: what it answers is not a JSON document, and it says so by its annotation (a ``Response``), not by its path, so a
    route that shares its path with one of them (``DELETE /api/log``, next to the download of the log) is checked."""
    return route.response_model is None and "Response" in str(inspect.unwrap(route.endpoint).__annotations__.get("return"))


def _said_by_a_schema(kind) -> bool:
    if isinstance(kind, type) and issubclass(kind, BaseModel):
        return kind.__module__.endswith(".api_schemas")
    args = typing.get_args(kind)
    return typing.get_origin(kind) is list and bool(args) and all(_said_by_a_schema(a) for a in args)


def test_every_json_route_says_what_it_answers_with_a_schema():
    routes = _routes()
    assert len(routes) > 40
    undeclared = sorted(f"{method} {r.path}" for r in routes if not _not_json(r) and not _said_by_a_schema(r.response_model)
                        for method in r.methods)
    assert not undeclared, f"Routes that answer without a schema of an api_schemas: {undeclared}"


def _models(kind) -> set:
    found = set()
    for arg in typing.get_args(kind):
        found |= _models(arg)
    if isinstance(kind, type) and issubclass(kind, BaseModel) and kind not in found:
        found.add(kind)
        for field in kind.model_fields.values():
            found |= _models(field.annotation)
    return found


def _json_routes() -> list[APIRoute]:
    return [r for r in _routes() if not _not_json(r)]


def test_every_json_route_answers_with_what_it_leaves_out_left_out():
    """The routes answer with response_model_exclude_unset, so a key an answer leaves out stays out."""
    assert not sorted(f"{method} {r.path}" for r in _json_routes() if not r.response_model_exclude_unset for method in r.methods)


# The modules whose answers the app builds itself (#189): their schemas are exact. The rest read files written by another version, a CSV or
# the answer of another service, which can hold more than the schema says, and stay an ``Answer``. A module joins this tuple when it is looked at.
EXACT_MODULES = ("camtrapdp", "entrypoints", "files", "media", "multiclassifier", "results", "trapper", "updates", "workflow")


def _module_of(model: type) -> str:
    """The module of a schema: the name of its folder in ``modules``, or ``entrypoints`` for the answers of the routes that belong to none."""
    if model.__module__.startswith("camtrap_verify.modules."):
        return model.__module__.split(".")[2]
    return "entrypoints" if model.__module__.startswith("camtrap_verify.entrypoints.") else ""


def test_the_schemas_of_the_answers_are_made_of_answer_and_hold_what_they_do_not_say():
    """An answer holds a key its schema does not say yet as it is (``extra="allow"``), never dropped: every schema is an ``Answer`` and
    none changes that — but those of the exact modules, which refuse it."""
    models = set().union(*(_models(r.response_model) for r in _json_routes()))
    assert models
    assert not sorted(m.__name__ for m in models if not issubclass(m, Answer))
    loose = [m for m in models if _module_of(m) not in EXACT_MODULES]
    assert not sorted(m.__name__ for m in loose if m.model_config.get("extra") != "allow")


def test_the_schemas_of_the_exact_modules_are_exact_and_the_others_are_not():
    """#189: a schema of a module in ``EXACT_MODULES`` is an ``ExactAnswer`` (it refuses a key it does not say), and one that is not in them
    is not, so a module is made exact on purpose and the list says which."""
    models = set().union(*(_models(r.response_model) for r in _json_routes()))
    exact = {m for m in models if _module_of(m) in EXACT_MODULES}
    assert exact
    assert not sorted(m.__name__ for m in exact if not issubclass(m, ExactAnswer) or m.model_config.get("extra") != "forbid")
    assert not sorted(m.__name__ for m in models - exact if issubclass(m, ExactAnswer))
    assert {_module_of(m) for m in exact} == set(EXACT_MODULES)


def test_a_key_that_an_exact_answer_does_not_say_is_refused_and_one_it_leaves_out_stays_out():
    class Told(ExactAnswer):
        said: int
        sometimes: typing.Optional[str] = None

    told_app = FastAPI()

    @told_app.get("/told", response_model=Told, response_model_exclude_unset=True)
    def told() -> dict:
        return {"said": 1}

    @told_app.get("/more", response_model=Told, response_model_exclude_unset=True)
    def more() -> dict:
        return {"said": 1, "unsaid": "refused"}

    @told_app.get("/less", response_model=Told, response_model_exclude_unset=True)
    def less() -> dict:
        return {"sometimes": "x"}

    client = TestClient(told_app)
    assert client.get("/told").json() == {"said": 1}
    for path in ("/more", "/less"):
        try:
            client.get(path)
        except ResponseValidationError:
            continue
        raise AssertionError(f"{path} should have been refused")


def test_a_key_an_answer_holds_that_its_schema_does_not_say_is_passed_on_and_one_it_leaves_out_stays_out():
    class Shown(Answer):
        said: int
        sometimes: typing.Optional[str] = None

    shown_app = FastAPI()

    @shown_app.get("/shown", response_model=Shown, response_model_exclude_unset=True)
    def shown() -> dict:
        return {"said": 1, "unsaid": "kept"}

    assert TestClient(shown_app).get("/shown").json() == {"said": 1, "unsaid": "kept"}


def test_every_route_of_the_app_is_one_of_the_routes_this_file_checks():
    """``_routes()`` finds the routes of the modules of ``entrypoints.api``: a route added to the app anywhere else would escape every test of it."""
    operations = {(method.upper(), path) for path, item in app.openapi()["paths"].items() for method in item}
    found = {(method, r.path_format) for r in _routes() for method in r.methods if method != "HEAD"}
    assert operations == found


def test_the_routes_that_answer_a_file_are_the_ones_known_and_delete_log_is_checked_as_json():
    """What is left out of the JSON checks is what answers a file or an image: if a route joins them it is a decision, not a slip."""
    files = sorted(f"{method} {r.path}" for r in _routes() if _not_json(r) for method in r.methods)
    assert files == ["GET /api/backup", "GET /api/image/{media_id}", "GET /api/log", "GET /api/preferences/configs/{config_id}/download",
                     "GET /api/proxy-image", "GET /api/results/download", "GET /api/session/export"]
    assert "DELETE /api/log" in {f"{method} {r.path}" for r in _json_routes() for method in r.methods}


def test_every_route_is_a_plain_def_and_asks_the_container_through_dishka_only():
    """A route that is ``async`` cannot be injected by the synchronous container, and a helper that reaches into the request for the container
    (``injected``) would be a second way to get a service: the routes are ``def`` with ``FromDishka``, as in the other two apps."""
    import inspect

    routes = _routes()
    assert routes
    assert [r.path for r in routes if inspect.iscoroutinefunction(r.endpoint)] == []
    assert not [f for f in (importlib.import_module(f"{api.__name__}.{m.name}") for m in pkgutil.iter_modules(api.__path__))
                if hasattr(f, "injected")]


def test_what_the_domain_enumerates_is_a_literal_of_the_schema_so_the_frontend_can_check_it():
    """#181: `phase`, `status`, `mode`, the decisions and the state of a job are `Literal` in the schemas: the OpenAPI says them as an
    `enum` and `api.contract.ts` compares them with the unions of `types.ts`."""
    schemas = TestClient(app).get("/openapi.json").json()["components"]["schemas"]
    enums = {
        ("SpeciesStats", "phase"): ["rounds", "pending", "complete"],
        ("SavedProgress", "mode"): ["rounds", "pending"],
        ("CrossSpecies", "status"): ["none", "cross", "confirmed"],
        ("JobAnswer", "status"): ["running", "done", "error"],
    }
    for (schema, key), values in enums.items():
        assert schemas[schema]["properties"][key]["enum"] == values, (schema, key)
    assert schemas["SavedProgress"]["properties"]["decisions"]["additionalProperties"]["enum"] == ["confirmed", "rejected", "unsure"]
    status = schemas["GalleryEvent"]["properties"]["status"]["anyOf"]
    assert {"enum": ["confirmed", "not_confirmed", "pending"], "type": "string"} in status
