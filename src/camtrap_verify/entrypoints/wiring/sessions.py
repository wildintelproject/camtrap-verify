"""What the sessions module is made of."""
from dishka import Provider, Scope, alias, provide

from camtrap_verify.modules.sessions.application.use_cases import SessionUseCases
from camtrap_verify.modules.sessions.application.photos import PhotoUseCases
from camtrap_verify.modules.sessions.domain.ports import (
    PhotoService, SessionBackupService, SessionLibraryService, SessionService, SessionStore,
)
from camtrap_verify.modules.sessions.infrastructure.folders import SessionFolders
from camtrap_verify.modules.preferences.domain.ports import PreferencesService
from camtrap_verify.shared.infrastructure.settings import settings


class SessionsProvider(Provider):
    scope = Scope.APP

    @provide
    def store(self, preferences: PreferencesService) -> SessionStore:
        return SessionFolders(lambda: settings.app_dir, lambda: preferences.output_dir(settings.default_output_dir))

    use_cases = provide(SessionUseCases)          # one object, asked for by what each client needs of it
    service = alias(source=SessionUseCases, provides=SessionService)
    library = alias(source=SessionUseCases, provides=SessionLibraryService)
    backup = alias(source=SessionUseCases, provides=SessionBackupService)
    photos = provide(PhotoUseCases, provides=PhotoService)
