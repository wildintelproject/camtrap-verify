"""The releases published on GitHub."""
import httpx

from camtrap_verify.modules.updates.domain.ports import Releases, ReleasesUnavailable
from camtrap_verify.shared.infrastructure.app_version import app_version

_GITHUB_RELEASES = "https://api.github.com/repos/wildintelproject/camtrap-verify/releases/latest"


class GitHubReleases(Releases):
    def current(self) -> str:
        return app_version()

    def latest(self) -> tuple[str, str | None]:
        try:
            with httpx.Client(timeout=5.0) as client:
                r = client.get(_GITHUB_RELEASES, headers={"Accept": "application/vnd.github+json"})
                r.raise_for_status()
                data = r.json()
        except (httpx.HTTPError, ValueError) as exc:  # offline, a rate limit (HTTPError), a body that is not JSON (ValueError)
            raise ReleasesUnavailable(str(exc)) from exc
        return data.get("tag_name", ""), data.get("html_url")
