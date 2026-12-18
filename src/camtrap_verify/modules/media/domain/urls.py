"""The URL a gallery frame loads its photo from."""
from typing import Optional
from urllib.parse import quote

from camtrap_verify.modules.media.domain.paths import image_url, is_remote_path
from camtrap_verify.modules.media.domain.ports import MediaLocator


def gallery_frame_img_url(
    file_path: str,
    media_id: str,
    deployment_id: str,
    file_name: str,
    image_base_dir: str,
    resolver: Optional[MediaLocator] = None,
    token: str = "",
) -> str:
    """Pick the URL a gallery frame should load its image from.

    A remote ``filePath`` doesn't necessarily mean the file has to be
    fetched over the network: when ``image_base_dir`` is set, the same
    TRAPPER-style layout ``resolve_media_path`` already knows how to find
    (deploymentID/fileName, or flat search) may have the file downloaded
    locally. Only proxy the remote URL when that local lookup misses --
    otherwise reviewers without access to the remote server always get a
    404 on data that's already on disk for exactly this reason.
    """
    if is_remote_path(file_path):
        if image_base_dir and resolver is not None:
            local_path = resolver.resolve(file_path, deployment_id, file_name)
            if resolver.exists(local_path):
                return image_url(media_id, token)
        return f'/api/proxy-image?url={quote(file_path, safe="")}'
    return image_url(media_id, token)
