"""The preferences: what the user chose to keep between runs (for now, whether the welcome page opens first)."""
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from camtrap_verify.modules.preferences.application.use_cases import PreferencesUseCases
from camtrap_verify.modules.preferences.infrastructure.file import PreferencesFile
from camtrap_verify.shared.infrastructure.settings import settings


# the starting values of the parameters of a new session
PARAMETERS = {"occasion_days": 5, "occasion_hours": 0, "gap_seconds": 60, "min_score": 0.5, "review_order": "score",
              "include_burst_context": False, "review_idle_seconds": 120, "classified_by": "expert_review",
              "extended_confirmation": False, "record_rejection_species": False}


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
    assert preferences.get() == {"show_welcome": True, "expert": False, "data_dir": "", "output_dir": "", "trapper_url": "", "trapper_user": "",
                                 "trapper_verify_ssl": True, "log_level": "INFO",
                                 **PARAMETERS}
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


# ── Configs ──────────────────────────────────────────────────────────────

def test_there_is_always_the_default_config_and_it_is_the_one_in_use(preferences):
    configs = preferences.configs()
    assert [(c["id"], c["active"]) for c in configs] == [("default", True)]


def test_a_new_config_starts_from_the_defaults_and_does_not_become_the_active_one(preferences):
    preferences.update({"trapper_user": "me", "expert": True})
    configs = preferences.create_config("  Field Work ")
    assert [(c["id"], c["active"]) for c in configs] == [("default", True), ("field-work", False)]
    assert preferences.get()["trapper_user"] == "me"                       # still the default config's


def test_switching_changes_what_is_read_and_saved_and_is_remembered(preferences, tmp_path):
    preferences.update({"trapper_user": "first"})
    preferences.create_config("second")
    preferences.activate_config("second")
    assert preferences.get()["trapper_user"] == ""                         # defaults
    preferences.update({"trapper_user": "other"})
    again = PreferencesUseCases(PreferencesFile(lambda: tmp_path / "app"))  # another run
    assert again.get()["trapper_user"] == "other"
    again.activate_config("default")
    assert again.get()["trapper_user"] == "first"


@pytest.mark.parametrize("name", ["", "   ", "-start", "a/b", "../x", "x" * 41, "ñandú", "con.json/"])
def test_a_name_that_is_not_valid_is_refused(preferences, name):
    from camtrap_verify.shared.errors import AppError
    with pytest.raises(AppError) as caught:
        preferences.create_config(name)
    assert caught.value.status_code == 422
    assert len(preferences.configs()) == 1


def test_a_name_that_is_taken_is_refused_whatever_the_case(preferences):
    from camtrap_verify.shared.errors import AppError
    preferences.create_config("Lab")
    for name in ("lab", "LAB", "default"):
        with pytest.raises(AppError) as caught:
            preferences.create_config(name)
        assert caught.value.status_code == 422


def test_a_config_that_does_not_exist_is_not_found(preferences):
    from camtrap_verify.shared.errors import AppError
    for call in (preferences.activate_config, preferences.config_file):
        with pytest.raises(AppError) as caught:
            call("nothing")
        assert caught.value.status_code == 404


def test_a_config_that_was_active_and_is_gone_falls_back_to_the_default(preferences, tmp_path):
    preferences.create_config("temp")
    preferences.activate_config("temp")
    (tmp_path / "app" / "configs" / "temp.json").unlink()
    assert [(c["id"], c["active"]) for c in preferences.configs()] == [("default", True)]


def test_the_file_of_a_config_is_there_once_it_was_saved(preferences):
    from camtrap_verify.shared.errors import AppError
    with pytest.raises(AppError) as caught:
        preferences.config_file("default")                                # never saved
    assert caught.value.status_code == 404
    preferences.update({"trapper_user": "me"})
    assert preferences.config_file("default").read_text().count("trapper_user") == 1


def test_the_routes_of_the_configs(tmp_path, monkeypatch):
    from camtrap_verify.web.main import app
    monkeypatch.setattr(settings, "app_dir", tmp_path / "routes")
    client = TestClient(app)
    assert [c["id"] for c in client.get("/api/preferences/configs").json()] == ["default"]
    created = client.post("/api/preferences/configs", json={"name": "Lab"}).json()
    assert [(c["id"], c["active"]) for c in created] == [("default", True), ("lab", False)]
    assert client.post("/api/preferences/configs", json={"name": "lab"}).status_code == 422
    activated = client.post("/api/preferences/configs/lab/activate").json()
    assert [(c["id"], c["active"]) for c in activated] == [("default", False), ("lab", True)]
    assert client.post("/api/preferences/configs/nope/activate").status_code == 404
    client.post("/api/preferences", json={"trapper_user": "lab-user"})
    downloaded = client.get("/api/preferences/configs/lab/download")
    assert downloaded.status_code == 200 and "lab-user" in downloaded.text
    assert "attachment" in downloaded.headers["content-disposition"]
    assert client.get("/api/preferences/configs/nope/download").status_code == 404


# ── The parameters a new session starts from ─────────────────────────────

def test_the_parameters_are_kept_and_the_others_stay(preferences):
    answer = preferences.update({"occasion_days": 7, "min_score": 1, "review_order": "time", "classified_by": "  me "})
    assert answer["occasion_days"] == 7 and answer["review_order"] == "time" and answer["classified_by"] == "me"
    assert answer["min_score"] == 1.0 and isinstance(answer["min_score"], float)    # a whole number is a float here
    assert answer["gap_seconds"] == 60


@pytest.mark.parametrize("changes", [
    {"occasion_days": 0}, {"occasion_days": 366}, {"occasion_days": True}, {"occasion_days": 2.5}, {"occasion_hours": -1},
    {"gap_seconds": 0}, {"min_score": 1.01}, {"min_score": -0.1}, {"min_score": True}, {"min_score": "0.5"},
    {"review_order": "random"}, {"review_idle_seconds": 9}, {"classified_by": "   "}, {"classified_by": "x" * 121},
    {"include_burst_context": 1}, {"extended_confirmation": "yes"},
])
def test_a_parameter_out_of_its_limits_or_kind_is_refused_and_nothing_changes(preferences, changes):
    from camtrap_verify.shared.errors import AppError
    with pytest.raises(AppError) as caught:
        preferences.update({"gap_seconds": 90, **changes})
    assert caught.value.status_code == 422
    assert preferences.get()["gap_seconds"] == 60                         # not even the valid one of the same call


def test_a_saved_parameter_that_is_not_valid_means_its_default(preferences, tmp_path):
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "preferences.json").write_text('{"gap_seconds": 0, "min_score": true, "review_order": "x", "occasion_days": 9}')
    got = preferences.get()
    assert (got["gap_seconds"], got["min_score"], got["review_order"], got["occasion_days"]) == (60, 0.5, "score", 9)


def test_the_parameters_through_the_route(tmp_path, monkeypatch):
    from camtrap_verify.web.main import app
    monkeypatch.setattr(settings, "app_dir", tmp_path / "params")
    client = TestClient(app)
    answer = client.post("/api/preferences", json={"gap_seconds": 30, "include_burst_context": True}).json()
    assert answer["gap_seconds"] == 30 and answer["include_burst_context"] is True
    assert client.post("/api/preferences", json={"gap_seconds": 0}).status_code == 422
    assert client.post("/api/preferences", json={"gap_seconds": True}).status_code == 422
    assert client.get("/api/preferences").json()["gap_seconds"] == 30


# ── What round 1 of the reviews found (#142) ─────────────────────────────

def test_saving_the_log_level_applies_it_at_once(tmp_path, monkeypatch):
    import logging
    from camtrap_verify.shared.infrastructure import logging_setup
    from camtrap_verify.web.main import app
    monkeypatch.setattr(settings, "app_dir", tmp_path / "level")
    root = logging.getLogger()
    before = root.level
    try:
        logging_setup.use_saved_level(lambda: PreferencesFile(lambda: settings.app_dir).read().get("log_level", "INFO"))
        client = TestClient(app)
        client.post("/api/preferences", json={"log_level": "DEBUG"})
        assert root.level == logging.DEBUG
        client.post("/api/preferences", json={"log_level": "ERROR"})
        assert root.level == logging.ERROR
        client.post("/api/preferences", json={"gap_seconds": 30})              # not about the level: not touched
        assert root.level == logging.ERROR
    finally:
        root.setLevel(before)


def test_only_what_was_said_is_written_so_the_defaults_of_a_release_still_reach_the_user(preferences, tmp_path):
    import json
    preferences.update({"trapper_user": "me"})
    assert json.loads((tmp_path / "app" / "preferences.json").read_text()) == {"trapper_user": "me"}
    preferences.update({"gap_seconds": 20})
    assert json.loads((tmp_path / "app" / "preferences.json").read_text()) == {"trapper_user": "me", "gap_seconds": 20}
    assert preferences.get()["review_order"] == "score"                       # still the default, not frozen


def test_a_folder_with_a_tilde_is_the_home_folder(preferences):
    import os
    answer = preferences.update({"output_dir": " ~/Documents/camtrap_verify ", "data_dir": "~"})
    assert answer["output_dir"] == os.path.expanduser("~/Documents/camtrap_verify")
    assert answer["data_dir"] == os.path.expanduser("~")
    assert not answer["output_dir"].startswith("~")


def test_the_folder_of_new_sessions_survives_a_file_with_a_wrong_value(tmp_path, monkeypatch):
    from camtrap_verify.entrypoints.wiring.preferences import output_dir
    monkeypatch.setattr(settings, "default_output_dir", tmp_path / "default")
    (tmp_path / "app").mkdir()
    for content in ('{"output_dir": 5}', '{"output_dir": ["x"]}', '{"output_dir": "   "}', '[]', 'broken'):
        (tmp_path / "app" / "preferences.json").write_text(content)
        assert output_dir(PreferencesFile(lambda: tmp_path / "app")) == tmp_path / "default", content


def test_a_file_put_in_configs_with_a_name_that_is_not_one_is_not_listed(preferences, tmp_path):
    preferences.create_config("ok")
    for name in ("with space", "UPPER", "-dash", "x" * 80):
        (tmp_path / "app" / "configs" / f"{name}.json").write_text("{}")
    assert [c["id"] for c in preferences.configs()] == ["default", "ok"]


def test_a_save_leaves_no_half_file_behind(preferences, tmp_path, monkeypatch):
    preferences.update({"trapper_user": "kept"})
    original = Path.replace

    def failing(self, target):
        raise OSError("disk full")
    monkeypatch.setattr(Path, "replace", failing)
    with pytest.raises(OSError):
        preferences.update({"trapper_user": "lost"})
    monkeypatch.setattr(Path, "replace", original)
    assert preferences.get()["trapper_user"] == "kept"                        # the file is whole, with what was there


def test_a_number_over_http_must_be_a_number(tmp_path, monkeypatch):
    from camtrap_verify.web.main import app
    monkeypatch.setattr(settings, "app_dir", tmp_path / "strict")
    client = TestClient(app)
    for bad in ("0.5", True, [0.5]):
        assert client.post("/api/preferences", json={"min_score": bad}).status_code == 422, bad
    assert client.post("/api/preferences", json={"min_score": 1}).json()["min_score"] == 1.0
    assert client.post("/api/preferences", json={"min_score": 0.25}).json()["min_score"] == 0.25
