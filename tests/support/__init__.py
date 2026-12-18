"""What the tests of the rules need to read a Camtrap DP folder, as the use cases hand it to them."""
from pathlib import Path

from camtrap_verify.entrypoints.wiring.container import app_container
from camtrap_verify.modules.sessions.domain.ports import SessionService
from camtrap_verify.shared.infrastructure.settings import settings
from camtrap_verify.modules.camtrapdp.application.use_cases import CamtrapUseCases
from camtrap_verify.modules.camtrapdp.infrastructure.files import DiskCamtrapFolders

CAMTRAP_FOLDERS = DiskCamtrapFolders()
archive_stats = CamtrapUseCases(CAMTRAP_FOLDERS).archive_stats


def deployments_of(config: dict):
    """The deployments table of the session's dataset, or None."""
    return CAMTRAP_FOLDERS.deployments(Path(config.get("camtrap_dir", "")))


def fresh_session(monkeypatch, tmp_path: Path):
    """The app's sessions with nothing loaded, keeping its files under ``tmp_path``."""
    monkeypatch.setattr(settings, "app_dir", tmp_path)
    monkeypatch.setattr(settings, "default_output_dir", tmp_path / "default_out")
    sessions = app_container().get(SessionService)
    monkeypatch.setattr(sessions, "state", {})
    return sessions
