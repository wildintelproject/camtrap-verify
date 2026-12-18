"""What the backup routes are asked and answer."""
from pydantic import BaseModel

from camtrap_verify.shared.answers import Answer, Scalar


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


class SettingsItemAnswer(Answer):
    key: str
    value: bool | int | float | str
    state: str                       # new, same or different


class SettingsComparisonAnswer(Answer):
    new: int
    same: int
    different: int
    ignored: int
    items: list[SettingsItemAnswer]


class BackupSessionAnswer(Answer):
    folder: str
    session_name: str
    exists: bool
    blocked: bool                    # a folder of that name is there and is not a session: it is not touched
    invalid: bool                    # the session in the backup cannot be restored: the backup cannot


class PlannedSessionAnswer(Answer):
    folder: str
    session_name: Scalar


class LeftOutAnswer(Answer):
    folder: str
    reason: str                      # unreadable, too_large, too_many or not_restorable


class BackupPlanAnswer(Answer):
    sessions: list[PlannedSessionAnswer]
    left_out: list[LeftOutAnswer]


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
