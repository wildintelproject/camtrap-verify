"""The contract of the multiclassifier module."""
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from camtrap_verify.modules.multiclassifier.domain.config import ClassifierSource, PipelineConfig
from camtrap_verify.modules.multiclassifier.domain.records import Log
from camtrap_verify.modules.multiclassifier.domain.shapes import Defaults, GroupMemory, GroupProposal, Groups, Inventory, Job, JobStarted, RunSummary


@dataclass
class RunOptions:
    """How to combine, as chosen in the form."""

    date_start: str
    date_end: str
    occasion_days: int
    occasion_hours: int
    gap_seconds: int
    filter_mode: str
    cell_retention: float
    event_retention: float
    tie_break: str
    use_reference_in_output: bool
    strict_taxonomy: bool


class MulticlassifierService(ABC):
    """Several classifiers combined into one scored Camtrap DP, in the background."""

    @abstractmethod
    def defaults(self) -> Defaults:
        """Default output folder, shown in the form."""

    @abstractmethod
    def labels(self, classifiers: list[ClassifierSource], date_start: Optional[str],
               date_end: Optional[str]) -> Inventory:
        """Animal labels of each classifier on the study photos and the date range."""

    @abstractmethod
    def groups(self, species: list[str], labels: list[str]) -> GroupProposal:
        """Proposed groups, and what other labels meant the last time."""

    @abstractmethod
    def start(self, options: RunOptions, classifiers: list[ClassifierSource], groups: dict[str, list[str]],
              aliases: dict[str, str], media_source: Optional[str], output_dir: Optional[str],
              output_name: Optional[str]) -> JobStarted:
        """Start a combination; returns the job id and the output folder."""

    @abstractmethod
    def job(self, job_id: str) -> Job:
        """Progress of a combination."""


class Combiner(ABC):
    """The pipeline and the files around it."""

    @abstractmethod
    def is_dir(self, path: Path) -> bool:
        """Whether that folder is there."""

    @abstractmethod
    def is_file(self, path: Path) -> bool:
        """Whether that file is there."""

    @abstractmethod
    def has_table(self, folder: Path, name: str) -> bool:
        """Whether the folder has that Camtrap DP table."""

    @abstractmethod
    def default_output(self) -> Path:
        """Where the combined datasets are written unless another folder is chosen."""

    @abstractmethod
    def is_free(self, folder: Path) -> bool:
        """Whether nothing would be overwritten there."""

    @abstractmethod
    def make_writable(self, folder: Path) -> None:
        """Make the folder and check it can be written; raises OSError."""

    @abstractmethod
    def inventory(self, classifiers: list[ClassifierSource], date_start: Optional[str],
                  date_end: Optional[str]) -> Inventory:
        """Labels of each classifier."""

    @abstractmethod
    def propose(self, species: list[str], labels: list[str], remembered: dict[str, str]) -> Groups:
        """Groups for the chosen species."""

    @abstractmethod
    def read_memory(self) -> GroupMemory:
        """Groups and aliases chosen before ({} when there are none)."""

    @abstractmethod
    def write_memory(self, memory: GroupMemory) -> None:
        """Save them; raises OSError."""

    @abstractmethod
    def run(self, config: PipelineConfig, out_dir: Path, log: Log) -> RunSummary:
        """Run the pipeline and write the dataset."""
