"""Who may use the local API (#156). It listens on 127.0.0.1 only, but that is not enough:

- **DNS rebinding.** A page of another site whose name is made to resolve to 127.0.0.1 is of the same origin for the browser, and could read
  every answer: the sessions, the folders of the disk, the Trapper connection that is open. Its requests say the name of that site in their
  ``Host`` header: only those that say a name of this computer (``allowed_hosts``) are answered; the rest get a 400.
- **Other processes and users of the computer.** When the app is started (``web.app_entry``) it makes a token, and opens the browser at
  ``/?token=…``: that first load is answered with a cookie (``HttpOnly``, ``SameSite=Strict``) and sent on to the address without the token, so
  it stays neither in the history nor in the address bar. From then on the API answers only who has the cookie: a cookie, and not a header,
  because the images and the downloads are reached through links the page does not fetch itself. ``/api/health`` stays open, so the page can
  tell that the server is down. With no token (``uv run cli backend serve dev``, the tests) the cookie is not asked for.
"""
from __future__ import annotations

import logging
import re
import secrets
from collections.abc import Callable, Iterable

from starlette.datastructures import Headers
from starlette.requests import Request
from starlette.responses import JSONResponse, RedirectResponse
from starlette.types import ASGIApp, Receive, Scope, Send

# what is answered without the cookie: whether the server is up
OPEN_PATHS = frozenset({"/api/health"})
NOT_OPENED_BY_THE_APP = ("This page was not opened by the app. Close it and open the app again, or open the address the app printed when it "
                         "started.")
WRONG_HOST = "Invalid host header."
ACCESS_REFUSED_CODE = "access_refused"      # what the page reads: a 401 is also what Trapper answers to wrong credentials

_token: str | None = None


def use_token(token: str | None) -> None:
    """Says the token the API asks for, from now on (None: the cookie is not asked for)."""
    global _token
    _token = token


def new_token() -> str:
    """A token, made at random: 43 characters that can go in an address."""
    return secrets.token_urlsafe(32)


def current_token() -> str | None:
    """The token the API asks for, or None."""
    return _token


def host_of(header: str) -> str:
    """The name of a ``Host`` header, without its port.

    >>> host_of("LocalHost:8765"), host_of("[::1]:8765"), host_of("127.0.0.1")
    ('localhost', '[::1]', '127.0.0.1')
    """
    header = header.strip().lower()
    if header.startswith("["):
        end = header.find("]")
        return header[:end + 1] if end != -1 else header
    return header.rsplit(":", 1)[0] if header.count(":") == 1 else header


def cookie_name(port: int | None) -> str:
    """The name of the cookie, with the port: two instances of the app on two ports keep a cookie each.

    >>> cookie_name(8765)
    'camtrap_verify_access_8765'
    """
    return f"camtrap_verify_access_{port or 0}"


class LocalAccess:
    """The ASGI middleware that answers only this computer's names and, with a token, only who has its cookie.

    Args:
        app: The app.
        allowed_hosts: The names a request may say in its ``Host``.
        token: Gives the token, asked at each request; None for none.
    """

    def __init__(self, app: ASGIApp, allowed_hosts: Iterable[str], token: Callable[[], str | None] = current_token):
        self.app = app
        self.allowed_hosts = frozenset(h.lower() for h in allowed_hosts)
        self.token = token

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return
        if host_of(Headers(scope=scope).get("host", "")) not in self.allowed_hosts:
            await JSONResponse({"detail": WRONG_HOST}, status_code=400)(scope, receive, send)
            return
        token = self.token()
        if token is None or scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request = Request(scope)
        name = cookie_name((scope.get("server") or (None, None))[1])
        given = request.query_params.get("token")
        if given is not None and request.method == "GET" and secrets.compare_digest(given, token):
            # the first load: the cookie, and the same address without the token
            query = request.url.remove_query_params("token").query
            answer = RedirectResponse(request.url.path + (f"?{query}" if query else ""), status_code=303)
            answer.set_cookie(name, token, httponly=True, samesite="strict", path="/")
            await answer(scope, receive, send)
            return
        path = scope["path"]
        if path.startswith("/api/") and path not in OPEN_PATHS and not secrets.compare_digest(request.cookies.get(name, ""), token):
            await JSONResponse({"detail": NOT_OPENED_BY_THE_APP, "code": ACCESS_REFUSED_CODE},
                                      status_code=401)(scope, receive, send)
            return
        await self.app(scope, receive, send)


class HideToken(logging.Filter):
    """Hides the token in what the log writes (the address of the first load, in uvicorn's access log)."""

    _TOKEN = re.compile(r"(token=)[^\s&\"']+")

    def filter(self, record: logging.LogRecord) -> bool:
        if record.args:
            record.args = tuple(self._TOKEN.sub(r"\1…", a) if isinstance(a, str) else a for a in record.args)  # type: ignore[union-attr]
        record.msg = self._TOKEN.sub(r"\1…", str(record.msg))
        return True
