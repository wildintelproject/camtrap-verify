"""What the routes that belong to no module answer."""
from camtrap_verify.shared.answers import Answer


class HealthAnswer(Answer):
    status: str


class LogInfoAnswer(Answer):
    file: str
    exists: bool
    level_override: str | None = None


class ClearedLogAnswer(Answer):
    deleted: int
