"""A rebuild that fails leaves the outputs marked as out of date."""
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


def test_the_results_are_made_again_after_a_rebuild_that_failed(client, camtrap_dir, tmp_path, monkeypatch):
    from camtrap_verify.modules.results.application import use_cases

    assert client.post("/api/setup", json={
        "camtrap_dir": str(camtrap_dir), "output_dir": str(tmp_path / "out"), "target_species": ["Vulpes vulpes"],
        "study_start": "2025-11-01", "study_end": "2025-11-10",
    }).status_code == 200
    events = client.get("/api/species/Vulpes_vulpes/events", params={"iteration": 1}).json()
    build = use_cases.build_occupancy_inputs

    def disk_full(*args, **kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(use_cases, "build_occupancy_inputs", disk_full)
    saved = client.post("/api/decisions", json={
        "species": "Vulpes_vulpes", "iteration": 1, "confirmed": [e["repObsId"] for e in events],
    })
    assert saved.status_code == 500

    made = []
    monkeypatch.setattr(use_cases, "build_occupancy_inputs", lambda *a, **k: (made.append(1), build(*a, **k))[1])
    assert client.get("/api/results").status_code == 200
    assert made
