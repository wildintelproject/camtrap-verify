"""What the routes that belong to no module answer."""
from camtrap_verify.shared.answers import Answer


class HealthAnswer(Answer):
    status: str
