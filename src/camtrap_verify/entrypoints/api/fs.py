from fastapi import APIRouter
from dishka.integrations.fastapi import DishkaSyncRoute, FromDishka

from camtrap_verify.modules.files.domain.shapes import Folder
from camtrap_verify.modules.media.domain.shapes import ImageCheck
from camtrap_verify.modules.camtrapdp.domain.ports import CamtrapService
from camtrap_verify.modules.files.domain.ports import FilesService
from camtrap_verify.modules.media.domain.ports import MediaService
from camtrap_verify.modules.camtrapdp.infrastructure.api_schemas import InspectAnswer
from camtrap_verify.modules.files.infrastructure.api_schemas import BrowseAnswer, CsvHeadersAnswer, CsvLabelsAnswer
from camtrap_verify.modules.media.infrastructure.api_schemas import ImageCheckAnswer
from camtrap_verify.modules.camtrapdp.domain.shapes import Inspection
from camtrap_verify.modules.files.domain.shapes import CsvHeaders, CsvLabels


router = APIRouter(prefix="/api/fs", tags=["filesystem"], route_class=DishkaSyncRoute)


@router.get("/inspect", response_model=InspectAnswer,
            response_model_exclude_unset=True)
def fs_inspect(path: str, camtrap: FromDishka[CamtrapService]) -> Inspection:
    """Inspect a CamtrapDP directory for species and date range.

    Accepts plain .csv and gzip-compressed .csv.gz files, and also searches
    one level of subdirectory (needed when a Trapper ZIP extracts into a
    named subfolder).

    If the directory already ships a ``datapackage.json`` (e.g. it came from
    Trapper or another CamtrapDP-producing tool), it's validated with
    ``frictionless`` and any errors are returned in ``datapackage_errors`` --
    non-fatal, just surfaced to the user. Packages this app itself converts
    from a DeepFaune/generic CSV don't have one, so that key is ``None`` then.
    """
    return camtrap.inspect(path)


@router.get("/check-images", response_model=ImageCheckAnswer,
            response_model_exclude_unset=True)
def check_images(camtrap_dir: str, image_base_dir: str = "", flat_search: bool = False, *, media: FromDishka[MediaService]) -> ImageCheck:
    """Check how many media.csv entries resolve to an existing local file.

    When image_base_dir is given, it takes precedence over filePath: each
    image is first looked up at image_base_dir/deploymentID/fileName, even
    for remote (http/https) filePath values -- a common TRAPPER export has a
    remote filePath but the files were downloaded locally under that layout.
    If that misses and flat_search is enabled, fileName is looked up anywhere
    under image_base_dir (see resolve_media_path). Falls back to the previous
    rule (filePath resolved against image_base_dir if given, otherwise
    against camtrap_dir itself) when nothing above matched, or when
    image_base_dir is not set (in which case remote filePath values are
    skipped, since those are fetched on demand via the image proxy and are
    not expected to exist locally).
    """
    return media.check(camtrap_dir, image_base_dir, flat_search)


@router.get("/browse", response_model=BrowseAnswer,
            response_model_exclude_unset=True)
def fs_browse(path: str = "", show_files: bool = False, ext: str = "", *, files: FromDishka[FilesService]) -> Folder:
    """Return subdirectories (and optionally files) of path for the filesystem picker.

    When ``show_files=True``, files matching ``ext`` (e.g. ``'.csv'``) are also
    returned in a ``files`` list alongside the usual ``dirs`` list.
    """
    return files.browse(path, show_files, ext)


@router.get("/csv-headers", response_model=CsvHeadersAnswer,
            response_model_exclude_unset=True)
def csv_headers(path: str, files: FromDishka[FilesService]) -> CsvHeaders:
    """Return column names of a CSV file."""
    return files.csv_headers(path)


@router.get("/csv-labels", response_model=CsvLabelsAnswer,
            response_model_exclude_unset=True)
def csv_labels(path: str, col: str, files: FromDishka[FilesService]) -> CsvLabels:
    """Return unique (lowercased) values of a column, pre-filled with DeepFaune map matches."""
    return files.csv_labels(path, col)
