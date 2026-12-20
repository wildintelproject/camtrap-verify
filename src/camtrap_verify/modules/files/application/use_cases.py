"""The files contract over the disk it is given."""
import logging
from pathlib import Path

from camtrap_verify.modules.files.domain.shapes import Entry
from camtrap_verify.modules.camtrapdp.domain.records import DEEPFAUNE_LABEL_MAP
from camtrap_verify.modules.files.domain.ports import Disk, FilesService
from camtrap_verify.shared.errors import AppError
from camtrap_verify.modules.files.domain.shapes import CsvHeaders, CsvLabels, Folder

logger = logging.getLogger(__name__)


class FilesUseCases(FilesService):
    def __init__(self, disk: Disk) -> None:
        self._disk = disk

    def browse(self, path: str, show_files: bool, ext: str) -> Folder:
        folder = self._disk.closest_folder(path)
        try:
            entries = self._disk.entries(folder)
        except PermissionError:
            logger.warning("Permission denied browsing %s", folder)
            raise AppError(403, "Sin permiso de acceso")
        visible = sorted((e for e in entries if not e[0].name.startswith(".")), key=lambda e: e[0].name.lower())
        files: list[Entry] = [
            {"name": item.name, "path": str(item)}
            for item, is_dir in visible
            if show_files and not is_dir and (not ext or item.suffix.lower() == ext.lower())
        ]
        return {
            "current": str(folder),
            "parent": str(folder.parent) if folder.parent != folder else None,
            "dirs": [{"name": item.name, "path": str(item)} for item, is_dir in visible if is_dir],
            "files": files,
        }

    def _csv(self, path: str) -> Path:
        source = Path(path)
        if not self._disk.is_file(source):
            raise AppError(400, f"No se encontró el fichero: {path}")
        return source

    def csv_headers(self, path: str) -> CsvHeaders:
        source = self._csv(path)
        try:
            return {"columns": self._disk.columns(source)}
        except Exception as exc:
            raise AppError(400, f"Error al leer el CSV: {exc}") from exc

    def csv_labels(self, path: str, col: str) -> CsvLabels:
        source = self._csv(path)
        try:
            values = self._disk.values(source, col)
        except Exception as exc:
            raise AppError(400, f"Error al leer la columna '{col}': {exc}") from exc
        labels = sorted({v.lower().strip() for v in values})
        prefilled = {lbl: DEEPFAUNE_LABEL_MAP[lbl] for lbl in labels if lbl in DEEPFAUNE_LABEL_MAP}
        return {"labels": labels, "prefilled": prefilled}
