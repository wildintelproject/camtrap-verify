"""The backup: the settings and the review state of the sessions in a .zip, and the way to put them back."""
import io
import json
import os
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from camtrap_verify.modules.preferences.application.use_cases import PreferencesUseCases
from camtrap_verify.modules.preferences.infrastructure.app_log import LoggingSetupLog
from camtrap_verify.modules.preferences.infrastructure.file import PreferencesFile
from camtrap_verify.modules.sessions.domain.records import folder_name_of, is_folder_name
from camtrap_verify.modules.sessions.infrastructure import transfer
from camtrap_verify.shared.errors import AppError
from camtrap_verify.shared.infrastructure.settings import settings
from tests.support import fresh_session


@pytest.fixture(autouse=True)
def this_computer(monkeypatch, tmp_path):
    fresh_session(monkeypatch, tmp_path / "here")


@pytest.fixture
def client():
    from camtrap_verify.web.main import app
    return TestClient(app, raise_server_exceptions=True)


def another_computer(monkeypatch, tmp_path) -> None:
    fresh_session(monkeypatch, tmp_path / "there")


def a_session(client, camtrap_dir, tmp_path, output_dir=None) -> dict:
    answer = client.post("/api/setup", json={
        "camtrap_dir": str(camtrap_dir), "output_dir": str(output_dir or tmp_path / "out"), "target_species": ["Vulpes vulpes"],
        "study_start": "2025-11-01", "study_end": "2025-11-10", "occasion_days": 5, "total_iterations": 100_000,
        "gap_seconds": 60, "min_score": 0.5})
    assert answer.status_code == 200
    return answer.json()


def counts(settings_: dict) -> dict:
    """The counts of a comparison, without the list of its items."""
    return {k: v for k, v in settings_.items() if k != "items"}


def made(client, tmp_path, sessions=True, name="backup.zip") -> Path:
    answer = client.get("/api/backup", params={"sessions": sessions})
    assert answer.status_code == 200 and answer.headers["content-type"] == "application/zip"
    assert "camtrap-verify-backup-" in answer.headers["content-disposition"]
    path = tmp_path / name
    path.write_bytes(answer.content)
    return path


def manifest_of(label: str = "m") -> str:
    """A candidate manifest the app can open (it needs its ``ts`` column)."""
    return f"ts,mediaID\n2025-11-01T00:00:00,{label}\n"


def session_zip(config=None, manifest=None, extra=None) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as zf:
        zf.writestr("config.json", json.dumps(config if config is not None else {"session_name": "Fox"}))
        zf.writestr("candidate_manifest.csv", manifest if manifest is not None else manifest_of())
        for name, text in (extra or {}).items():
            zf.writestr(name, text)
    return buffer.getvalue()


def backup_file(tmp_path, sessions=None, settings_=None, manifest=None, name="made.zip", raw=None) -> Path:
    """A backup written by hand, so what is wrong with it can be whatever the test needs."""
    sessions = sessions or {}
    head = {"format": "camtrap-verify-backup", "version": 1, "app": "camtrap-verify", "app_version": "1.0", "created_at": "2026-12-18T10:00:00",
            "sessions": [{"folder": f, "session_name": "Fox"} for f in sessions], **(manifest or {})}
    path = tmp_path / name
    with zipfile.ZipFile(path, "w") as zf:
        for entry, text in (raw or {}).items():
            zf.writestr(entry, text)
        if raw is None:
            zf.writestr("manifest.json", json.dumps(head))
            zf.writestr("settings.json", json.dumps(settings_ or {}))
        for folder, data in sessions.items():
            zf.writestr(f"sessions/{folder}.zip", data)
    return path


# ── What goes in, and what never does ────────────────────────────────────────

def test_a_backup_holds_the_settings_that_travel_and_never_a_folder_or_a_password(client, tmp_path):
    client.post("/api/preferences", json={"trapper_url": "https://t.example", "trapper_user": "me", "log_level": "DEBUG",
                                          "output_dir": str(tmp_path / "sessions"), "data_dir": str(tmp_path / "data")})
    zf = zipfile.ZipFile(made(client, tmp_path, sessions=False))
    assert sorted(zf.namelist()) == ["manifest.json", "settings.json"]
    saved = json.loads(zf.read("settings.json"))
    assert saved == {"trapper_url": "https://t.example", "trapper_user": "me", "log_level": "DEBUG"}      # not the folders, not the defaults
    manifest = json.loads(zf.read("manifest.json"))
    assert manifest["format"] == "camtrap-verify-backup" and manifest["version"] == 1 and manifest["sessions"] == []
    assert "password" not in zf.read("settings.json").decode().lower()


def test_the_sessions_go_in_only_when_asked_and_only_their_review_state(client, camtrap_dir, tmp_path):
    a_session(client, camtrap_dir, tmp_path)
    assert [n for n in zipfile.ZipFile(made(client, tmp_path, sessions=False)).namelist() if n.startswith("sessions/")] == []
    zf = zipfile.ZipFile(made(client, tmp_path, sessions=True))
    names = [n for n in zf.namelist() if n.startswith("sessions/")]
    assert len(names) == 1
    inner = zipfile.ZipFile(io.BytesIO(zf.read(names[0]))).namelist()
    assert "config.json" in inner and "candidate_manifest.csv" in inner
    assert not any(n.endswith((".jpg", ".png")) or "camtrap_dp" in n for n in inner)                   # no photos, no packages


# ── The way back ─────────────────────────────────────────────────────────────

def test_a_backup_is_put_back_on_another_computer(client, camtrap_dir, tmp_path, monkeypatch):
    opened = a_session(client, camtrap_dir, tmp_path)
    client.post("/api/preferences", json={"trapper_url": "https://t.example", "trapper_user": "me", "gap_seconds": 90})
    path = made(client, tmp_path)
    another_computer(monkeypatch, tmp_path)
    assert client.get("/api/preferences").json()["trapper_url"] == ""
    assert client.get("/api/session/recent").json() == []

    read = client.post("/api/backup/read", json={"zip_path": str(path)}).json()
    assert read["manifest"]["app"] == "camtrap-verify" and read["manifest"]["version"] == 1
    assert counts(read["settings"]) == {"new": 3, "same": 0, "different": 0, "ignored": 0}
    assert {(i["key"], i["value"], i["state"]) for i in read["settings"]["items"]} == {
        ("trapper_url", "https://t.example", "new"), ("trapper_user", "me", "new"), ("gap_seconds", 90, "new")}      # the user sees the values
    assert len(read["sessions"]) == 1 and read["sessions"][0]["exists"] is False and read["sessions"][0]["blocked"] is False

    done = client.post("/api/backup/restore", json={"zip_path": str(path)}).json()
    assert done["settings"] == {"added": 3, "replaced": 0, "kept": 0, "ignored": 0}
    assert done["sessions"] == {"added": 1, "replaced": 0, "kept": 0, "failed": []}
    preferences = client.get("/api/preferences").json()
    assert (preferences["trapper_url"], preferences["trapper_user"], preferences["gap_seconds"]) == ("https://t.example", "me", 90)
    recent = client.get("/api/session/recent").json()
    assert len(recent) == 1 and recent[0]["session_dir"].startswith(str(settings.default_output_dir))
    assert Path(recent[0]["session_dir"]).name == Path(opened["session_dir"]).name
    config = json.loads((Path(recent[0]["session_dir"]) / "config.json").read_text())
    assert config["session_dir"] == recent[0]["session_dir"]                                           # it points at where it is now
    assert client.post("/api/session/load", json={"session_dir": recent[0]["session_dir"]}).status_code == 200


def test_what_is_already_here_is_left_unless_the_user_asks_to_replace_it(client, camtrap_dir, tmp_path, monkeypatch):
    a_session(client, camtrap_dir, tmp_path)
    client.post("/api/preferences", json={"trapper_user": "from-the-backup", "gap_seconds": 90})
    path = made(client, tmp_path)
    another_computer(monkeypatch, tmp_path)
    client.post("/api/backup/restore", json={"zip_path": str(path)})
    client.post("/api/preferences", json={"trapper_user": "changed-here"})
    folder = Path(client.get("/api/session/recent").json()[0]["session_dir"])
    (folder / "kept-by-the-user.txt").write_text("notes")
    (folder / "rejected_media.json").write_text('["changed-here"]')

    read = client.post("/api/backup/read", json={"zip_path": str(path)}).json()
    assert counts(read["settings"]) == {"new": 0, "same": 1, "different": 1, "ignored": 0} and read["sessions"][0]["exists"] is True
    assert {i["key"]: i["state"] for i in read["settings"]["items"]} == {"trapper_user": "different", "gap_seconds": "same"}

    left = client.post("/api/backup/restore", json={"zip_path": str(path)}).json()
    assert left["settings"] == {"added": 0, "replaced": 0, "kept": 2, "ignored": 0}
    assert left["sessions"] == {"added": 0, "replaced": 0, "kept": 1, "failed": []}
    assert client.get("/api/preferences").json()["trapper_user"] == "changed-here"
    assert (folder / "rejected_media.json").read_text() == '["changed-here"]'

    over = client.post("/api/backup/restore", json={"zip_path": str(path), "replace": True}).json()
    assert over["settings"] == {"added": 0, "replaced": 1, "kept": 1, "ignored": 0}
    assert over["sessions"] == {"added": 0, "replaced": 1, "kept": 0, "failed": []}
    assert client.get("/api/preferences").json()["trapper_user"] == "from-the-backup"
    assert not (folder / "rejected_media.json").exists() or (folder / "rejected_media.json").read_text() != '["changed-here"]'   # the review state is the backup's
    assert (folder / "kept-by-the-user.txt").read_text() == "notes"                                    # the rest of the folder stays
    assert (folder / ".outputs_all_stale").exists()                                                    # what was made from the old decisions is stale


def test_the_session_that_is_open_is_never_replaced(client, camtrap_dir, tmp_path):
    a_session(client, camtrap_dir, tmp_path, output_dir=settings.default_output_dir)      # open, in the folder the backup goes back to
    path = made(client, tmp_path)
    recent = client.get("/api/session/recent").json()
    (Path(recent[0]["session_dir"]) / "rejected_media.json").write_text('["open"]')
    done = client.post("/api/backup/restore", json={"zip_path": str(path), "replace": True}).json()
    assert done["sessions"] == {"added": 0, "replaced": 0, "kept": 1, "failed": []}
    assert (Path(recent[0]["session_dir"]) / "rejected_media.json").read_text() == '["open"]'


def test_a_folder_that_is_not_a_session_is_never_touched(client, tmp_path):
    folder = settings.default_output_dir / "2026-01-01_000000"
    folder.mkdir(parents=True)
    (folder / "mine.txt").write_text("not a session")
    path = backup_file(tmp_path, sessions={"2026-01-01_000000": session_zip()})
    done = client.post("/api/backup/restore", json={"zip_path": str(path), "replace": True}).json()
    assert done["sessions"] == {"added": 0, "replaced": 0, "kept": 1, "failed": []}
    assert sorted(p.name for p in folder.iterdir()) == ["mine.txt"]


# ── What is refused ──────────────────────────────────────────────────────────

@pytest.mark.parametrize("make_it", [
    lambda t: t / "nowhere.zip",
    lambda t: (t / "text.zip").write_text("not a zip") and t / "text.zip",
    lambda t: backup_file(t, raw={"other.txt": "x"}),                                                    # a zip with no manifest
    lambda t: backup_file(t, manifest={"format": "something-else"}),
    lambda t: backup_file(t, manifest={"version": 2}),                                                   # of a newer version
    lambda t: backup_file(t, manifest={"version": True}),
    lambda t: backup_file(t, raw={"manifest.json": "{not json", "settings.json": "{}"}),
    lambda t: backup_file(t, raw={"manifest.json": "[]", "settings.json": "{}"}),
    lambda t: backup_file(t, manifest={"sessions": {"folder": "x"}}),                                    # a list that is not one
    lambda t: backup_file(t, manifest={"sessions": [{"folder": "../escape"}]}),                          # a name that leaves the folder
    lambda t: backup_file(t, manifest={"sessions": [{"folder": "con"}]}),                                # a name Windows cannot create
    lambda t: backup_file(t, manifest={"sessions": [{"folder": "missing"}]}),                            # listed, but not in the zip
    lambda t: backup_file(t, sessions={"one": session_zip()}, manifest={"sessions": [{"folder": "one"}, {"folder": "one"}]}),
])
def test_a_file_that_is_not_a_backup_is_refused_before_anything_is_written(client, tmp_path, make_it):
    path = make_it(tmp_path)
    for route, body in (("read", {}), ("restore", {"replace": True})):
        answer = client.post(f"/api/backup/{route}", json={"zip_path": str(path), **body})
        assert answer.status_code == 400 and answer.json()["detail"]
    assert not settings.default_output_dir.exists() or list(settings.default_output_dir.iterdir()) == []


def test_two_files_of_the_same_name_make_a_backup_that_is_refused(client, tmp_path):
    path = tmp_path / "twice.zip"
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("manifest.json", json.dumps({"format": "camtrap-verify-backup", "version": 1}))
        with pytest.warns(UserWarning):
            zf.writestr("manifest.json", "{}")
    assert client.post("/api/backup/read", json={"zip_path": str(path)}).status_code == 400


def test_a_session_of_the_backup_that_is_not_one_stops_everything_before_anything_is_written(client, tmp_path):
    bad = io.BytesIO()
    with zipfile.ZipFile(bad, "w") as zf:
        zf.writestr("readme.txt", "no config here")
    path = backup_file(tmp_path, sessions={"good": session_zip(), "bad": bad.getvalue()}, settings_={"trapper_user": "me"})
    answer = client.post("/api/backup/restore", json={"zip_path": str(path)})
    assert answer.status_code == 400 and "bad" in answer.json()["detail"]
    assert client.get("/api/preferences").json()["trapper_user"] == ""                                 # not the settings either
    assert not (settings.default_output_dir / "good").exists()


def test_the_members_of_a_session_that_would_leave_its_folder_are_left_out(client, tmp_path):
    evil = session_zip(extra={"../../outside.txt": "x", "/abs.txt": "x", "decisions/../../up.csv": "x", "decisions/ok.csv": "a\n1\n"})
    path = backup_file(tmp_path, sessions={"fox": evil})
    assert client.post("/api/backup/restore", json={"zip_path": str(path)}).status_code == 200
    folder = settings.default_output_dir / "fox"
    assert sorted(p.name for p in folder.iterdir()) == ["candidate_manifest.csv", "config.json", "decisions"]
    assert [p.name for p in (folder / "decisions").iterdir()] == ["ok.csv"]
    assert not (settings.default_output_dir.parent / "outside.txt").exists()


def test_a_session_that_cannot_be_written_is_said_and_the_others_still_come_back(client, tmp_path, monkeypatch):
    path = backup_file(tmp_path, sessions={"one": session_zip(), "two": session_zip()})
    real = transfer.restore_zip

    def broken(data, dest, replace):
        if dest.name == "one":
            raise OSError("disk full")
        return real(data, dest, replace)
    monkeypatch.setattr("camtrap_verify.modules.sessions.infrastructure.folders.restore_zip", broken)
    done = client.post("/api/backup/restore", json={"zip_path": str(path)}).json()
    assert done["sessions"]["added"] == 1 and done["sessions"]["failed"] == [{"folder": "one", "error": "disk full"}]
    assert (settings.default_output_dir / "two" / "config.json").is_file()


# ── The settings of a backup ─────────────────────────────────────────────────

@pytest.fixture
def preferences(tmp_path):
    return PreferencesUseCases(PreferencesFile(lambda: tmp_path / "app"), LoggingSetupLog())


def test_only_what_the_user_chose_and_means_the_same_elsewhere_travels(preferences):
    assert preferences.portable() == {}
    preferences.update({"trapper_user": "me", "output_dir": "/somewhere", "data_dir": "/data", "min_score": 0.8, "expert": True})
    assert preferences.portable() == {"trapper_user": "me", "min_score": 0.8, "expert": True}


def test_a_value_of_a_backup_that_does_not_fit_is_ignored_not_kept(preferences):
    values = {"trapper_user": "me", "gap_seconds": 0, "min_score": "high", "log_level": "LOUD", "unknown": 1, "output_dir": "/x",
              "trapper_password": "secret", "include_burst_context": 1}
    assert counts(preferences.compare(values)) == {"new": 1, "same": 0, "different": 0, "ignored": 7}
    assert preferences.restore(values, replace=True) == {"added": 1, "replaced": 0, "kept": 0, "ignored": 7}
    assert preferences.get()["trapper_user"] == "me" and preferences.get()["gap_seconds"] == 60 and preferences.get()["output_dir"] == ""


def test_a_login_in_a_trapper_url_of_a_backup_is_not_kept(preferences):
    preferences.restore({"trapper_url": "https://user:secret@trapper.example/path"}, replace=False)
    assert preferences.get()["trapper_url"] == "https://trapper.example/path"
    assert "secret" not in json.dumps(preferences.portable())


def test_restoring_counts_what_it_added_replaced_and_left(preferences):
    preferences.update({"trapper_user": "here", "gap_seconds": 60, "min_score": 0.5})
    values = {"trapper_user": "there", "gap_seconds": 60, "min_score": 0.7, "review_order": "time"}
    assert counts(preferences.compare(values)) == {"new": 1, "same": 1, "different": 2, "ignored": 0}
    assert preferences.restore(values, replace=False) == {"added": 1, "replaced": 0, "kept": 3, "ignored": 0}
    assert (preferences.get()["trapper_user"], preferences.get()["min_score"], preferences.get()["review_order"]) == ("here", 0.5, "time")
    assert preferences.restore(values, replace=True) == {"added": 0, "replaced": 2, "kept": 2, "ignored": 0}
    assert (preferences.get()["trapper_user"], preferences.get()["min_score"]) == ("there", 0.7)


def test_a_backup_goes_into_the_config_in_use_not_in_another(preferences):
    preferences.create_config("work")
    preferences.activate_config("work")
    preferences.restore({"trapper_user": "work-user"}, replace=False)
    assert preferences.get()["trapper_user"] == "work-user"
    preferences.activate_config("default")
    assert preferences.get()["trapper_user"] == ""


# ── The names of the folders, and the swap of a session's state ──────────────

@pytest.mark.parametrize("name,fits", [("2026-12-18_101500", True), ("My session", False), ("a", True), ("..", False), ("../x", False),
                                       (".hidden", False), ("end.", False), ("a" * 100, True), ("a" * 101, False), ("", False),
                                       ("con", False), ("NUL.txt", False), ("com1", False), ("comet", True)])
def test_what_a_session_folder_may_be_called(name, fits):
    assert is_folder_name(name) is fits


@pytest.mark.parametrize("name", ["My session", "ñandú 2026", "..", "con", "***", "a" * 300, "x.", ".y"])
def test_any_folder_name_becomes_one_that_fits(name):
    assert is_folder_name(folder_name_of(name))


def test_a_swap_of_the_review_state_that_fails_puts_back_what_was_there(tmp_path, monkeypatch):
    dest = tmp_path / "s"
    dest.mkdir()
    (dest / "config.json").write_text('{"session_name": "old"}')
    (dest / "candidate_manifest.csv").write_text("old")
    (dest / "photos.txt").write_text("not state")
    real = os.replace
    calls = []

    def failing(source, target):
        calls.append(target)
        if len(calls) == 4:                      # half way: some are swapped, one is not
            raise OSError("disk trouble")
        return real(source, target)
    monkeypatch.setattr(os, "replace", failing)
    with pytest.raises(OSError, match="disk trouble"):
        transfer.restore_zip(session_zip({"session_name": "new"}, manifest="new"), dest, True)
    monkeypatch.undo()
    assert json.loads((dest / "config.json").read_text())["session_name"] == "old"
    assert (dest / "candidate_manifest.csv").read_text() == "old" and (dest / "photos.txt").exists()
    assert [p.name for p in dest.parent.iterdir() if p.name.startswith(".")] == []                     # no staging left
    assert [p.name for p in dest.iterdir() if p.name.startswith(".")] == []


def test_a_zip_that_is_not_a_session_cannot_be_checked_in(tmp_path):
    for data in (b"not a zip", session_zip({"x": 1}).replace(b"config.json", b"nothing.json"), session_zip(config=[1, 2])):
        with pytest.raises(AppError):
            transfer.check_zip(data)
    transfer.check_zip(session_zip())


# ── What the reviews found ───────────────────────────────────────────────────

def test_a_backup_without_its_settings_is_refused(client, tmp_path):
    path = backup_file(tmp_path, raw={"manifest.json": json.dumps({"format": "camtrap-verify-backup", "version": 1, "sessions": []})})
    assert client.post("/api/backup/read", json={"zip_path": str(path)}).status_code == 400


def test_a_damaged_file_in_a_backup_is_a_400_never_a_500(client, tmp_path):
    good = backup_file(tmp_path, sessions={"fox": session_zip()}, name="good.zip")
    raw = bytearray(good.read_bytes())
    for target in (b"manifest.json", b"settings.json"):                 # flip a byte of the stored data after the name: the CRC no longer says so
        broken = bytearray(raw)
        at = broken.index(target) + len(target)
        broken[at] ^= 0xFF
        path = tmp_path / f"broken-{target.decode()}.zip"
        path.write_bytes(bytes(broken))
        for route in ("read", "restore"):
            assert client.post(f"/api/backup/{route}", json={"zip_path": str(path)}).status_code == 400


def test_a_damaged_file_in_a_session_of_a_backup_is_found_before_anything_is_written(client, tmp_path):
    inner = bytearray(session_zip(extra={"decisions/a.csv": "x,y\n1,2\n" * 50}))
    at = inner.index(b"decisions/a.csv") + len(b"decisions/a.csv")
    inner[at + 2] ^= 0xFF                                                # the data of a file that is not the config
    path = backup_file(tmp_path, sessions={"fox": bytes(inner)}, settings_={"trapper_user": "me"})
    answer = client.post("/api/backup/restore", json={"zip_path": str(path)})
    assert answer.status_code == 400 and "fox" in answer.json()["detail"]
    assert client.get("/api/preferences").json()["trapper_user"] == "" and not (settings.default_output_dir / "fox").exists()


def test_a_session_with_a_file_twice_or_too_many_files_or_a_huge_config_is_refused(client, tmp_path):
    twice = io.BytesIO()
    with zipfile.ZipFile(twice, "w") as zf:
        zf.writestr("config.json", "{}")
        zf.writestr("candidate_manifest.csv", "a\n1\n")
        with pytest.warns(UserWarning):
            zf.writestr("config.json", '{"session_name": "other"}')
    crowd = io.BytesIO()
    with zipfile.ZipFile(crowd, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("config.json", "{}")
        zf.writestr("candidate_manifest.csv", "a\n1\n")
        for i in range(transfer.MAX_MEMBERS + 1):
            zf.writestr(f"decisions/{i}.csv", "")
    huge = session_zip(config={"pad": "0" * (transfer.MAX_CONFIG_BYTES + 10)})
    for data in (twice.getvalue(), crowd.getvalue(), huge):
        path = backup_file(tmp_path, sessions={"fox": data}, name="refused.zip")
        assert client.post("/api/backup/restore", json={"zip_path": str(path)}).status_code == 400
    assert not (settings.default_output_dir / "fox").exists()


def test_a_backup_that_lists_a_folder_twice_in_other_letters_is_refused(client, tmp_path):
    path = backup_file(tmp_path, sessions={"Fox": session_zip(), "fox": session_zip()})
    assert client.post("/api/backup/read", json={"zip_path": str(path)}).status_code == 400


def test_the_date_of_a_backup_is_a_date_or_nothing(client, tmp_path):
    good = client.post("/api/backup/read", json={"zip_path": str(backup_file(tmp_path))}).json()
    bad = client.post("/api/backup/read", json={"zip_path": str(backup_file(tmp_path, manifest={"created_at": "<b>soon</b>"}, name="b.zip"))}).json()
    assert good["manifest"]["created_at"] == "2026-12-18T10:00:00" and bad["manifest"]["created_at"] == ""


def test_a_folder_that_is_in_the_way_is_said_by_read_and_left_alone_by_restore(client, tmp_path):
    folder = settings.default_output_dir / "2026-01-01_000000"
    folder.mkdir(parents=True)
    (folder / "mine.txt").write_text("not a session")
    path = backup_file(tmp_path, sessions={"2026-01-01_000000": session_zip()})
    shown = client.post("/api/backup/read", json={"zip_path": str(path)}).json()["sessions"][0]
    assert shown["exists"] is False and shown["blocked"] is True


def test_a_session_put_back_joins_the_recent_list_even_when_it_is_full(client, tmp_path):
    from camtrap_verify.modules.sessions.domain.records import MAX_RECENT_SESSIONS
    out = settings.default_output_dir
    old = []
    for i in range(MAX_RECENT_SESSIONS):
        folder = out / f"old{i}"
        folder.mkdir(parents=True)
        (folder / "config.json").write_text(json.dumps({"session_name": f"old{i}"}))
        old.append({"session_dir": str(folder), "last_opened": f"2026-01-0{i + 1}T00:00:00"})
    (settings.app_dir).mkdir(parents=True, exist_ok=True)
    (settings.app_dir / "recent_sessions.json").write_text(json.dumps(old))
    assert len(client.get("/api/session/recent").json()) == MAX_RECENT_SESSIONS
    path = backup_file(tmp_path, sessions={"back1": session_zip(), "back2": session_zip(), "back3": session_zip()})
    assert client.post("/api/backup/restore", json={"zip_path": str(path)}).json()["sessions"]["added"] == 3
    names = [Path(e["session_dir"]).name for e in client.get("/api/session/recent").json()]
    assert len(names) == MAX_RECENT_SESSIONS
    assert names[-3:] == ["back1", "back2", "back3"]                                                   # all that came back are there
    assert names[:5] == ["old0", "old1", "old2", "old3", "old4"]                                       # the oldest opened made room


def test_the_open_session_is_not_replaced_however_its_folder_is_named(client, camtrap_dir, tmp_path):
    alias = tmp_path / "alias"
    try:
        alias.symlink_to(settings.default_output_dir.parent / "default_out", target_is_directory=True)
    except OSError:
        pytest.skip("this system does not allow symbolic links")
    settings.default_output_dir.mkdir(parents=True, exist_ok=True)
    a_session(client, camtrap_dir, tmp_path, output_dir=alias)                                          # open through the link
    path = made(client, tmp_path)
    recent = client.get("/api/session/recent").json()
    (Path(recent[0]["session_dir"]) / "rejected_media.json").write_text('["open"]')
    done = client.post("/api/backup/restore", json={"zip_path": str(path), "replace": True}).json()
    assert done["sessions"] == {"added": 0, "replaced": 0, "kept": 1, "failed": []}
    assert (Path(recent[0]["session_dir"]) / "rejected_media.json").read_text() == '["open"]'


def test_a_replace_keeps_where_the_data_is_on_this_computer_and_does_not_swap_the_review_of_another_dataset(client, tmp_path):
    def here(fingerprint):
        folder = settings.default_output_dir / "fox"
        if folder.exists():
            import shutil
            shutil.rmtree(folder)
        folder.mkdir(parents=True)
        (folder / "config.json").write_text(json.dumps({"camtrap_dir": "/local/data", "image_base_dir": "/local/photos", "dataset_fingerprint": fingerprint,
                                                        "session_name": "here"}))
        (folder / "candidate_manifest.csv").write_text("here")
        return folder
    theirs = session_zip({"camtrap_dir": "/other/data", "image_base_dir": "/other/photos", "dataset_fingerprint": "aaa", "session_name": "there"}, manifest=manifest_of("there"))
    path = backup_file(tmp_path, sessions={"fox": theirs})

    folder = here("aaa")                                                                                  # the same dataset
    assert client.post("/api/backup/restore", json={"zip_path": str(path), "replace": True}).json()["sessions"]["replaced"] == 1
    config = json.loads((folder / "config.json").read_text())
    assert config["session_name"] == "there" and (folder / "candidate_manifest.csv").read_text() == manifest_of("there")
    assert config["camtrap_dir"] == "/local/data" and config["image_base_dir"] == "/local/photos"         # where it is here stays
    assert config["session_dir"] == str(folder)

    folder = here("bbb")                                                                                  # another dataset: not this session's review
    assert client.post("/api/backup/restore", json={"zip_path": str(path), "replace": True}).json()["sessions"]["kept"] == 1
    assert json.loads((folder / "config.json").read_text())["session_name"] == "here"


def test_a_swap_that_cannot_even_be_undone_keeps_what_is_left_of_the_old_state_and_says_where(tmp_path, monkeypatch):
    dest = tmp_path / "s"
    dest.mkdir()
    (dest / "config.json").write_text('{"session_name": "old"}')
    (dest / "candidate_manifest.csv").write_text("old")
    real = os.replace
    calls = []

    def failing(source, target):
        calls.append((Path(source).name, Path(target).name))
        if len(calls) >= 4:                          # the third swap fails, and so does every move back
            raise OSError("locked")
        return real(source, target)
    monkeypatch.setattr(os, "replace", failing)
    with pytest.raises(OSError, match="está en"):
        transfer.restore_zip(session_zip({"session_name": "new"}, manifest="new"), dest, True)
    monkeypatch.undo()
    holders = [p for p in dest.iterdir() if p.name.startswith(".replaced-")]
    assert len(holders) == 1
    left = sorted(p.name for p in holders[0].iterdir()) + [n for n in ("config.json", "candidate_manifest.csv") if (dest / n).exists()]
    assert "config.json" in left and "candidate_manifest.csv" in left                                  # nothing of the old state is gone


# ── What the second round found ──────────────────────────────────────────────

def test_a_session_the_app_could_not_open_is_never_restored_and_never_replaces_one_that_works(client, tmp_path):
    folder = settings.default_output_dir / "fox"
    folder.mkdir(parents=True)
    (folder / "config.json").write_text(json.dumps({"session_name": "mine"}))
    (folder / "candidate_manifest.csv").write_text(manifest_of("mine"))
    (folder / "rejected_media.json").write_text('["mine"]')
    broken = session_zip(manifest="a,b\n1,2\n")                                     # no ts column: it cannot be opened
    path = backup_file(tmp_path, sessions={"fox": broken})
    shown = client.post("/api/backup/read", json={"zip_path": str(path)}).json()["sessions"][0]
    assert shown["invalid"] is True
    answer = client.post("/api/backup/restore", json={"zip_path": str(path), "replace": True})
    assert answer.status_code == 400 and "candidate_manifest.csv" in answer.json()["detail"]
    assert (folder / "rejected_media.json").read_text() == '["mine"]'                # what worked still does
    assert client.post("/api/backup/read", json={"zip_path": str(backup_file(tmp_path, sessions={"ok": session_zip()}, name="ok.zip"))}).json()["sessions"][0]["invalid"] is False


def test_a_restored_session_can_be_opened(client, camtrap_dir, tmp_path, monkeypatch):
    a_session(client, camtrap_dir, tmp_path)
    path = made(client, tmp_path)
    another_computer(monkeypatch, tmp_path)
    client.post("/api/backup/restore", json={"zip_path": str(path)})
    folder = client.get("/api/session/recent").json()[0]["session_dir"]
    assert client.post("/api/session/load", json={"session_dir": folder}).status_code == 200


@pytest.mark.parametrize("local,theirs,kept", [("aaa", None, True), (None, "aaa", True), ("aaa", "bbb", True), ("aaa", "aaa", False), (None, None, False)])
def test_a_replace_needs_the_fingerprints_to_agree_or_both_be_missing(client, tmp_path, local, theirs, kept):
    folder = settings.default_output_dir / "fox"
    folder.mkdir(parents=True)
    (folder / "config.json").write_text(json.dumps({"session_name": "here", **({"dataset_fingerprint": local} if local else {})}))
    (folder / "candidate_manifest.csv").write_text(manifest_of("here"))
    config = {"session_name": "there", **({"dataset_fingerprint": theirs} if theirs else {})}
    path = backup_file(tmp_path, sessions={"fox": session_zip(config)})
    done = client.post("/api/backup/restore", json={"zip_path": str(path), "replace": True}).json()["sessions"]
    saved = json.loads((folder / "config.json").read_text())
    assert (done["kept"], done["replaced"]) == ((1, 0) if kept else (0, 1))
    assert saved["session_name"] == ("here" if kept else "there")
    assert saved.get("dataset_fingerprint") == local                                    # a replace never changes the dataset of a session


def test_a_log_level_that_comes_back_runs_at_once(client, tmp_path, monkeypatch):
    from camtrap_verify.shared.infrastructure import logging_setup
    applied = []
    monkeypatch.setattr(logging_setup, "apply_level", lambda level: applied.append(level))
    path = backup_file(tmp_path, settings_={"log_level": "DEBUG"})
    assert client.post("/api/backup/restore", json={"zip_path": str(path)}).status_code == 200
    assert applied == [logging_setup.effective_level()] and client.get("/api/preferences").json()["log_level"] == "DEBUG"


def test_deeply_nested_json_is_a_400_not_a_crash(client, tmp_path):
    deep = "[" * 200_000
    path = backup_file(tmp_path, raw={"manifest.json": deep, "settings.json": "{}"})
    assert client.post("/api/backup/read", json={"zip_path": str(path)}).status_code == 400
    nested = io.BytesIO()
    with zipfile.ZipFile(nested, "w") as zf:
        zf.writestr("config.json", deep)
        zf.writestr("candidate_manifest.csv", manifest_of())
    path = backup_file(tmp_path, sessions={"fox": nested.getvalue()}, name="deep.zip")
    assert client.post("/api/backup/restore", json={"zip_path": str(path)}).status_code == 400


def test_a_decision_file_in_capitals_travels_too(client, tmp_path):
    path = backup_file(tmp_path, sessions={"fox": session_zip(extra={"decisions/a.CSV": "x\n1\n"})})
    assert client.post("/api/backup/restore", json={"zip_path": str(path)}).status_code == 200
    assert [p.name for p in (settings.default_output_dir / "fox" / "decisions").iterdir()] == ["a.CSV"]


def test_a_backup_with_more_sessions_than_the_list_holds_keeps_the_first_ones_in_the_list(client, tmp_path):
    from camtrap_verify.modules.sessions.domain.records import MAX_RECENT_SESSIONS
    names = [f"s{i:02d}" for i in range(MAX_RECENT_SESSIONS + 4)]
    path = backup_file(tmp_path, sessions={n: session_zip() for n in names})
    assert client.post("/api/backup/restore", json={"zip_path": str(path)}).json()["sessions"]["added"] == len(names)
    assert [Path(e["session_dir"]).name for e in client.get("/api/session/recent").json()] == names[:MAX_RECENT_SESSIONS]
    assert all((settings.default_output_dir / n / "config.json").is_file() for n in names)            # all are on the disk


def test_a_file_that_grows_after_it_was_looked_at_is_not_read_beyond_the_limit(client, tmp_path, monkeypatch):
    from camtrap_verify.modules.backup.infrastructure import zip_archive
    monkeypatch.setattr(zip_archive, "MAX_BYTES", 2000)
    path = backup_file(tmp_path, settings_={"trapper_user": "x" * 5000})
    assert path.stat().st_size > 2000
    answer = client.post("/api/backup/read", json={"zip_path": str(path)})
    assert answer.status_code == 400 and "demasiado grande" in answer.json()["detail"]


# ── What CodeRabbit found ────────────────────────────────────────────────────

def _zip_with(method, name="settings.json", body=b'{"trapper_user": "me"}' * 50, damage=True) -> bytes:
    """A backup whose ``name`` is packed with ``method`` and, if asked, has a byte of that packed data changed."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as zf:
        zf.writestr("manifest.json", json.dumps({"format": "camtrap-verify-backup", "version": 1, "sessions": []}))
        zf.writestr(zipfile.ZipInfo(name), body, compress_type=method)
    raw = bytearray(buffer.getvalue())
    if damage:
        start = raw.index(name.encode()) + len(name)
        for at in range(start + 4, start + 12):                       # inside the packed data, after the header of the member
            raw[at] ^= 0xFF
    return bytes(raw)


@pytest.mark.parametrize("method", [zipfile.ZIP_BZIP2, zipfile.ZIP_LZMA, zipfile.ZIP_DEFLATED])
def test_a_member_packed_another_way_and_damaged_is_a_400_never_a_500(client, tmp_path, method):
    path = tmp_path / "other.zip"
    path.write_bytes(_zip_with(method))
    for route in ("read", "restore"):
        assert client.post(f"/api/backup/{route}", json={"zip_path": str(path)}).status_code == 400


def test_a_file_name_that_is_not_utf8_is_a_400_in_a_backup_and_in_a_session(client, tmp_path):
    def spoiled(inner: bytes) -> bytes:
        raw = bytearray(inner)
        marker = "é".encode()
        while marker in raw:                                          # local header and central directory: the same length
            at = raw.index(marker)
            raw[at:at + 2] = b"\xff\xfe"
        return bytes(raw)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as zf:
        zf.writestr("manifest.json", json.dumps({"format": "camtrap-verify-backup", "version": 1, "sessions": []}))
        zf.writestr("settings.json", "{}")
        zf.writestr("é.txt", "x")                                     # the UTF-8 flag is set for a name like this
    path = tmp_path / "name.zip"
    path.write_bytes(spoiled(buffer.getvalue()))
    assert client.post("/api/backup/read", json={"zip_path": str(path)}).status_code == 400
    inner = io.BytesIO()
    with zipfile.ZipFile(inner, "w") as zf:
        zf.writestr("config.json", "{}")
        zf.writestr("candidate_manifest.csv", manifest_of())
        zf.writestr("é.txt", "x")
    path = backup_file(tmp_path, sessions={"fox": spoiled(inner.getvalue())}, name="inner.zip")
    assert client.post("/api/backup/restore", json={"zip_path": str(path)}).status_code == 400
    assert not (settings.default_output_dir / "fox").exists()


def folders_of(content: bytes) -> list[str]:
    return [s["folder"] for s in json.loads(zipfile.ZipFile(io.BytesIO(content)).read("manifest.json"))["sessions"]]


def test_a_backup_is_made_only_of_what_this_app_would_restore(client, camtrap_dir, tmp_path, monkeypatch):
    from camtrap_verify.modules.backup.application import use_cases
    a_session(client, camtrap_dir, tmp_path)
    assert len(folders_of(client.get("/api/backup", params={"sessions": True}).content)) == 1

    with monkeypatch.context() as patch:                                          # only what is patched here is undone
        patch.setattr(use_cases, "MAX_SESSION_BYTES", 10)                         # larger than a restore reads
        answer = client.get("/api/backup", params={"sessions": True})
        assert answer.status_code == 200 and folders_of(answer.content) == []
    with monkeypatch.context() as patch:
        patch.setattr(use_cases, "MAX_SESSIONS", 0)                               # more sessions than a restore takes
        assert folders_of(client.get("/api/backup", params={"sessions": True}).content) == []

    folder = Path(client.get("/api/session/recent").json()[0]["session_dir"])
    (folder / "candidate_manifest.csv").write_text("a,b\n1,2\n")                  # the app could not open it: the restore would refuse it
    assert folders_of(client.get("/api/backup", params={"sessions": True}).content) == []


def test_the_backup_that_is_made_is_one_that_restores(client, camtrap_dir, tmp_path, monkeypatch):
    a_session(client, camtrap_dir, tmp_path)
    path = made(client, tmp_path)
    another_computer(monkeypatch, tmp_path)
    done = client.post("/api/backup/restore", json={"zip_path": str(path)})
    assert done.status_code == 200 and done.json()["sessions"]["added"] == 1


@pytest.mark.parametrize("method", [zipfile.ZIP_BZIP2, zipfile.ZIP_LZMA])
def test_a_session_with_a_member_packed_another_way_and_damaged_is_found_before_anything_is_written(client, tmp_path, method):
    packed = io.BytesIO()                                                           # a session that is fine but for one member
    with zipfile.ZipFile(packed, "w") as out:
        out.writestr("config.json", "{}")
        out.writestr("candidate_manifest.csv", manifest_of())
        out.writestr(zipfile.ZipInfo("decisions/a.csv"), b"x,y\n1,2\n" * 200, compress_type=method)
    data = bytearray(packed.getvalue())
    at = data.index(b"decisions/a.csv") + len(b"decisions/a.csv")
    for i in range(at + 4, at + 12):
        data[i] ^= 0xFF
    path = backup_file(tmp_path, sessions={"fox": bytes(data)}, settings_={"trapper_user": "me"})
    answer = client.post("/api/backup/restore", json={"zip_path": str(path)})
    assert answer.status_code == 400 and "fox" in answer.json()["detail"]
    assert client.get("/api/preferences").json()["trapper_user"] == "" and not (settings.default_output_dir / "fox").exists()


# ── What the third round found ───────────────────────────────────────────────

def left_out_of(content: bytes) -> list[dict]:
    return json.loads(zipfile.ZipFile(io.BytesIO(content)).read("manifest.json")).get("left_out", [])


def test_a_session_left_out_of_a_backup_is_said_with_its_reason_before_and_in_the_file(client, camtrap_dir, tmp_path, monkeypatch):
    from camtrap_verify.modules.backup.application import use_cases
    from camtrap_verify.modules.sessions.infrastructure import folders
    a_session(client, camtrap_dir, tmp_path)
    nothing = client.get("/api/backup/plan", params={"sessions": True}).json()
    assert len(nothing["sessions"]) == 1 and nothing["left_out"] == []
    assert client.get("/api/backup/plan").json() == {"sessions": [], "left_out": []}                    # no sessions asked: none to leave out
    assert left_out_of(client.get("/api/backup", params={"sessions": True}).content) == []              # the file says nothing when nothing is missing
    folder = nothing["sessions"][0]["folder"]

    for patched, reason in ((("MAX_SESSION_BYTES", 10), "too_large"), (("MAX_SESSIONS", 0), "too_many")):
        with monkeypatch.context() as patch:
            patch.setattr(use_cases, *patched)
            plan = client.get("/api/backup/plan", params={"sessions": True}).json()
            assert plan["sessions"] == [] and plan["left_out"] == [{"folder": folder, "reason": reason}]
            assert left_out_of(client.get("/api/backup", params={"sessions": True}).content) == [{"folder": folder, "reason": reason}]
    with monkeypatch.context() as patch:
        patch.setattr(folders, "export_zip", lambda sd: (_ for _ in ()).throw(OSError("unreadable")))
        assert client.get("/api/backup/plan", params={"sessions": True}).json()["left_out"] == [{"folder": folder, "reason": "unreadable"}]
    session_dir = Path(client.get("/api/session/recent").json()[0]["session_dir"])
    (session_dir / "candidate_manifest.csv").write_text("a,b\n1,2\n")
    assert client.get("/api/backup/plan", params={"sessions": True}).json()["left_out"] == [{"folder": folder, "reason": "not_restorable"}]


@pytest.mark.parametrize("config", [
    {"session_name": {"a": 1}}, {"session_name": ["Fox"]}, {"target_species": "Vulpes"}, {"target_species": None}, {"target_species": [1]},
    {"study_start": {"x": 1}}, {"study_end": [1]}, {"session_name": True}])
def test_a_session_the_list_of_recent_sessions_could_not_show_is_not_restored(client, tmp_path, config):
    path = backup_file(tmp_path, sessions={"fox": session_zip(config)})
    assert client.post("/api/backup/read", json={"zip_path": str(path)}).json()["sessions"][0]["invalid"] is True
    assert client.post("/api/backup/restore", json={"zip_path": str(path)}).status_code == 400
    assert client.get("/api/session/recent").status_code == 200 and not (settings.default_output_dir / "fox").exists()


def test_a_session_with_values_the_list_shows_is_restored_and_listed(client, tmp_path):
    config = {"session_name": "Foxes", "target_species": ["Vulpes vulpes"], "study_start": "2025-11-01", "study_end": 20251110}
    path = backup_file(tmp_path, sessions={"fox": session_zip(config)})
    assert client.post("/api/backup/restore", json={"zip_path": str(path)}).status_code == 200
    assert [e["session_name"] for e in client.get("/api/session/recent").json()] == ["Foxes"]


def test_what_the_settings_hold_is_what_a_backup_can_hold(client, tmp_path):
    from camtrap_verify.modules.preferences.application.use_cases import MAX_TEXT, MAX_URL
    assert client.post("/api/preferences", json={"trapper_url": "https://t.example/" + "a" * MAX_URL}).status_code == 422
    assert client.post("/api/preferences", json={"trapper_user": "u" * (MAX_TEXT + 1)}).status_code == 422
    assert client.post("/api/preferences", json={"trapper_url": "https://t.example/" + "a" * 100, "trapper_user": "u" * MAX_TEXT}).status_code == 200
    path = backup_file(tmp_path, settings_={"trapper_url": "https://t.example/" + "a" * (MAX_URL + 1), "trapper_user": "ok"})
    read = client.post("/api/backup/read", json={"zip_path": str(path)}).json()["settings"]
    assert counts(read) == {"new": 0, "same": 0, "different": 1, "ignored": 1}                          # the user differs from the one saved; the URL is ignored
    made_ = made(client, tmp_path, sessions=False)
    assert client.post("/api/backup/read", json={"zip_path": str(made_)}).status_code == 200            # what is made can be read


def test_two_decision_files_that_differ_only_in_case_are_refused(client, tmp_path):
    path = backup_file(tmp_path, sessions={"fox": session_zip(extra={"decisions/a.csv": "x\n1\n", "decisions/A.CSV": "y\n2\n"})})
    answer = client.post("/api/backup/restore", json={"zip_path": str(path)})
    assert answer.status_code == 400 and not (settings.default_output_dir / "fox").exists()


def test_a_zip_with_a_crowd_of_entries_nobody_asked_for_is_refused(client, tmp_path, monkeypatch):
    from camtrap_verify.modules.sessions.infrastructure import transfer
    crowd = io.BytesIO()
    with zipfile.ZipFile(crowd, "w") as zf:
        zf.writestr("config.json", "{}")
        zf.writestr("candidate_manifest.csv", manifest_of())
        for i in range(30):
            zf.writestr(f"unknown/{i}.txt", "")                                                           # ignored one by one, but they are read whole
    with monkeypatch.context() as patch:
        patch.setattr(transfer, "MAX_ENTRIES", 10)
        path = backup_file(tmp_path, sessions={"fox": crowd.getvalue()})
        assert client.post("/api/backup/restore", json={"zip_path": str(path)}).status_code == 400
    outer = tmp_path / "outer.zip"
    with zipfile.ZipFile(outer, "w") as zf:
        zf.writestr("manifest.json", json.dumps({"format": "camtrap-verify-backup", "version": 1, "sessions": []}))
        zf.writestr("settings.json", "{}")
        for i in range(202):
            zf.writestr(f"unknown/{i}.txt", "")
    assert client.post("/api/backup/read", json={"zip_path": str(outer)}).status_code == 400


def test_a_folder_with_a_config_that_cannot_be_read_is_not_taken_for_a_session(client, tmp_path):
    folder = settings.default_output_dir / "fox"
    folder.mkdir(parents=True)
    (folder / "config.json").write_text("{not json")
    (folder / "rejected_media.json").write_text('["mine"]')
    path = backup_file(tmp_path, sessions={"fox": session_zip()})
    assert client.post("/api/backup/read", json={"zip_path": str(path)}).json()["sessions"][0]["blocked"] is True
    done = client.post("/api/backup/restore", json={"zip_path": str(path), "replace": True}).json()
    assert done["sessions"]["replaced"] == 0 and (folder / "rejected_media.json").read_text() == '["mine"]'


def test_a_backup_of_only_the_minimum_is_read(client, tmp_path):
    """The schemas of the answers do not ask for more than the domain does: a manifest of only its format and version, no settings and no sessions."""
    from camtrap_verify.modules.backup.domain.records import FORMAT, MANIFEST, SETTINGS
    path = tmp_path / "minimum.zip"
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr(MANIFEST, json.dumps({"format": FORMAT, "version": 1}))
        zf.writestr(SETTINGS, json.dumps({}))
    answer = client.post("/api/backup/read", json={"zip_path": str(path)})
    assert answer.status_code == 200
    read = answer.json()
    assert read["sessions"] == [] and counts(read["settings"]) == {"new": 0, "same": 0, "different": 0, "ignored": 0}
    assert read["manifest"]["version"] == 1
