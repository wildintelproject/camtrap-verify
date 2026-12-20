"""The contract of the Trapper module."""
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Optional

from camtrap_verify.modules.trapper.domain.shapes import GenerationStatus, Login, TrapperProject


class TrapperService(ABC):
    """Packages downloaded from a Trapper server."""

    @abstractmethod
    def login(self, url: str, username: str, password: str, verify_ssl: bool = True) -> Login:
        """Check the credentials and keep the connection. ``verify_ssl=False`` accepts a server whose certificate
        is self-signed or from an unknown authority (the identity of the server is then not checked)."""

    @abstractmethod
    def research_projects(self) -> list[TrapperProject]:
        """Research projects of the user."""

    @abstractmethod
    def classification_projects(self, research_project_pk: int) -> list[TrapperProject]:
        """Classification projects of a research project."""

    @abstractmethod
    def generate(self, classification_project_pk: int, output_dir: str, clear_cache: bool) -> str:
        """Start building and downloading a package; returns a task id."""

    @abstractmethod
    def task(self, task_id: str) -> GenerationStatus:
        """State of that task."""


class TrapperGateway(ABC):
    """A connection to Trapper; its errors are ``AppError`` with the status they stand for."""

    @abstractmethod
    def login(self, url: str, username: str, password: str, verify_ssl: bool = True) -> Login:
        """Check the credentials and keep the connection; a certificate that cannot be verified is an ``AppError``
        with status 502 (unless ``verify_ssl`` is False), here and in the calls that follow. A login that fails
        leaves no connection."""

    @abstractmethod
    def research_projects(self) -> list[TrapperProject]:
        """Research projects of the user."""

    @abstractmethod
    def classification_projects(self, research_project_pk: int) -> list[TrapperProject]:
        """Classification projects of a research project."""

    @abstractmethod
    def download_package(self, classification_project_pk: int, output_dir: Path,
                               clear_cache: bool) -> Optional[Path]:
        """Folder with the downloaded package."""
