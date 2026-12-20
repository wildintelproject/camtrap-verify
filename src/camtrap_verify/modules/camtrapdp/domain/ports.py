"""The contract of the Camtrap DP module and what it needs from outside."""
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Optional

import pandas as pd

from camtrap_verify.modules.camtrapdp.domain.shapes import StatsConfig, ArchiveStats, ConvertedCsv, ConvertedDeepfaune, Inspection


class CamtrapService(ABC):
    """Camtrap DP packages: looking into them, reading them and making them."""

    @abstractmethod
    def read_resource(self, camtrap_dir: Path, name: str) -> Optional[pd.DataFrame]:
        """A resource as text (plain or gzipped), or None when there is none."""

    @abstractmethod
    def folder_exists(self, camtrap_dir: Path) -> bool:
        """Whether that folder (or file) is there."""

    @abstractmethod
    def full_path(self, camtrap_dir: Path) -> Path:
        """The folder named from the root of the disk, with links and ``..`` followed."""

    @abstractmethod
    def resource(self, camtrap_dir: Path, name: str) -> Optional[Path]:
        """File of the resource ``name`` (``deployments``, ``media``, ``observations``), or None."""

    @abstractmethod
    def datapackage(self, camtrap_dir: Path) -> Optional[Path]:
        """The package descriptor of the folder, or None."""

    @abstractmethod
    def load(self, camtrap_dir: Path, minimal: bool = False) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
        """Deployments, media and observations; ``minimal`` reads only the columns the review needs."""

    @abstractmethod
    def deployments(self, camtrap_dir: Path) -> Optional[pd.DataFrame]:
        """The deployments table as text, or None when it cannot be found."""

    @abstractmethod
    def validate(self, datapackage_path: Path) -> list[str]:
        """Problems of the package according to its descriptor."""

    @abstractmethod
    def fingerprint(self, camtrap_dir: Path) -> Optional[str]:
        """Hash that recognises the same dataset on another computer, or None."""

    @abstractmethod
    def observed_species(self, camtrap_dir: Path) -> Optional[pd.DataFrame]:
        """The ``scientificName`` column of the observations, or None when it cannot be read."""

    @abstractmethod
    def inspect(self, path: str) -> Inspection:
        """Species, date range and descriptor problems of a folder."""

    @abstractmethod
    def convert_deepfaune_file(self, csv_path: str, min_score: float) -> ConvertedDeepfaune:
        """Make a Camtrap DP folder from a DeepFaune CSV."""

    @abstractmethod
    def convert_csv_file(self, csv_path: str, col_filename: str, col_datetime: str, col_label: str,
                         col_score: Optional[str], col_site: Optional[str], species_map: dict[str, str]) -> ConvertedCsv:
        """Make a Camtrap DP folder from any classifier CSV."""

    @abstractmethod
    def archive_stats(self, config: StatsConfig) -> ArchiveStats:
        """Size of the classified archive of a session ({} when the data cannot be read)."""

class CamtrapFolders(ABC):
    """What the module needs from the disk."""

    @abstractmethod
    def full_path(self, camtrap_dir: Path) -> Path:
        """The folder named from the root of the disk, with links and ``..`` followed."""

    @abstractmethod
    def read_resource(self, camtrap_dir: Path, name: str) -> Optional[pd.DataFrame]:
        """A resource as text (plain or gzipped), or None when there is none."""

    @abstractmethod
    def read_descriptor(self, datapackage_path: Path) -> object:
        """What the package descriptor says, or None when it cannot be read."""

    @abstractmethod
    def read_csv(self, path: Path) -> pd.DataFrame:
        """A classifier CSV as text."""

    @abstractmethod
    def is_file(self, path: Path) -> bool:
        """Whether that file is there."""

    @abstractmethod
    def exists(self, path: Path) -> bool:
        """Whether something is there."""

    @abstractmethod
    def conversion_dir(self, prefix: str) -> Path:
        """A new, empty folder for a converted dataset, made here so that no other conversion takes it."""

    @abstractmethod
    def resource(self, camtrap_dir: Path, name: str) -> Optional[Path]:
        """File of the resource ``name`` (``deployments``, ``media``, ``observations``), or None."""

    @abstractmethod
    def datapackage(self, camtrap_dir: Path) -> Optional[Path]:
        """The package descriptor of the folder, or None."""

    @abstractmethod
    def load(self, camtrap_dir: Path, minimal: bool = False) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
        """Deployments, media and observations; ``minimal`` reads only the columns the review needs."""

    @abstractmethod
    def deployments(self, camtrap_dir: Path) -> Optional[pd.DataFrame]:
        """The deployments table as text, or None when it cannot be found."""

    @abstractmethod
    def validate(self, datapackage_path: Path) -> list[str]:
        """Problems of the package according to its descriptor."""

    @abstractmethod
    def fingerprint(self, camtrap_dir: Path) -> Optional[str]:
        """Hash that recognises the same dataset on another computer, or None."""

    @abstractmethod
    def convert_deepfaune(self, df: pd.DataFrame, out_dir: Path, label_col: str, score_col: str, min_score: float) -> None:
        """Write a DeepFaune CSV as a Camtrap DP folder."""

    @abstractmethod
    def convert_csv(self, df: pd.DataFrame, out_dir: Path, *, col_filename: str, col_datetime: str, col_label: str,
                    col_score: Optional[str], col_site: Optional[str], species_map: dict[str, str]) -> None:
        """Write any classifier CSV as a Camtrap DP folder, with the column names given."""

    @abstractmethod
    def observed_species(self, camtrap_dir: Path) -> Optional[pd.DataFrame]:
        """The ``scientificName`` column of the observations, or None when it cannot be read."""
