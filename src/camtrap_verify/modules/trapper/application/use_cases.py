"""The Trapper contract: one connection and the downloads in progress."""
import logging
import threading
import uuid
from pathlib import Path
from typing import Callable

from camtrap_verify.modules.trapper.domain.ports import TrapperGateway, TrapperService
from camtrap_verify.shared.errors import AppError
from camtrap_verify.modules.trapper.domain.shapes import GenerationStatus, Login, TrapperProject

logger = logging.getLogger(__name__)


class TrapperUseCases(TrapperService):
    def __init__(self, gateway: TrapperGateway, imports_dir: Callable[[], Path]) -> None:
        self._gateway = gateway
        self._imports_dir = imports_dir          # used when the request names no folder
        self._tasks: dict[str, GenerationStatus] = {}

    def login(self, url: str, username: str, password: str, verify_ssl: bool = True) -> Login:
        logger.info("Trapper login attempt: user=%s", username)
        return self._gateway.login(url, username, password, verify_ssl)

    def research_projects(self) -> list[TrapperProject]:
        return self._gateway.research_projects()

    def classification_projects(self, research_project_pk: int) -> list[TrapperProject]:
        return self._gateway.classification_projects(research_project_pk)

    def generate(self, classification_project_pk: int, output_dir: str, clear_cache: bool) -> str:
        logger.info("Generate requested: project_pk=%d clear_cache=%s", classification_project_pk, clear_cache)
        folder = Path(output_dir) if output_dir else self._imports_dir()
        task_id = str(uuid.uuid4())
        self._tasks[task_id] = {"status": "running", "path": None, "error": None}
        logger.info("Started generation task %s for project %d", task_id, classification_project_pk)

        def _run() -> None:
            try:
                path = self._gateway.download_package(classification_project_pk, folder, clear_cache)
                self._tasks[task_id].update({"status": "done", "path": str(path)})
                logger.info("Generation task %s completed: %s", task_id, path)
            except Exception as exc:
                self._tasks[task_id].update({"status": "error", "error": str(exc)})
                logger.error("Generation task %s failed: %s", task_id, exc)

        threading.Thread(target=_run, name=f"trapper-{task_id}", daemon=True).start()
        return task_id

    def task(self, task_id: str) -> GenerationStatus:
        status = self._tasks.get(task_id)
        if status is None:
            raise AppError(404, f"Tarea {task_id!r} no encontrada")
        return status
