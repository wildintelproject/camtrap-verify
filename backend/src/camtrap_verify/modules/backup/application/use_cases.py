"""The backup contract over the settings and the sessions."""
import logging
from collections.abc import Callable
from datetime import datetime

from camtrap_verify.modules.backup.domain.ports import BackupArchive, BackupService
from camtrap_verify.modules.backup.domain.records import FORMAT, VERSION
from camtrap_verify.modules.preferences.domain.ports import PreferencesService
from camtrap_verify.modules.sessions.domain.ports import SessionService
from camtrap_verify.shared.errors import AppError

logger = logging.getLogger(__name__)


class BackupUseCases(BackupService):
    def __init__(self, archive: BackupArchive, preferences: PreferencesService, sessions: SessionService,
                 version: Callable[[], str]) -> None:
        self._archive = archive
        self._preferences = preferences
        self._sessions = sessions
        self._version = version

    def make(self, with_sessions: bool) -> tuple[str, bytes]:
        now = datetime.now()
        archives = self._sessions.export_recent() if with_sessions else []
        manifest = {
            "format": FORMAT, "version": VERSION, "app": "camtrap-verify", "app_version": self._version(),
            "created_at": now.isoformat(timespec="seconds"),
            "sessions": [{"folder": a.folder, "session_name": a.session_name} for a in archives],
        }
        data = self._archive.write(manifest, self._preferences.portable(), archives)
        logger.info("Backup made: %d sessions", len(archives))
        return f"camtrap-verify-backup-{now:%Y%m%d-%H%M%S}.zip", data

    def read(self, zip_path: str) -> dict:
        backup = self._archive.read(zip_path)
        return {
            "manifest": backup.manifest,
            "settings": self._preferences.compare(backup.settings),
            "sessions": [{"folder": s.folder, "session_name": s.session_name, "exists": self._sessions.has_session_folder(s.folder)}
                         for s in backup.sessions],
        }

    def restore(self, zip_path: str, replace: bool) -> dict:
        backup = self._archive.read(zip_path)
        for entry in backup.sessions:           # all of it is checked first: a backup with a session that is not one changes nothing
            try:
                self._sessions.check_zip(self._archive.session(zip_path, entry.folder))
            except AppError as exc:
                raise AppError(400, f"La sesión «{entry.folder}» de la copia no es válida: {exc.detail}") from exc
        settings = self._preferences.restore(backup.settings, replace)
        counts = {"added": 0, "replaced": 0, "kept": 0}
        failed: list[dict] = []
        for entry in backup.sessions:
            try:
                counts[self._sessions.restore_session(entry.folder, self._archive.session(zip_path, entry.folder), replace)] += 1
            except (AppError, OSError) as exc:
                logger.warning("A session of the backup could not be restored: %s", entry.folder, exc_info=True)
                failed.append({"folder": entry.folder, "error": exc.detail if isinstance(exc, AppError) else str(exc)})
        logger.info("Backup restored: settings %s, sessions %s, %d failed", settings, counts, len(failed))
        return {"settings": settings, "sessions": {**counts, "failed": failed}}
