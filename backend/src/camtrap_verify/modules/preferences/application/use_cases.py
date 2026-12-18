"""The preferences contract over their store."""
from camtrap_verify.modules.preferences.domain.ports import PreferencesService, PreferencesStore
from camtrap_verify.shared.errors import AppError

# each preference with its default, which also says its kind
DEFAULTS = {
    "show_welcome": True,
    "output_dir": "",              # where new sessions are kept; empty: the app's own folder
    "trapper_url": "",
    "trapper_user": "",            # the password is never kept
    "trapper_verify_ssl": True,
}


class PreferencesUseCases(PreferencesService):
    def __init__(self, store: PreferencesStore) -> None:
        self._store = store

    def get(self) -> dict:
        saved = self._store.read()
        return {key: saved[key] if isinstance(saved.get(key), type(default)) else default for key, default in DEFAULTS.items()}

    def update(self, changes: dict) -> dict:
        for key, value in changes.items():
            if key not in DEFAULTS:
                raise AppError(422, f"Unknown preference: {key}")
            if not isinstance(value, type(DEFAULTS[key])):
                raise AppError(422, f"The preference {key} must be a {type(DEFAULTS[key]).__name__}")
        preferences = {**self.get(), **{k: v.strip() if isinstance(v, str) else v for k, v in changes.items()}}
        self._store.write(preferences)
        return preferences

    def set_show_welcome(self, show: bool) -> dict:
        return self.update({"show_welcome": show})
