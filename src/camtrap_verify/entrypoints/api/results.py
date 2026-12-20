from fastapi import APIRouter
from fastapi.responses import FileResponse
from starlette.background import BackgroundTask
from dishka.integrations.fastapi import DishkaSyncRoute, FromDishka

from camtrap_verify.modules.results.domain.ports import ResultsService
from camtrap_verify.modules.results.infrastructure.api_schemas import OccupancyFit, OpenFolderAnswer, ResultsAnswer
from camtrap_verify.modules.results.domain.shapes import OccupancyFit as OccupancyFitShape, OpenedFolder, ResultsSummary


router = APIRouter(prefix="/api", tags=["results"], route_class=DishkaSyncRoute)


@router.get("/results", response_model=ResultsAnswer,
            response_model_exclude_unset=True)
def get_results(results: FromDishka[ResultsService]) -> ResultsSummary:
    """Aggregate verification results for the active session."""
    return results.summary()


@router.get("/results/occupancy", response_model=list[OccupancyFit],
            response_model_exclude_unset=True)
def get_occupancy(results: FromDishka[ResultsService]) -> list[OccupancyFitShape]:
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


@router.post("/open-folder", response_model=OpenFolderAnswer,
            response_model_exclude_unset=True)
def open_folder(results: FromDishka[ResultsService]) -> OpenedFolder:
    """Open the session directory in the OS file manager."""
    return results.open_folder()
