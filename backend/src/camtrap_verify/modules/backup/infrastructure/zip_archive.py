"""The backup as a zip file, built in memory and read without extracting anything to a folder."""
import io
import json
import zipfile
from pathlib import Path

from camtrap_verify.modules.backup.domain.ports import Backup, BackupArchive
from camtrap_verify.modules.backup.domain.records import FORMAT, MANIFEST, SETTINGS, VERSION, BackupSession, session_entry
from camtrap_verify.modules.sessions.domain.ports import SessionArchive
from camtrap_verify.modules.sessions.domain.records import is_folder_name
from camtrap_verify.shared.documents import Document
from camtrap_verify.shared.errors import AppError

MAX_JSON_BYTES = 1024 * 1024                    # the manifest and the settings are small: more than this is not a backup
MAX_SESSION_BYTES = 1024**3                     # a session zip, opened
MAX_BYTES = 8 * 1024**3                         # all of it, opened
MAX_SESSIONS = 200
MAX_TEXT = 200


class ZipBackupArchive(BackupArchive):
    def write(self, manifest: Document, settings: Document, sessions: list[SessionArchive]) -> bytes:
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr(MANIFEST, json.dumps(manifest, indent=2, ensure_ascii=False))
            zf.writestr(SETTINGS, json.dumps(settings, indent=2, ensure_ascii=False))
            for archive in sessions:
                zf.writestr(zipfile.ZipInfo(session_entry(archive.folder)), archive.data, compress_type=zipfile.ZIP_STORED)   # already zipped
        return buffer.getvalue()

    def read(self, zip_path: str) -> Backup:
        with self._open(zip_path) as zf:
            infos = zf.infolist()
            names = [info.filename for info in infos]
            if len(set(names)) != len(names):
                raise AppError(400, "La copia tiene dos archivos con el mismo nombre.")
            if sum(info.file_size for info in infos) > MAX_BYTES:
                raise AppError(400, "El archivo es demasiado grande para ser una copia.")
            manifest = self._json(zf, MANIFEST)
            if manifest.get("format") != FORMAT or not isinstance(manifest.get("version"), int) or isinstance(manifest.get("version"), bool):
                raise AppError(400, "El archivo no es una copia de CamTrap Verify.")
            if manifest["version"] > VERSION:
                raise AppError(400, "La copia es de una versión más nueva de la aplicación: actualízala para restaurarla.")
            settings = self._json(zf, SETTINGS) if SETTINGS in names else {}
            listed = manifest.get("sessions", [])
            if not isinstance(listed, list) or len(listed) > MAX_SESSIONS:
                raise AppError(400, "La lista de sesiones de la copia no es válida.")
            sessions: list[BackupSession] = []
            for item in listed:
                folder = item.get("folder") if isinstance(item, dict) else None
                if not isinstance(folder, str) or not is_folder_name(folder) or session_entry(folder) not in names \
                        or any(s.folder == folder for s in sessions):
                    raise AppError(400, "La lista de sesiones de la copia no es válida.")
                sessions.append(BackupSession(folder, self._text(item.get("session_name"))))
        shown = {key: self._text(manifest.get(key)) for key in ("app", "app_version", "created_at")}
        return Backup({**shown, "version": manifest["version"]}, settings, sessions)

    def session(self, zip_path: str, folder: str) -> bytes:
        if not is_folder_name(folder):
            raise AppError(400, "El nombre de la carpeta de la sesión no es válido.")
        with self._open(zip_path) as zf:
            try:
                info = zf.getinfo(session_entry(folder))
            except KeyError:
                raise AppError(400, f"La copia no tiene la sesión «{folder}».") from None
            if info.file_size > MAX_SESSION_BYTES:
                raise AppError(400, "Una sesión de la copia es demasiado grande.")
            return zf.read(info)

    @staticmethod
    def _open(zip_path: str) -> zipfile.ZipFile:
        path = Path(zip_path)
        if not path.is_file():
            raise AppError(400, f"Archivo no encontrado: {path}")
        try:
            return zipfile.ZipFile(path)
        except (zipfile.BadZipFile, OSError):
            raise AppError(400, "El archivo no es un ZIP válido.") from None

    @staticmethod
    def _json(zf: zipfile.ZipFile, name: str) -> Document:
        try:
            info = zf.getinfo(name)
        except KeyError:
            raise AppError(400, "El archivo no es una copia de CamTrap Verify.") from None
        if info.file_size > MAX_JSON_BYTES:
            raise AppError(400, "El archivo no es una copia de CamTrap Verify.")
        try:
            content = json.loads(zf.read(info).decode("utf-8"))
        except (ValueError, RuntimeError, NotImplementedError):
            raise AppError(400, "La copia está dañada.") from None
        if not isinstance(content, dict):
            raise AppError(400, "La copia está dañada.")
        return content

    @staticmethod
    def _text(value: object) -> str:
        return value[:MAX_TEXT] if isinstance(value, str) else ""
