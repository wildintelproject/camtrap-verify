"""The Camtrap DP contract over the folders it is given."""
import logging
from pathlib import Path
from typing import Optional, cast

import pandas as pd

from camtrap_verify.modules.camtrapdp.domain.ports import CamtrapFolders, CamtrapService
from camtrap_verify.modules.camtrapdp.domain.records import compute_archive_stats
from camtrap_verify.modules.camtrapdp.domain.sources import animal_species, date_range, detect_deepfaune_columns, vernacular_names
from camtrap_verify.shared.errors import AppError
from camtrap_verify.modules.camtrapdp.domain.shapes import StatsConfig, ArchiveStats, ConvertedCsv, ConvertedDeepfaune, Inspection

logger = logging.getLogger(__name__)


class CamtrapUseCases(CamtrapService):
    def __init__(self, folders: CamtrapFolders) -> None:
        self._folders = folders

    def read_resource(self, camtrap_dir: Path, name: str) -> Optional[pd.DataFrame]:
        return self._folders.read_resource(camtrap_dir, name)

    def folder_exists(self, camtrap_dir: Path) -> bool:
        return self._folders.exists(camtrap_dir)

    def full_path(self, camtrap_dir: Path) -> Path:
        return self._folders.full_path(camtrap_dir)

    def resource(self, camtrap_dir: Path, name: str) -> Optional[Path]:
        return self._folders.resource(camtrap_dir, name)

    def datapackage(self, camtrap_dir: Path) -> Optional[Path]:
        return self._folders.datapackage(camtrap_dir)

    def load(self, camtrap_dir: Path, minimal: bool = False) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
        return self._folders.load(camtrap_dir, minimal)

    def deployments(self, camtrap_dir: Path) -> Optional[pd.DataFrame]:
        return self._folders.deployments(camtrap_dir)

    def validate(self, datapackage_path: Path) -> list[str]:
        return self._folders.validate(datapackage_path)

    def fingerprint(self, camtrap_dir: Path) -> Optional[str]:
        return self._folders.fingerprint(camtrap_dir)

    def observed_species(self, camtrap_dir: Path) -> Optional[pd.DataFrame]:
        return self._folders.observed_species(camtrap_dir)

    def inspect(self, path: str) -> Inspection:
        logger.info("Inspecting CamtrapDP directory: %s", path)
        folder = Path(path)
        obs = self._folders.read_resource(folder, "observations")
        if obs is None:
            logger.warning("observations.csv not found in %s", path)
            raise AppError(400, f"No se encontró observations.csv en {path}")
        species = animal_species(obs)

        media = self._folders.read_resource(folder, "media")
        start_date, end_date = (None, None) if media is None else date_range(media)

        datapackage_errors: Optional[list[str]] = None
        names: dict[str, dict[str, str]] = {}
        dp_path = self._folders.datapackage(folder)
        if dp_path is not None:
            names = vernacular_names(self._folders.read_descriptor(dp_path))
            try:
                datapackage_errors = self._folders.validate(dp_path)
            except Exception:
                logger.exception("Failed to validate datapackage.json at %s", dp_path)

        logger.info("Inspect result: %d species, %s to %s", len(species), start_date, end_date)
        return {"species": species, "study_start": start_date, "study_end": end_date,
                "datapackage_errors": datapackage_errors, "vernacular_names": names}

    def _classifier_csv(self, csv_path: Path) -> pd.DataFrame:
        try:
            return self._folders.read_csv(csv_path)
        except Exception as exc:
            raise AppError(400, f"Error al leer el CSV: {exc}") from exc

    def convert_deepfaune_file(self, csv_path: str, min_score: float) -> ConvertedDeepfaune:
        source = Path(csv_path)
        if not self._folders.exists(source):
            raise AppError(400, f"No se encontró el fichero: {csv_path}")
        if not self._folders.is_file(source):
            raise AppError(400, f"La ruta no es un fichero: {csv_path}")
        df = self._classifier_csv(source)
        missing = {"filename", "date"} - set(df.columns)
        if missing:
            raise AppError(
                400,
                f"El CSV no contiene las columnas obligatorias: {sorted(missing)}. "
                f"Columnas disponibles: {sorted(df.columns)}",
            )
        try:
            label_col, score_col = detect_deepfaune_columns(df)
        except ValueError as exc:
            raise AppError(400, str(exc)) from exc
        out_dir = self._folders.conversion_dir("deepfaune")
        try:
            self._folders.convert_deepfaune(df, out_dir, label_col, score_col, min_score)
        except Exception as exc:
            logger.exception("Error converting DeepFaune CSV: %s", exc)
            raise AppError(500, f"Error en la conversión: {exc}") from exc
        logger.info("DeepFaune conversion complete: %s → %s (label_col=%s, score_col=%s)",
                    source, out_dir, label_col, score_col)
        return {"camtrap_dir": str(out_dir), "label_col": label_col, "score_col": score_col}

    def convert_csv_file(self, csv_path: str, col_filename: str, col_datetime: str, col_label: str,
                         col_score: Optional[str], col_site: Optional[str], species_map: dict[str, str]) -> ConvertedCsv:
        source = Path(csv_path)
        if not self._folders.exists(source) or not self._folders.is_file(source):
            raise AppError(400, f"No se encontró el fichero: {csv_path}")
        df = self._classifier_csv(source)
        missing = {col_filename, col_datetime, col_label} - set(df.columns)
        if missing:
            raise AppError(400, f"Columnas no encontradas en el CSV: {sorted(missing)}")
        out_dir = self._folders.conversion_dir("csv")
        try:
            self._folders.convert_csv(df, out_dir, col_filename=col_filename, col_datetime=col_datetime,
                                      col_label=col_label, col_score=col_score, col_site=col_site,
                                      species_map=species_map)
        except Exception as exc:
            logger.exception("Error converting custom CSV: %s", exc)
            raise AppError(500, f"Error en la conversión: {exc}") from exc
        logger.info("Custom CSV conversion complete: %s → %s", source, out_dir)
        return {"camtrap_dir": str(out_dir)}

    def archive_stats(self, config: StatsConfig) -> ArchiveStats:
        cached = config.get("archive_stats")
        if isinstance(cached, dict) and "total_observations" in cached:
            return cached
        try:
            names = self._folders.observed_species(Path(str(config.get("camtrap_dir", ""))))
        except (OSError, ValueError):          # pandas' ParserError is a ValueError
            names = None
        if names is None:
            return {}
        return compute_archive_stats(names, cast("list[str]", config.get("target_species", [])))

