"""Two requests may write the same file at once (the autosave and the Save progress button)."""
from concurrent.futures import ThreadPoolExecutor

import pandas as pd

from camtrap_verify.modules.sessions.infrastructure.folders import SessionFolders
from camtrap_verify.shared.infrastructure.file_tables import FileTables


def _at_once(write):
    with ThreadPoolExecutor(2) as pool:
        for done in [pool.submit(lambda: [write() for _ in range(200)]) for _ in range(2)]:
            done.result()          # raises what the thread raised


def test_two_writes_of_the_same_table_at_once(tmp_path):
    table = pd.DataFrame({"a": range(50)})
    _at_once(lambda: FileTables(tmp_path).write("x.csv", table))
    assert len(pd.read_csv(tmp_path / "x.csv")) == 50
    assert [f.name for f in tmp_path.iterdir()] == ["x.csv"]


def test_two_writes_of_the_configuration_at_once(tmp_path):
    store = SessionFolders(lambda: tmp_path, lambda: tmp_path)
    _at_once(lambda: store.write_config(tmp_path, {"a": 1}))
    assert store.read_config(tmp_path) == {"a": 1}
    assert [f.name for f in tmp_path.iterdir()] == ["config.json"]
