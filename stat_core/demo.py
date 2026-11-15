"""Reproducible synthetic integration fixture. Never treated as market evidence."""

import numpy as np
import pandas as pd
from .config import load_config


def synthetic_returns(periods=620, seed=8803, config=None):
    config = config or load_config()
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range("2023-01-02", periods=periods, tz="America/New_York") + pd.Timedelta(hours=16)
    factors = rng.normal(size=(periods, len(config.hedges))) * .018
    # Known relationship plus independent equity noise; artificial regime change.
    loadings = rng.uniform(.05, .35, size=(len(config.hedges), len(config.equities)))
    equities = factors @ loadings + rng.normal(0, .009, size=(periods, len(config.equities)))
    equities[periods // 2:] += factors[periods // 2:, [0]] * .10
    frame = pd.DataFrame(np.c_[equities, factors], index=dates.tz_convert("UTC"), columns=list(config.equities) + config.hedges)
    frame.index.name = "available_at"
    return frame


def new_york(dates, hour, minute=0):
    """Naive dates at a New York wall-clock time, as UTC (DST handled by tz_localize)."""
    return (pd.DatetimeIndex(dates) + pd.Timedelta(hours=hour, minutes=minute)).tz_localize("America/New_York").tz_convert("UTC")


def synthetic_eia(seed=8803, start="2015-01-02", end="2026-12-31", slope_end="2025-06-30"):
    """Synthetic EIA files with the real release-time pattern. Never market evidence."""
    rng = np.random.default_rng(seed)
    weeks = pd.date_range(start, end, freq="W-FRI")
    season = np.sin(2 * np.pi * weeks.dayofyear / 365.25)
    crude = 420_000 + 25_000 * season + np.cumsum(rng.normal(0, 3_000, len(weeks)))
    gas = 2_800 + 900 * season + np.cumsum(rng.normal(0, 15, len(weeks)))
    days = pd.bdate_range(start, end)
    crack = 20 + 6 * np.sin(2 * np.pi * days.dayofyear / 365.25) + np.cumsum(rng.normal(0, .3, len(days)))
    slope = np.where(days <= pd.Timestamp(slope_end), rng.normal(-.005, .01, len(days)), np.nan)
    return {
        "weekly_petroleum": pd.DataFrame({"period_end": weeks, "available_at": new_york(weeks + pd.Timedelta(days=5), 10, 30),
                                          "crude_stocks_ex_spr": crude}),
        "weekly_gas_storage": pd.DataFrame({"period_end": weeks, "available_at": new_york(weeks + pd.Timedelta(days=6), 10, 30),
                                            "gas_storage_lower48": gas}),
        "derived_daily": pd.DataFrame({"date": days, "available_at": new_york(days, 17),
                                       "crack_321_nyh_spot": crack, "wti_log_c1_over_c2": slope}),
    }
