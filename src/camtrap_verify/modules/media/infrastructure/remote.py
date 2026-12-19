"""Remote photos, fetched so the browser is not stopped by CORS."""
import httpx

from camtrap_verify.modules.media.domain.ports import RemoteImages


class HttpImages(RemoteImages):
    def fetch(self, url: str) -> tuple[int, bytes, str]:
        with httpx.Client() as client:
            resp = client.get(url, timeout=30)
        return resp.status_code, resp.content, resp.headers.get("content-type", "image/jpeg")
