from fastapi import APIRouter, Response
from fastapi.responses import FileResponse
from dishka.integrations.fastapi import DishkaSyncRoute, FromDishka

from camtrap_verify.modules.sessions.domain.ports import PhotoService


router = APIRouter(prefix="/api", tags=["media"], route_class=DishkaSyncRoute)


@router.get("/image/{media_id}")
def serve_image(media_id: str, obs: str | None = None, boxes: bool = False, v: str | None = None, *, photos: FromDishka[PhotoService]) -> Response:
    """Serve a camera-trap image from the local filesystem by mediaID.

    With ``boxes=true`` and ``obs=<observationID>``, the bounding boxes of that
    observation's species in the photo are drawn on the image (only when the
    candidate has valid boxes; otherwise the original file is served).
    """
    photo = photos.photo(media_id, obs, boxes)
    # URLs carrying the session token (?v=) can be kept by the browser; bare URLs never are.
    cache = {"Cache-Control": "private, max-age=86400"} if v else {"Cache-Control": "no-store"}
    if photo.content is not None:
        return Response(content=photo.content, media_type=photo.media_type, headers=cache)
    return FileResponse(str(photo.path), media_type=photo.media_type, headers={**cache, "X-Content-Type-Options": "nosniff"})


@router.get("/proxy-image")
def proxy_image(url: str, photos: FromDishka[PhotoService]) -> Response:
    """A photo of the session whose ``filePath`` is a URL, fetched by the server. Any other address is refused."""
    content, media_type = photos.remote_photo(url)
    return Response(content=content, media_type=media_type, headers={"X-Content-Type-Options": "nosniff"})
