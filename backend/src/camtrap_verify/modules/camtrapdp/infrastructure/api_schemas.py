"""What the conversion routes are asked."""
from pydantic import BaseModel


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
