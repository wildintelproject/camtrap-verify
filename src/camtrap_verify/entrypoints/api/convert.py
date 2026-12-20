from fastapi import APIRouter
from dishka.integrations.fastapi import DishkaSyncRoute, FromDishka

from camtrap_verify.modules.camtrapdp.domain.ports import CamtrapService
from camtrap_verify.modules.camtrapdp.infrastructure.api_schemas import (
    CsvConvertRequest,
    CsvConvertedAnswer,
    DeepfauneConvertRequest,
    DeepfauneConvertedAnswer,
)
from camtrap_verify.modules.camtrapdp.domain.shapes import ConvertedCsv, ConvertedDeepfaune


router = APIRouter(prefix="/api/convert", tags=["convert"], route_class=DishkaSyncRoute)


@router.post("/deepfaune", response_model=DeepfauneConvertedAnswer,
            response_model_exclude_unset=True)
def convert_deepfaune(req: DeepfauneConvertRequest, camtrap: FromDishka[CamtrapService]) -> ConvertedDeepfaune:
    """Convert a DeepFaune CSV to CamtrapDP format.

    Returns the path to the generated CamtrapDP directory so the caller can
    inspect it with ``/api/fs/inspect`` and continue the normal setup flow.
    """
    return camtrap.convert_deepfaune_file(req.csv_path, req.min_score)


@router.post("/csv", response_model=CsvConvertedAnswer,
            response_model_exclude_unset=True)
def convert_csv(req: CsvConvertRequest, camtrap: FromDishka[CamtrapService]) -> ConvertedCsv:
    """Convert any classifier CSV to CamtrapDP using user-supplied column mapping."""
    return camtrap.convert_csv_file(
        req.csv_path, req.col_filename, req.col_datetime, req.col_label, req.col_score, req.col_site, req.species_map,
    )
