"""#163: every error of the API is a problem detail (RFC 9457), as in wildintel-uploader and wildintel-zooniverse: ``application/problem+json``
with the kind of error as its ``type``, which a page can tell one from another by, and the words as its ``detail``."""
import doctest
import re
from http import HTTPStatus
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from camtrap_verify.entrypoints.api import problems
from camtrap_verify.shared.errors import AppError, BackupRefused, NoSession, TrapperCertificate
from tests.support import fresh_session

DOCS = Path(__file__).resolve().parents[3] / "docs" / "errors.md"


@pytest.fixture(autouse=True)
def reset_state(monkeypatch, tmp_path):
    fresh_session(monkeypatch, tmp_path)


@pytest.fixture
def client():
    from camtrap_verify.web.main import app
    return TestClient(app, raise_server_exceptions=True)


def only_problem(answer, status: int) -> dict:
    assert answer.status_code == status and answer.headers["content-type"] == "application/problem+json"
    body = answer.json()
    assert body["status"] == status and set(body) >= {"type", "title", "status", "detail", "instance"}
    return body


# ── What a use case refuses ──────────────────────────────────────────────────

def test_an_error_with_no_kind_of_its_own_is_about_blank_titled_as_its_status(client):
    body = only_problem(client.post("/api/preferences", json={"min_score": 5}), 422)           # an AppError of no class of its own (out of range)
    assert body["type"] == "about:blank" and body["title"] == HTTPStatus(422).phrase and "min_score" in body["detail"]
    assert body["instance"] == "/api/preferences"


def test_an_error_of_a_class_with_a_kind_has_it(client):
    for route in ("/api/results", "/api/results/occupancy"):                                   # they need a session and none is open
        body = only_problem(client.get(route), 400)
        assert body["type"] == problems.KINDS[NoSession].type and body["type"].endswith("#no-session"), route
        assert body["title"] == problems.KINDS[NoSession].title and "sesión" in body["detail"]


def test_no_candidates_loaded_is_not_taken_for_no_session_open(client):
    # a session can be open without its manifest: the page must not be told to open one
    body = only_problem(client.post("/api/decisions", json={"rounds": []}), 400)
    assert body["type"] == "about:blank" and body["detail"] == "Workflow not initialized. POST /api/setup first."


def test_a_file_that_is_not_a_backup_is_the_kind_backup_refused(client, tmp_path):
    path = tmp_path / "x.zip"
    path.write_bytes(b"not a zip")
    body = only_problem(client.post("/api/backup/read", json={"zip_path": str(path)}), 400)
    assert body["type"].endswith("#backup-refused") and body["instance"] == "/api/backup/read"


def test_the_kind_of_an_error_is_the_one_of_its_class_and_none_when_it_has_none():
    assert problems.kind_of(TrapperCertificate(502, "x")).slug == "trapper-certificate"
    assert problems.kind_of(BackupRefused(400, "x")).slug == "backup-refused"
    assert problems.kind_of(AppError(400, "x")) is None                                           # nothing is made up for it
    assert problems.kind_of(ValueError("x")) is None and problems.kind_of(None) is None


def test_a_subclass_of_a_class_with_a_kind_takes_its_kind():
    class SessionGone(NoSession):
        pass

    assert problems.kind_of(SessionGone(400, "x")).slug == "no-session"


# ── What FastAPI itself refuses, and what fails ──────────────────────────────

def test_a_request_that_does_not_match_its_schema_says_each_field_that_is_wrong(client):
    body = only_problem(client.post("/api/trapper/login", json={"url": 3}), 422)
    assert body["type"] == problems.INVALID_REQUEST.type and isinstance(body["detail"], str)       # a sentence, no longer a list
    assert [(e["loc"], e["type"]) for e in body["errors"]] == [(["body", "url"], "string_type"), (["body", "username"], "missing"),
                                                               (["body", "password"], "missing")]
    assert body["detail"] == "url: Input should be a valid string; username: Field required; password: Field required"


def test_the_fields_that_are_wrong_never_say_what_was_sent(client):
    answer = client.post("/api/trapper/login", json={"url": "https://t.example", "password": "hunter2"})
    body = only_problem(answer, 422)
    assert "hunter2" not in answer.text and all(set(e) == {"type", "loc", "msg"} for e in body["errors"])
    assert [e["loc"] for e in body["errors"]] == [["body", "username"]]


def test_a_body_with_a_number_json_cannot_hold_is_still_an_invalid_request_and_not_a_500(client):
    answer = client.post("/api/trapper/login", content='{"url": NaN, "username": "u", "password": "p"}', headers={"content-type": "application/json"})
    body = only_problem(answer, 422)
    assert body["type"] == problems.INVALID_REQUEST.type and body["errors"][0]["loc"] == ["body", "url"]


def test_an_answer_that_has_no_body_has_none():
    from fastapi import HTTPException
    app = FastAPI()
    problems.install(app)

    @app.get("/same")
    def same() -> dict:
        raise HTTPException(304)

    answer = TestClient(app).get("/same")
    assert answer.status_code == 304 and answer.content == b""


def test_a_route_that_does_not_exist_is_a_problem_too(client):
    body = only_problem(client.get("/api/nothing-here"), 404)
    assert body["type"] == "about:blank" and body["title"] == "Not Found" and body["instance"] == "/api/nothing-here"


def test_what_fails_unforeseen_is_a_500_that_tells_nothing_of_it_and_is_logged(caplog):
    app = FastAPI()
    problems.install(app)

    @app.get("/boom")
    def boom() -> dict:
        raise RuntimeError("a secret path /home/someone/x")

    with caplog.at_level("ERROR"):
        body = only_problem(TestClient(app, raise_server_exceptions=False).get("/boom"), 500)
    assert body["type"] == problems.SERVER_ERROR.type and "secret" not in str(body)                  # the traceback is for the log
    assert any("a secret path" in r.getMessage() for r in caplog.records)


def test_what_fails_unforeseen_in_the_real_app_is_the_same_problem(monkeypatch):
    from camtrap_verify.modules.preferences.application.use_cases import PreferencesUseCases
    from camtrap_verify.web.main import app
    monkeypatch.setattr(PreferencesUseCases, "get", lambda self: (_ for _ in ()).throw(RuntimeError("a secret path /home/someone/x")))
    answer = TestClient(app, base_url="http://127.0.0.1", raise_server_exceptions=False).get("/api/preferences")
    body = only_problem(answer, 500)
    assert body["type"] == problems.SERVER_ERROR.type and "secret" not in answer.text and body["instance"] == "/api/preferences"


def test_the_headers_of_an_http_exception_are_kept():
    from fastapi import HTTPException
    app = FastAPI()
    problems.install(app)

    @app.get("/need")
    def need() -> dict:
        raise HTTPException(401, "Log in.", headers={"WWW-Authenticate": "Basic"})

    answer = TestClient(app).get("/need")
    assert only_problem(answer, 401)["detail"] == "Log in." and answer.headers["www-authenticate"] == "Basic"


def test_the_title_of_a_status_that_http_has_no_name_for_is_error_and_does_not_fail():
    assert problems.problem(499, detail="Closed.")["title"] == "Error"


def test_an_http_exception_of_a_server_error_with_no_kind_of_its_own_is_the_kind_server_error():
    from fastapi import HTTPException
    app = FastAPI()
    problems.install(app)

    @app.get("/broken")
    def broken() -> dict:
        raise HTTPException(503, "Down.")

    body = only_problem(TestClient(app).get("/broken"), 503)
    assert body["type"] == problems.SERVER_ERROR.type and body["detail"] == "Down."


def test_a_detail_that_is_a_message_with_members_says_them_and_the_fields_that_are_wrong_say_no_value():
    from fastapi import HTTPException
    app = FastAPI()
    problems.install(app)

    @app.get("/fields")
    def fields() -> dict:
        raise HTTPException(422, {"message": "No.", "field": "acronym", "errors": [{"type": "missing", "loc": ("body", "a"), "msg": "Required", "input": "s3cret"}]})

    body = only_problem(TestClient(app).get("/fields"), 422)
    assert body["detail"] == "No." and body["field"] == "acronym"
    assert body["errors"] == [{"type": "missing", "loc": ["body", "a"], "msg": "Required"}]


# ── The access ───────────────────────────────────────────────────────────────

def test_the_refusals_of_the_access_are_problems_of_their_own_kind(client):
    body = only_problem(client.get("/api/health", headers={"host": "evil.example"}), 400)
    assert body["type"] == problems.WRONG_HOST.type and body["instance"] == "/api/health"


# ── What the OpenAPI says ────────────────────────────────────────────────────

def test_the_openapi_says_every_route_can_answer_a_problem_and_in_its_media_type(client):
    schema = client.get("/openapi.json").json()
    assert {"Problem", "FieldProblem"} <= set(schema["components"]["schemas"])
    assert "errors" in schema["components"]["schemas"]["Problem"]["properties"]            # the 422 says its fields, and the schema says so
    assert set(schema["components"]["schemas"]["FieldProblem"]["properties"]) == {"type", "loc", "msg"}
    for path, methods in schema["paths"].items():
        for method, operation in methods.items():
            if not isinstance(operation, dict):                              # a path item may hold more than operations
                continue
            assert {"4XX", "422", "5XX"} <= set(operation["responses"]), f"{method.upper()} {path}"
            for status in ("4XX", "422", "5XX"):
                content = operation["responses"][status]["content"]
                assert list(content) == ["application/problem+json"], f"{method.upper()} {path} {status}"      # the one the API answers
                assert content["application/problem+json"]["schema"]["$ref"].endswith("/Problem")


# ── The kinds and their documentation ────────────────────────────────────────

def test_a_kind_is_one_slug_one_title_and_an_address_in_the_documentation():
    kinds = [*problems.KINDS.values(), *problems.OWN_KINDS]
    assert len({k.slug for k in kinds}) == len(kinds)
    assert all(re.fullmatch(r"[a-z]+(-[a-z]+)*", k.slug) and k.title for k in kinds)
    assert all(k.type == problems.DOCS + k.slug for k in kinds)
    assert problems.DOCS == "https://wildintelproject.github.io/camtrap-verify/latest/errors/#"


def test_the_openapi_is_made_again_when_the_routes_change_and_when_it_was_made_before_install():
    app = FastAPI(responses=problems.RESPONSES)
    before = app.openapi()                                                  # made before install and cached by FastAPI
    problems.install(app)

    @app.get("/a")
    def a() -> dict:
        return {}

    assert "/a" in app.openapi()["paths"]                                   # the routes that came after
    responses = app.openapi()["paths"]["/a"]["get"]["responses"]
    assert list(responses["422"]["content"]) == ["application/problem+json"] and before is not app.openapi()

    @app.get("/b")
    def b() -> dict:
        return {}

    assert {"/a", "/b"} <= set(app.openapi()["paths"])                      # a route added after the first OpenAPI is there too


def test_the_media_type_is_moved_only_where_the_problem_is_said_and_whatever_a_path_holds_is_left():
    import copy
    ref = {"schema": {"$ref": "#/components/schemas/Problem"}}
    schema = {"paths": {"/x": {"parameters": [{"name": "id", "in": "query"}], "summary": "x",
                               "get": {"responses": {"200": {"content": {"application/json": {"schema": {"$ref": "#/components/schemas/Other"}}}},
                                                     "404": {"description": "no content"},
                                                     "422": {"content": {"application/json": ref}},
                                                     "409": {"content": {"application/json": ref, "application/problem+json": {"schema": {"type": "object"}}}}}}}}}
    done = problems._as_problem_media(schema)["paths"]["/x"]["get"]["responses"]
    assert list(done["200"]["content"]) == ["application/json"]             # an answer that is not a problem
    assert "content" not in done["404"] and list(done["422"]["content"]) == ["application/problem+json"]
    assert done["409"]["content"] == {"application/problem+json": {"schema": {"type": "object"}}}      # what the route says of its own is kept
    assert problems._as_problem_media(copy.deepcopy(schema)) == schema      # again: nothing changes
    assert problems._as_problem_media({"paths": {"/y": {"get": {"responses": {"200": {"content": None}}}}}})        # a null content is left alone


def test_every_kind_of_a_module_is_of_a_subclass_of_app_error_that_exists():
    from camtrap_verify.shared import errors
    classes = {value for value in vars(errors).values() if isinstance(value, type) and issubclass(value, AppError) and value is not AppError}
    assert classes == set(problems.KINDS)


def test_every_kind_has_its_entry_in_the_documentation_and_no_entry_is_without_a_kind():
    told = set(re.findall(r"^### `([a-z-]+)`", DOCS.read_text(), re.M))
    assert told == {k.slug for k in [*problems.KINDS.values(), *problems.OWN_KINDS]}


def test_the_examples_of_the_module_are_true():
    assert doctest.testmod(problems).failed == 0
