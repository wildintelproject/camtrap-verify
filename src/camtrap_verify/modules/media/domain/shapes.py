"""The shapes the media ports answer with: the keys of each dict and the kind of each."""
from typing import TypedDict


class AmbiguousFile(TypedDict):
    """A photo whose file name is found in several places."""

    mediaID: str
    fileName: str
    deploymentID: str
    candidates: list[str]


class ImageCheck(TypedDict):
    """Which photos of a dataset are reachable."""

    total: int
    missing: int
    permission_denied: int
    examples: list[str]
    ambiguous: list[AmbiguousFile]
