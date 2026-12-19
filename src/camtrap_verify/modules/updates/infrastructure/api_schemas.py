"""What the updates routes are asked and answer."""
from camtrap_verify.shared.answers import ExactAnswer


class VersionAnswer(ExactAnswer):
    current: str
    latest: str | None
    update_available: bool
    release_url: str | None
    error: str | None = None
