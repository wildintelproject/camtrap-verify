"""The photos contract over the active session."""
import hashlib
import json
import logging
from pathlib import Path
from typing import Optional, cast

from camtrap_verify.modules.media.domain.image_types import image_type
from camtrap_verify.modules.media.domain.paths import count_boxes, is_remote_path
from camtrap_verify.modules.media.domain.ports import MediaLocator, MediaService
from camtrap_verify.modules.sessions.domain.ports import Photo, PhotoService, SessionService, SessionStore
from camtrap_verify.shared.errors import AppError
from camtrap_verify.modules.sessions.domain.shapes import MediaRow

logger = logging.getLogger(__name__)


class PhotoUseCases(PhotoService):
    def __init__(self, session: SessionService, store: SessionStore, media: MediaService) -> None:
        self._session = session
        self._store = store
        self._media = media
        self._cache: dict = {}     # locator and indexes, rebuilt when what they were made from changes

    def resolver(self) -> Optional[MediaLocator]:
        """One listing per photo folder, kept while the session and where its photos are looked up
        stay the same (opening another session or relinking the folders makes a new one)."""
        config = self._session.config()
        if config is None:
            return None
        image_base_dir = cast(str, config.get("image_base_dir", "") or "")
        camtrap_dir = cast(str, config.get("camtrap_dir", ""))
        flat_search = bool(config.get("flat_search", False))
        key = (self._session.revision(), str(self._session.session_dir()), camtrap_dir, image_base_dir, flat_search)
        cur = self._cache.get("_resolver")
        if cur is None or cur[0] != key:
            fallback = Path(image_base_dir) if image_base_dir else Path(camtrap_dir or ".")
            locator = self._media.locator(image_base_dir, fallback, flat_search,
                                          self._media.extra_bases(camtrap_dir, image_base_dir))
            cur = (key, locator, {})
            self._cache["_resolver"] = cur
        return cur[1]

    def resolve_image_path(self, media_id: str) -> Optional[Path]:
        row = self.media_lookup(media_id)
        resolver = self.resolver()
        if row is None or resolver is None:
            return None
        cache = self._cache["_resolver"][2]
        if media_id not in cache:
            cache[media_id] = resolver.resolve(str(row["filePath"]), str(row.get("deploymentID", "")),
                                               str(row.get("fileName", "")))
        return cache[media_id]

    def photo(self, media_id: str, observation_id: Optional[str], boxes: bool) -> Photo:
        if self._session.candidates() is None:
            raise AppError(404, "No data loaded")
        if self.media_lookup(media_id) is None:
            logger.warning("Image not found: mediaId=%s", media_id)
            raise AppError(404, f"Media {media_id} not found")
        file_path = self.resolve_image_path(media_id)
        if file_path is None:
            raise AppError(404, f"Media {media_id} not found")
        try:
            self._store.reach(file_path)
            start = self._store.first_bytes(file_path)
        except FileNotFoundError:
            logger.warning("Image file missing on disk: %s", file_path)
            raise AppError(404, f"File not found: {file_path}")
        except PermissionError:
            logger.warning("Permission denied reading image file: %s", file_path)
            raise AppError(403, "Permiso denegado. Revisa los permisos de acceso de la aplicación.")
        except OSError:                             # a folder, a device that fails
            logger.warning("Could not read image file: %s", file_path, exc_info=True)
            raise AppError(404, f"File not found: {file_path}")
        # filePath can name any file of this computer: only an image is served, as what its bytes say and not its name
        media_type = image_type(start)
        if media_type is None:
            logger.warning("Not an image, not served: %s", file_path)
            raise AppError(404, f"Not an image: {file_path}")
        if boxes and observation_id:
            raw = self.observation_boxes(observation_id)
            if raw is not None and count_boxes(raw):
                try:
                    content, media_type = self._media.with_boxes(file_path, json.loads(raw))
                    return Photo(file_path, content, media_type)
                except Exception:                   # unreadable or unsupported image: fall back to the file
                    logger.warning("Could not draw boxes on %s; serving the original", file_path, exc_info=True)
        return Photo(file_path, media_type=media_type)

    def remote_photo(self, url: str) -> tuple[bytes, str]:
        candidates = self._session.candidates()
        if candidates is None:
            raise AppError(404, "No data loaded")
        known = self._cache.get("_photo_urls")
        if known is None or known[0] is not candidates:
            known = (candidates, set(candidates["filePath"].astype(str)))
            self._cache["_photo_urls"] = known
        if not is_remote_path(url) or url not in known[1]:
            logger.warning("Proxy image refused, not a photo of this session: %s", url)
            raise AppError(404, "Not a photo of this session")
        return self._media.remote(url)

    def media_lookup(self, media_id: str) -> Optional[MediaRow]:
        """Built once per loaded manifest (a pandas scan of every candidate per image request does not
        scale to archives of millions of rows). The first row of a mediaID wins."""
        candidates = self._session.candidates()
        if candidates is None:
            return None
        idx = self._cache.get("_media_index")
        if idx is None or idx[0] is not candidates:
            first = candidates.drop_duplicates("mediaID")
            cols = [c for c in ("filePath", "deploymentID", "fileName") if c in first.columns]
            records = first[["mediaID"] + cols].to_dict("records")
            idx = (candidates, {str(r["mediaID"]): r for r in records})
            self._cache["_media_index"] = idx
        return cast("Optional[MediaRow]", idx[1].get(media_id))

    def observation_boxes(self, observation_id: str) -> Optional[str]:
        candidates = self._session.candidates()
        if candidates is None or "bboxes" not in candidates.columns:
            return None
        idx = self._cache.get("_box_index")
        if idx is None or idx[0] is not candidates:
            with_boxes = candidates[candidates["bboxes"].notna() & (candidates["bboxes"].astype(str) != "")]
            with_boxes = with_boxes.drop_duplicates("observationID")
            idx = (candidates, dict(zip(with_boxes["observationID"].astype(str), with_boxes["bboxes"])))
            self._cache["_box_index"] = idx
        return idx[1].get(observation_id)

    def image_token(self) -> str:
        config = self._session.config() or {}
        raw = "|".join(str(x) for x in (
            self._session.session_dir(), config.get("camtrap_dir", ""), config.get("image_base_dir", ""),
            config.get("flat_search", False),
        ))
        return hashlib.sha1(raw.encode()).hexdigest()[:10]
