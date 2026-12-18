"""The preferences contract over their store."""
from camtrap_verify.modules.preferences.domain.ports import PreferencesService, PreferencesStore
from camtrap_verify.shared.errors import AppError

# each preference with its default, which also says its kind
DEFAULTS = {
    "show_welcome": True,
    "data_dir": "",                # where the pickers of local data open; empty: the folder the app starts in
    "output_dir": "",              # where new sessions are kept; empty: the app's own folder
    "trapper_url": "",
    "trapper_user": "",            # the password is never kept
    "trapper_verify_ssl": True,
    "log_level": "INFO",           # what the activity log writes down
}
# the values a preference may take, when not any of its kind
CHOICES = {"log_level": ("ERROR", "WARNING", "INFO", "DEBUG")}


class PreferencesUseCases(PreferencesService):
    def __init__(self, store: PreferencesStore) -> None:
        self._store = store

    def get(self) -> dict:
        saved = self._store.read()
        return {key: saved[key] if isinstance(saved.get(key), type(default)) and saved[key] in CHOICES.get(key, (saved[key],))
                else default for key, default in DEFAULTS.items()}

    def update(self, changes: dict) -> dict:
        for key, value in changes.items():
            if key not in DEFAULTS:
                raise AppError(422, f"Unknown preference: {key}")
            if not isinstance(value, type(DEFAULTS[key])):
                raise AppError(422, f"The preference {key} must be a {type(DEFAULTS[key]).__name__}")
            if key in CHOICES and value not in CHOICES[key]:
                raise AppError(422, f"The preference {key} must be one of {', '.join(CHOICES[key])}")
        preferences = {**self.get(), **{k: v.strip() if isinstance(v, str) else v for k, v in changes.items()}}
        self._store.write(preferences)
        return preferences

    def set_show_welcome(self, show: bool) -> dict:
        return self.update({"show_welcome": show})
