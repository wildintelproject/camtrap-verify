"""What the preferences routes are asked and answer."""
from pydantic import BaseModel

from camtrap_verify.shared.answers import Answer


class PreferencesAnswer(Answer):
    show_welcome: bool
    expert: bool
    data_dir: str
    output_dir: str
    trapper_url: str
    trapper_user: str
    trapper_verify_ssl: bool
    log_level: str


class ConfigAnswer(Answer):
    id: str
    name: str
    path: str
    active: bool


class NewConfigRequest(BaseModel):
    name: str


class PreferencesRequest(BaseModel):
    """Only what is sent changes."""

    show_welcome: bool | None = None
    expert: bool | None = None
    data_dir: str | None = None
    output_dir: str | None = None
    trapper_url: str | None = None
    trapper_user: str | None = None
    trapper_verify_ssl: bool | None = None
    log_level: str | None = None


class ShowWelcomeRequest(BaseModel):
    show_welcome: bool
