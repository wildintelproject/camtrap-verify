"""The workflow contract: sessions, review and results put to work together."""
from typing import cast
import logging
from dataclasses import asdict
from datetime import date, datetime
from pathlib import Path

import pandas as pd

from camtrap_verify.modules.workflow.domain.shapes import CrossSpecies
from camtrap_verify.modules.camtrapdp.domain.ports import CamtrapService
from camtrap_verify.modules.media.domain.ports import MediaService
from camtrap_verify.modules.results.domain.ports import ResultsService
from camtrap_verify.modules.review.domain.candidates import build_candidates, compute_min_score_exclusions
from camtrap_verify.modules.review.domain.decisions import (
    DECISION_COLUMNS,
    cell_states,
    confirmed_keys_set,
    confirmed_observations,
    cross_key,
    load_all_decisions,
    load_all_unsure,
    load_cross,
    remove_cross_confirmations,
    resolve_pending,
    rounds_completed,
    save_decisions,
    save_unsure,
    set_cross_confirmation,
)
from camtrap_verify.modules.review.domain.events import get_events
from camtrap_verify.modules.review.domain.log import (
    load_rejection_corrections,
    load_review_log,
    save_rejection_corrections,
    save_review_log,
)
from camtrap_verify.modules.review.domain.progress import clear_progress, save_progress
from camtrap_verify.modules.sessions.domain.ports import SessionLibraryService, SessionService
from camtrap_verify.modules.sessions.domain.records import clean_session_name
from camtrap_verify.modules.camtrapdp.domain.records import compute_archive_stats
from camtrap_verify.modules.workflow.domain.ports import RoundDecisions, SetupParams, WorkflowService
from camtrap_verify.shared.errors import AppError
from camtrap_verify.shared.text import sanitize
from camtrap_verify.modules.workflow.domain.shapes import CrossAdded, CrossRemoved, CrossSpecies, OpenedSession, PendingSettled, Relinked, Reopened, RoundSaved, SetUp

logger = logging.getLogger(__name__)


class WorkflowUseCases(WorkflowService):
    def __init__(self, session: SessionService, library: SessionLibraryService, results: ResultsService, camtrap: CamtrapService,
                 media: MediaService) -> None:
        self._session = session
        self._library = library
        self._results = results
        self._camtrap = camtrap
        self._media = media

    def setup(self, req: SetupParams) -> SetUp:
        """Execute the full setup workflow for a new session.

        The caller must verify that req.camtrap_dir exists before calling.

        Returns:
            Dict with ok, session_dir, n_candidates, n_combos.
        """
        logger.info("Starting setup: camtrap_dir=%s species=%s", req.camtrap_dir, req.target_species)
        camtrap_dir = Path(req.camtrap_dir)
        if not self._camtrap.folder_exists(camtrap_dir):
            logger.warning("camtrap_dir not found: %s", camtrap_dir)
            raise AppError(400, f"camtrap_dir no encontrado: {camtrap_dir}")
        self._media.forget()
        dep, med, obs = self._camtrap.load(camtrap_dir, minimal=True)

        if req.flat_search and req.image_base_dir:
            ambiguous = self._media.ambiguities(med, req.image_base_dir)
            if ambiguous:
                examples = ", ".join(str(a["fileName"]) for a in ambiguous[:5])
                logger.warning(
                    "Setup aborted: %d ambiguous flat-search match(es) under %s",
                    len(ambiguous), req.image_base_dir,
                )
                raise AppError(
                    400,
                    f"{len(ambiguous)} imagen(es) con nombre ambiguo bajo {req.image_base_dir} "
                    f"(el mismo nombre de archivo aparece en varias carpetas y deploymentID no "
                    f"lo distingue): {examples}. Corrige la estructura de carpetas o desactiva "
                    "la búsqueda en subcarpetas antes de continuar.",
                )

        candidates = build_candidates(
            dep, med, obs,
            target_species=req.target_species,
            study_start=date.fromisoformat(req.study_start),
            study_end=date.fromisoformat(req.study_end),
            occasion_days=req.occasion_days,
            total_iterations=req.total_iterations,
            gap_seconds=req.gap_seconds,
            include_burst_context=req.include_burst_context,
            min_score=req.min_score,
            min_score_by_species=req.min_score_by_species,
            occasion_hours=req.occasion_hours or None,
            review_order=req.review_order,
        )

        if candidates.empty:
            raise AppError(
                400,
                "No queda ninguna detección candidata con estos parámetros (especies, periodo de estudio y "
                "puntuación mínima). Revisa el periodo y baja la puntuación mínima, general o de la especie.",
            )

        config = asdict(req)
        config["session_name"] = clean_session_name(req.session_name)
        config["dataset_fingerprint"] = self._camtrap.fingerprint(camtrap_dir)   # recognises the same data elsewhere
        config["archive_stats"] = compute_archive_stats(obs, req.target_species)     # sized once, not on every save
        config["camtrap_dir"] = str(self._camtrap.full_path(camtrap_dir))

        exclusions = compute_min_score_exclusions(
            candidates, dep, med, obs,
            target_species=req.target_species,
            study_start=date.fromisoformat(req.study_start),
            study_end=date.fromisoformat(req.study_end),
            occasion_days=req.occasion_days,
            total_iterations=req.total_iterations,
            gap_seconds=req.gap_seconds,
            min_score=req.min_score,
            min_score_by_species=req.min_score_by_species,
            occasion_hours=req.occasion_hours or None,
            review_order=req.review_order,
        )
        sd = self._library.create(Path(req.output_dir) if req.output_dir else None, config, candidates, exclusions)
        self._results.rebuild()

        logger.info(
            "Setup complete: session=%s candidates=%d combos=%d",
            sd, len(candidates), int(candidates["site_occasion_key"].nunique()),
        )
        return {
            "ok": True,
            "session_dir": str(sd),
            "n_candidates": len(candidates),
            "n_combos": int(candidates["site_occasion_key"].nunique()),
        }

    def save_round(self, req: RoundDecisions) -> RoundSaved:
        """Save confirmed observations for one round and regenerate all output files."""
        session, decisions = self._session.tables(), self._session.decisions()
        decisions.ensure()
        candidates = self._session.loaded_candidates()
        config = self._session.loaded_config()
        logger.info(
            "Saving decisions: species=%s iteration=%d confirmed=%d",
            req.species, req.iteration, len(req.confirmed),
        )
        unsure = [u for u in req.unsure if u not in set(req.confirmed)]
        save_decisions(decisions, candidates, req.species, req.iteration, req.confirmed)
        save_unsure(decisions, candidates, req.species, req.iteration, unsure)
        save_review_log(session, candidates, req.species, req.iteration, req.confirmed, unsure, req.decision_times)
        if config.get("record_rejection_species"):
            skip = set(req.confirmed) | set(req.unsure)
            save_rejection_corrections(
                session, candidates, req.species, req.iteration,
                {k: v for k, v in req.corrections.items() if k not in skip},
            )
        conf_keys = confirmed_keys_set(decisions)
        rejected = self._session.rejected_media()
        next_iter = req.iteration + 1
        next_cands = candidates[
            (candidates["species_safe"] == req.species)
            & (candidates["rank"] == next_iter)
            & (~candidates["site_occasion_key"].isin(conf_keys))
            & (~candidates["mediaID"].isin(rejected))
        ]
        done = len(next_cands) == 0 or next_iter > cast(int, config["total_iterations"])
        logger.info("Decisions saved: done=%s next_iteration=%s remaining=%d", done,
                    next_iter if not done else None,
                    int(next_cands["site_occasion_key"].nunique()) if not done else 0)
        clear_progress(decisions, req.species, "rounds", req.iteration)
        self._results.rebuild(export=False)       # camtrap_dp_verified/ is rebuilt when results are opened
        states = cell_states(candidates, decisions)
        n_pending = int(((states["species_safe"] == req.species) & (states["status"] == "pending")).sum())
        return {
            "success": True,
            "saved": len(req.confirmed),
            "done": done,
            "pending": n_pending,
            "next_iteration": next_iter if not done else None,
            "remaining": int(next_cands["site_occasion_key"].nunique()) if not done else 0,
        }

    def replace_species_decisions(self, species_safe: str, confirmed_keys: list[str]) -> int:
        """Replace all decisions for a species with a corrected set and regenerate outputs.

        Deletes existing decision CSVs for the species, writes a fresh iter1.csv
        from confirmed_keys (keeping the detection event already confirmed for a
        cell, or the rank-1 representative for a newly confirmed one), then
        regenerates all output files.

        The number of rounds already done is preserved (an empty file for the last
        round is kept), so cells the expert leaves unconfirmed stay settled as "not
        detected" instead of re-opening for review.

        Returns:
            Number of confirmed keys saved.
        """
        logger.info(
            "Replacing decisions for %s: %d confirmed keys", species_safe, len(confirmed_keys)
        )
        decisions = self._session.decisions()
        decisions.ensure()
        candidates = self._session.loaded_candidates()
        sp_cands = candidates[candidates["species_safe"] == species_safe]
        rounds_done = rounds_completed(decisions).get(species_safe, 0)
        previous = confirmed_observations(decisions, sp_cands)       # cell -> event already confirmed

        # Looked at before anything is removed: the saved decisions are replaced as a whole.
        unknown = sorted(set(confirmed_keys) - set(sp_cands["site_occasion_key"]))
        if unknown:
            raise AppError(400, f"No son celdas de {species_safe}: {', '.join(unknown[:5])}")

        # Cells pending expert review before the edit are settled by it.
        states = cell_states(sp_cands, decisions)
        was_pending = set(states.loc[states["status"] == "pending", "site_occasion_key"])
        flagged = set(load_all_unsure(decisions, species_safe)["site_occasion_key"].dropna())

        for pattern in (f"decisions_{species_safe}_iter*.csv", f"decisions_{species_safe}_pending.csv"):
            for f in decisions.glob(pattern):
                decisions.delete(f)

        if confirmed_keys:
            rank1 = sp_cands[sp_cands["rank"] == 1]
            obs_ids = sp_cands["observationID"].astype(str)
            confirmed_rows = []
            for key in confirmed_keys:
                if key in previous:                                       # keep the event that was confirmed
                    kept = sp_cands[obs_ids == previous[key]]
                    if not kept.empty:
                        confirmed_rows.append(kept.iloc[0])
                        continue
                key_cands = rank1[rank1["site_occasion_key"] == key]
                if not key_cands.empty:
                    prob_col = pd.to_numeric(
                        key_cands["classificationProbability"], errors="coerce"
                    ).fillna(0)
                    confirmed_rows.append(cast(pd.Series, key_cands.loc[cast(int, prob_col.idxmax())]))
            if confirmed_rows:
                cols = ["observationID", "site_occasion_key", "mediaID",
                        "scientificName", "siteID", "occasion"]
                decisions.write(f"decisions_{species_safe}_iter1.csv", pd.DataFrame(confirmed_rows)[cols])

        # Keep the number of rounds done: an empty file for the last round if the edit left none.
        last_round = f"decisions_{species_safe}_iter{max(rounds_done, 1)}.csv"
        if rounds_done and not decisions.has(last_round):
            decisions.write(last_round, pd.DataFrame(columns=DECISION_COLUMNS))

        # Unsure cells the edit left unconfirmed are settled as not detected (they no longer wait for a verdict).
        settled = sorted((flagged | was_pending) - set(confirmed_keys))
        if settled:
            cleared = f"unsure_cleared_{species_safe}.csv"
            existing = decisions.read(cleared) if decisions.has(cleared) else pd.DataFrame(columns=["site_occasion_key"])
            merged = pd.concat([existing, pd.DataFrame({"site_occasion_key": settled})]).drop_duplicates("site_occasion_key")
            decisions.write(cleared, merged)

        # Cells of this species confirmed from another species' gallery that the expert has now left
        # unconfirmed in this review are dropped too.
        shown = set(sp_cands["site_occasion_key"])
        remove_cross_confirmations(decisions, species_safe, shown - set(confirmed_keys))

        # Remember the species was edited as a whole: the rounds no longer describe what was decided
        # in each, so the last one cannot be reopened any more.
        decisions.write(f"edited_{species_safe}.csv",
                        pd.DataFrame({"edited_at": [datetime.now().isoformat(timespec="seconds")]}))
        clear_progress(decisions, species_safe)
        self._results.rebuild()
        return len(set(confirmed_keys))

    def settle_pending(self, species_safe: str, confirmed_ids: list[str], rejected_keys: list[str]) -> PendingSettled:
        """Apply an expert's verdict on pending cells and refresh the outputs."""
        decisions = self._session.decisions()
        n_conf, n_rej = resolve_pending(
            decisions, self._session.loaded_candidates(), species_safe, confirmed_ids, rejected_keys,
        )
        clear_progress(decisions, species_safe, "pending", 0)
        self._results.rebuild(export=False)
        sp_cands = self._session.loaded_candidates()
        sp_cands = sp_cands[sp_cands["species_safe"] == species_safe]
        left = int((cell_states(sp_cands, decisions)["status"] == "pending").sum())
        logger.info("Pending cells settled for %s: confirmed=%d rejected=%d still pending=%d",
                    species_safe, n_conf, n_rej, left)
        return {"success": True, "confirmed": n_conf, "rejected": n_rej, "pending": left}

    def reopen_last_round(self, species_safe: str) -> Reopened:
        """Re-open the last finished round of a species so it can be corrected.

        The round's decision files are moved to ``decisions/reopened/`` (a backup the app never
        reads) and its decisions, actual-species corrections and decision times become the saved
        progress of that round, so the gallery shows them exactly as they were. Progress of the
        round that was being reviewed is kept. Finishing the re-opened round again writes the same
        files as deciding it once.
        """
        d = self._session.decisions()
        session = self._session.tables()
        rounds = rounds_completed(d).get(species_safe, 0)
        if rounds < 1:
            raise AppError(400, "Esta especie no tiene ninguna ronda terminada.")
        if d.has(f"edited_{species_safe}.csv"):
            raise AppError(
                400,
                "Las decisiones de esta especie se han editado en bloque; para corregir algo, "
                "usa la edición de la especie (candado).",
            )
        if any(d.has(f"{name}_{species_safe}{ext}") for name, ext in
               (("decisions", "_pending.csv"), ("unsure_cleared", ".csv"), ("pending_rejected", ".csv"))):
            raise AppError(
                400,
                "Ya se han resuelto ocasiones pendientes de revisión por un experto; para corregir algo, "
                "usa la edición de la especie (candado) cuando esté completa.",
            )
        dec_file = f"decisions_{species_safe}_iter{rounds}.csv"
        unc_file = f"unsure_{species_safe}_iter{rounds}.csv"
        confirmed_ids = set(d.read(dec_file)["observationID"].dropna()) if d.has(dec_file) else set()
        unsure_ids = set(d.read(unc_file)["observationID"].dropna()) if d.has(unc_file) else set()

        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        for f in (dec_file, unc_file):
            d.set_aside(f, stamp)

        candidates = self._session.loaded_candidates()
        events = get_events(candidates, d, self._session.rejected_media(), species_safe, rounds)

        def _of(ev: dict, ids: set[str]) -> bool:
            return ev["repObsId"] in ids or any(f["obsId"] in ids for f in ev["frames"])

        decisions = {
            ev["key"]: "confirmed" if _of(ev, confirmed_ids) else "unsure" if _of(ev, unsure_ids) else "rejected"
            for ev in events
        }
        corr = load_rejection_corrections(session)
        corr = corr[(corr["species_safe"] == species_safe) & (corr["iteration"] == str(rounds))]
        corrections = {k: t for k, t in zip(corr["site_occasion_key"], corr["actual_species"]) if k in decisions}
        log = load_review_log(session)
        times: dict[str, int] = {}
        if not log.empty:
            mine = log[(log["species_safe"] == species_safe) & (log["iteration"] == str(rounds))]
            for k, at in zip(mine["site_occasion_key"], mine["decided_at"]):
                if k in decisions and at:
                    times[k] = int(pd.Timestamp(at).timestamp() * 1000)
        save_progress(d, species_safe, "rounds", rounds, decisions, {}, corrections, times)
        self._results.rebuild()
        logger.info("Round %d of %s re-opened (%d decisions restored)", rounds, species_safe, len(decisions))
        return {"success": True, "iteration": rounds, "restored": len(decisions)}

    def _target_species(self) -> list[str]:
        return list(cast("list[str]", (self._session.config() or {}).get("target_species", [])))

    def cross_status(self, site_id: str, occasion: int) -> list[CrossSpecies]:
        """State of every target species at one site and occasion.

        ``status`` is ``cross`` (confirmed from a photo of another species, with that photo's mediaID),
        ``confirmed`` (confirmed in its own review) or ``none``. ``has_candidates`` tells whether the
        classifier flagged the species there: a confirmation where it did not is kept apart ("added";
        see ``added_cross_keys``).
        """
        d = self._session.decisions()
        cands = self._session.candidates()
        cand_keys = set(cands["site_occasion_key"]) if cands is not None else set()
        dec = load_all_decisions(d) if d.exists() else pd.DataFrame()
        own = set(dec["site_occasion_key"].dropna()) if "site_occasion_key" in dec.columns else set()
        cross = load_cross(d).set_index("site_occasion_key") if d.exists() else pd.DataFrame()
        out: list[CrossSpecies] = []
        for sp in self._target_species():
            sp_safe = sanitize(sp)
            key = cross_key(site_id, occasion, sp_safe)
            item: CrossSpecies = {"scientificName": sp, "species_safe": sp_safe, "status": "none",
                    "has_candidates": key in cand_keys}
            if key in own:
                item["status"] = "confirmed"
            elif not cross.empty and key in cross.index:
                row = cross.loc[key]
                if isinstance(row, pd.DataFrame):
                    row = row.iloc[-1]
                item.update({"status": "cross", "mediaID": row["mediaID"], "observationID": row["observationID"], "source": row["source_scientificName"]})
            out.append(item)
        return out

    def add_cross(self, species: str, site_id: str, occasion: int, media_id: str, observation_id: str,
                  source_species: str) -> CrossAdded:
        if species not in self._target_species():
            raise AppError(400, f"{species} no es una especie objetivo de esta sesión.")
        if species == source_species:
            raise AppError(400, "Para la especie que se está revisando usa Confirmada.")
        key = set_cross_confirmation(
            self._session.decisions(), species, site_id, occasion, media_id, observation_id, source_species,
        )
        self._results.mark_stale()
        cands = self._session.candidates()
        added = cands is not None and key not in set(cands["site_occasion_key"])
        logger.info("Cross-species confirmation: %s from a photo of %s (%s)%s", key, source_species, media_id,
                    " [no candidates: added]" if added else "")
        return {"success": True, "key": key, "added": added}

    def remove_cross(self, species: str, site_id: str, occasion: int) -> CrossRemoved:
        sp_safe = sanitize(species)
        n = remove_cross_confirmations(
            self._session.decisions(), sp_safe, {cross_key(site_id, occasion, sp_safe)},
        )
        if n:
            self._results.mark_stale()
        return {"success": True, "removed": n}

    def set_classified_by(self, value: str) -> str:
        clean = self._session.set_classified_by(value)
        self._results.mark_stale()       # classifiedBy is written into camtrap_dp_verified/
        return clean

    def load_session(self, session_dir: str) -> OpenedSession:
        logger.info("Loading session from %s", session_dir)
        sd = self._library.open_existing(session_dir)
        relink = self._library.auto_relink()
        return {"ok": True, "session_dir": str(sd), "config": self._session.config(), "relink": relink}

    def import_session(self, zip_path: str) -> OpenedSession:
        dest = self._library.import_zip(zip_path)
        relink = self._library.auto_relink()
        self._results.mark_stale()       # an imported session brings decisions, not the outputs derived from them
        return {"ok": True, "session_dir": str(dest), "config": self._session.config(), "relink": relink}

    def relink_session(self, camtrap_dir: str, image_base_dir: str, flat_search: bool) -> Relinked:
        relink = self._library.relink(camtrap_dir, image_base_dir, flat_search)
        self._results.mark_stale()       # the histories and reports are rebuilt when Results is opened
        return {"ok": True, "relink": relink}
