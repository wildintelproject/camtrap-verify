"""The shapes the trapper ports answer with: the keys of each dict and the kind of each."""
from typing import TypedDict


class Login(TypedDict):
    """The server that was logged in to."""

    ok: bool
    base_url: str
    research_projects_count: int


class GenerationStatus(TypedDict):
    """Where the generation of a package stands."""

    status: str
    path: str | None
    error: str | None


# A project as Trapper sends it: its keys are the server's, so they are not named here.
TrapperProject = dict[str, object]
