"""The last session is read when the app starts: damaged files must not keep it from starting."""
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from tests.support import app_container, fresh_session

from camtrap_verify.modules.sessions.domain.ports import SessionLibraryService


@pytest.fixture(autouse=True)
def reset_state(monkeypatch, tmp_path):
    fresh_session(monkeypatch, tmp_path)


@pytest.fixture
def client():
    from camtrap_verify.web.main import app
    return TestClient(app, raise_server_exceptions=True)


@pytest.mark.parametrize("damaged, content", [
    ("pointer", '{"session_'), ("pointer", "[]"), ("pointer", "{}"),
    ("config.json", '{"camtrap'), ("config.json", "[]"), ("rejected_media.json", "["), ("candidate_manifest.csv", ""), ("candidate_manifest.csv", None),
])
def test_a_damaged_file_leaves_the_app_without_a_session(client, camtrap_dir, tmp_path, damaged, content):
    r = client.post("/api/setup", json={
        "camtrap_dir": str(camtrap_dir), "output_dir": str(tmp_path / "out"),
        "target_species": ["Vulpes vulpes"], "study_start": "2025-11-01", "study_end": "2025-11-10",
    })
    assert r.status_code == 200, r.text
    session_dir = Path(r.json()["session_dir"])
    pointers = list(tmp_path.rglob("last_session.json"))
    assert len(pointers) == 1
    target = pointers[0] if damaged == "pointer" else session_dir / damaged
    if content is None:
        target.unlink()
    else:
        target.write_text(content)

    fresh = app_container().get(SessionLibraryService)
    fresh.state.clear()          # type: ignore[attr-defined]
    fresh.reload()

    assert client.get("/api/state").json()["ready"] is False
