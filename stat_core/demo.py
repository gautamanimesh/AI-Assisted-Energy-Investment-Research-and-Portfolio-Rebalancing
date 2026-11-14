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
