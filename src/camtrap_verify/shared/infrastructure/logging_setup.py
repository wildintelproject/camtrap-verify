"""The app's logging: to the console and to a rotating file in the app's folder, at the level the settings page sets
(the preference ``log_level``), which is changed on the fly when it is saved (``apply_level``).

``CAMTRAP_LOG_LEVEL``, when set, wins over the settings page: handy for a one-off debugging session.

At DEBUG the app logs each step of its work with the full tracebacks; the libraries' own chatter (httpcore, urllib3…)
stays at INFO."""
from __future__ import annotations

import logging
import sys
from collections.abc import Callable
from logging.handlers import RotatingFileHandler
from pathlib import Path

from camtrap_verify.shared.errors import AppError
from camtrap_verify.shared.infrastructure.settings import settings

LEVELS = ("ERROR", "WARNING", "INFO", "DEBUG")
LOG_FORMAT = "%(asctime)s  %(levelname)-8s  %(name)s  %(message)s"
MAX_BYTES = 5 * 1024 * 1024
BACKUP_COUNT = 5

# Too chatty below INFO even when debugging the app.
_NOISY = ("httpcore", "httpx", "urllib3", "multipart", "python_multipart", "watchfiles", "asyncio", "PIL")
_MARK = "_camtrap_verify"


def log_file() -> Path:
    return settings.app_dir / "logs" / "camtrap-verify.log"


def env_override() -> str | None:
    """The level ``CAMTRAP_LOG_LEVEL`` sets, if it is set."""
    return settings.log_level if "log_level" in settings.model_fields_set else None


# Gives the level the settings page saved: the wiring sets it, as this module knows nothing of the preferences.
_saved_level: Callable[[], str] = lambda: "INFO"


def use_saved_level(saved_level: Callable[[], str]) -> None:
    global _saved_level
    _saved_level = saved_level


def effective_level() -> str:
    """The environment's level if set, else the settings page's."""
    if (env := env_override()) is not None:
        return env
    try:
        level = _saved_level()
    except Exception:  # an unreadable preferences file must not stop the logging
        return "INFO"
    return level if level in LEVELS else "INFO"


class _HealthCheckFilter(logging.Filter):
    """Drops the access log's /api/health lines, which the page polls, unless debugging."""

    def filter(self, record: logging.LogRecord) -> bool:
        if logging.getLogger().isEnabledFor(logging.DEBUG):
            return True
        args = record.args if isinstance(record.args, tuple) else ()
        return not (len(args) >= 3 and str(args[2]).startswith("/api/health"))


def _ours(handler: logging.Handler) -> bool:
    return getattr(handler, _MARK, False)


def _mark(handler: logging.Handler) -> logging.Handler:
    setattr(handler, _MARK, True)
    handler.setFormatter(logging.Formatter(LOG_FORMAT, datefmt="%Y-%m-%d %H:%M:%S"))
    return handler


def configure() -> None:
    """Sets the handlers up (once, however many times it is called) and the level."""
    root = logging.getLogger()
    if not any(_ours(h) for h in root.handlers):
        root.addHandler(_mark(logging.StreamHandler(sys.stderr)))
        try:
            log_file().parent.mkdir(parents=True, exist_ok=True)
            with log_file().open("a", encoding="utf-8"):      # the handler opens the file only at the first line: find out now
                pass
            root.addHandler(_mark(RotatingFileHandler(log_file(), maxBytes=MAX_BYTES, backupCount=BACKUP_COUNT,
                                                      encoding="utf-8", delay=True)))
        except OSError as exc:  # a read-only folder: console only
            logging.getLogger(__name__).warning("Cannot write the log file %s: %s", log_file(), exc)
        logging.getLogger("uvicorn.access").addFilter(_HealthCheckFilter())
    apply_level(effective_level())


def apply_level(level: str) -> None:
    """Changes the level on the fly (the settings page's Save)."""
    level = level.upper()
    if level not in (*LEVELS, "CRITICAL"):
        level = "INFO"
    logging.getLogger().setLevel(level)
    for name in _NOISY:
        logging.getLogger(name).setLevel(max(logging.getLevelName(level), logging.INFO))
    logging.getLogger(__name__).info("Log level: %s — log file: %s", level, log_file())


def clear_log() -> int:
    """Deletes the log file and its rotated copies, closing the file first (Windows cannot delete an open file);
    it is reopened on the next line logged. Returns how many files were deleted."""
    handlers = [h for h in logging.getLogger().handlers if _ours(h) and isinstance(h, RotatingFileHandler)]
    for handler in handlers:        # locked from the close to the last delete: no thread reopens the file (and writes to a deleted one) in between
        handler.acquire()
    path = log_file()
    deleted = 0
    failure: OSError | None = None
    try:
        for handler in handlers:
            handler.close()
        for candidate in [path, *(path.with_name(f"{path.name}.{i}") for i in range(1, BACKUP_COUNT + 1))]:
            try:
                candidate.unlink()
                deleted += 1
            except FileNotFoundError:
                pass
            except OSError as exc:      # in use by another program (Windows), or not ours to delete
                failure = exc
                break
    finally:
        for handler in reversed(handlers):
            handler.release()
    if failure is not None:             # said out of the lock: logging reopens the file
        logging.getLogger(__name__).warning("Cannot delete the log file: %s", failure)
        raise AppError(409, f"The log file could not be deleted ({failure.strerror or failure}). "
                            "Close what uses it, or try again.") from failure
    logging.getLogger(__name__).info("Log cleared (%d file(s) deleted)", deleted)
    return deleted
