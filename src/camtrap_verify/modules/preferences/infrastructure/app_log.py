"""The log of the app, as ``shared/infrastructure/logging_setup`` keeps it."""
from pathlib import Path

from camtrap_verify.modules.preferences.domain.ports import AppLog
from camtrap_verify.shared.infrastructure import logging_setup


class LoggingSetupLog(AppLog):
    def file(self) -> Path:
        return logging_setup.log_file()

    def exists(self) -> bool:
        return logging_setup.log_file().is_file()

    def level_override(self) -> str | None:
        return logging_setup.env_override()

    def apply_level(self) -> None:
        logging_setup.apply_level(logging_setup.effective_level())

    def clear(self) -> int:
        return logging_setup.clear_log()
