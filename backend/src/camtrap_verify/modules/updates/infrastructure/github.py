"""The releases published on GitHub."""
import httpx

from camtrap_verify.modules.updates.domain.ports import Releases
from camtrap_verify.shared.infrastructure.app_version import app_version

_GITHUB_RELEASES = "https://api.github.com/repos/wildintelproject/camtrap-verify/releases/latest"


class GitHubReleases(Releases):
    def current(self) -> str:
        return app_version()

    async def latest(self) -> tuple[str, str | None]:
        async with httpx.AsyncClient(timeout=5.0) as client:
            r = await client.get(_GITHUB_RELEASES, headers={"Accept": "application/vnd.github+json"})
            r.raise_for_status()
            data = r.json()
            return data.get("tag_name", ""), data.get("html_url")
