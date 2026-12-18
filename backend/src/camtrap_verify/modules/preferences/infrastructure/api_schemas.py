"""What the preferences routes are asked and answer."""
from pydantic import BaseModel

from camtrap_verify.shared.answers import Answer


class PreferencesAnswer(Answer):
    show_welcome: bool
    output_dir: str
    trapper_url: str
    trapper_user: str
    trapper_verify_ssl: bool


class PreferencesRequest(BaseModel):
    """Only what is sent changes."""

    show_welcome: bool | None = None
    output_dir: str | None = None
    trapper_url: str | None = None
    trapper_user: str | None = None
    trapper_verify_ssl: bool | None = None


class ShowWelcomeRequest(BaseModel):
    show_welcome: bool
