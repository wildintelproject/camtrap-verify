"""A package downloaded from Trapper is opened within limits."""
import gzip
import io
import zipfile

import pytest

from camtrap_verify.modules.trapper.infrastructure import client


def _package(files: dict[str, bytes]) -> bytes:
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, content in files.items():
            zf.writestr(name, content)
    return data.getvalue()


def test_a_package_is_opened_and_its_csv_decompressed(tmp_path):
    client._extract(_package({"media.csv.gz": gzip.compress(b"mediaID\nm1\n")}), tmp_path)
    assert (tmp_path / "media.csv").read_bytes() == b"mediaID\nm1\n"
    assert [f.name for f in tmp_path.iterdir()] == ["media.csv"]


@pytest.mark.parametrize("files", [
    {"a": b"1", "b": b"2", "c": b"3"},                     # too many entries
    {"a.csv": b"0" * 200},                                 # too big once unzipped
    {"a.csv.gz": gzip.compress(b"0" * 200)},               # small zipped, too big once decompressed
])
def test_a_package_over_the_limits_is_refused(tmp_path, monkeypatch, files):
    monkeypatch.setattr(client, "MAX_PACKAGE_ENTRIES", 2)
    monkeypatch.setattr(client, "MAX_PACKAGE_BYTES", 100)
    with pytest.raises(RuntimeError, match="demasiado grande"):
        client._extract(_package(files), tmp_path)
    assert not (tmp_path / "a.csv").exists()
