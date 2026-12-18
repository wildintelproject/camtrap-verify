"""Trapper integration — thin async wrapper around wildintel-trapper-sdk.

wildintel-trapper-sdk's TrapperClient is synchronous (a plain httpx.Client
under the hood); every call into it here runs inside asyncio.to_thread() so
it never blocks this backend's event loop.

One connection is kept at a time: ``login`` first, then the projects and the package.
"""

from __future__ import annotations

import asyncio
import gzip
import logging
import shutil
import zipfile
from io import BytesIO
from pathlib import Path
from typing import Any

import httpx
from trapper_client import TrapperClient, err

from camtrap_verify.modules.trapper.domain.ports import TrapperGateway
from camtrap_verify.shared.errors import AppError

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


def _app_error(exc: Exception) -> AppError:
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
        for p in client.research_projects.where(page_size=500)
    ]


def _fetch_classification_projects(
    client: TrapperClient, research_project_pk: int
) -> list[dict[str, Any]]:
    # Resolve the research project name (classification list uses it as a field)
    rp = client.research_projects.find(pk=research_project_pk)
    rp_name = rp.name or ""

    # search is fuzzy — narrow to exact match
    return [
        {"pk": p.pk, "name": p.name, "is_active": p.is_active}
        for p in client.classification_projects.where(search=rp_name, page_size=500)
        if p.research_project == rp_name
    ]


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

    logger.info("Downloading package from %s", download_url)
    dl_resp = client.make_request(endpoint=download_url, method="GET")

    output_dir.mkdir(parents=True, exist_ok=True)
    extract_dir = output_dir / "camtrap_dp"
    extract_dir.mkdir(exist_ok=True)

    with zipfile.ZipFile(BytesIO(dl_resp.content)) as zf:
        zf.extractall(extract_dir)

    # Trapper exports .csv.gz files; decompress them so downstream tools
    # (the folder inspection, the review) can read plain CSV without special handling.
    for gz_path in extract_dir.rglob("*.csv.gz"):
        csv_path = gz_path.with_suffix("")  # strips .gz → keeps .csv
        with gzip.open(gz_path, "rb") as f_in, csv_path.open("wb") as f_out:
            shutil.copyfileobj(f_in, f_out)
        gz_path.unlink()

    logger.info("Package extracted to %s", extract_dir)
    return extract_dir


class SdkTrapper(TrapperGateway):
    def __init__(self) -> None:
        self._client: TrapperClient | None = None

    def _require_client(self) -> TrapperClient:
        if self._client is None:
            raise RuntimeError("No hay conexión activa. Llama a login() primero.")
        return self._client

    async def login(self, url: str, username: str, password: str) -> dict[str, Any]:
        """HTTP Basic Auth (via TrapperClient's user_name/user_password): no session/CSRF to manage."""
        logger.info("Logging in to Trapper at %s as %s", url, username)
        base_url = url.rstrip("/")
        try:
            candidate = TrapperClient(base_url=base_url, user_name=username, user_password=password)
            result = await asyncio.to_thread(candidate.research_projects.get, page=1, page_size=1)
        except err.UnauthorizedError as exc:
            logger.warning("Login failed for user %s at %s (401 Unauthorized)", username, url)
            raise AppError(401, "Credenciales incorrectas o acceso denegado") from exc
        except ValueError as exc:
            logger.warning("Trapper login failed: %s", exc)
            raise AppError(401, str(exc)) from exc
        except Exception as exc:
            logger.error("Trapper login error: %s", exc)
            raise _app_error(exc) from exc
        self._client = candidate
        count = result.pagination.count
        logger.info("Login successful: %d research projects available", count)
        return {"ok": True, "base_url": base_url, "research_projects_count": count}

    async def research_projects(self) -> list[dict[str, Any]]:
        try:
            return await asyncio.to_thread(_fetch_research_projects, self._require_client())
        except Exception as exc:
            raise _app_error(exc) from exc

    async def classification_projects(self, research_project_pk: int) -> list[dict[str, Any]]:
        try:
            return await asyncio.to_thread(_fetch_classification_projects, self._require_client(), research_project_pk)
        except Exception as exc:
            raise _app_error(exc) from exc

    async def download_package(self, classification_project_pk: int, output_dir: Path, clear_cache: bool) -> Path:
        client = self._require_client()
        return await asyncio.to_thread(_generate_and_download, client, classification_project_pk, output_dir,
                                       clear_cache)
