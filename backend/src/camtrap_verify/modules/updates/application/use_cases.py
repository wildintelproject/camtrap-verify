"""The updates contract over the published releases."""
from camtrap_verify.modules.updates.domain.ports import Releases, UpdatesService


def _parse(v: str) -> tuple[int, ...]:
    try:
        return tuple(int(x) for x in v.lstrip("v").split("-")[0].split(".")[:3])
    except (ValueError, AttributeError):
        return (0, 0, 0)


class UpdatesUseCases(UpdatesService):
    def __init__(self, releases: Releases) -> None:
        self._releases = releases

    async def version(self) -> dict:
        current = self._releases.current()
        nothing = {"current": current, "latest": None, "update_available": False, "release_url": None}
        if current == "dev":
            return nothing
        try:
            tag, url = await self._releases.latest()
            latest = tag.lstrip("v")
            return {"current": current, "latest": latest, "update_available": _parse(latest) > _parse(current),
                    "release_url": url}
        except Exception:
            return nothing
