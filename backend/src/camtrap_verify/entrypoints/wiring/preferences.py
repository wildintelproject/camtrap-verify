"""What the preferences module is made of."""
from pathlib import Path

from dishka import Provider, Scope, provide

from camtrap_verify.modules.preferences.application.use_cases import PreferencesUseCases
from camtrap_verify.modules.preferences.domain.ports import PreferencesService, PreferencesStore
from camtrap_verify.modules.preferences.infrastructure.file import PreferencesFile
from camtrap_verify.shared.infrastructure import logging_setup
from camtrap_verify.shared.infrastructure.settings import settings


def output_dir(store: PreferencesStore) -> Path:
    """Where new sessions are kept: what the user chose, else the app's own folder. Asked each time, so a change is seen at once."""
    chosen = store.read().get("output_dir")
    return Path(chosen.strip()).expanduser() if isinstance(chosen, str) and chosen.strip() else settings.default_output_dir


def configure_logging() -> None:
    """Starts the logging at the level the user saved (or the environment's)."""
    logging_setup.use_saved_level(lambda: PreferencesFile(lambda: settings.app_dir).read().get("log_level", "INFO"))
    logging_setup.configure()


class PreferencesProvider(Provider):
    scope = Scope.APP

    @provide
    def store(self) -> PreferencesStore:
        return PreferencesFile(lambda: settings.app_dir)

    service = provide(PreferencesUseCases, provides=PreferencesService)
