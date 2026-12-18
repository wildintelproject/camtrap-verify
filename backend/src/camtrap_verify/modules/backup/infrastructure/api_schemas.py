"""What the backup routes are asked and answer."""
from pydantic import BaseModel

from camtrap_verify.shared.answers import Answer


class BackupFileRequest(BaseModel):
    zip_path: str


class RestoreBackupRequest(BaseModel):
    zip_path: str
    replace: bool = False


class BackupManifestAnswer(Answer):
    app: str
    app_version: str
    created_at: str
    version: int


class SettingsComparisonAnswer(Answer):
    new: int
    same: int
    different: int
    ignored: int


class BackupSessionAnswer(Answer):
    folder: str
    session_name: str
    exists: bool


class BackupContentsAnswer(Answer):
    manifest: BackupManifestAnswer
    settings: SettingsComparisonAnswer
    sessions: list[BackupSessionAnswer]


class SettingsRestorationAnswer(Answer):
    added: int
    replaced: int
    kept: int
    ignored: int


class FailedSessionAnswer(Answer):
    folder: str
    error: str


class SessionsRestorationAnswer(Answer):
    added: int
    replaced: int
    kept: int
    failed: list[FailedSessionAnswer]


class RestorationAnswer(Answer):
    settings: SettingsRestorationAnswer
    sessions: SessionsRestorationAnswer
