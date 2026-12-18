from fastapi import APIRouter
from fastapi.responses import FileResponse
from starlette.background import BackgroundTask
from dishka.integrations.fastapi import DishkaSyncRoute, FromDishka

from camtrap_verify.modules.results.domain.ports import ResultsService


router = APIRouter(prefix="/api", tags=["results"], route_class=DishkaSyncRoute)


@router.get("/results")
def get_results(results: FromDishka[ResultsService]) -> dict:
    """Aggregate verification results for the active session."""
    return results.summary()


@router.get("/results/occupancy")
def get_occupancy(results: FromDishka[ResultsService]) -> list[dict]:
    """Return psi(.)p(.) occupancy fit (naive vs verified) for the active session.

    Reads occupancy_fit.csv if it already exists; otherwise runs the fit on demand.
    """
    return results.occupancy()


@router.get("/results/download")
def download_results(results: FromDishka[ResultsService]) -> FileResponse:
    """Stream the session output directory as a ZIP file.

    The archive is built on disk (not in memory) so RAM use stays bounded
    regardless of dataset size; the temp file is deleted once the response
    has been fully sent.
    """
    zip_name, tmp_path = results.archive()
    return FileResponse(
        tmp_path,
        media_type="application/zip",
        filename=f"{zip_name}.zip",
        background=BackgroundTask(tmp_path.unlink, missing_ok=True),
    )


@router.post("/open-folder")
def open_folder(results: FromDishka[ResultsService]) -> dict:
    """Open the session directory in the OS file manager."""
    return results.open_folder()
