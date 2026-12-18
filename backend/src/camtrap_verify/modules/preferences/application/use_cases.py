"""The preferences contract over their store."""
from camtrap_verify.modules.preferences.domain.ports import PreferencesService, PreferencesStore

DEFAULTS = {"show_welcome": True}


class PreferencesUseCases(PreferencesService):
    def __init__(self, store: PreferencesStore) -> None:
        self._store = store

    def get(self) -> dict:
        saved = self._store.read()
        return {key: saved[key] if isinstance(saved.get(key), type(default)) else default for key, default in DEFAULTS.items()}

    def set_show_welcome(self, show: bool) -> dict:
        preferences = {**self.get(), "show_welcome": show}
        self._store.write(preferences)
        return preferences
