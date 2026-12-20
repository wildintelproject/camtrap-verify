"""Order and time shown of the frames of an event."""

import pandas as pd

from camtrap_verify.modules.media.domain.paths import capture_seq


def sort_frames(df: pd.DataFrame, by: list[str]) -> pd.DataFrame:
    """Sort by ``by`` and then by capture number, keeping the order of rows that still tie."""
    return (df.assign(_seq=capture_seq(df))
              .sort_values(by + ["_seq"], kind="stable", na_position="last")
              .drop(columns="_seq"))


def frame_times(df: pd.DataFrame) -> pd.Series:
    """Vectorised :func:`frame_time`: time to the second from ``ts``, else the stored text, else ''."""
    shown = df["ts"].dt.strftime("%Y-%m-%d %H:%M:%S") if "ts" in df.columns else pd.Series(index=df.index, dtype=object)
    if "timestamp_display" in df.columns:
        shown = shown.where(df["ts"].notna(), df["timestamp_display"])
    return shown.fillna("")


def frame_time(row: pd.Series) -> str:
    """Time shown for a frame, to the second (from ``ts``; the stored text is the fallback)."""
    ts = row.get("ts")
    if ts is not None and pd.notna(ts):
        return pd.Timestamp(ts).strftime("%Y-%m-%d %H:%M:%S")
    shown = row.get("timestamp_display")
    return str(shown) if pd.notna(shown) else ""
