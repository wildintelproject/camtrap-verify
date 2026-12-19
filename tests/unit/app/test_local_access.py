"""#156: the local API answers only this computer's names — a page of another site made to resolve to 127.0.0.1 gets a 400 — and, when the app
was started with a token, only the browser it opened: the first load at /?token=… gets the cookie, and the API asks for it."""
import doctest
import logging

import pytest
from fastapi import FastAPI, WebSocket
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

    @app.post("/api/open-folder")
    def open_folder() -> dict:
        return {"opened": True}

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
    assert answer.status_code == 401 and answer.json()["detail"] == access.NOT_OPENED_BY_THE_APP_DETAIL
    assert answer.headers["content-type"] == "application/problem+json"                     # a problem, as every error of the API (#163)
    assert answer.json()["type"].endswith("#not-opened-by-the-app") and answer.json()["instance"] == "/api/fs/browse"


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


def test_a_token_or_a_cookie_with_other_characters_is_refused_not_an_error():
    import asyncio
    client = _client(TOKEN)
    assert "set-cookie" not in client.get("/?token=%C3%B1", follow_redirects=False).headers
    sent = []

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        sent.append(message)

    scope = {"type": "http", "method": "GET", "path": "/api/fs/browse", "raw_path": b"/api/fs/browse", "query_string": b"",
             "headers": [(b"host", b"127.0.0.1:8765"), (b"cookie", cookie_name(8765).encode() + b"=\xf1")],
             "server": ("127.0.0.1", 8765), "scheme": "http"}
    asyncio.run(_app(TOKEN)(scope, receive, send))
    assert sent[0]["status"] == 401


def test_the_description_of_the_api_asks_for_the_cookie_too():
    from camtrap_verify.web.main import app
    access.use_token(TOKEN)
    try:
        client = TestClient(app, base_url="http://127.0.0.1:8765")
        assert client.get("/openapi.json").status_code == 401
        client.get(f"/?token={TOKEN}", follow_redirects=False)
        assert client.get("/openapi.json").status_code == 200
    finally:
        access.use_token(None)


def test_a_websocket_asks_for_the_cookie_and_the_host_like_anything_else():
    from starlette.websockets import WebSocketDisconnect
    app = _app(TOKEN)

    @app.websocket("/ws")
    async def ws(websocket: WebSocket) -> None:
        await websocket.accept()
        await websocket.send_json({"ws": "data"})
        await websocket.close()

    client = TestClient(app, base_url="http://127.0.0.1:8765")
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/ws", headers={"host": "127.0.0.1:8765"}):      # no cookie
            pass
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/ws", headers={"host": "evil.example", "cookie": f"{cookie_name(80)}={TOKEN}"}):
            pass


def test_the_allowed_hosts_may_be_written_with_a_port():
    app = _app(None)
    app.user_middleware.clear()
    app.middleware_stack = None
    app.add_middleware(LocalAccess, allowed_hosts=["127.0.0.1:8765", "LocalHost"], token=lambda: None)
    client = TestClient(app, base_url="http://127.0.0.1:8765")
    assert client.get("/api/health").status_code == 200


def test_the_packaged_defaults_do_not_include_the_name_of_the_test_client():
    from camtrap_verify.shared.infrastructure.settings import Settings
    assert "testserver" not in Settings.model_fields["allowed_hosts"].default


def test_the_redirect_keeps_the_path_it_was_asked():
    answer = _client(TOKEN).get("/a%3Fb?token=the-token", follow_redirects=False)
    assert answer.headers["location"] == "/a%3Fb"


def test_the_manual_and_the_description_of_the_api_ask_for_the_cookie():
    from camtrap_verify.web.main import app
    access.use_token(TOKEN)
    try:
        client = TestClient(app, base_url="http://127.0.0.1:8765")
        for path in ("/docs", "/docs/oauth2-redirect", "/redoc", "/openapi.json", "/api/health/x"):
            assert client.get(path).status_code == 401, path
        assert client.get("/api/health/").status_code == 200          # a trailing slash does not close the health probe
    finally:
        access.use_token(None)


def test_what_changes_something_must_be_of_this_origin_even_with_the_cookie():
    client = _client(TOKEN)
    client.get(f"/?token={TOKEN}", follow_redirects=False)
    assert client.post("/api/open-folder").status_code == 200                                   # no Sec-Fetch-Site: not a browser
    assert client.post("/api/open-folder", headers={"sec-fetch-site": "same-origin"}).status_code == 200
    for site in ("same-site", "cross-site"):                      # another port of 127.0.0.1 is the same site
        refused = client.post("/api/open-folder", headers={"sec-fetch-site": site})
        assert refused.status_code == 403 and refused.headers["content-type"] == "application/problem+json"
        assert refused.json()["type"].endswith("#not-same-origin") and refused.json()["detail"] == access.NOT_SAME_ORIGIN_DETAIL
    assert client.get("/api/fs/browse", headers={"sec-fetch-site": "same-site"}).status_code == 200   # a read: CORS keeps the answer


def test_the_prefix_of_the_server_does_not_hide_the_api():
    import asyncio
    sent = []

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        sent.append(message)

    scope = {"type": "http", "method": "GET", "root_path": "/x", "path": "/x/api/fs/browse", "raw_path": b"/x/api/fs/browse",
             "query_string": b"", "headers": [(b"host", b"127.0.0.1:8765")], "server": ("127.0.0.1", 8765), "scheme": "http"}
    asyncio.run(_app(TOKEN)(scope, receive, send))
    assert sent[0]["status"] == 401


def test_a_websocket_with_the_cookie_is_accepted():
    app = _app(TOKEN)

    @app.websocket("/ws")
    async def ws(websocket: WebSocket) -> None:
        await websocket.accept()
        await websocket.send_json({"ws": "data"})
        await websocket.close()

    client = TestClient(app, base_url="http://127.0.0.1:8765")
    # TestClient's websocket scope says server ("testserver", 80): the cookie is the one of that port
    with client.websocket_connect("/ws", headers={"host": "127.0.0.1:8765", "cookie": f"{cookie_name(80)}={TOKEN}"}) as socket:
        assert socket.receive_json() == {"ws": "data"}


def test_the_cookie_of_another_port_is_refused():
    client = _client(TOKEN)
    client.cookies.set(cookie_name(9999), TOKEN)
    assert client.get("/api/fs/browse").status_code == 401


def test_the_packaged_app_answers_the_names_of_this_computer():
    from camtrap_verify.web.main import app
    for host in ("127.0.0.1:8765", "localhost:8765", "[::1]:8765"):
        assert TestClient(app).get("/api/health", headers={"host": host}).status_code == 200


def test_the_log_hides_the_token_whatever_the_arguments_are_made_of():
    record = logging.LogRecord("x", logging.INFO, "", 0, "%(u)s", None, None)
    record.args = {"u": "/?token=abc"}
    access.HideToken().filter(record)
    assert "abc" not in record.getMessage()


def test_the_examples_hold():
    result = doctest.testmod(access)
    assert result.attempted > 0 and result.failed == 0


def test_every_answer_says_only_the_app_itself_may_load_it():
    for answer in (_client().get("/api/fs/browse"), _client(TOKEN).get("/api/fs/browse"), _client().get("/api/fs/browse", headers={"host": "evil.example"})):
        assert answer.headers["cross-origin-resource-policy"] == "same-origin"
