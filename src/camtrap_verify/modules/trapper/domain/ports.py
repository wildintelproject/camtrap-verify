"""The contract of the Trapper module."""
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Optional

from camtrap_verify.shared.documents import Document


class TrapperService(ABC):
    """Packages downloaded from a Trapper server."""

    @abstractmethod
    async def login(self, url: str, username: str, password: str, verify_ssl: bool = True) -> Document:
        """Check the credentials and keep the connection. ``verify_ssl=False`` accepts a server whose certificate
        is self-signed or from an unknown authority (the identity of the server is then not checked)."""

    @abstractmethod
    async def research_projects(self) -> list[Document]:
        """Research projects of the user."""

    @abstractmethod
    async def classification_projects(self, research_project_pk: int) -> list[Document]:
        """Classification projects of a research project."""

    @abstractmethod
    async def generate(self, classification_project_pk: int, output_dir: str, clear_cache: bool) -> str:
        """Start building and downloading a package; returns a task id."""

    @abstractmethod
    def task(self, task_id: str) -> Document:
        """State of that task."""


class TrapperGateway(ABC):
    """A connection to Trapper; its errors are ``AppError`` with the status they stand for."""

    @abstractmethod
    async def login(self, url: str, username: str, password: str, verify_ssl: bool = True) -> Document:
        """Check the credentials and keep the connection; a certificate that cannot be verified is an ``AppError``
        with status 502 (unless ``verify_ssl`` is False), here and in the calls that follow. A login that fails
        leaves no connection."""

    @abstractmethod
    async def research_projects(self) -> list[Document]:
        """Research projects of the user."""

    @abstractmethod
    async def classification_projects(self, research_project_pk: int) -> list[Document]:
        """Classification projects of a research project."""

    @abstractmethod
    async def download_package(self, classification_project_pk: int, output_dir: Path,
                               clear_cache: bool) -> Optional[Path]:
        """Folder with the downloaded package."""
