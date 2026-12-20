"""The contract of the review module."""
from abc import ABC, abstractmethod
from typing import Optional

from camtrap_verify.modules.review.domain.shapes import GalleryEvent, RoundVerdicts, SavedProgress, SpeciesProgress, Taxa


class ReviewService(ABC):
    """What the reviewer sees and records, without touching the derived results (see the workflow module)."""

    @abstractmethod
    def species_list(self) -> list[SpeciesProgress]:
        """Progress and thumbnails of each species."""

    @abstractmethod
    def events(self, species_safe: str, iteration: int) -> list[GalleryEvent]:
        """Cards of a round."""

    @abstractmethod
    def review_events(self, species_safe: str) -> list[GalleryEvent]:
        """Every cell of a finished species with its status."""

    @abstractmethod
    def pending_events(self, species_safe: str) -> list[GalleryEvent]:
        """Cells pending expert review."""

    @abstractmethod
    def decisions(self, species: str, iteration: int) -> RoundVerdicts:
        """What was decided in a round."""

    @abstractmethod
    def taxa(self) -> Taxa:
        """Taxa of the dataset, for the "actual species" suggestions."""

    @abstractmethod
    def rejected(self) -> list[str]:
        """Photos removed by hand."""

    @abstractmethod
    def reject_burst(self, media_id: str) -> list[str]:
        """Remove every photo of the detection event of this one."""

    @abstractmethod
    def unreject(self, media_ids: list[str]) -> None:
        """Put photos back."""

    @abstractmethod
    def progress(self, species_safe: str, mode: Optional[str], iteration: Optional[int]) -> Optional[SavedProgress]:
        """Saved progress of an unfinished round or of the pending view."""

    @abstractmethod
    def save_progress(self, species_safe: str, mode: str, iteration: int, decisions: dict[str, str], chosen_rep: dict[str, str],
                      corrections: dict[str, str], decision_times: dict[str, int]) -> str:
        """Keep the decisions made so far; returns when."""
