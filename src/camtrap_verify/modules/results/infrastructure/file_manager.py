"""The file manager of the operating system."""
import logging
import subprocess
import sys

from camtrap_verify.modules.results.domain.ports import FileManager

logger = logging.getLogger(__name__)

_OPEN_FOLDER_CMD = {"linux": "xdg-open", "darwin": "open", "win32": "explorer"}


class SystemFileManager(FileManager):
    def show(self, folder: str) -> bool:
        cmd = _OPEN_FOLDER_CMD.get(sys.platform, "xdg-open")
        try:
            subprocess.Popen([cmd, folder])
        except FileNotFoundError:
            logger.warning("No se encontró el gestor de archivos '%s' para abrir %s", cmd, folder)
            return False
        return True
