"""Two requests may write the same file at once (the autosave and the Save progress button)."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd
import pytest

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


@pytest.mark.parametrize("write, name", [
    (lambda store, folder: store.write_rejected(folder, {"new"}), "rejected_media.json"),
    (lambda store, folder: store.write_recent([{"session_dir": "new", "last_opened": ""}]), "recent_sessions.json"),
    (lambda store, folder: store.write_pointer(folder / "new"), "last_session.json"),
])
def test_an_interrupted_write_leaves_the_file_as_it_was(tmp_path, monkeypatch, write, name):
    store = SessionFolders(lambda: tmp_path, lambda: tmp_path)
    (tmp_path / name).write_text("before")

    def fail(*_):
        raise OSError("the disk is full")
    monkeypatch.setattr(Path, "replace", fail)

    with pytest.raises(OSError):
        write(store, tmp_path)

    assert (tmp_path / name).read_text() == "before"
    assert [f.name for f in tmp_path.iterdir()] == [name]

