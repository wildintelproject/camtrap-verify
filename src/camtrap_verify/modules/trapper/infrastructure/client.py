"""Trapper integration — thin wrapper around wildintel-trapper-sdk.

wildintel-trapper-sdk's TrapperClient is synchronous (a plain httpx.Client
under the hood), and so is this wrapper: the routes that call it are plain
``def`` ones, which FastAPI runs in its thread pool.

One connection is kept at a time: ``login`` first, then the projects and the package.
"""

from __future__ import annotations

import contextlib
import gzip
import logging
import ssl
import zipfile
from io import BytesIO
from collections.abc import Iterator
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast
from urllib.parse import urlsplit

import httpx
from trapper_client import TrapperClient, err

from camtrap_verify.modules.trapper.domain.ports import TrapperGateway
from camtrap_verify.shared.errors import AppError, TrapperCertificate
from camtrap_verify.modules.trapper.domain.shapes import Login, TrapperProject

if TYPE_CHECKING:
    from trapper_client.schemas.classifications import ClassificationProject as SdkClassificationProject
    from trapper_client.schemas.research_projects import ResearchProject as SdkResearchProject

logger = logging.getLogger(__name__)

# wildintel-trapper-sdk raises typed err.APIError subclasses instead of a raw
# httpx.HTTPStatusError — map each back to the HTTP status it represents.
_ERR_STATUS: dict[type[err.APIError], int] = {
    err.BadRequestError: 400,
    err.UnauthorizedError: 401,
    err.ForbiddenError: 403,
    err.NotFoundError: 404,
    err.ConflictError: 409,
    err.UnprocessableEntityError: 422,
    err.ServerError: 500,
}


def _is_certificate_error(exc: BaseException | None) -> bool:
    """Whether the certificate of the server could not be verified, however deep the SDK or httpx wrapped it."""
    seen: set[int] = set()
    while exc is not None and id(exc) not in seen:
        seen.add(id(exc))
        if isinstance(exc, ssl.SSLCertVerificationError) or "CERTIFICATE_VERIFY_FAILED" in str(exc):
            return True
        exc = exc.__cause__ or exc.__context__
    return False


_CERTIFICATE_DETAIL = ("No se pudo verificar el certificado del servidor (autofirmado o de una autoridad desconocida). "
                       "Si es un servidor tuyo, marca que usa un certificado autofirmado.")


def _app_error(exc: Exception) -> AppError:
    # First of all: an ``ssl.SSLCertVerificationError`` is a ``ValueError`` and httpx may wrap it in anything
    if _is_certificate_error(exc):
        return TrapperCertificate(502, _CERTIFICATE_DETAIL)   # answered as the kind ``trapper-certificate``: the page explains the self-signed option
    if isinstance(exc, err.APIError):
        return AppError(_ERR_STATUS.get(type(exc), 400), str(exc))
    if isinstance(exc, httpx.HTTPStatusError):
        return AppError(exc.response.status_code, str(exc))
    if isinstance(exc, RuntimeError):
        return AppError(401, str(exc))
    return AppError(400, str(exc))


def _fetch_research_projects(client: TrapperClient) -> list[dict[str, Any]]:
    return [
        {"pk": p.pk, "name": p.name, "acronym": p.acronym}
        for p in cast("Iterator[SdkResearchProject]", client.research_projects.where(page_size=500))
    ]


def _fetch_classification_projects(
    client: TrapperClient, research_project_pk: int
) -> list[dict[str, Any]]:
    # Resolve the research project name (classification list uses it as a field)
    rp = cast("SdkResearchProject", client.research_projects.find(pk=research_project_pk))
    rp_name = rp.name or ""

    # search is fuzzy — narrow to exact match
    return [
        {"pk": p.pk, "name": p.name, "is_active": p.is_active}
        for p in cast("Iterator[SdkClassificationProject]", client.classification_projects.where(search=rp_name, page_size=500))
        if p.research_project == rp_name
    ]


# What a package may hold once opened. A project of millions of photos is some gigabytes of CSV; past this it is not one.
MAX_PACKAGE_ENTRIES = 10_000
MAX_PACKAGE_BYTES = 10 * 1024**3
_TOO_BIG = "El paquete descargado de Trapper es demasiado grande para abrirlo."


def _extract(content: bytes, extract_dir: Path) -> None:
    """Opens a downloaded package, within the limits."""
    with zipfile.ZipFile(BytesIO(content)) as zf:
        members = zf.infolist()                 # zipfile gives no more bytes of a member than it declares here
        if len(members) > MAX_PACKAGE_ENTRIES or sum(m.file_size for m in members) > MAX_PACKAGE_BYTES:
            raise RuntimeError(_TOO_BIG)
        zf.extractall(extract_dir)

    # Trapper exports .csv.gz files; decompress them so downstream tools
    # (the folder inspection, the review) can read plain CSV without special handling.
    room = MAX_PACKAGE_BYTES
    for gz_path in extract_dir.rglob("*.csv.gz"):
        csv_path = gz_path.with_suffix("")  # strips .gz → keeps .csv
        with gzip.open(gz_path, "rb") as f_in, csv_path.open("wb") as f_out:
            while chunk := f_in.read(1024**2):          # a .gz does not say its size: counted while it is written
                room -= len(chunk)
                if room < 0:
                    f_out.close()
                    csv_path.unlink()
                    raise RuntimeError(_TOO_BIG)
                f_out.write(chunk)
        gz_path.unlink()


def _generate_and_download(
    client: TrapperClient,
    classification_project_pk: int,
    output_dir: Path,
    clear_cache: bool,
) -> Path:
    logger.info(
        "Requesting CamtrapDP package for classification project %d (clear_cache=%s)",
        classification_project_pk, clear_cache,
    )
    response = client.classification_package.get_project_package(
        project_pk=classification_project_pk,
        export_format="camtrapdp",
        export_filetype="csv.gz",
        clear_cache="true" if clear_cache else "false",
    )
    data = response.data
    download_url = data.package if data else None

    if not download_url:
        msg = data.message if data else ""
        errors = data.errors if data else ""
        logger.error(
            "Trapper did not return a download URL. Message: %r  Errors: %r", msg, errors
        )
        raise RuntimeError(
            f"Trapper no devolvió URL de descarga. "
            f"Mensaje: {msg!r}  Errores: {errors!r}"
        )

    parts = urlsplit(download_url)      # the query of the URL may carry a token
    logger.info("Downloading package from %s%s", parts.netloc, parts.path)
    dl_resp = client.make_request(endpoint=download_url, method="GET")

    output_dir.mkdir(parents=True, exist_ok=True)
    extract_dir = output_dir / "camtrap_dp"
    extract_dir.mkdir(exist_ok=True)

    _extract(dl_resp.content, extract_dir)

    logger.info("Package extracted to %s", extract_dir)
    return extract_dir


class SdkTrapper(TrapperGateway):
    def __init__(self) -> None:
        self._client: TrapperClient | None = None

    def _drop_client(self) -> None:
        """Forget the connection and free its sockets."""
        client, self._client = self._client, None
        if client is not None:
            with contextlib.suppress(Exception):
                client.close()

    def _require_client(self) -> TrapperClient:
        if self._client is None:
            raise RuntimeError("No hay conexión activa. Llama a login() primero.")
        return self._client

    def login(self, url: str, username: str, password: str, verify_ssl: bool = True) -> Login:
        """HTTP Basic Auth (via TrapperClient's user_name/user_password): no session/CSRF to manage."""
        base_url = url.rstrip("/")
        host = urlsplit(base_url).hostname or "?"      # the URL may carry credentials: only the host is logged
        logger.info("Logging in to Trapper at %s as %s", host, username)
        if not verify_ssl:
            logger.warning("The certificate of %s is not verified (the user said it is self-signed)", host)
        # a login that fails leaves no connection, so a previous one (maybe without verification) is never reused
        self._drop_client()
        try:
            candidate = TrapperClient(base_url=base_url, user_name=username, user_password=password,
                                      verify_ssl=verify_ssl)
            result = candidate.research_projects.get(page=1, page_size=1)
        except err.UnauthorizedError as exc:
            logger.warning("Login failed for user %s at %s (401 Unauthorized)", username, host)
            raise AppError(401, "Credenciales incorrectas o acceso denegado") from exc
        except ValueError as exc:
            logger.warning("Trapper login failed: %s", exc)
            if _is_certificate_error(exc):
                raise _app_error(exc) from exc
            raise AppError(401, str(exc)) from exc
        except Exception as exc:
            logger.error("Trapper login error: %s", exc)
            raise _app_error(exc) from exc
        self._client = candidate
        count = result.pagination.count
        logger.info("Login successful: %d research projects available", count)
        return {"ok": True, "base_url": base_url, "research_projects_count": count}

    def research_projects(self) -> list[TrapperProject]:
        try:
            return _fetch_research_projects(self._require_client())
        except Exception as exc:
            raise _app_error(exc) from exc

    def classification_projects(self, research_project_pk: int) -> list[TrapperProject]:
        try:
            return _fetch_classification_projects(self._require_client(), research_project_pk)
        except Exception as exc:
            raise _app_error(exc) from exc

    def download_package(self, classification_project_pk: int, output_dir: Path, clear_cache: bool) -> Path:
        try:
            return _generate_and_download(self._require_client(), classification_project_pk, output_dir, clear_cache)
        except Exception as exc:
            if _is_certificate_error(exc):
                raise _app_error(exc) from exc
            raise                                       # any other failure is told as it always was
