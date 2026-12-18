"""The preferences: what the user chose to keep between runs (for now, whether the welcome page opens first)."""
import pytest
from fastapi.testclient import TestClient

from camtrap_verify.modules.preferences.application.use_cases import PreferencesUseCases
from camtrap_verify.modules.preferences.infrastructure.file import PreferencesFile
from camtrap_verify.shared.infrastructure.settings import settings


@pytest.fixture
def preferences(tmp_path):
    return PreferencesUseCases(PreferencesFile(lambda: tmp_path / "app"))


def test_the_welcome_page_is_shown_until_the_user_says_otherwise(preferences):
    assert preferences.get() == {"show_welcome": True}


def test_the_choice_is_kept_and_can_be_turned_back_on(preferences, tmp_path):
    assert preferences.set_show_welcome(False) == {"show_welcome": False}
    assert PreferencesUseCases(PreferencesFile(lambda: tmp_path / "app")).get() == {"show_welcome": False}   # another run
    assert preferences.set_show_welcome(True) == {"show_welcome": True}


@pytest.mark.parametrize("content", ["not json", "[1, 2]", '{"show_welcome": "no"}', ""])
def test_a_file_that_cannot_be_read_means_the_defaults(preferences, tmp_path, content):
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "preferences.json").write_text(content)
    assert preferences.get() == {"show_welcome": True}


def test_the_routes(tmp_path, monkeypatch):
    from camtrap_verify.web.main import app
    monkeypatch.setattr(settings, "app_dir", tmp_path / "app")
    client = TestClient(app)
    assert client.get("/api/preferences").json() == {"show_welcome": True}
    assert client.post("/api/preferences/show-welcome", json={"show_welcome": False}).json() == {"show_welcome": False}
    assert client.get("/api/preferences").json() == {"show_welcome": False}
    assert client.post("/api/preferences/show-welcome", json={"show_welcome": "maybe"}).status_code == 422
