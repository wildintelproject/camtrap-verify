from fastapi import APIRouter, Response
from fastapi.responses import FileResponse
from dishka.integrations.fastapi import DishkaSyncRoute, FromDishka

from camtrap_verify.entrypoints.api.injection import injected
from camtrap_verify.modules.media.domain.ports import MediaService
from camtrap_verify.modules.sessions.domain.ports import SessionService


router = APIRouter(prefix="/api", tags=["media"], route_class=DishkaSyncRoute)


@router.get("/image/{media_id}")
def serve_image(media_id: str, obs: str | None = None, boxes: bool = False, v: str | None = None, *, sessions: FromDishka[SessionService]) -> Response:
    """Serve a camera-trap image from the local filesystem by mediaID.

    With ``boxes=true`` and ``obs=<observationID>``, the bounding boxes of that
    observation's species in the photo are drawn on the image (only when the
    candidate has valid boxes; otherwise the original file is served).
    """
    photo = sessions.photo(media_id, obs, boxes)
    # URLs carrying the session token (?v=) can be kept by the browser; bare URLs never are.
    cache = {"Cache-Control": "private, max-age=86400"} if v else {"Cache-Control": "no-store"}
    if photo.content is not None:
        return Response(content=photo.content, media_type=photo.media_type, headers=cache)
    return FileResponse(str(photo.path), stat_result=photo.stat, headers=cache)


@router.get("/proxy-image")
async def proxy_image(url: str, media: injected(MediaService)) -> Response:
    """Proxy a remote image URL to bypass browser CORS restrictions."""
    content, media_type = await media.remote(url)
    return Response(content=content, media_type=media_type)
