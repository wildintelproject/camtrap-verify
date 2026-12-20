"""Entry point when running as a bundled executable (PyInstaller)."""
import logging
import socket
import sys
import threading
import time
import webbrowser
from pathlib import Path

import uvicorn

from camtrap_verify.shared.infrastructure.settings import settings
from camtrap_verify.web import access
from camtrap_verify.web.main import app

PORT_SCAN_SPAN = 100  # nº de puertos a probar a partir de settings.port si está ocupado


def _find_free_port(start: int, end: int) -> int:
    for port in range(start, end + 1):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if sys.platform == "win32":
                # SO_REUSEADDR would let it bind a port where another process listens; this one does not
                s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    raise RuntimeError(f"No hay ningún puerto libre entre {start} y {end}")


def _open_browser(url: str) -> None:
    time.sleep(1.8)
    webbrowser.open(url)


if __name__ == "__main__":
    port = _find_free_port(settings.port, settings.port + PORT_SCAN_SPAN - 1)
    print(f"Directorio de trabajo: {Path.cwd()}", flush=True)
    # The API answers only the browser the app opens (#156, see web.access): the token goes in the address it opens, once.
    token = access.new_token()
    access.use_token(token)
    logging.getLogger("uvicorn.access").addFilter(access.HideToken())
    url = f"http://127.0.0.1:{port}/?token={token}"
    print(f"Servidor en http://127.0.0.1:{port} — ábrelo en {url}", flush=True)
    threading.Thread(target=_open_browser, args=(url,), daemon=True).start()
    # log_config=None: uvicorn's loggers go through the root one, which writes the console and the log file (#142)
    uvicorn.run(app, host="127.0.0.1", port=port, log_config=None, log_level=None)
