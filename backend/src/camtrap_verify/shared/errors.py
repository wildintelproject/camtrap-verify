"""What a use case refuses to do. The entry points turn it into their own answer."""


class AppError(Exception):
    """``status`` follows HTTP (400 bad request, 404 not found...); ``detail`` is shown to the user."""

    def __init__(self, status: int, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status
        self.detail = detail
