"""What the session routes are asked and answer."""
from pydantic import BaseModel, Field

from camtrap_verify.shared.answers import Answer, Document, Scalar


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


class RelinkStatus(Answer):
    camtrap_dir_ok: bool
    images_ok: bool
    needs_relink: bool
    camtrap_dir: str
    image_base_dir: str
    flat_search: bool


class StateAnswer(Answer):
    ready: bool
    config: Document | None = None
    default_output_dir: str
    session_dir: str | None = None
    relink: RelinkStatus | None = None


class SessionNameAnswer(Answer):
    session_dir: str
    session_name: str


class RecentSession(Answer):
    session_dir: str
    last_opened: str
    session_name: Scalar
    target_species: list[str]
    study_start: Scalar
    study_end: Scalar
