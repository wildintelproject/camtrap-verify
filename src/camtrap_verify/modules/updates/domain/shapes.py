"""The shapes the updates ports answer with: the keys of each dict and the kind of each."""
from typing import NotRequired, TypedDict


class Version(TypedDict):
    """The running version and the latest release."""

    current: str
    latest: str | None
    update_available: bool
    release_url: str | None
    error: NotRequired[str | None]
