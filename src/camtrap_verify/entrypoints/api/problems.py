"""The errors of the web API as problem details (#163, RFC 9457), as in wildintel-uploader and wildintel-zooniverse: every error is
answered as ``application/problem+json``,

    {"type": "https://…/errors/#trapper-certificate", "title": "The certificate of the Trapper server can't be verified", "status": 502,
     "detail": "No se pudo verificar el certificado del servidor…", "instance": "/api/trapper/login"}

with members of its own where it needs them (``errors``, those of a request that does not match its schema). ``detail`` is what the app
shows the person, ``type`` the kind of error, the same for every error of its kind, which a page can tell one from another by; it names its
entry in the documentation (``docs/errors.md``).

What a use case refuses is an ``AppError`` with its status and its words; the ones a page has to tell from the others, or a person looks
up, are an ``AppError`` of their own class, and the handler takes the kind from it (``KINDS``). An error with no kind of its own is ``about:blank``, its title
the name of its status. FastAPI's own errors — a request that does not match its schema — and what fails unforeseen are problems too, and so
are the 400, the 401 and the 403 of ``web.access``.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from http import HTTPStatus
from typing import Any

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.utils import is_body_allowed_for_status_code
from pydantic import BaseModel, ConfigDict
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.responses import JSONResponse, Response

from camtrap_verify.shared.errors import AppError, BackupRefused, NoSession, TrapperCertificate

logger = logging.getLogger(__name__)

MEDIA_TYPE = "application/problem+json"
# Where each kind is told: its entry in the documentation of the version in use (docs/errors.md).
DOCS = "https://wildintelproject.github.io/camtrap-verify/latest/errors/#"


@dataclass(frozen=True)
class Kind:
    """A kind of error: what ``type`` and ``title`` an error of it says.

    Attributes:
        slug: Its name, in the address of its entry in the documentation: ``trapper-certificate``.
        title: What it is, the same for every error of the kind.
    """

    slug: str
    title: str

    @property
    def type(self) -> str:
        """The ``type`` of a problem of this kind.

        Returns:
            The address of its entry in the documentation.

        Examples:
            >>> Kind("no-session", "No session is open").type
            'https://wildintelproject.github.io/camtrap-verify/latest/errors/#no-session'
        """
        return DOCS + self.slug


# The kinds of the errors of the modules, by their class: an error takes the kind of the nearest of its classes here.
KINDS: dict[type[BaseException], Kind] = {
    TrapperCertificate: Kind("trapper-certificate", "The certificate of the Trapper server can't be verified"),
    BackupRefused: Kind("backup-refused", "The file is not a backup that can be put back"),
    NoSession: Kind("no-session", "No session is open"),
}

# The kinds the entry points say themselves.
INVALID_REQUEST = Kind("invalid-request", "The request is not valid")
WRONG_HOST = Kind("wrong-host", "The request is not for this computer")
NOT_OPENED_BY_THE_APP = Kind("not-opened-by-the-app", "The page was not opened by the app")
NOT_SAME_ORIGIN = Kind("not-same-origin", "The request is not of this page")
SERVER_ERROR = Kind("server-error", "The app failed")
OWN_KINDS = (INVALID_REQUEST, WRONG_HOST, NOT_OPENED_BY_THE_APP, NOT_SAME_ORIGIN, SERVER_ERROR)


class FieldProblem(BaseModel):
    """A field of a request that does not match its schema, as a problem says it: where it is and what is wrong. The value that was sent is
    never said: it may be a password. (``msg`` is Pydantic's own words, which don't hold the value; a validator that puts it in its message
    would.)

    Attributes:
        type: What kind of mistake (Pydantic's): ``missing``, ``string_type``…
        loc: Where in the request it is: ``["body", "username"]``.
        msg: What is wrong, in words.
    """

    type: str
    loc: list[str | int]
    msg: str


class Problem(BaseModel):
    """A problem detail (RFC 9457), as the API answers an error — what the OpenAPI says of every error.

    Attributes:
        type: The kind of error: the address of its entry in the documentation, or ``about:blank``.
        title: What the kind is.
        status: The HTTP status.
        detail: What happened, for the person.
        instance: The address that was asked.
        errors: The fields that are wrong, of a request that does not match its schema.
    """

    model_config = ConfigDict(extra="allow")

    type: str = "about:blank"
    title: str
    status: int | None = None
    detail: str | None = None
    instance: str | None = None
    errors: list[FieldProblem] | None = None


def kind_of(exc: BaseException | None) -> Kind | None:
    """The kind of an error: that of the nearest of its classes in ``KINDS``.

    Args:
        exc: The error, or None.

    Returns:
        Its kind, or None when it has none.

    Examples:
        >>> kind_of(NoSession(400, "No hay sesión activa.")).slug
        'no-session'
        >>> kind_of(AppError(400, "Mal.")) is None
        True
        >>> kind_of(ValueError("x")) is None
        True
    """
    if exc is None:
        return None
    return next((KINDS[cls] for cls in type(exc).__mro__ if cls in KINDS), None)


def _phrase(status: int | None) -> str:
    """The name of a status, as HTTP says it: ``Error`` for none, or for one that HTTP has no name for.

    Args:
        status: The HTTP status.

    Returns:
        Its name.

    Examples:
        >>> _phrase(404), _phrase(499), _phrase(None)
        ('Not Found', 'Error', 'Error')
    """
    try:
        return HTTPStatus(status).phrase if status else "Error"
    except ValueError:
        return "Error"


def problem(status: int | None, *, kind: Kind | None = None, detail: str | None = None, instance: str | None = None,
            **extra: Any) -> dict[str, Any]:
    """A problem detail.

    Args:
        status: The HTTP status; None for none.
        kind: Its kind; None for ``about:blank``, titled as its status.
        detail: What happened, for the person.
        instance: The address that was asked.
        **extra: Members of its own: ``errors``…

    Returns:
        The problem, without the members it has nothing for.

    Examples:
        >>> problem(404, detail="Not here.")
        {'type': 'about:blank', 'title': 'Not Found', 'status': 404, 'detail': 'Not here.'}
        >>> problem(None, kind=Kind("x", "X"))["type"]
        'https://wildintelproject.github.io/camtrap-verify/latest/errors/#x'
    """
    title = kind.title if kind else _phrase(status)
    out: dict[str, Any] = {"type": kind.type if kind else "about:blank", "title": title, "status": status, "detail": detail,
                           "instance": instance, **extra}
    return {k: v for k, v in out.items() if v is not None}


def answer(content: dict[str, Any], headers: dict[str, str] | None = None) -> JSONResponse:
    """A problem, as the answer of the API.

    Args:
        content: The problem.
        headers: Headers of its own.

    Returns:
        The answer, ``application/problem+json``, with the status of the problem.
    """
    return JSONResponse(content, status_code=content.get("status") or 500, media_type=MEDIA_TYPE, headers=headers)


async def _app_error(request: Request, exc: Exception) -> JSONResponse:
    """What a use case refused, as a problem: the kind of its class, its status, its words.

    Args:
        request: The request.
        exc: The error.

    Returns:
        The answer.
    """
    assert isinstance(exc, AppError)
    return answer(problem(exc.status_code, kind=kind_of(exc), detail=exc.detail, instance=request.url.path))


def _detail_and_extra(detail: Any) -> tuple[str | None, dict[str, Any]]:
    """What an ``HTTPException`` says, as the ``detail`` of a problem and its members of its own.

    Args:
        detail: Its ``detail``: words, or ``{"message", …}``.

    Returns:
        The words, and the rest.

    Examples:
        >>> _detail_and_extra({"field": "acronym", "message": "Too short."})
        ('Too short.', {'field': 'acronym'})
        >>> _detail_and_extra("No.")
        ('No.', {})
    """
    if isinstance(detail, dict):
        rest = {k: v for k, v in detail.items() if k != "message"}
        if "errors" in rest:                              # the fields that are wrong, as a request that is not valid says them
            rest["errors"] = _fields(rest["errors"])
        return (str(detail["message"]) if "message" in detail else None), jsonable_encoder(rest)
    if detail is None or isinstance(detail, str):
        return detail, {}
    return str(detail), {}


async def _http_exception(request: Request, exc: Exception) -> Response:
    """An ``HTTPException`` as a problem: the kind of the error it was raised from, if it has one, its status, its words.

    Args:
        request: The request.
        exc: The exception.

    Returns:
        The answer.
    """
    assert isinstance(exc, StarletteHTTPException)
    if not is_body_allowed_for_status_code(exc.status_code):         # a 204 or a 304 has no body
        return Response(status_code=exc.status_code, headers=getattr(exc, "headers", None))
    words, extra = _detail_and_extra(exc.detail)
    kind = kind_of(exc.__cause__) or (SERVER_ERROR if exc.status_code >= 500 else None)
    content = problem(exc.status_code, kind=kind, detail=words, instance=request.url.path, **extra)
    return answer(content, headers=getattr(exc, "headers", None))


def _where(loc: tuple | list) -> str:
    """Where in a request an error is, as a person reads it.

    Args:
        loc: Its place, as Pydantic says it: ``("body", "occasion", "days")``.

    Returns:
        The place, without where in the request it is.

    Examples:
        >>> _where(("body", "occasion", "days")), _where(("query", "size")), _where(("body",))
        ('occasion.days', 'size', 'body')
    """
    parts = [str(p) for p in loc]
    if len(parts) > 1 and parts[0] in ("body", "query", "path", "header", "cookie"):
        parts = parts[1:]
    return ".".join(parts)


def _fields(errors: Any) -> list[dict[str, Any]]:
    """The fields that are wrong, as a problem says them: where and what, never the value that was sent (Pydantic's ``input``, which may be a
    password, and which, if it were a ``NaN``, would make the answer itself fail).

    Args:
        errors: Those of Pydantic (``exc.errors()``).

    Returns:
        One ``{"type", "loc", "msg"}`` for each.

    Examples:
        >>> _fields([{"type": "missing", "loc": ("body", "name"), "msg": "Field required", "input": {"password": "x"}}])
        [{'type': 'missing', 'loc': ['body', 'name'], 'msg': 'Field required'}]
        >>> _fields([{"loc": ("a.toml",), "msg": "bad"}])
        [{'type': '', 'loc': ['a.toml'], 'msg': 'bad'}]
    """
    return [{"type": str(e.get("type", "")), "loc": jsonable_encoder(list(e.get("loc", ()))), "msg": str(e.get("msg", ""))} for e in errors]


async def _invalid_request(request: Request, exc: Exception) -> JSONResponse:
    """A request that does not match the schema of its route, as a problem: each field that is wrong in ``errors``.

    Args:
        request: The request.
        exc: The error.

    Returns:
        The answer, a 422.
    """
    assert isinstance(exc, RequestValidationError)
    errors = _fields(exc.errors())
    detail = "; ".join(f"{_where(e['loc'])}: {e['msg']}" for e in errors) or None
    return answer(problem(422, kind=INVALID_REQUEST, detail=detail, instance=request.url.path, errors=errors))


async def _unforeseen(request: Request, exc: Exception) -> JSONResponse:
    """What fails unforeseen, as a problem: a 500. Its traceback goes to the log.

    Args:
        request: The request.
        exc: The error.

    Returns:
        The answer, a 500.
    """
    logger.error("%s %s failed: %s", request.method, request.url.path, exc, exc_info=exc)
    return answer(problem(500, kind=SERVER_ERROR, detail="Something went wrong. The log of the app says what.", instance=request.url.path))


def _as_problem_media(schema: dict[str, Any]) -> dict[str, Any]:
    """Says in an OpenAPI that the errors of every route are ``application/problem+json``: FastAPI puts the schema of what ``RESPONSES`` says
    under the media type of the route (``application/json``) and leaves the problem one empty.

    Args:
        schema: The OpenAPI of the app.

    Returns:
        The same, with the schema of ``Problem`` under ``application/problem+json`` and nowhere else. Doing it again changes nothing.
    """
    for methods in schema.get("paths", {}).values():
        for operation in methods.values():
            if not isinstance(operation, dict):           # a path item may also hold ``parameters``, ``summary``…
                continue
            for response in operation.get("responses", {}).values():
                content = (response.get("content") if isinstance(response, dict) else None) or {}
                said = content.get("application/json", {}).get("schema", {})
                if str(said.get("$ref", "")).rsplit("/", 1)[-1] in ("Problem", "Problem-Output"):
                    moved = content.pop("application/json")
                    if not content.get(MEDIA_TYPE):       # what a route says of its own problems is kept
                        content[MEDIA_TYPE] = moved
    return schema


def install(app: FastAPI) -> None:
    """Answers every error of the app as a problem, and says so in its OpenAPI.

    Args:
        app: The app.
    """
    app.add_exception_handler(AppError, _app_error)
    app.add_exception_handler(StarletteHTTPException, _http_exception)
    app.add_exception_handler(RequestValidationError, _invalid_request)
    app.add_exception_handler(Exception, _unforeseen)
    openapi = app.openapi

    def problem_openapi() -> dict[str, Any]:
        # FastAPI keeps the schema and makes it again when the routes change: this does not keep another one
        return _as_problem_media(openapi())

    app.openapi = problem_openapi  # type: ignore[method-assign]


# What the OpenAPI says of the errors of every route.
RESPONSES: dict[int | str, dict[str, Any]] = {
    "4XX": {"model": Problem, "description": "A problem (RFC 9457): the request was refused."},
    422: {"model": Problem, "description": "A problem (RFC 9457): the request is not valid."},
    "5XX": {"model": Problem, "description": "A problem (RFC 9457): the app failed."},
}
