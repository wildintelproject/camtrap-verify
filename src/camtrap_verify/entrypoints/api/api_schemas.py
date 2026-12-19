"""What the routes that belong to no module answer."""
from camtrap_verify.shared.answers import ExactAnswer


class HealthAnswer(ExactAnswer):
    status: str


class LogInfoAnswer(ExactAnswer):
    file: str
    exists: bool
    level_override: str | None = None


class ClearedLogAnswer(ExactAnswer):
    deleted: int
