"""Writing camtrap_dp_verified/."""
import json
import logging
import shutil
from pathlib import Path
from typing import Optional

import pandas as pd

from camtrap_verify.modules.camtrapdp.domain.datapackage import generate_default_datapackage
from camtrap_verify.modules.camtrapdp.domain.ports import CamtrapService
from camtrap_verify.modules.results.domain.export import verified_observations
from camtrap_verify.modules.results.domain.ports import VerifiedPackage
from camtrap_verify.shared.tables import Tables

logger = logging.getLogger(__name__)


def export_verified_camtrapdp(
    camtrap: CamtrapService,
    camtrap_dir: Path,
    out_dir: Path,
    decisions: Tables,
    rejected_media: set,
    classified_by_label: str = "expert_review",
    extended_confirmation: bool = False,
    candidates: Optional["pd.DataFrame"] = None,
    corrections: Optional[dict[str, str]] = None,
) -> None:
    """Write ``camtrap_dp_verified/``, replicating R's ``update_metadata()`` + ``export_results()``.

    ``deployments.csv`` and ``media.csv`` are copied unchanged, as is
    ``datapackage.json`` when the source package has one (only the values in
    ``observations.csv`` change, not its schema, so the original descriptor
    still describes the exported package correctly). When the source has no
    ``datapackage.json`` -- e.g. it was converted from a DeepFaune/generic CSV,
    or it came from Trapper/elsewhere without one -- a best-effort default is
    generated instead via ``generate_default_datapackage()``, so the exported
    package is never missing the file outright; callers can check
    ``datapackage.json``'s ``wildintelGenerated.fabricatedFields`` to warn the
    user which parts are placeholders. In ``observations.csv`` the
    representative observation of each confirmed detection event is updated:
    ``classificationMethod='human'``,
    ``classificationProbability=1.0``, ``classifiedBy``, and
    ``classificationTimestamp`` (UTC). When ``extended_confirmation=True`` all
    observations that belong to the same burst as each confirmed representative
    are updated too. No ``verificationStatus`` column is added.

    Args:
        camtrap_dir: Source CamtrapDP directory.
        out_dir: Destination directory (created if absent).
        decisions: The decision tables.
        rejected_media: Set of manually rejected ``mediaID`` values (not used
            for the export itself, kept for API symmetry).
        classified_by_label: Value written to ``classifiedBy`` on confirmed
            observations. Defaults to ``'expert_review'``.
        extended_confirmation: When True, all observations in each confirmed
            burst (not just the representative) are updated. Requires
            ``candidates``.
        candidates: Candidate manifest DataFrame (needed when
            ``extended_confirmation=True``).
    """
    out_dir.mkdir(parents=True, exist_ok=True)

    # deployments y media se copian sin cambios, bajo su nombre real (para no
    # romper el path declarado en datapackage.json si éste se copia tal cual)
    for src in (
        camtrap.resource(camtrap_dir, "deployments"),
        camtrap.resource(camtrap_dir, "media"),
    ):
        if src is not None:
            shutil.copy2(src, out_dir / src.name)

    # Cargar deployments/media (para el datapackage.json) y observaciones originales
    dep, med, obs = camtrap.load(camtrap_dir)

    obs = verified_observations(
        obs, med, decisions, classified_by_label=classified_by_label, extended_confirmation=extended_confirmation,
        candidates=candidates, corrections=corrections,
    )
    obs.to_csv(out_dir / "observations.csv", index=False)

    dp_src = camtrap.datapackage(camtrap_dir)
    if dp_src is not None:
        shutil.copy2(dp_src, out_dir / "datapackage.json")
    else:
        descriptor = generate_default_datapackage(dep, med, obs)
        (out_dir / "datapackage.json").write_text(json.dumps(descriptor, indent=2))


class DiskVerifiedPackage(VerifiedPackage):
    """``camtrap_dp_verified/`` on this computer."""

    def __init__(self, camtrap: CamtrapService) -> None:
        self._camtrap = camtrap

    def write(self, camtrap_dir: Path, out_dir: Path, decisions: Tables, *, classified_by_label: str,
              extended_confirmation: bool, candidates: pd.DataFrame, corrections: dict[str, str]) -> None:
        export_verified_camtrapdp(
            self._camtrap, camtrap_dir, out_dir, decisions, set(), classified_by_label=classified_by_label,
            extended_confirmation=extended_confirmation, candidates=candidates, corrections=corrections,
        )

    def marker(self, out_dir: Path) -> tuple[bool, list[str]]:
        dp_path = out_dir / "datapackage.json"
        if not dp_path.exists():
            return False, []
        try:
            marker = json.loads(dp_path.read_text()).get("wildintelGenerated")
        except (OSError, ValueError):
            logger.exception("Failed to read %s", dp_path)
            return False, []
        if not marker:
            return False, []
        return True, marker.get("fabricatedFields", [])

    def exists(self, out_dir: Path) -> bool:
        return out_dir.exists()
