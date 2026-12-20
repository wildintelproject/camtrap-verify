"""The shapes the workflow ports answer with: the keys of each dict and the kind of each."""
from typing import Literal, NotRequired, TypedDict

from camtrap_verify.modules.sessions.domain.shapes import RelinkStatus, SessionConfig


class SetUp(TypedDict):
    """A new session."""

    ok: bool
    session_dir: str
    n_candidates: int
    n_combos: int


class RoundSaved(TypedDict):
    """What a saved round leaves to do."""

    success: bool
    saved: int
    done: bool
    pending: int
    next_iteration: int | None
    remaining: int


class PendingSettled(TypedDict):
    """What the verdict on the pending cells settled."""

    success: bool
    confirmed: int
    rejected: int
    pending: int


class Reopened(TypedDict):
    """A round opened again."""

    success: bool
    iteration: int
    restored: int


class CrossSpecies(TypedDict):
    """A target species at one site and occasion."""

    scientificName: str
    species_safe: str
    status: Literal["none", "cross", "confirmed"]
    has_candidates: bool
    mediaID: NotRequired[object]
    observationID: NotRequired[object]
    source: NotRequired[object]


class CrossAdded(TypedDict):
    """A confirmation taken from a photo of another species."""

    success: bool
    key: str
    added: bool


class CrossRemoved(TypedDict):
    """Confirmations taken away."""

    success: bool
    removed: int


class OpenedSession(TypedDict):
    """The session that was opened."""

    ok: bool
    session_dir: str
    config: SessionConfig | None
    relink: RelinkStatus


class Relinked(TypedDict):
    """The session pointing at its data."""

    ok: bool
    relink: RelinkStatus
