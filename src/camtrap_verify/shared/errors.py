"""What a use case refuses to do. The entry points turn it into their own answer."""


# What a request that needs the candidates of a session is told when there is none.
NOT_LOADED = "Workflow not initialized. POST /api/setup first."


class AppError(Exception):
    """``status`` follows HTTP (400 bad request, 404 not found...); ``detail`` is shown to the user. An error of no class of its own has no kind
    in the API (it is ``about:blank``); the ones a page has to tell from the others, or a person looks up, are the subclasses below, and
    ``entrypoints/api/problems.py`` gives each its kind by its class."""

    def __init__(self, status: int, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status
        self.detail = detail


class TrapperCertificate(AppError):
    """The certificate of a Trapper server cannot be verified."""


class BackupRefused(AppError):
    """The file is not a backup that can be read or put back."""


class NoSession(AppError):
    """The request needs a session and none is open."""
