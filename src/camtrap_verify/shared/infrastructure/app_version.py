"""The version of the app that runs."""


def app_version() -> str:
    """The version CI injected when it built the app, or ``dev`` when it runs from the sources."""
    try:
        from _version import __version__  # injected by CI at build time
        return __version__
    except ImportError:
        return "dev"
