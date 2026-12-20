"""A Camtrap DP folder on disk."""
import logging
from datetime import datetime
import json
from pathlib import Path
from typing import Optional

import pandas as pd

from camtrap_verify.modules.camtrapdp.domain.ports import CamtrapFolders
from camtrap_verify.modules.camtrapdp.infrastructure.conversions import (
    deepfaune_to_camtrapdp,
    generic_csv_to_camtrapdp,
)
from camtrap_verify.modules.camtrapdp.domain.records import (
    DEEPFAUNE_LABEL_MAP,
    WORKFLOW_MEDIA_COLUMNS,
    WORKFLOW_OBS_COLUMNS,
    dedupe_observation_ids,
)

logger = logging.getLogger(__name__)


def find_datapackage(camtrap_dir: Path) -> Optional[Path]:
    """Return the path to ``datapackage.json`` if present, at the root or one subdir down.

    One level of subdirectory is checked because a Trapper ZIP extracts into
    a named subfolder.
    """
    if not camtrap_dir.exists() or not camtrap_dir.is_dir():
        return None
    for base in (camtrap_dir, *[d for d in camtrap_dir.iterdir() if d.is_dir()]):
        candidate = base / "datapackage.json"
        if candidate.exists():
            return candidate
    return None


def resolve_camtrapdp_resource(camtrap_dir: Path, name: str) -> Optional[Path]:
    """Locate one of the CamtrapDP tables (``deployments``, ``media`` or ``observations``).

    When a ``datapackage.json`` is present, the Data Package spec requires
    each resource to declare where its data lives via ``path`` -- so that's
    used first, resolved relative to the datapackage.json's own directory
    (not necessarily ``camtrap_dir`` itself, since it may be one subdir
    down). This is what lets non-standard file names (e.g. a Trapper export
    named ``deployments.csv.gz`` or something else entirely) still be found.

    Falls back to the ``{name}.csv`` / ``{name}.csv.gz`` naming convention
    (checked at ``camtrap_dir``'s root or one subdir down) when there's no
    datapackage.json, the resource is missing from it, or its declared path
    doesn't actually exist on disk.
    """
    dp_path = find_datapackage(camtrap_dir)
    if dp_path is not None:
        try:
            descriptor = json.loads(dp_path.read_text())
        except (ValueError, OSError):
            logger.warning("Failed to read %s while resolving resource %r", dp_path, name)
        else:
            # Whatever is not written as a data package says is left out: the file names are looked for below.
            resources = descriptor.get("resources") if isinstance(descriptor, dict) else None
            for resource in resources if isinstance(resources, list) else []:
                if isinstance(resource, dict) and resource.get("name") == name:
                    path = resource.get("path")
                    if isinstance(path, str):
                        candidate = (dp_path.parent / path).resolve()
                        if candidate.exists():
                            return candidate
                    break

    if not camtrap_dir.exists() or not camtrap_dir.is_dir():
        return None
    for base in (camtrap_dir, *[d for d in camtrap_dir.iterdir() if d.is_dir()]):
        for suffix in ("csv", "csv.gz"):
            candidate = base / f"{name}.{suffix}"
            if candidate.exists():
                return candidate
    return None


def load_camtrapdp(
    camtrap_dir: Path, minimal: bool = False,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Read the three core CamtrapDP tables from a directory.

    All columns are kept as ``str`` to avoid silent type coercions on IDs.
    File locations are resolved via :func:`resolve_camtrapdp_resource`, so a
    ``datapackage.json`` declaring non-standard file names (or ``.csv.gz``
    compression) is honoured; missing tables raise the same
    ``FileNotFoundError`` pandas would for a plain ``{name}.csv`` lookup.

    Args:
        camtrap_dir: Path to the directory containing ``deployments.csv``,
            ``media.csv`` and ``observations.csv`` (or a ``datapackage.json``
            pointing at differently-named equivalents).
        minimal: Read only the columns of ``media.csv`` and ``observations.csv`` that building the
            candidates needs (:data:`WORKFLOW_MEDIA_COLUMNS`, :data:`WORKFLOW_OBS_COLUMNS`). The
            default reads everything, as the verified export and the converters need.

    Returns:
        Tuple of ``(deployments, media, observations)`` DataFrames.
    """
    def _load(name: str, wanted: Optional[frozenset] = None) -> pd.DataFrame:
        path = resolve_camtrapdp_resource(camtrap_dir, name)
        if path is None:
            path = camtrap_dir / f"{name}.csv"  # let pandas raise a familiar error
        if wanted is None:
            return pd.read_csv(path, dtype=str)
        return pd.read_csv(path, dtype=str, usecols=lambda c: c in wanted)

    dep = _load("deployments")
    med = _load("media", WORKFLOW_MEDIA_COLUMNS if minimal else None)
    obs = _load("observations", WORKFLOW_OBS_COLUMNS if minimal else None)
    if "fileName" not in med.columns:
        med["fileName"] = med["filePath"].apply(
            lambda x: Path(str(x)).name if pd.notna(x) else ""
        )
    return dep, med, dedupe_observation_ids(obs)


VALIDATION_ROW_LIMIT = 50_000


def validate_camtrapdp_datapackage(datapackage_path: Path) -> list[str]:
    """Validate a ``datapackage.json`` with ``frictionless``, as its own CLI does.

    Checks the descriptor is well-formed and that each declared resource's
    data matches its own schema (types, required fields, missing files).
    Returns a list of human-readable error strings (empty when valid). This
    only applies to a *pre-existing* CamtrapDP package (e.g. from Trapper or
    another tool) that already ships a ``datapackage.json`` -- packages this
    app generates itself from a DeepFaune/generic CSV don't have one yet, so
    callers should skip validation rather than treat its absence as an error.
    """
    import frictionless

    # Only the first rows of each table are checked: validation runs at about 25 k rows/s, so the
    # whole observations table of a large archive would take minutes for no extra information.
    report = frictionless.validate(str(datapackage_path), limit_rows=VALIDATION_ROW_LIMIT)
    if report.valid:
        return []

    def _describe(err) -> str:
        # Some error types (e.g. missing-label) leave .note empty and put the
        # actual detail in .message instead.
        return err.note or err.message or err.title

    errors = [_describe(err) for err in report.errors]
    for task in report.tasks:
        for err in task.errors:
            row, field = getattr(err, "row_number", None), getattr(err, "field_name", None)
            detail = _describe(err)
            if row is not None and field is not None:
                errors.append(f"{task.name}: fila {row}, campo '{field}': {detail}")
            else:
                errors.append(f"{task.name}: {detail}")
    return errors


def dataset_fingerprint(camtrap_dir: Path) -> Optional[str]:
    """Content hash of a CamtrapDP's deployments table, or None if it cannot be read.

    It identifies "the same dataset" across computers regardless of where it is stored, so a
    session imported from another computer can find the data folder automatically when this
    computer already used the same dataset in another session.
    """
    import hashlib

    dep = resolve_camtrapdp_resource(Path(camtrap_dir), "deployments")
    if dep is None:
        return None
    try:
        return hashlib.sha1(dep.read_bytes()).hexdigest()
    except OSError:
        return None


class DiskCamtrapFolders(CamtrapFolders):
    """Camtrap DP folders on this computer."""

    def read_resource(self, camtrap_dir: Path, name: str) -> Optional[pd.DataFrame]:
        path = resolve_camtrapdp_resource(camtrap_dir, name)
        if path is None:
            return None
        return pd.read_csv(path, dtype=str, compression="gzip" if path.name.endswith(".gz") else None)

    def read_csv(self, path: Path) -> pd.DataFrame:
        return pd.read_csv(path, dtype=str)

    def is_file(self, path: Path) -> bool:
        return path.is_file()

    def exists(self, path: Path) -> bool:
        return path.exists()

    def conversion_dir(self, prefix: str) -> Path:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        base = Path.home() / "Documents" / "camtrap_verify" / "conversions"
        base.mkdir(parents=True, exist_ok=True)
        folder, n = base / f"{prefix}_{ts}", 1
        while True:
            try:
                folder.mkdir()          # fails when it is taken: never write over another conversion
                return folder
            except FileExistsError:
                n += 1
                folder = base / f"{prefix}_{ts}_{n}"

    def resource(self, camtrap_dir: Path, name: str) -> Optional[Path]:
        return resolve_camtrapdp_resource(camtrap_dir, name)

    def datapackage(self, camtrap_dir: Path) -> Optional[Path]:
        return find_datapackage(camtrap_dir)

    def load(self, camtrap_dir: Path, minimal: bool = False) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
        return load_camtrapdp(camtrap_dir, minimal=minimal)

    def deployments(self, camtrap_dir: Path) -> Optional[pd.DataFrame]:
        path = resolve_camtrapdp_resource(camtrap_dir, "deployments")
        return None if path is None else pd.read_csv(path, dtype=str)

    def validate(self, datapackage_path: Path) -> list[str]:
        return validate_camtrapdp_datapackage(datapackage_path)

    def read_descriptor(self, datapackage_path: Path) -> object:
        try:
            return json.loads(datapackage_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    def full_path(self, camtrap_dir: Path) -> Path:
        return camtrap_dir.resolve()

    def fingerprint(self, camtrap_dir: Path) -> Optional[str]:
        return dataset_fingerprint(camtrap_dir)

    def observed_species(self, camtrap_dir: Path) -> Optional[pd.DataFrame]:
        path = resolve_camtrapdp_resource(camtrap_dir, "observations")
        if path is None:
            return None
        return pd.read_csv(path, dtype=str, usecols=lambda c: c == "scientificName")

    def convert_deepfaune(self, df: pd.DataFrame, out_dir: Path, label_col: str, score_col: str, min_score: float) -> None:
        deepfaune_to_camtrapdp(df=df, species_map=DEEPFAUNE_LABEL_MAP, out_dir=out_dir, label_col=label_col,
                               score_col=score_col, min_score=min_score)

    def convert_csv(self, df: pd.DataFrame, out_dir: Path, *, col_filename: str, col_datetime: str, col_label: str,
                    col_score: Optional[str], col_site: Optional[str], species_map: dict[str, str]) -> None:
        generic_csv_to_camtrapdp(df=df, out_dir=out_dir, col_filename=col_filename, col_datetime=col_datetime,
                                 col_label=col_label, col_score=col_score, col_site=col_site, species_map=species_map)
