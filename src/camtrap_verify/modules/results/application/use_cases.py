"""The results contract over the active session."""
from typing import cast
import logging
from datetime import datetime
from pathlib import Path

from camtrap_verify.modules.camtrapdp.domain.ports import CamtrapService
from camtrap_verify.modules.results.domain.effort import (
    build_false_positive_sources,
    build_review_effort,
    build_species_effort,
)
from camtrap_verify.modules.results.domain.histories import build_occupancy_inputs
from camtrap_verify.modules.results.domain.occupancy import fit_naive_vs_verified
from camtrap_verify.modules.results.domain.ports import FileManager, ResultsService, SessionArchiver, VerifiedPackage
from camtrap_verify.modules.results.domain.summary import summarize
from camtrap_verify.modules.review.domain.decisions import rounds_completed
from camtrap_verify.modules.review.domain.log import load_rejection_corrections, load_review_log
from camtrap_verify.modules.sessions.domain.ports import SessionService
from camtrap_verify.modules.sessions.domain.records import EXPORT_STALE_MARKER, OUTPUTS_STALE_MARKER
from camtrap_verify.shared.errors import AppError, NoSession
from camtrap_verify.modules.results.domain.shapes import OccupancyFit, OpenedFolder, ResultsSummary

logger = logging.getLogger(__name__)


class ResultsUseCases(ResultsService):
    def __init__(self, session: SessionService, camtrap: CamtrapService, package: VerifiedPackage,
                 archiver: SessionArchiver, file_manager: FileManager) -> None:
        self._session = session
        self._camtrap = camtrap
        self._package = package
        self._archiver = archiver
        self._file_manager = file_manager

    def _write_package(self) -> None:
        """Rewrites the whole observations table from the current decisions."""
        p = self._session.paths()
        config = self._session.loaded_config()
        corr = load_rejection_corrections(self._session.tables())
        self._package.write(
            Path(cast(str, config["camtrap_dir"])), p["camtrap_out"], self._session.decisions(),
            classified_by_label=cast(str, config.get("classified_by", "expert_review")),
            extended_confirmation=bool(config.get("extended_confirmation", False)),
            candidates=self._session.loaded_candidates(),
            corrections=dict(zip(corr["observationID"], corr["actual_species"])) if not corr.empty else {},
        )
        self._session.unmark(EXPORT_STALE_MARKER)

    def mark_stale(self) -> None:
        """For actions that must answer at once, like confirming another species from a photo: rebuilding the
        histories and fits of every species takes seconds on a long study."""
        if self._session.session_dir() is not None:
            self._session.mark(OUTPUTS_STALE_MARKER, datetime.now().isoformat())
            self._session.mark(EXPORT_STALE_MARKER)

    def ensure_fresh(self) -> None:
        """Saving a round only marks the verified package stale (rewriting the whole observations table is
        the slowest step on a large archive); it is rebuilt here. A session imported from another computer
        has no derived files yet: everything is rebuilt."""
        if self._session.session_dir() is None or self._session.config() is None:
            return
        if self._session.marked(OUTPUTS_STALE_MARKER) or not self._session.has_outputs():
            logger.info("Rebuilding every output (stale or missing)")
            self.rebuild(export=True)
        elif self._session.marked(EXPORT_STALE_MARKER) or not self._package.exists(self._session.paths()["camtrap_out"]):
            logger.info("Rebuilding the verified CamtrapDP (stale)")
            self._write_package()

    def rebuild(self, export: bool = True) -> None:
        logger.info("Rebuilding output files")
        config = self._session.loaded_config()
        candidates = self._session.loaded_candidates()
        session, decisions, outputs = self._session.tables(), self._session.decisions(), self._session.outputs()

        if "archive_stats" not in config:                      # a session made before they were stored: once
            stats = self._camtrap.archive_stats(config)
            if stats:
                config["archive_stats"] = stats
                self._session.save_config()
        # Out of date until the last of them is written: a failure on the way leaves them to be made again.
        self._session.mark(OUTPUTS_STALE_MARKER, datetime.now().isoformat())
        if export:
            self._write_package()
        else:
            self._session.mark(EXPORT_STALE_MARKER)
        build_occupancy_inputs(candidates, decisions, config,
                               self._camtrap.deployments(Path(cast(str, config["camtrap_dir"]))), outputs)
        build_review_effort(candidates, decisions, config, self._camtrap.archive_stats(config), outputs)
        exclusions = session.read("min_score_exclusions.csv", dtype=None) \
            if session.has("min_score_exclusions.csv") else None
        effort = build_species_effort(
            candidates, decisions, outputs, rounds_completed(decisions),
            exclusions=exclusions,
            review_log=load_review_log(session),
            idle_seconds=int(cast(int, config.get("review_idle_seconds", 120))),
        )
        build_false_positive_sources(effort, decisions, session, outputs)
        # Also with occasions in hours; Results and the manual caution that the estimate is not
        # meaningful when the occasions are hours of the same day.
        fit_naive_vs_verified(outputs, cast("list[str]", config.get("target_species", [])))
        self._session.unmark(OUTPUTS_STALE_MARKER)
        logger.info("Output files rebuilt successfully")

    def summary(self) -> ResultsSummary:
        candidates = self._session.candidates()
        if candidates is None:
            raise NoSession(400, "Aún no hay sesión activa.")
        logger.info("Computing results for %d candidate rows", len(candidates))
        self.ensure_fresh()
        p = self._session.paths()
        totals = summarize(candidates, self._session.config() or {}, self._session.tables(),
                           self._session.decisions(), self._session.outputs())
        generated, fabricated = self._package.marker(p["camtrap_out"])
        return {
            "session_dir":     str(self._session.session_dir()),
            "output_dir":      str(p["camtrap_out"]),
            "occupancy_dir":   str(p["occupancy_out"]),
            "datapackage_generated":         generated,
            "datapackage_fabricated_fields": fabricated,
            **totals,
        }

    def occupancy(self) -> list[OccupancyFit]:
        self.ensure_fresh()                 # an imported session has no histories until they are rebuilt
        outputs = self._session.outputs()
        if outputs.has("occupancy_fit.csv"):
            df = outputs.read("occupancy_fit.csv", dtype=None)
            return cast("list[OccupancyFit]", df.where(df.notna(), None).to_dict(orient="records"))
        config = self._session.config()
        if config is None:
            raise NoSession(400, "No hay sesión activa.")
        results = fit_naive_vs_verified(outputs, cast("list[str]", config.get("target_species", [])))
        if not results:
            raise AppError(404, "No se encontraron historiales de detección. Ejecuta primero una sesión completa.")
        return cast("list[OccupancyFit]", results)

    def archive(self) -> tuple[str, Path]:
        sd = self._session.session_dir()
        if sd is None:
            raise NoSession(400, "No hay sesión activa.")
        self.ensure_fresh()
        return f"wildintel-camtrap-verify-{sd.name}", self._archiver.archive(sd)

    def open_folder(self) -> OpenedFolder:
        sd = self._session.session_dir()
        if sd is None:
            raise NoSession(400, "No hay sesión activa.")
        self.ensure_fresh()
        folder = str(sd)
        logger.info("Opening session folder: %s", folder)
        return {"ok": self._file_manager.show(folder), "path": folder}
