"""The preferences contract over their store."""
from typing import cast
from urllib.parse import urlsplit
import re
from pathlib import Path

from camtrap_verify.modules.preferences.domain.shapes import SettingsItem
from camtrap_verify.modules.preferences.domain.ports import CONFIG_ID, AppLog, PreferencesService, PreferencesStore
from camtrap_verify.shared.errors import AppError
from camtrap_verify.modules.preferences.domain.shapes import ConfigEntry, LogInfo, PreferencesView, SettingValues, SettingsComparison, SettingsRestoration

# each preference with its default, which also says its kind
DEFAULTS = {
    "show_welcome": True,
    "expert": False,               # Normal or Expert: Expert also shows the activity log
    "data_dir": "",                # where the pickers of local data open; empty: the folder the app starts in
    "output_dir": "",              # where new sessions are kept; empty: Documents/camtrap_verify
    "trapper_url": "",
    "trapper_user": "",            # the password is never kept
    "trapper_verify_ssl": True,
    "log_level": "INFO",           # what the activity log writes down
    # The starting values of the parameters of a new session, as the setup asks them (the names of a session's config)
    "occasion_days": 5,
    "occasion_hours": 0,           # 0: the length is in days
    "gap_seconds": 60,
    "min_score": 0.5,
    "review_order": "score",
    "include_burst_context": False,
    "review_idle_seconds": 120,
    "classified_by": "expert_review",
    "extended_confirmation": False,
    "record_rejection_species": False,
}
# the values a preference may take, when not any of its kind
PATH_KEYS = ("data_dir", "output_dir")      # of this computer: a leading ~ is the home folder
CHOICES = {"log_level": ("ERROR", "WARNING", "INFO", "DEBUG"), "review_order": ("score", "time")}
# the limits of the numbers (both included); the ones the settings page keeps to; the setup only asks for the minimums, so a session can run with a value beyond them that cannot be kept as a default
RANGES = {
    "occasion_days": (1, 365), "occasion_hours": (0, 720), "gap_seconds": (1, 86400),
    "min_score": (0.0, 1.0), "review_idle_seconds": (10, 3600),
}
MAX_TEXT = 120
MAX_URL = 2048                  # a URL is not longer; and a backup of the settings must be able to hold what they hold


def _kind_fits(key: str, value: object) -> bool:
    """Of the kind of the default: a number is not a bool (``True`` is an ``int`` in Python), and a float may be given whole."""
    kind = type(DEFAULTS[key])
    return type(value) in (int, float) if kind is float else type(value) is kind


def _without_login(url):
    """The URL without a user or a password in it: a login in a URL would be kept in the file and sent back and downloaded."""
    if not isinstance(url, str) or "@" not in url:
        return url
    parts = urlsplit(url)                  # ValueError when it is not a URL (e.g. a bad IPv6 host)
    if parts.username is None and parts.password is None:
        return url
    host = parts.netloc.rsplit("@", 1)[1]
    return parts._replace(netloc=host).geturl()


def _valid(key: str, value: object) -> bool:
    if not _kind_fits(key, value):
        return False
    if key == "trapper_url" and len(value) > MAX_URL:        # type: ignore[arg-type]
        return False
    if key == "trapper_user" and len(value) > MAX_TEXT:      # type: ignore[arg-type]
        return False
    if key == "trapper_url":
        try:
            _without_login(value)          # type: ignore[arg-type]
        except ValueError:
            return False                   # a hand-edited file with a malformed URL: the default
    if key in CHOICES and value not in CHOICES[key]:
        return False
    if key in RANGES and not RANGES[key][0] <= value <= RANGES[key][1]:  # type: ignore[operator]
        return False
    if key == "classified_by":
        return isinstance(value, str) and 0 < len(value.strip()) <= MAX_TEXT
    return True


class PreferencesUseCases(PreferencesService):
    def __init__(self, store: PreferencesStore, log: AppLog) -> None:
        self._store = store
        self._log = log

    def output_dir(self, fallback: Path) -> Path:
        chosen = self._store.read().get("output_dir")        # asked each time, so a change is seen at once
        return Path(self._store.expand(chosen.strip())) if isinstance(chosen, str) and chosen.strip() else fallback

    def log_info(self) -> LogInfo:
        return {"file": str(self._log.file()), "exists": self._log.exists(), "level_override": self._log.level_override()}

    def log_file(self) -> Path:
        if not self._log.exists():
            raise AppError(404, "There is no log file yet.")
        return self._log.file()

    def clear_log(self) -> int:
        return self._log.clear()

    def get(self) -> PreferencesView:
        return self._view(self._store.read())

    def _view(self, saved: dict) -> PreferencesView:
        return cast("PreferencesView", {key: self._clean(key, saved[key]) if key in saved and _valid(key, saved[key]) else default
                for key, default in DEFAULTS.items()})

    def _clean(self, key: str, value):
        if isinstance(DEFAULTS[key], float):
            return float(value)
        value = value.strip() if isinstance(value, str) else value
        if key == "trapper_url":
            return _without_login(value)
        return self._store.expand(value) if key in PATH_KEYS and value else value

    def update(self, changes: SettingValues) -> PreferencesView:
        said: dict = changes            # any kind of value may come: it is checked here
        for key, value in said.items():
            if key not in DEFAULTS:
                raise AppError(422, f"Unknown preference: {key}")
            if not _kind_fits(key, value):
                raise AppError(422, f"The preference {key} must be a {type(DEFAULTS[key]).__name__}")
            if key in CHOICES and value not in CHOICES[key]:
                raise AppError(422, f"The preference {key} must be one of {', '.join(CHOICES[key])}")
            if key in RANGES and not RANGES[key][0] <= value <= RANGES[key][1]:
                raise AppError(422, f"The preference {key} must be between {RANGES[key][0]} and {RANGES[key][1]}")
            if key == "trapper_url" and len(value.strip()) > MAX_URL:
                raise AppError(422, f"The Trapper URL must have at most {MAX_URL} characters")
            if key == "trapper_user" and len(value.strip()) > MAX_TEXT:
                raise AppError(422, f"The preference {key} must have at most {MAX_TEXT} characters")
            if key == "trapper_url":
                try:
                    clean = _without_login(value.strip())
                except ValueError:
                    raise AppError(422, "The Trapper URL is not a valid URL.") from None      # never with the URL: it may hold a password
                if clean != value.strip():
                    raise AppError(422, "The Trapper URL must not hold a user or a password: they are asked apart, and never kept.")
            if key == "classified_by" and not 0 < len(value.strip()) <= MAX_TEXT:
                raise AppError(422, f"The preference {key} must have 1 to {MAX_TEXT} characters")
        # only what was said is written: the preferences never said keep following the defaults of each release; the config
        # read is the config written (another instance may activate another one meanwhile)
        config_id = self._store.active()
        merged = {**self._store.read(config_id), **{k: self._clean(k, v) for k, v in changes.items()}}
        self._store.write(merged, config_id)
        if "log_level" in changes:
            self._log.apply_level()      # it applies right away, as the page says
        return self._view(merged)

    # ── Configs ──────────────────────────────────────────────────────────────

    def configs(self) -> list[ConfigEntry]:
        active = self._store.active()
        return [{"id": i, "name": i, "path": str(self._store.path_of(i)), "active": i == active} for i in self._store.ids()]

    def create_config(self, name: str) -> list[ConfigEntry]:
        config_id = re.sub(r"\s+", "-", name.strip().lower())
        if not CONFIG_ID.fullmatch(config_id):
            raise AppError(422, "A config name has 1 to 40 letters, digits, dots, dashes or underscores, and starts with a letter or a digit.")
        if config_id in self._store.ids():
            raise AppError(422, f"There is already a config called {config_id}.")
        self._store.create(config_id, {})      # nothing said: it follows the defaults of each release, like the default config
        return self.configs()

    def activate_config(self, config_id: str) -> list[ConfigEntry]:
        self._known(config_id)
        self._store.set_active(config_id)
        self._log.apply_level()           # the level that config holds
        return self.configs()

    def config_file(self, config_id: str) -> Path:
        self._known(config_id)
        path = self._store.own_file(config_id)
        if path is None:
            raise AppError(404, "There is no settings file yet.")
        return path

    def _known(self, config_id: str) -> None:
        if config_id not in self._store.ids():
            raise AppError(404, f"There is no config {config_id!r}.")

    # ── Backup ────────────────────────────────────────────────────────────────

    def portable(self) -> SettingValues:
        saved = self._store.read()
        return {key: self._clean(key, saved[key]) for key in DEFAULTS if key in saved and key not in PATH_KEYS and _valid(key, saved[key])}

    def _plan(self, values: dict, saved: dict) -> tuple[dict[str, list[str]], dict]:
        """Each value of a backup sorted: ``new``, ``same``, ``different`` or ``ignored`` (with the clean values)."""
        plan: dict[str, list[str]] = {"new": [], "same": [], "different": [], "ignored": []}
        clean: dict = {}
        for key, value in values.items():
            if key not in DEFAULTS or key in PATH_KEYS or not _valid(key, value):
                plan["ignored"].append(key)
                continue
            clean[key] = self._clean(key, value)
            if key not in saved or not _valid(key, saved[key]):
                plan["new"].append(key)
            else:
                plan["same" if self._clean(key, saved[key]) == clean[key] else "different"].append(key)
        return plan, clean

    def compare(self, values: SettingValues) -> SettingsComparison:
        plan, clean = self._plan(values, self._store.read())
        items: list[SettingsItem] = [{"key": key, "value": clean[key], "state": state} for state in ("new", "different", "same") for key in plan[state]]
        return {"new": len(plan["new"]), "same": len(plan["same"]), "different": len(plan["different"]), "ignored": len(plan["ignored"]), "items": items}

    def restore(self, values: SettingValues, replace: bool) -> SettingsRestoration:
        config_id = self._store.active()
        saved = self._store.read(config_id)
        plan, clean = self._plan(values, saved)
        take = plan["new"] + (plan["different"] if replace else [])
        if take:
            self._store.write({**saved, **{key: clean[key] for key in take}}, config_id)
        self._log.apply_level()           # a log level that came back runs now
        left = len(plan["same"]) + (0 if replace else len(plan["different"]))
        return {"added": len(plan["new"]), "replaced": len(plan["different"]) if replace else 0, "kept": left, "ignored": len(plan["ignored"])}

    def set_show_welcome(self, show: bool) -> PreferencesView:
        return self.update({"show_welcome": show})
