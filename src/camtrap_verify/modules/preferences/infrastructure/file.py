"""The preferences kept in JSON files of the app's own folder: the default config is ``preferences.json``; the others
are ``configs/<id>.json``. The one in use is named in ``active_config.txt``."""
import json
import os
import tempfile
from pathlib import Path
from typing import Callable

from camtrap_verify.modules.preferences.domain.ports import CONFIG_ID, PreferencesStore
from camtrap_verify.shared.errors import AppError
from camtrap_verify.modules.preferences.domain.shapes import SettingValues

DEFAULT = "default"


def put(path: Path, text: str) -> None:
    """Writes the file whole and puts it in place (a crash never leaves half a file). The temporary file has a name of its
    own, so two writers at once (two tabs, two instances of the app) never trample each other's. A folder that cannot
    be written says so (409) instead of a bare 500."""
    tmp = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        handle, tmp = tempfile.mkstemp(dir=path.parent, prefix=f"{path.name}.", suffix=".tmp")
        with os.fdopen(handle, "w", encoding="utf-8") as out:
            out.write(text)
        os.replace(tmp, path)
    except OSError as exc:
        if tmp is not None:
            Path(tmp).unlink(missing_ok=True)
        raise AppError(409, f"The settings could not be saved in {path.parent}: {exc.strerror or exc}") from exc


class PreferencesFile(PreferencesStore):
    """``app_dir`` is asked each time, so a change is seen at once."""

    def __init__(self, app_dir: Callable[[], Path]) -> None:
        self._app_dir = app_dir

    def _configs(self) -> Path:
        return self._app_dir() / "configs"

    def path_of(self, config_id: str) -> Path:
        return self._app_dir() / "preferences.json" if config_id == DEFAULT else self._configs() / f"{config_id}.json"

    def ids(self) -> list[str]:
        others = sorted(p.stem for p in self._configs().glob("*.json")) if self._configs().is_dir() else []
        return [DEFAULT, *(i for i in others if i != DEFAULT and CONFIG_ID.fullmatch(i))]

    def active(self) -> str:
        try:
            chosen = (self._app_dir() / "active_config.txt").read_text(encoding="utf-8").strip()
        except OSError:
            return DEFAULT
        return chosen if chosen in self.ids() else DEFAULT

    def set_active(self, config_id: str) -> None:
        put(self._app_dir() / "active_config.txt", config_id)

    def _read(self, config_id: str) -> dict:
        try:
            saved = json.loads(self.path_of(config_id).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return saved if isinstance(saved, dict) else {}

    def _write(self, config_id: str, preferences: dict) -> None:
        put(self.path_of(config_id), json.dumps(preferences, indent=2))

    def read(self, config_id: str | None = None) -> SettingValues:
        return self._read(config_id or self.active())

    def write(self, preferences: SettingValues, config_id: str | None = None) -> None:
        self._write(config_id or self.active(), preferences)

    def expand(self, path: str) -> str:
        return os.path.expanduser(path)

    def own_file(self, config_id: str) -> Path | None:
        path = self.path_of(config_id)
        return path if path.is_file() and path.resolve().parent == path.parent.resolve() else None

    def create(self, config_id: str, preferences: SettingValues) -> None:
        path = self.path_of(config_id)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise AppError(409, f"The settings could not be saved in {path.parent}: {exc.strerror or exc}") from exc
        try:                      # the name is taken first and for good: of two instances creating it, one answers 422
            os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644))
        except FileExistsError as exc:
            raise AppError(422, f"There is already a config called {config_id}.") from exc
        except OSError as exc:
            raise AppError(409, f"The settings could not be saved in {path.parent}: {exc.strerror or exc}") from exc
        try:
            self._write(config_id, preferences)
        except BaseException:
            path.unlink(missing_ok=True)      # a config that could not be filled is not left behind, empty, to be listed and used
            raise
