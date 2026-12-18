"""What the preferences routes are asked and answer."""
from pydantic import BaseModel, ConfigDict, StrictBool, StrictFloat, StrictInt, StrictStr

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
    occasion_days: int
    occasion_hours: int
    gap_seconds: int
    min_score: float
    review_order: str
    include_burst_context: bool
    review_idle_seconds: int
    classified_by: str
    extended_confirmation: bool
    record_rejection_species: bool


class ConfigAnswer(Answer):
    id: str
    name: str
    path: str
    active: bool


class NewConfigRequest(BaseModel):
    name: str


class PreferencesRequest(BaseModel):
    """Only what is sent changes; a key that does not exist is refused (a typo must not answer "saved")."""

    model_config = ConfigDict(extra="forbid")

    show_welcome: StrictBool | None = None
    expert: StrictBool | None = None
    data_dir: StrictStr | None = None
    output_dir: StrictStr | None = None
    trapper_url: StrictStr | None = None
    trapper_user: StrictStr | None = None
    trapper_verify_ssl: StrictBool | None = None
    log_level: StrictStr | None = None
    occasion_days: StrictInt | None = None
    occasion_hours: StrictInt | None = None
    gap_seconds: StrictInt | None = None
    min_score: StrictFloat | StrictInt | None = None
    review_order: StrictStr | None = None
    include_burst_context: StrictBool | None = None
    review_idle_seconds: StrictInt | None = None
    classified_by: StrictStr | None = None
    extended_confirmation: StrictBool | None = None
    record_rejection_species: StrictBool | None = None


class ShowWelcomeRequest(BaseModel):
    show_welcome: StrictBool
