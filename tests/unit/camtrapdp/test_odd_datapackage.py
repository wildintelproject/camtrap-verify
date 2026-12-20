"""A datapackage.json that is valid JSON but not what a data package looks like."""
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


@pytest.mark.parametrize("content", ["[]", '"text"', "3", '{"resources": 3}', '{"resources": ["observations.csv"]}'])
def test_a_dataset_with_it_is_still_read_and_the_datapackage_reported(client, camtrap_dir, content):
    (camtrap_dir / "datapackage.json").write_text(content)

    resp = client.get("/api/fs/inspect", params={"path": str(camtrap_dir)})

    assert resp.status_code == 200, resp.text
    assert resp.json()["species"]
    assert resp.json()["datapackage_errors"]

    made = client.post("/api/setup", json={
        "camtrap_dir": str(camtrap_dir), "target_species": resp.json()["species"],
        "study_start": resp.json()["study_start"], "study_end": resp.json()["study_end"],
    })
    assert made.status_code == 200, made.text
