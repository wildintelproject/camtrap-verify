"""Names safe for files."""
import re


def sanitize(name: str) -> str:
    """Replace non-alphanumeric characters with underscores.

    Used to produce safe filenames and DataFrame key suffixes from scientific
    names (e.g. ``'Vulpes vulpes'`` → ``'Vulpes_vulpes'``).

    Args:
        name: Arbitrary string to sanitize.

    Returns:
        String with every character outside ``[A-Za-z0-9]`` replaced by ``_``.
    """
    return re.sub(r"[^A-Za-z0-9]", "_", name)
