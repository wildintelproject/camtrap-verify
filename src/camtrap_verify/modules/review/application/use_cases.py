"""The review contract over the active session."""
import logging
from pathlib import Path
from typing import Optional, cast

from camtrap_verify.modules.review.domain.shapes import GalleryEvent, SavedProgress, SpeciesProgress
from camtrap_verify.modules.camtrapdp.domain.ports import CamtrapService
from camtrap_verify.modules.review.domain import events as cards
from camtrap_verify.modules.review.domain import progress as saved
from camtrap_verify.modules.review.domain.decisions import rounds_completed
from camtrap_verify.modules.review.domain.log import NO_ANIMAL_LABEL, load_rejection_corrections
from camtrap_verify.modules.review.domain.ports import ReviewService
from camtrap_verify.modules.sessions.domain.ports import PhotoService, SessionService
from camtrap_verify.shared.errors import AppError
from camtrap_verify.modules.review.domain.shapes import GalleryEvent, RoundVerdicts, SavedProgress, SpeciesProgress, Taxa

logger = logging.getLogger(__name__)


class ReviewUseCases(ReviewService):
    def __init__(self, session: SessionService, photos: PhotoService, camtrap: CamtrapService) -> None:
        self._session = session
        self._photo_service = photos
        self._camtrap = camtrap
        self._taxa: dict[str, list[str]] = {}

    def _with_image_token(self, events: list[dict]) -> list[dict]:
        token = self._photo_service.image_token()
        for ev in events:
            for fr in ev["frames"]:
                if fr["img"].startswith("/api/image/") and "?" not in fr["img"]:
                    fr["img"] = f"{fr['img']}?v={token}"
        return events

    def _photos(self) -> dict:
        """Where the photos of the session are looked up, matching how they are served."""
        return {"image_base_dir": self._session.loaded_config().get("image_base_dir", ""),
                "resolver": self._photo_service.resolver()}

    def _species_candidates(self, species_safe: str):
        candidates = self._session.loaded_candidates()
        return candidates[candidates["species_safe"] == species_safe]

    def species_list(self) -> list[SpeciesProgress]:
        decisions = self._session.decisions()
        decisions.ensure()
        candidates = self._session.loaded_candidates()
        stats = cards.species_stats(candidates, decisions, cast(int, self._session.loaded_config()["total_iterations"]))
        logger.debug("Species list requested: %d species returned", len(stats))
        for sp in stats:
            media_ids = self._species_candidates(sp["species_safe"])["mediaID"].drop_duplicates().head(4).tolist()
            sp["thumbnails"] = [f"/api/image/{mid}" for mid in media_ids]
        return cast("list[SpeciesProgress]", stats)

    def events(self, species_safe: str, iteration: int) -> list[GalleryEvent]:
        logger.info("Events requested: species=%s iteration=%d", species_safe, iteration)
        decisions = self._session.decisions()
        decisions.ensure()
        photos = self._photos()
        return cast("list[GalleryEvent]", self._with_image_token(cards.get_events(
            self._session.loaded_candidates(), decisions, self._session.rejected_media(), species_safe, iteration, **photos)))

    def review_events(self, species_safe: str) -> list[GalleryEvent]:
        decisions = self._session.decisions()
        species = self._species_candidates(species_safe)
        if species.empty:
            return []
        return cast("list[GalleryEvent]", self._with_image_token(cards.get_review_events(species, decisions, **self._photos())))

    def pending_events(self, species_safe: str) -> list[GalleryEvent]:
        decisions = self._session.decisions()
        species = self._species_candidates(species_safe)
        if species.empty:
            return []
        return cast("list[GalleryEvent]", self._with_image_token(cards.get_pending_events(species, decisions, **self._photos())))

    def decisions(self, species: str, iteration: int) -> RoundVerdicts:
        tables = self._session.decisions()
        confirmed, unsure = (
            tables.read(name)["observationID"].tolist() if tables.has(name) else []
            for name in (f"decisions_{species}_iter{iteration}.csv", f"unsure_{species}_iter{iteration}.csv")
        )
        corr = load_rejection_corrections(self._session.tables())
        corr = corr[(corr["species_safe"] == species) & (corr["iteration"] == str(iteration))]
        return {"confirmed": confirmed, "unsure": unsure,
                "corrections": dict(zip(corr["observationID"], corr["actual_species"]))}

    def taxa(self) -> Taxa:
        camtrap_dir = str((self._session.config() or {}).get("camtrap_dir", ""))
        if camtrap_dir not in self._taxa:
            observed = self._camtrap.observed_species(Path(camtrap_dir)) if camtrap_dir else None
            self._taxa[camtrap_dir] = [] if observed is None else sorted(observed["scientificName"].dropna().unique().tolist())
        return {"taxa": self._taxa[camtrap_dir], "extra": ["Homo sapiens", NO_ANIMAL_LABEL]}

    def rejected(self) -> list[str]:
        return list(self._session.rejected_media())

    def reject_burst(self, media_id: str) -> list[str]:
        candidates = self._session.loaded_candidates()
        logger.info("Reject burst request for mediaId=%s", media_id)
        row = candidates[candidates["mediaID"] == media_id]
        if row.empty:
            logger.warning("Reject failed: mediaId=%s not found", media_id)
            raise AppError(404, "Media not found")
        key = row.iloc[0]["site_occasion_key"]
        burst_id = row.iloc[0]["burst_id"]
        burst_media = candidates[
            (candidates["site_occasion_key"] == key) & (candidates["burst_id"] == burst_id)
        ]["mediaID"].tolist()
        self._session.add_rejected_media(burst_media)
        logger.info("Burst rejected: key=%s burst_id=%s frames=%d", key, burst_id, len(burst_media))
        return burst_media

    def unreject(self, media_ids: list[str]) -> None:
        logger.info("Unreject request for %d media IDs", len(media_ids))
        self._session.discard_rejected_media(media_ids)

    def progress(self, species_safe: str, mode: Optional[str], iteration: Optional[int]) -> Optional[SavedProgress]:
        return cast("Optional[SavedProgress]", saved.load_progress(self._session.decisions(), species_safe, mode, iteration))

    def save_progress(self, species_safe: str, mode: str, iteration: int, decisions: dict[str, str], chosen_rep: dict[str, str],
                      corrections: dict[str, str], decision_times: dict[str, int]) -> str:
        tables = self._session.decisions()
        if mode == "rounds" and iteration <= rounds_completed(tables).get(species_safe, 0):
            raise AppError(400, "Esa ronda ya está terminada.")
        return saved.save_progress(tables, species_safe, mode, iteration, decisions, chosen_rep, corrections, decision_times)
