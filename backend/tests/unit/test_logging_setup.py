"""The log file: where it is, the level on the fly, downloading and clearing it (#142)."""
import logging

import pytest
from fastapi.testclient import TestClient

from camtrap_verify.shared.infrastructure import logging_setup
from camtrap_verify.shared.infrastructure.settings import settings


@pytest.fixture
def logs(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "app_dir", tmp_path)
    import camtrap_verify.web.main  # noqa: F401  (installs the real callback of the saved level: the snapshot is taken after it)
    root = logging.getLogger()
    before, level = list(root.handlers), root.level
    saved_level = logging_setup._saved_level
    noisy = {name: logging.getLogger(name).level for name in logging_setup._NOISY}
    for h in before:
        if logging_setup._ours(h):
            root.removeHandler(h)
    logging_setup.use_saved_level(lambda: "INFO")
    logging_setup.configure()
    yield tmp_path / "logs" / "camtrap-verify.log"
    for h in list(root.handlers):
        if logging_setup._ours(h):
            h.close()
            root.removeHandler(h)
    for h in before:
        if h not in root.handlers:
            root.addHandler(h)
    root.setLevel(level)
    logging_setup.use_saved_level(saved_level)
    for name, noisy_level in noisy.items():
        logging.getLogger(name).setLevel(noisy_level)


def test_the_log_goes_to_a_file_in_the_app_folder(logs):
    logging.getLogger("camtrap_verify.test").info("hello log")
    assert "hello log" in logs.read_text(encoding="utf-8")


def test_the_level_changes_on_the_fly(logs):
    logging.getLogger("camtrap_verify.test").debug("not yet")
    logging_setup.apply_level("DEBUG")
    logging.getLogger("camtrap_verify.test").debug("now it is")
    text = logs.read_text(encoding="utf-8")
    assert "not yet" not in text and "now it is" in text


def test_the_environment_wins_over_the_saved_level(logs, monkeypatch):
    logging_setup.use_saved_level(lambda: "DEBUG")
    assert logging_setup.effective_level() == "DEBUG"
    monkeypatch.setattr(settings, "__pydantic_fields_set__", {"log_level"})
    monkeypatch.setattr(settings, "log_level", "WARNING")
    assert logging_setup.effective_level() == "WARNING" and logging_setup.env_override() == "WARNING"


def test_an_unreadable_saved_level_falls_back_to_info(logs):
    def broken() -> str:
        raise OSError("no")
    logging_setup.use_saved_level(broken)
    assert logging_setup.effective_level() == "INFO"


def test_clearing_deletes_the_file_and_the_copies_and_logging_goes_on(logs):
    logging.getLogger("camtrap_verify.test").info("old line")
    old = logs.with_name(logs.name + ".1")
    old.write_text("older", encoding="utf-8")
    assert logging_setup.clear_log() == 2
    assert not old.exists()
    logging.getLogger("camtrap_verify.test").info("new line")
    text = logs.read_text(encoding="utf-8")
    assert "new line" in text and "old line" not in text


def test_the_routes_tell_download_and_clear(logs):
    from camtrap_verify.web.main import app
    client = TestClient(app)
    info = client.get("/api/log/info").json()
    assert info["file"] == str(logs) and info["level_override"] is None
    logging.getLogger("camtrap_verify.test").info("to attach")
    downloaded = client.get("/api/log")
    assert downloaded.status_code == 200 and "to attach" in downloaded.text
    assert client.delete("/api/log").json() == {"deleted": 1}


def test_downloading_without_a_log_says_so(logs, tmp_path, monkeypatch):
    from camtrap_verify.web.main import app
    monkeypatch.setattr(logging_setup, "log_file", lambda: tmp_path / "none.log")
    assert TestClient(app).get("/api/log").status_code == 404


def test_a_log_that_cannot_be_deleted_says_why_instead_of_failing(logs, monkeypatch):
    from pathlib import Path
    from camtrap_verify.shared.errors import AppError
    from camtrap_verify.web.main import app
    logging.getLogger("camtrap_verify.test").info("something")

    def locked(self, *args, **kwargs):
        raise PermissionError(13, "Permission denied")
    monkeypatch.setattr(Path, "unlink", locked)
    with pytest.raises(AppError) as caught:
        logging_setup.clear_log()
    assert caught.value.status_code == 409 and "could not be deleted" in caught.value.detail
    answer = TestClient(app).delete("/api/log")
    assert answer.status_code == 409 and "could not be deleted" in answer.json()["detail"]


def test_a_logs_folder_that_cannot_be_written_leaves_the_console_only(tmp_path, monkeypatch, capsys):
    import os
    from camtrap_verify.shared.infrastructure.settings import settings
    folder = tmp_path / "app"
    (folder / "logs").mkdir(parents=True)
    (folder / "logs").chmod(0o555)
    try:
        if os.access(folder / "logs", os.W_OK):
            pytest.skip("this user can write anywhere (root)")
        monkeypatch.setattr(settings, "app_dir", folder)
        root = logging.getLogger()
        kept = list(root.handlers)
        for h in kept:
            if logging_setup._ours(h):
                root.removeHandler(h)
        try:
            logging_setup.configure()
            logging.getLogger("camtrap_verify.test").warning("hello")
            assert "Logging error" not in capsys.readouterr().err              # no traceback at every line
            assert not any(isinstance(h, logging.handlers.RotatingFileHandler) and logging_setup._ours(h) for h in root.handlers)
        finally:
            for h in list(root.handlers):
                if logging_setup._ours(h):
                    root.removeHandler(h)
            for h in kept:
                root.addHandler(h)
    finally:
        (folder / "logs").chmod(0o755)


def test_the_poll_of_health_stays_out_of_the_log():
    record = logging.LogRecord("uvicorn.access", logging.INFO, "", 0, '%s - "%s %s HTTP/%s" %d', ("127.0.0.1:1", "GET", "/api/health", "1.1", 200), None)
    other = logging.LogRecord("uvicorn.access", logging.INFO, "", 0, '%s - "%s %s HTTP/%s" %d', ("127.0.0.1:1", "GET", "/api/state", "1.1", 200), None)
    filtering = logging_setup._HealthCheckFilter()
    assert filtering.filter(record) is False and filtering.filter(other) is True


def test_clearing_keeps_the_handlers_locked_until_the_last_file_is_deleted(logs, monkeypatch):
    """No other thread may reopen the file between the close and the delete: it would write into a deleted file."""
    import threading
    from pathlib import Path
    logging.getLogger("camtrap_verify.test").info("something")
    handler = next(h for h in logging.getLogger().handlers if logging_setup._ours(h) and isinstance(h, logging.handlers.RotatingFileHandler))
    free_for_others = []
    real_unlink = Path.unlink

    def watching(self, *args, **kwargs):
        def another_thread():
            got = handler.lock.acquire(blocking=False)         # the lock is re-entrant: only a thread of its own tells
            free_for_others.append(got)
            if got:
                handler.lock.release()
        thread = threading.Thread(target=another_thread)
        thread.start()
        thread.join()
        return real_unlink(self, *args, **kwargs)
    monkeypatch.setattr(Path, "unlink", watching)
    logging_setup.clear_log()
    assert free_for_others and not any(free_for_others)
    assert handler.lock.acquire(blocking=False)                # and it is let go afterwards
    handler.lock.release()
