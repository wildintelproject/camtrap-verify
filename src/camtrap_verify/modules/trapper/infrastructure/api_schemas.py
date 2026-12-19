"""What the Trapper routes are asked and answer."""
from pydantic import BaseModel

from camtrap_verify.shared.answers import Document, ExactAnswer


class TrapperLoginRequest(BaseModel):
    url: str
    username: str
    password: str
    verify_ssl: bool = True      # False: the server has a self-signed certificate (or from an unknown authority)


class TrapperGenerateRequest(BaseModel):
    classification_project_pk: int
    output_dir: str
    clear_cache: bool = False


class TrapperLoginAnswer(ExactAnswer):
    ok: bool
    base_url: str
    research_projects_count: int


class TrapperProjectsAnswer(ExactAnswer):
    results: list[Document]


class GenerationStartedAnswer(ExactAnswer):
    task_id: str


class GenerationStatusAnswer(ExactAnswer):
    status: str
    path: str | None
    error: str | None
