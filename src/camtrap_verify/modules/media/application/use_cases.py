"""The media contract over the files it is given."""
import logging
from pathlib import Path

import pandas as pd

from camtrap_verify.modules.camtrapdp.domain.ports import CamtrapService
from camtrap_verify.modules.media.domain.image_types import image_type
from camtrap_verify.modules.media.domain.paths import is_remote_path
from camtrap_verify.modules.media.domain.placeholder import error_image
from camtrap_verify.modules.media.domain.ports import MediaFiles, MediaLocator, MediaService, RemoteImages
from camtrap_verify.shared.errors import AppError
from camtrap_verify.modules.media.domain.shapes import AmbiguousFile, ImageCheck

logger = logging.getLogger(__name__)


class MediaUseCases(MediaService):
    def __init__(self, files: MediaFiles, remote_images: RemoteImages, camtrap: CamtrapService) -> None:
        self._files = files
        self._remote_images = remote_images
        self._camtrap = camtrap

    def locator(self, image_base_dir: str, fallback_base: Path, flat_search: bool, extra_bases: tuple) -> MediaLocator:
        return self._files.locator(image_base_dir, fallback_base, flat_search, extra_bases)

    def check(self, camtrap_dir: str, image_base_dir: str, flat_search: bool) -> ImageCheck:
        """When ``image_base_dir`` is given, it takes precedence over ``filePath``: each image is first
        looked up at ``image_base_dir/deploymentID/fileName``, even for remote ``filePath`` values (a common
        TRAPPER export). Without it, remote values are skipped: they are fetched through the image proxy."""
        folder = Path(camtrap_dir)
        med = self._camtrap.read_resource(folder, "media")
        if med is None:
            raise AppError(400, f"No se encontró media.csv en {camtrap_dir}")
        if "fileName" in med.columns:
            med["fileName"] = med["fileName"].fillna("")
        else:
            med["fileName"] = med.get("filePath", pd.Series(dtype=str)).fillna("").apply(lambda x: Path(x).name)
        dep_ids = med.get("deploymentID", pd.Series(dtype=str)).fillna("")
        file_paths = med.get("filePath", pd.Series(dtype=str))
        fallback_base = Path(image_base_dir) if image_base_dir else folder
        # one listing per folder, not one stat per photo
        resolver = self.locator(image_base_dir, fallback_base, flat_search,
                                self.extra_bases(camtrap_dir, image_base_dir))

        total = missing = permission_denied = 0
        examples: list[str] = []
        for fp_raw, dep_id, file_name in zip(file_paths, dep_ids, med["fileName"]):
            if pd.isna(fp_raw) or str(fp_raw) == "":
                continue
            fp = str(fp_raw)
            if is_remote_path(fp) and not image_base_dir:
                continue
            total += 1
            file_path = resolver.resolve(fp, str(dep_id), str(file_name))
            state = resolver.status(file_path)
            if state == "denied":
                permission_denied += 1
            elif state == "missing":
                missing += 1
            if state in ("denied", "missing") and len(examples) < 5:
                examples.append(str(file_path))

        ambiguous = self.ambiguities(med, image_base_dir) if flat_search else []

        if missing:
            logger.warning("Image check: %d/%d media files missing under base=%s", missing, total, fallback_base)
        if permission_denied:
            logger.warning("Image check: %d/%d media files denied access under base=%s",
                           permission_denied, total, fallback_base)
        if ambiguous:
            logger.warning("Image check: %d ambiguous flat-search match(es) under %s", len(ambiguous), image_base_dir)
        return {"total": total, "missing": missing, "permission_denied": permission_denied,
                "examples": examples, "ambiguous": ambiguous}

    def remote(self, url: str) -> tuple[bytes, str]:
        logger.debug("Proxying image: %s", url)
        try:
            status, content, _ = self._remote_images.fetch(url)
        except Exception as exc:
            logger.warning("Proxy image failed (%s): %s", type(exc).__name__, url)
            return error_image("Network error")
        if status != 200:
            logger.warning("Proxy image HTTP %d: %s", status, url)
            return error_image(f"HTTP {status}")
        # The type the other server says is not believed: what is served runs on the origin of the application.
        media_type = image_type(content)
        if media_type is None:
            logger.warning("Proxy image: what %s answered is not an image", url)
            return error_image("Not an image")
        return content, media_type

    def ambiguities(self, media: pd.DataFrame, image_base_dir: str) -> list[AmbiguousFile]:
        return self._files.ambiguities(media, image_base_dir)

    def extra_bases(self, camtrap_dir: str, image_base_dir: str) -> tuple[str, ...]:
        return self._files.extra_bases(camtrap_dir, image_base_dir)

    def forget(self) -> None:
        self._files.forget()

    def with_boxes(self, path: Path, boxes: list) -> tuple[bytes, str]:
        return self._files.with_boxes(path, boxes)
