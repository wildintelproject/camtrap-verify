"""What the session routes are asked."""
from pydantic import BaseModel, Field


class LoadSessionRequest(BaseModel):
    session_dir: str


class ImportSessionRequest(BaseModel):
    zip_path: str


class RelinkRequest(BaseModel):
    camtrap_dir: str
    image_base_dir: str = ""
    flat_search: bool = False


class ClassifiedByRequest(BaseModel):
    classified_by: str = Field("", max_length=200)   # empty: back to the default label


class RenameSessionRequest(BaseModel):
    session_dir: str = ""          # empty: the active session
    name: str = Field("", max_length=120)
