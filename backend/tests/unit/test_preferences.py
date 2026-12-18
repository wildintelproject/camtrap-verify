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
    assert preferences.get()["show_welcome"] is True


def test_the_choice_is_kept_and_can_be_turned_back_on(preferences, tmp_path):
    assert preferences.set_show_welcome(False)["show_welcome"] is False
    assert PreferencesUseCases(PreferencesFile(lambda: tmp_path / "app")).get()["show_welcome"] is False   # another run
    assert preferences.set_show_welcome(True)["show_welcome"] is True


@pytest.mark.parametrize("content", ["not json", "[1, 2]", '{"show_welcome": "no"}', ""])
def test_a_file_that_cannot_be_read_means_the_defaults(preferences, tmp_path, content):
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "preferences.json").write_text(content)
    assert preferences.get()["show_welcome"] is True


def test_each_preference_has_its_default_and_is_kept_apart(preferences):
    assert preferences.get() == {"show_welcome": True, "data_dir": "", "output_dir": "", "trapper_url": "", "trapper_user": "",
                                 "trapper_verify_ssl": True, "log_level": "INFO"}
    preferences.update({"trapper_url": " https://trapper.example ", "trapper_verify_ssl": False})
    assert preferences.get()["trapper_url"] == "https://trapper.example"      # trimmed
    assert preferences.get()["trapper_verify_ssl"] is False
    assert preferences.get()["show_welcome"] is True                          # the others stay as they were


def test_a_preference_that_does_not_exist_or_has_another_kind_is_refused(preferences):
    from camtrap_verify.shared.errors import AppError
    for changes in ({"nothing": 1}, {"show_welcome": "yes"}, {"output_dir": 3}):
        with pytest.raises(AppError) as caught:
            preferences.update(changes)
        assert caught.value.status_code == 422
    assert preferences.get()["show_welcome"] is True


def test_the_password_of_trapper_is_not_something_that_can_be_kept(preferences):
    from camtrap_verify.shared.errors import AppError
    with pytest.raises(AppError):
        preferences.update({"trapper_password": "secret"})


def test_new_sessions_go_where_the_user_chose(tmp_path, monkeypatch):
    from camtrap_verify.entrypoints.wiring.preferences import output_dir
    monkeypatch.setattr(settings, "default_output_dir", tmp_path / "default")
    preferences = PreferencesUseCases(PreferencesFile(lambda: tmp_path / "app"))
    assert output_dir(PreferencesFile(lambda: tmp_path / "app")) == tmp_path / "default"
    preferences.update({"output_dir": str(tmp_path / "mine")})
    assert output_dir(PreferencesFile(lambda: tmp_path / "app")) == tmp_path / "mine"
    preferences.update({"output_dir": ""})
    assert output_dir(PreferencesFile(lambda: tmp_path / "app")) == tmp_path / "default"


def test_the_routes(tmp_path, monkeypatch):
    from camtrap_verify.web.main import app
    monkeypatch.setattr(settings, "app_dir", tmp_path / "app")
    client = TestClient(app)
    assert client.get("/api/preferences").json()["show_welcome"] is True
    assert client.post("/api/preferences/show-welcome", json={"show_welcome": False}).json()["show_welcome"] is False
    assert client.get("/api/preferences").json()["show_welcome"] is False
    assert client.post("/api/preferences/show-welcome", json={"show_welcome": "maybe"}).status_code == 422
    answer = client.post("/api/preferences", json={"trapper_url": "https://t.example", "trapper_user": "me"}).json()
    assert answer["trapper_url"] == "https://t.example" and answer["trapper_user"] == "me" and answer["show_welcome"] is False
    assert client.post("/api/preferences", json={"trapper_verify_ssl": False}).json()["trapper_url"] == "https://t.example"
    assert "password" not in client.get("/api/preferences").text


def test_the_log_level_is_one_of_four(preferences):
    from camtrap_verify.shared.errors import AppError
    assert preferences.update({"log_level": "DEBUG"})["log_level"] == "DEBUG"
    with pytest.raises(AppError) as caught:
        preferences.update({"log_level": "LOUD"})
    assert caught.value.status_code == 422
    assert preferences.get()["log_level"] == "DEBUG"
