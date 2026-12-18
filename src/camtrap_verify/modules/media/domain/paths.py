"""Photo paths and URLs, without looking at the disk."""
import json
import os
import re
from urllib.parse import quote

import pandas as pd


def is_remote_path(file_path: str) -> bool:
    """True if a media record's ``filePath`` is a remote HTTP(S) URL rather
    than a local (absolute or relative) path."""
    return file_path.startswith("http://") or file_path.startswith("https://")


MAX_SUFFIX_PARTS = 6


# How deep below the images folder a folder named like a deployment is looked
# for (``images/R0025/dep_0011`` is 2 levels down).
DEPLOYMENT_DIR_DEPTH = 3


# Extensions that name the same kind of file: a classifier export may call a
# photo ``x.JPEG`` while the file on disk is ``x.jpg``.
_EXT_ALIASES = {".jpeg": ".jpg", ".jpe": ".jpg", ".tiff": ".tif"}


def norm_name(name: str) -> str:
    """File name in lower case with equivalent image extensions folded."""
    stem, ext = os.path.splitext(name.lower())
    return stem + _EXT_ALIASES.get(ext, ext)


def path_parts(file_path: str) -> list[str]:
    """Components of a path written on any OS (drive letter dropped)."""
    parts = [p for p in re.split(r"[\\/]+", file_path) if p and p not in (".", "..")]
    if parts and re.fullmatch(r"[A-Za-z]:", parts[0]):
        parts = parts[1:]
    return parts


def image_url(media_id: str, token: str = "") -> str:
    """URL of the local-image endpoint for a media record.

    ``token`` identifies the session (and its image folders) so the browser
    can cache images aggressively without ever showing a stale picture from
    another session that happens to reuse the same ``mediaID`` values.
    """
    return f"/api/image/{quote(str(media_id), safe='')}" + (f"?v={token}" if token else "")


_CAPTURE_SEQ = r"_(\d+)\.[^./\\]+$"


def capture_seq(df: pd.DataFrame) -> pd.Series:
    """Capture number from the trailing ``_<n>`` of the file name (``..._127.JPEG`` -> 127).

    It orders frames that share a timestamp (many cameras and exports keep whole
    seconds only). ``fileName`` is tried first because ``filePath`` may be a web
    address that does not contain the name (e.g. Trapper's ``.../media/4897674/file/``);
    ``filePath`` is the fallback. Frames without a number get NaN and sort last.
    """
    seq = pd.Series(float("nan"), index=df.index)
    for col in ("fileName", "filePath"):
        if col in df:
            n = pd.to_numeric(df[col].astype(str).str.extract(_CAPTURE_SEQ)[0], errors="coerce")
            seq = seq.fillna(n)
    return seq


def count_boxes(value: object) -> int:
    """Number of boxes in a candidate's ``bboxes`` cell (JSON text, empty or NaN)."""
    if not isinstance(value, str) or not value:
        return 0
    try:
        return len(json.loads(value))
    except (ValueError, TypeError):
        return 0
