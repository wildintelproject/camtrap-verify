"""What the preferences module is made of."""
from dishka import Provider, Scope, provide

from camtrap_verify.modules.preferences.application.use_cases import PreferencesUseCases
from camtrap_verify.modules.preferences.domain.ports import AppLog, PreferencesService, PreferencesStore
from camtrap_verify.modules.preferences.infrastructure.app_log import LoggingSetupLog
from camtrap_verify.modules.preferences.infrastructure.file import PreferencesFile
from camtrap_verify.shared.infrastructure import logging_setup
from camtrap_verify.shared.infrastructure.settings import settings


def configure_logging() -> None:
    """Starts the logging at the level the user saved (or the environment's)."""
    logging_setup.use_saved_level(lambda: str(PreferencesFile(lambda: settings.app_dir).read().get("log_level", "INFO")))
    logging_setup.configure()


class PreferencesProvider(Provider):
    scope = Scope.APP

    @provide
    def store(self) -> PreferencesStore:
        return PreferencesFile(lambda: settings.app_dir)

    log = provide(LoggingSetupLog, provides=AppLog)
    service = provide(PreferencesUseCases, provides=PreferencesService)
