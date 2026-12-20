"""The photos on this computer."""
from typing import cast
from pathlib import Path

import pandas as pd

from camtrap_verify.modules.media.domain.ports import MediaFiles, MediaLocator
from camtrap_verify.modules.media.infrastructure.boxes import render_with_boxes
from camtrap_verify.modules.media.infrastructure.resolver import (
    MediaResolver,
    clear_media_caches,
    find_flat_search_ambiguities,
    media_extra_bases,
)
from camtrap_verify.modules.media.domain.shapes import AmbiguousFile


class DiskMediaFiles(MediaFiles):
    def locator(self, image_base_dir: str, fallback_base: Path, flat_search: bool, extra_bases: tuple) -> MediaLocator:
        return MediaResolver(image_base_dir, fallback_base, flat_search, extra_bases)

    def ambiguities(self, media: pd.DataFrame, image_base_dir: str) -> list[AmbiguousFile]:
        return cast("list[AmbiguousFile]", find_flat_search_ambiguities(media, image_base_dir))

    def extra_bases(self, camtrap_dir: str, image_base_dir: str) -> tuple[str, ...]:
        return media_extra_bases(camtrap_dir, image_base_dir)

    def forget(self) -> None:
        clear_media_caches()

    def with_boxes(self, path: Path, boxes: list) -> tuple[bytes, str]:
        return render_with_boxes(path, boxes)
