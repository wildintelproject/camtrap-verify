"""Each converted CSV has a folder of its own."""
from concurrent.futures import ThreadPoolExecutor

from camtrap_verify.modules.camtrapdp.infrastructure.files import DiskCamtrapFolders


def test_conversions_started_at_once_do_not_share_a_folder():
    with ThreadPoolExecutor(4) as pool:
        folders = list(pool.map(lambda _: DiskCamtrapFolders().conversion_dir("csv"), range(12)))
    assert len(set(folders)) == 12
    assert all(f.is_dir() for f in folders)
