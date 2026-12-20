"""The backup as a zip file, built in memory and read without extracting anything to a folder."""
import io
import json
import lzma
import zipfile
import zlib
from datetime import datetime
from pathlib import Path

from camtrap_verify.modules.backup.domain.ports import Backup, BackupArchive
from camtrap_verify.modules.backup.domain.records import (
    FORMAT, MANIFEST, MAX_BYTES, MAX_JSON_BYTES, MAX_SESSION_BYTES, MAX_SESSIONS, SETTINGS, VERSION, BackupSession, session_entry)
from camtrap_verify.modules.sessions.domain.ports import SessionArchive
from camtrap_verify.modules.sessions.domain.records import is_folder_name
from camtrap_verify.shared.errors import AppError, BackupRefused
from camtrap_verify.modules.backup.domain.shapes import Manifest
from camtrap_verify.modules.preferences.domain.shapes import SettingValues

MAX_TEXT = 200
BROKEN = (zipfile.BadZipFile, zlib.error, lzma.LZMAError, OSError, UnicodeDecodeError, EOFError, RuntimeError, NotImplementedError)     # what a damaged member raises when it is read: bzip2 says OSError, lzma its own, a name that is not UTF-8 says UnicodeDecodeError


def _refused(detail: str) -> AppError:
    """The file is not a backup that can be read (the API answers it as the kind ``backup-refused``)."""
    return BackupRefused(400, detail)


class ZipBackupArchive(BackupArchive):
    def write(self, manifest: Manifest, settings: SettingValues, sessions: list[SessionArchive]) -> bytes:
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
            if len(infos) > MAX_SESSIONS + 2:                                    # the manifest, the settings and the sessions
                raise _refused("La copia tiene demasiados archivos.")
            names = [info.filename for info in infos]
            if len(set(names)) != len(names):
                raise _refused("La copia tiene dos archivos con el mismo nombre.")
            if sum(info.file_size for info in infos) > MAX_BYTES:
                raise _refused("El archivo es demasiado grande para ser una copia.")
            manifest = self._json(zf, MANIFEST)
            version = manifest.get("version")
            if manifest.get("format") != FORMAT or not isinstance(version, int) or isinstance(version, bool):
                raise _refused("El archivo no es una copia de CamTrap Verify.")
            if version > VERSION:
                raise _refused("La copia es de una versión más nueva de la aplicación: actualízala para restaurarla.")
            settings = self._json(zf, SETTINGS)
            listed = manifest.get("sessions", [])
            if not isinstance(listed, list) or len(listed) > MAX_SESSIONS:
                raise _refused("La lista de sesiones de la copia no es válida.")
            sessions: list[BackupSession] = []
            data: dict[str, bytes] = {}
            for item in listed:
                folder = item.get("folder") if isinstance(item, dict) else None
                if not isinstance(folder, str) or not is_folder_name(folder) or session_entry(folder) not in names \
                        or any(s.folder.lower() == folder.lower() for s in sessions):      # two names of one folder on a system that ignores case
                    raise _refused("La lista de sesiones de la copia no es válida.")
                info = zf.getinfo(session_entry(folder))
                if info.file_size > MAX_SESSION_BYTES:
                    raise _refused("Una sesión de la copia es demasiado grande.")
                sessions.append(BackupSession(folder, self._text(item.get("session_name"))))
                data[folder] = self._member(zf, info)
        shown = {key: self._text(manifest.get(key)) for key in ("app", "app_version")}
        return Backup({**shown, "created_at": self._date(manifest.get("created_at")), "version": manifest["version"]}, settings, sessions, data)

    @staticmethod
    def _open(zip_path: str) -> zipfile.ZipFile:
        """The file, read once whole: what is checked and what is restored come from the same bytes, whatever happens to the file meanwhile."""
        path = Path(zip_path)
        if not path.is_file():
            raise _refused(f"Archivo no encontrado: {path}")
        try:
            with path.open("rb") as handle:
                raw = handle.read(MAX_BYTES + 1)           # not more than the limit, whatever the file does meanwhile
            if len(raw) > MAX_BYTES:
                raise _refused("El archivo es demasiado grande para ser una copia.")
        except OSError as exc:
            raise _refused(f"No se pudo leer el archivo: {exc.strerror or exc}") from None
        try:
            return zipfile.ZipFile(io.BytesIO(raw))
        except (zipfile.BadZipFile, UnicodeDecodeError):
            raise _refused("El archivo no es un ZIP válido.") from None

    @staticmethod
    def _member(zf: zipfile.ZipFile, info: zipfile.ZipInfo) -> bytes:
        try:
            return zf.read(info)
        except BROKEN:
            raise _refused("La copia está dañada.") from None

    @classmethod
    def _json(cls, zf: zipfile.ZipFile, name: str) -> dict[str, object]:
        try:
            info = zf.getinfo(name)
        except KeyError:
            raise _refused("El archivo no es una copia de CamTrap Verify.") from None
        if info.file_size > MAX_JSON_BYTES:
            raise _refused("El archivo no es una copia de CamTrap Verify.")
        try:
            content = json.loads(cls._member(zf, info).decode("utf-8"))
        except (ValueError, RecursionError):
            raise _refused("La copia está dañada.") from None
        if not isinstance(content, dict):
            raise _refused("La copia está dañada.")
        return content

    @classmethod
    def _date(cls, value: object) -> str:
        """The date of a backup if it is one, else nothing: the page shows it as a date."""
        text = cls._text(value)
        try:
            datetime.fromisoformat(text)
        except ValueError:
            return ""
        return text

    @staticmethod
    def _text(value: object) -> str:
        return value[:MAX_TEXT] if isinstance(value, str) else ""
