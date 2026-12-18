"""#156: the local API answers only this computer's names — a page of another site made to resolve to 127.0.0.1 gets a 400 — and, when the app
was started with a token, only the browser it opened: the first load at /?token=… gets the cookie, and the API asks for it."""
import doctest
import logging

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from camtrap_verify.web import access
from camtrap_verify.web.access import LocalAccess, cookie_name

TOKEN = "the-token"


def _app(token: str | None) -> FastAPI:
    app = FastAPI()

    @app.get("/api/health")
    def health() -> dict:
        return {"status": "ok"}

    @app.get("/api/fs/browse")
    def browse() -> dict:
        return {"secret": "kept"}

    @app.get("/")
    def page() -> dict:
        return {"page": True}

    app.add_middleware(LocalAccess, allowed_hosts=["127.0.0.1", "localhost", "[::1]"], token=lambda: token)
    return app


def _client(token: str | None = None) -> TestClient:
    return TestClient(_app(token), base_url="http://127.0.0.1:8765")


@pytest.mark.parametrize("host", ["127.0.0.1:8765", "localhost:8765", "LOCALHOST", "[::1]:8765"])
def test_the_names_of_this_computer_are_answered(host):
    assert _client().get("/api/fs/browse", headers={"host": host}).status_code == 200


@pytest.mark.parametrize("host", ["evil.example:8765", "evil.example", "127.0.0.1.evil.example", ""])
def test_another_name_gets_a_400_dns_rebinding(host):
    answer = _client().get("/api/fs/browse", headers={"host": host})
    assert answer.status_code == 400 and "secret" not in answer.text


def test_the_app_checks_the_host_of_every_request():
    from camtrap_verify.web.main import app
    assert TestClient(app).get("/api/health", headers={"host": "evil.example:8765"}).status_code == 400


def test_the_whole_app_asks_for_the_cookie_once_it_has_a_token():
    from camtrap_verify.web.main import app
    access.use_token(TOKEN)
    try:
        client = TestClient(app, base_url="http://127.0.0.1:8765")
        assert client.get("/api/health").status_code == 200
        assert client.get("/api/state").status_code == 401
        client.get(f"/?token={TOKEN}", follow_redirects=False)
        assert client.get("/api/state").status_code == 200
    finally:
        access.use_token(None)


def test_with_no_token_no_cookie_is_asked_for():
    assert _client(None).get("/api/fs/browse").json() == {"secret": "kept"}


def test_with_a_token_the_api_refuses_who_has_no_cookie():
    answer = _client(TOKEN).get("/api/fs/browse")
    assert answer.status_code == 401 and answer.json()["detail"] == access.NOT_OPENED_BY_THE_APP
    assert answer.json()["code"] == "access_refused"


def test_health_stays_open_so_the_page_can_tell_the_server_is_down():
    assert _client(TOKEN).get("/api/health").status_code == 200


def test_the_page_itself_is_served_without_the_cookie():
    assert _client(TOKEN).get("/").status_code == 200


def test_the_first_load_gets_the_cookie_and_goes_on_without_the_token():
    client = _client(TOKEN)
    first = client.get("/?token=the-token&x=1", follow_redirects=False)
    assert first.status_code == 303 and first.headers["location"] == "/?x=1"
    cookie = first.headers["set-cookie"]
    assert f"{cookie_name(8765)}={TOKEN}" in cookie and "HttpOnly" in cookie and "samesite=strict" in cookie.lower()
    assert client.get("/api/fs/browse").json() == {"secret": "kept"}   # the cookie kept by the client


def test_the_token_in_the_address_is_taken_only_by_a_get():
    assert "set-cookie" not in _client(TOKEN).post("/?token=the-token", follow_redirects=False).headers


def test_a_wrong_token_gets_no_cookie():
    client = _client(TOKEN)
    answer = client.get("/?token=another", follow_redirects=False)
    assert "set-cookie" not in answer.headers and client.get("/api/fs/browse").status_code == 401


def test_a_cookie_of_another_start_is_refused():
    client = _client(TOKEN)
    client.cookies.set(cookie_name(8765), "the-token-of-before")
    assert client.get("/api/fs/browse").status_code == 401


def test_the_log_does_not_write_the_token():
    record = logging.LogRecord("uvicorn.access", logging.INFO, "", 0, '%s - "%s %s HTTP/%s" %d',
                               ("127.0.0.1:5", "GET", "/?token=abc&x=1", "1.1", 303), None)
    access.HideToken().filter(record)
    assert "abc" not in record.getMessage() and "token=…&x=1" in record.getMessage()


def test_the_examples_hold():
    result = doctest.testmod(access)
    assert result.attempted > 0 and result.failed == 0
