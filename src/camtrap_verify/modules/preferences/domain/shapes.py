"""The shapes the preferences ports answer with: the keys of each dict and the kind of each."""
from typing import TypedDict


class PreferencesView(TypedDict):
    """Every preference with the value in use."""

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


# Some preferences by their key, as a file holds them or a request brings them: any of the keys of ``PreferencesView``, or one of another version.
SettingValues = dict[str, object]


class ConfigEntry(TypedDict):
    """One of the settings files."""

    id: str
    name: str
    path: str
    active: bool


class LogInfo(TypedDict):
    """The log file and the level of the environment."""

    file: str
    exists: bool
    level_override: str | None


class SettingsItem(TypedDict):
    """One value of a backup and how it compares with the one here."""

    key: str
    value: object
    state: str


class SettingsComparison(TypedDict):
    """How the settings of a backup compare with the ones here."""

    new: int
    same: int
    different: int
    ignored: int
    items: list[SettingsItem]


class SettingsRestoration(TypedDict):
    """What was done with the settings of a backup."""

    added: int
    replaced: int
    kept: int
    ignored: int
