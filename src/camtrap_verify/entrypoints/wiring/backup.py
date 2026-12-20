"""What the backup module is made of."""
from dishka import Provider, Scope, provide

from camtrap_verify.modules.backup.application.use_cases import BackupUseCases
from camtrap_verify.modules.backup.domain.ports import BackupArchive, BackupService
from camtrap_verify.modules.backup.infrastructure.zip_archive import ZipBackupArchive
from camtrap_verify.modules.preferences.domain.ports import PreferencesService
from camtrap_verify.modules.sessions.domain.ports import SessionBackupService
from camtrap_verify.shared.infrastructure.app_version import app_version


class BackupProvider(Provider):
    scope = Scope.APP

    archive = provide(ZipBackupArchive, provides=BackupArchive)

    @provide
    def service(self, archive: BackupArchive, preferences: PreferencesService, sessions: SessionBackupService) -> BackupService:
        return BackupUseCases(archive, preferences, sessions, app_version)
