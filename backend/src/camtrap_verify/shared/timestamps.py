"""Reading timestamps with and without time zone."""
import re

import pandas as pd


_TZ_OFFSET_RE = re.compile(r"(Z|[+-]\d{2}:?\d{2})$")


def normalise_ts(x: str) -> str:
    """Convert an EXIF timestamp to a tz-naive ISO-8601 string.

    EXIF stores dates as ``'YYYY:MM:DD HH:MM:SS'``; this converts the date
    separator from ``:`` to ``-``. Already-ISO strings are returned unchanged
    other than the timezone stripping below.

    Also strips any trailing UTC offset or ``Z`` suffix (e.g. ``+01:00``,
    ``+0000``, ``Z``). Real-world Trapper/CamtrapDP exports can mix
    tz-aware and tz-naive timestamps in the same ``media.csv`` — e.g. some
    rows carry ``+00:00`` and others none at all — and pandas 2.x's
    ``to_datetime`` refuses to build one array out of a mix of aware/naive
    values ("Mixed timezones detected"). Every caller of this function
    only uses the resulting timestamp for its wall-clock date/time (sampling
    occasion assignment, burst gaps, display) via ``utc=False``, never as an
    absolute instant, so dropping the offset and keeping the recorded local
    time is the correct behavior here, not just a crash workaround.

    Args:
        x: Timestamp string, either EXIF (``'YYYY:MM:DD …'``) or ISO-8601,
            optionally with a UTC offset or ``Z`` suffix.

    Returns:
        Tz-naive ISO-8601 timestamp string ``'YYYY-MM-DD HH:MM:SS'``.
    """
    s = re.sub(r"^(\d{4}):(\d{2}):(\d{2})", r"\1-\2-\3", str(x))
    return _TZ_OFFSET_RE.sub("", s)


def parse_timestamps(values: pd.Series) -> pd.Series:
    """Vectorised equivalent of ``pd.to_datetime(values.apply(normalise_ts), errors="coerce")``.

    Same normalisation as :func:`normalise_ts` (EXIF date separators, trailing UTC offset stripped)
    with pandas string methods instead of one Python call per row, which matters for a ``media.csv``
    with hundreds of thousands of rows. Unparseable or missing values become ``NaT``.
    """
    s = values.astype("string")
    s = s.str.replace(r"^(\d{4}):(\d{2}):(\d{2})", r"\1-\2-\3", regex=True)
    s = s.str.replace(_TZ_OFFSET_RE.pattern, "", regex=True)
    return pd.to_datetime(s.astype(object), errors="coerce", utc=False)
