"""Remote photos, fetched so the browser is not stopped by CORS."""
import httpx

from camtrap_verify.modules.media.domain.ports import RemoteImages


class HttpImages(RemoteImages):
    async def fetch(self, url: str) -> tuple[int, bytes, str]:
        async with httpx.AsyncClient() as client:
            resp = await client.get(url, timeout=30)
        return resp.status_code, resp.content, resp.headers.get("content-type", "image/jpeg")
