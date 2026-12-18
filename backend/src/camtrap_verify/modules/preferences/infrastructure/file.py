"""The preferences kept in a JSON file of the app's own folder."""
import json
from pathlib import Path
from typing import Callable

from camtrap_verify.modules.preferences.domain.ports import PreferencesStore


class PreferencesFile(PreferencesStore):
    """``app_dir`` is asked each time, so a change is seen at once."""

    def __init__(self, app_dir: Callable[[], Path]) -> None:
        self._app_dir = app_dir

    def _file(self) -> Path:
        return self._app_dir() / "preferences.json"

    def read(self) -> dict:
        try:
            saved = json.loads(self._file().read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return saved if isinstance(saved, dict) else {}

    def write(self, preferences: dict) -> None:
        self._app_dir().mkdir(parents=True, exist_ok=True)
        self._file().write_text(json.dumps(preferences, indent=2), encoding="utf-8")
