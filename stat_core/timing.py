"""All external timestamps are timezone-aware public-availability times."""

import numpy as np
import pandas as pd


def utc(value):
    stamp = pd.Timestamp(value)
    if pd.isna(stamp) or stamp.tzinfo is None:
        raise ValueError("Timestamp must include a timezone")
    return stamp.tz_convert("UTC")


def history_asof(returns, decision_at, columns, min_history=2):
    if not isinstance(returns.index, pd.DatetimeIndex) or returns.index.tz is None:
        raise ValueError("Returns need a timezone-aware availability-time index")
    if returns.index.has_duplicates or not returns.index.is_monotonic_increasing:
        raise ValueError("Return timestamps must be unique and sorted")
    if returns.columns.has_duplicates or set(columns) - set(returns.columns):
        raise ValueError("Missing or duplicate instruments")
    # Slice BEFORE numerical validation, fitting, alignment or normalization.
    frame = returns.loc[returns.index <= utc(decision_at), columns].copy()
    if len(frame) < min_history:
        raise ValueError(f"Need at least {min_history} available return observations")
    if not np.isfinite(frame.to_numpy(dtype=float)).all() or (frame <= -1).any().any():
        raise ValueError("Returns must be finite decimal simple returns greater than -1")
    return frame


def weekly_decisions(index):
    """Literal Friday close decisions. Holiday Fridays are skipped, never guessed."""
    return index[index.tz_convert("America/New_York").dayofweek == 4]
