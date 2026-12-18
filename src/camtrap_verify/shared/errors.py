"""What a use case refuses to do. The entry points turn it into their own answer."""


# The ``code`` of the errors a page has to tell from the others, or a person looks up: ``entrypoints/api/problems.py`` gives each its kind.
TRAPPER_CERTIFICATE = "trapper_certificate"      # the certificate of a Trapper server cannot be verified
BACKUP_REFUSED = "backup_refused"                # the file is not a backup that can be read or put back
NO_SESSION = "no_session"                        # the request needs a session and none is open


class AppError(Exception):
    """``status`` follows HTTP (400 bad request, 404 not found...); ``detail`` is shown to the user; ``code``, when
    given, names the case for the caller to act on without reading ``detail`` (the API answers it as the kind of the problem)."""

    def __init__(self, status: int, detail: str, code: str | None = None) -> None:
        super().__init__(detail)
        self.status_code = status
        self.detail = detail
        self.code = code
