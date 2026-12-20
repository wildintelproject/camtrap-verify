"""The backup contract over the settings and the sessions."""
import logging
from collections.abc import Callable
from datetime import datetime

from camtrap_verify.modules.backup.domain.shapes import FailedSession
from camtrap_verify.modules.backup.domain.ports import BackupArchive, BackupService
from camtrap_verify.modules.backup.domain.records import FORMAT, MAX_BYTES, MAX_JSON_BYTES, MAX_SESSION_BYTES, MAX_SESSIONS, VERSION, LeftOut
from camtrap_verify.modules.preferences.domain.ports import PreferencesService
from camtrap_verify.modules.sessions.domain.ports import SessionArchive, SessionBackupService
from camtrap_verify.shared.errors import AppError, BackupRefused
from camtrap_verify.modules.backup.domain.shapes import BackupContents, BackupPlan, Restoration

logger = logging.getLogger(__name__)


class BackupUseCases(BackupService):
    def __init__(self, archive: BackupArchive, preferences: PreferencesService, sessions: SessionBackupService,
                 version: Callable[[], str]) -> None:
        self._archive = archive
        self._preferences = preferences
        self._sessions = sessions
        self._version = version

    def make(self, with_sessions: bool) -> tuple[str, bytes]:
        now = datetime.now()
        archives, left_out = self._gather(with_sessions)
        manifest: dict = {
            "format": FORMAT, "version": VERSION, "app": "camtrap-verify", "app_version": self._version(),
            "created_at": now.isoformat(timespec="seconds"),
            "sessions": [{"folder": a.folder, "session_name": a.session_name} for a in archives],
        }
        if left_out:
            manifest["left_out"] = [{"folder": x.folder, "reason": x.reason} for x in left_out]       # the file says it too
        data = self._archive.write(manifest, self._preferences.portable(), archives)
        logger.info("Backup made: %d sessions, %d left out", len(archives), len(left_out))
        return f"camtrap-verify-backup-{now:%Y%m%d-%H%M%S}.zip", data

    def plan(self, with_sessions: bool) -> BackupPlan:
        archives, left_out = self._gather(with_sessions)
        return {"sessions": [{"folder": a.folder, "session_name": a.session_name} for a in archives],
                "left_out": [{"folder": x.folder, "reason": x.reason} for x in left_out]}

    def _gather(self, with_sessions: bool) -> tuple[list[SessionArchive], list[LeftOut]]:
        """The sessions a backup holds and the ones it leaves out, with the reason of each."""
        if not with_sessions:
            return [], []
        export = self._sessions.export_recent()
        kept, refused = self._restorable_only(export.archives)
        return kept, [LeftOut(x.folder, x.reason) for x in export.left_out] + refused

    def read(self, zip_path: str) -> BackupContents:
        backup = self._archive.read(zip_path)
        return {
            "manifest": backup.manifest,
            "settings": self._preferences.compare(backup.settings),
            "sessions": [{"folder": s.folder, "session_name": s.session_name, "exists": state == "session", "blocked": state == "other",
                          "invalid": not self._restorable(backup.data[s.folder])}
                         for s in backup.sessions for state in [self._sessions.session_folder_state(s.folder)]],
        }

    def _restorable_only(self, archives: list[SessionArchive]) -> tuple[list[SessionArchive], list[LeftOut]]:
        """A backup is a promise that it can be put back, here or on another computer: a session this app would refuse to restore (it
        cannot be opened, or it is larger than a backup holds) is left out, as one that cannot be read is, and the reason is kept."""
        kept: list[SessionArchive] = []
        refused: list[LeftOut] = []
        room = MAX_BYTES - 2 * MAX_JSON_BYTES              # what the sessions of a backup may add up to
        for archive in archives:
            if len(archive.data) > MAX_SESSION_BYTES or len(archive.data) > room:
                reason = "too_large"
            elif len(kept) >= MAX_SESSIONS:
                reason = "too_many"
            elif not self._restorable(archive.data):
                reason = "not_restorable"
            else:
                room -= len(archive.data)
                kept.append(archive)
                continue
            logger.warning("A session left out of the backup, a restore would not take it (%s): %s", reason, archive.folder)
            refused.append(LeftOut(archive.folder, reason))
        return kept, refused

    def _restorable(self, data: bytes) -> bool:
        try:
            self._sessions.check_zip(data)
        except AppError:
            return False
        return True

    def restore(self, zip_path: str, replace: bool) -> Restoration:
        backup = self._archive.read(zip_path)           # read once: what is checked below is what is written
        for entry in backup.sessions:                   # all of it is checked first: a backup with a session that is not one changes nothing
            try:
                self._sessions.check_zip(backup.data[entry.folder])
            except AppError as exc:
                raise BackupRefused(400, f"La sesión «{entry.folder}» de la copia no es válida: {exc.detail}") from exc
        settings = self._preferences.restore(backup.settings, replace)
        counts = {"added": 0, "replaced": 0, "kept": 0}
        failed: list[FailedSession] = []
        back: list[str] = []
        for entry in backup.sessions:
            try:
                result = self._sessions.restore_session(entry.folder, backup.data[entry.folder], replace)
            except (AppError, OSError) as exc:
                logger.warning("A session of the backup could not be restored: %s", entry.folder, exc_info=True)
                failed.append({"folder": entry.folder, "error": exc.detail if isinstance(exc, AppError) else str(exc)})
                continue
            counts[result] += 1
            if result != "kept":
                back.append(entry.folder)
        if back:
            self._sessions.remember_restored(back)
        logger.info("Backup restored: settings %s, sessions %s, %d failed", settings, counts, len(failed))
        return {"settings": settings, "sessions": {"added": counts["added"], "replaced": counts["replaced"], "kept": counts["kept"], "failed": failed}}
