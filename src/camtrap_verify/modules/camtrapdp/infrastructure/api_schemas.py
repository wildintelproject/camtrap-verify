"""What the conversion routes are asked and answer."""
from pydantic import BaseModel

from camtrap_verify.shared.answers import ExactAnswer


class DeepfauneConvertRequest(BaseModel):
    csv_path: str
    min_score: float = 0.0


class CsvConvertRequest(BaseModel):
    csv_path: str
    col_filename: str
    col_datetime: str
    col_label: str
    col_score: str | None = None
    col_site: str | None = None
    species_map: dict[str, str] = {}


class InspectAnswer(ExactAnswer):
    species: list[str]
    study_start: str | None
    study_end: str | None
    datapackage_errors: list[str] | None
    vernacular_names: dict[str, dict[str, str]]


class DeepfauneConvertedAnswer(ExactAnswer):
    camtrap_dir: str
    label_col: str
    score_col: str


class CsvConvertedAnswer(ExactAnswer):
    camtrap_dir: str
