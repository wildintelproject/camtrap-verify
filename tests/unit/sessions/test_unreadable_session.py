"""A session that cannot be read is not opened by halves."""
import json

import pytest
from fastapi.testclient import TestClient

from tests.support import fresh_session


@pytest.fixture(autouse=True)
def reset_state(monkeypatch, tmp_path):
    fresh_session(monkeypatch, tmp_path)


@pytest.fixture
def client():
    from camtrap_verify.web.main import app
    return TestClient(app, raise_server_exceptions=False)


@pytest.mark.parametrize("damaged", ["candidate_manifest.csv", "config.json", "rejected_media.json"])
def test_the_session_open_stays_when_another_cannot_be_read(client, camtrap_dir, tmp_path, damaged):
    made = client.post("/api/setup", json={
        "camtrap_dir": str(camtrap_dir), "output_dir": str(tmp_path / "out"), "target_species": ["Vulpes vulpes"],
        "study_start": "2025-11-01", "study_end": "2025-11-10",
    })
    assert made.status_code == 200
    before = client.get("/api/state").json()
    other = tmp_path / "other"
    other.mkdir()
    (other / "config.json").write_text(json.dumps({"camtrap_dir": "/nowhere", "target_species": []}))
    (other / "candidate_manifest.csv").write_text("mediaID\nm1\n")
    (other / damaged).write_text("" if damaged.endswith(".csv") else "{")

    resp = client.post("/api/session/load", json={"session_dir": str(other)})

    assert resp.status_code == 400, resp.text
    assert client.get("/api/state").json() == before
