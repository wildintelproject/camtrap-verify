"""What the preferences routes are asked and answer."""
from pydantic import BaseModel

from camtrap_verify.shared.answers import Answer


class PreferencesAnswer(Answer):
    show_welcome: bool


class ShowWelcomeRequest(BaseModel):
    show_welcome: bool
