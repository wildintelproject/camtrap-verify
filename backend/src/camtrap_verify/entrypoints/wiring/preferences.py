"""What the preferences module is made of."""
from dishka import Provider, Scope, provide

from camtrap_verify.modules.preferences.application.use_cases import PreferencesUseCases
from camtrap_verify.modules.preferences.domain.ports import PreferencesService, PreferencesStore
from camtrap_verify.modules.preferences.infrastructure.file import PreferencesFile
from camtrap_verify.shared.infrastructure.settings import settings


class PreferencesProvider(Provider):
    scope = Scope.APP

    @provide
    def store(self) -> PreferencesStore:
        return PreferencesFile(lambda: settings.app_dir)

    service = provide(PreferencesUseCases, provides=PreferencesService)
