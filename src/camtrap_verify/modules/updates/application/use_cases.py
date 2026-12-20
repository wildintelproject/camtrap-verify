"""The updates contract over the published releases."""
import logging

from camtrap_verify.modules.updates.domain.ports import Releases, ReleasesUnavailable, UpdatesService
from camtrap_verify.modules.updates.domain.shapes import Version

logger = logging.getLogger(__name__)


def _parse(v: str) -> tuple[int, ...]:
    try:
        return tuple(int(x) for x in v.lstrip("v").split("-")[0].split(".")[:3])
    except (ValueError, AttributeError):
        return (0, 0, 0)


class UpdatesUseCases(UpdatesService):
    def __init__(self, releases: Releases) -> None:
        self._releases = releases

    def version(self) -> Version:
        current = self._releases.current()
        nothing: Version = {"current": current, "latest": None, "update_available": False, "release_url": None}
        if current == "dev":
            return nothing
        try:
            tag, url = self._releases.latest()
            latest = tag.lstrip("v")
            return {"current": current, "latest": latest, "update_available": _parse(latest) > _parse(current),
                    "release_url": url}
        except ReleasesUnavailable as exc:
            logger.warning("Could not check for updates: %s", exc)
            return {**nothing, "error": f"Could not check for updates: {exc}"}
