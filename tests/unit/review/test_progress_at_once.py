"""Two requests may save the progress of one species at once (the rounds and the pending view, or two tabs)."""
from concurrent.futures import ThreadPoolExecutor

from camtrap_verify.modules.review.domain.progress import load_progress, save_progress
from camtrap_verify.shared.infrastructure.file_tables import FileTables


def test_two_pieces_of_work_saved_at_once_are_both_kept(tmp_path):
    tables = FileTables(tmp_path)
    with ThreadPoolExecutor(8) as pool:
        for done in [pool.submit(save_progress, tables, "Sus_scrofa", "rounds", i, {f"cell{i}": "confirmed"}) for i in range(1, 41)]:
            done.result()
    for i in range(1, 41):
        saved = load_progress(tables, "Sus_scrofa", "rounds", i)
        assert saved is not None and saved["decisions"] == {f"cell{i}": "confirmed"}
