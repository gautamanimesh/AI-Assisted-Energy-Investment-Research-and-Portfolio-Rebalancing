"""Offline input adapter: explicit availability times, immutable cache files."""

import json
from pathlib import Path
from hashlib import sha256
import numpy as np
import pandas as pd
from .timing import utc


def read_returns(path):
    """CSV: available_at (timezone included), then decimal return columns."""
    raw = pd.read_csv(path)
    if "available_at" not in raw:
        raise ValueError("Return input needs an available_at column")
    stamps = [utc(t) for t in raw.pop("available_at")]
    raw.index = pd.DatetimeIndex(stamps, name="available_at")
    return raw


def adjusted_prices_to_returns(prices, decision_at, explanations=None):
    """Align only the available prefix; never backfill inception or forward-fill gaps."""
    explanations = explanations or {}
    if not isinstance(prices.index, pd.DatetimeIndex) or prices.index.tz is None or prices.index.has_duplicates or not prices.index.is_monotonic_increasing or prices.columns.has_duplicates:
        raise ValueError("Prices require unique sorted timezone-aware availability times and unique tickers")
    prefix = prices.loc[prices.index <= utc(decision_at)]
    inception = {name: prefix[name].first_valid_index() for name in prefix}
    if any(value is None for value in inception.values()):
        raise ValueError("An instrument has no available history")
    common_start = max(inception.values())
    aligned = prefix.loc[common_start:]
    if len(aligned) < 2 or not np.isfinite(aligned.to_numpy()).all() or (aligned <= 0).any().any():
        raise ValueError("Missing/nonpositive prices on common calendar; resolve upstream")
    returns = aligned.pct_change(fill_method=None).iloc[1:]
    jumps = []
    for name in returns:
        for stamp, value in returns.loc[returns[name].abs() > .40, name].items():
            key = f"{name}|{stamp.isoformat()}"
            if not explanations.get(key):
                raise ValueError(f"Unexplained adjusted-price jump: {key}")
            jumps.append({"key": key, "return": value, "explanation": explanations[key]})
    return returns, {"first_valid_dates": {k: v.isoformat() for k, v in inception.items()}, "common_start": common_start.isoformat(), "jumps": jumps}


def cache_input(frame, path, source, retrieved_at):
    path = Path(path)
    metadata_path = path.with_suffix(path.suffix + ".json")
    if path.exists() or metadata_path.exists():
        raise FileExistsError("Cache files are immutable; choose a new retrieval-stamped path")
    utc(retrieved_at)
    path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_parquet(path)
    with metadata_path.open("x", encoding="utf-8") as output:
        json.dump({"source": source, "retrieved_at": retrieved_at, "sha256": sha256(path.read_bytes()).hexdigest()}, output, indent=2)
