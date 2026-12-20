"""The contract of the workflow module: the actions that change what has been decided."""
from abc import ABC, abstractmethod
from dataclasses import dataclass, field

from camtrap_verify.modules.workflow.domain.shapes import CrossAdded, CrossRemoved, CrossSpecies, OpenedSession, PendingSettled, Relinked, Reopened, RoundSaved, SetUp


@dataclass
class SetupParams:
    """What the user chose for a new session; kept in ``config.json`` in this order."""

    camtrap_dir: str
    image_base_dir: str
    flat_search: bool
    output_dir: str
    target_species: list[str]
    study_start: str
    study_end: str
    occasion_days: int
    occasion_hours: int
    total_iterations: int
    gap_seconds: int
    min_score: float
    session_name: str
    min_score_by_species: dict[str, float]
    review_order: str
    include_burst_context: bool
    classified_by: str
    extended_confirmation: bool
    record_rejection_species: bool
    review_idle_seconds: int


@dataclass
class RoundDecisions:
    """The verdicts of one round."""

    species: str
    iteration: int
    confirmed: list[str]
    unsure: list[str] = field(default_factory=list)
    corrections: dict[str, str] = field(default_factory=dict)
    decision_times: dict[str, int] = field(default_factory=dict)


class WorkflowService(ABC):
    """Each action saves what was decided and brings the derived files up to date (or marks them stale)."""

    @abstractmethod
    def setup(self, params: SetupParams) -> SetUp:
        """Make a new session from a Camtrap DP folder."""

    @abstractmethod
    def save_round(self, round_: RoundDecisions) -> RoundSaved:
        """Keep the verdicts of a round and say what comes next."""

    @abstractmethod
    def replace_species_decisions(self, species_safe: str, confirmed_keys: list[str]) -> int:
        """Replace all the decisions of a species with a corrected set."""

    @abstractmethod
    def settle_pending(self, species_safe: str, confirmed_ids: list[str], rejected_keys: list[str]) -> PendingSettled:
        """Apply an expert's verdict on pending cells."""

    @abstractmethod
    def reopen_last_round(self, species_safe: str) -> Reopened:
        """Re-open the last finished round of a species."""

    @abstractmethod
    def cross_status(self, site_id: str, occasion: int) -> list[CrossSpecies]:
        """State of every target species at one site and occasion."""

    @abstractmethod
    def add_cross(self, species: str, site_id: str, occasion: int, media_id: str, observation_id: str,
                  source_species: str) -> CrossAdded:
        """Confirm another species from a photo."""

    @abstractmethod
    def remove_cross(self, species: str, site_id: str, occasion: int) -> CrossRemoved:
        """Undo it."""

    @abstractmethod
    def set_classified_by(self, value: str) -> str:
        """Change who is credited in the verified package."""

    @abstractmethod
    def load_session(self, session_dir: str) -> OpenedSession:
        """Open a session folder, relinking its data if it moved."""

    @abstractmethod
    def import_session(self, zip_path: str) -> OpenedSession:
        """Open an exported session."""

    @abstractmethod
    def relink_session(self, camtrap_dir: str, image_base_dir: str, flat_search: bool) -> Relinked:
        """Point the session at its data on this computer."""
