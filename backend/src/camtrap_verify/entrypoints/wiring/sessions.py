"""What the sessions module is made of."""
from dishka import Provider, Scope, provide

from camtrap_verify.modules.sessions.application.use_cases import SessionUseCases
from camtrap_verify.modules.sessions.application.photos import PhotoUseCases
from camtrap_verify.modules.sessions.domain.ports import PhotoService, SessionService, SessionStore
from camtrap_verify.modules.sessions.infrastructure.folders import SessionFolders
from camtrap_verify.entrypoints.wiring.preferences import output_dir
from camtrap_verify.modules.preferences.domain.ports import PreferencesStore
from camtrap_verify.shared.infrastructure.settings import settings


class SessionsProvider(Provider):
    scope = Scope.APP

    @provide
    def store(self, preferences: PreferencesStore) -> SessionStore:
        return SessionFolders(lambda: settings.app_dir, lambda: output_dir(preferences))

    service = provide(SessionUseCases, provides=SessionService)
    photos = provide(PhotoUseCases, provides=PhotoService)
