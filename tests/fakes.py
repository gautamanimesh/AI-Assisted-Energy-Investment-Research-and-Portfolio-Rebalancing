"""Deterministic stand-ins for the LLMs, for tests only (the classes live in src/research/scripted.py)."""
import numpy as np
import pandas as pd
from stat_core.demo import new_york
from src.research.scripted import MARKER, Scripted, _rng  # noqa: F401
from src.research.scripted import ScriptedCritic as FakeCritic  # noqa: F401
from src.research.scripted import ScriptedSpecialist as FakeCrude  # noqa: F401
from src.research.scripted import ScriptedSynthesizer as FakeSynthesizer  # noqa: F401


def prices_daily(start="2015-01-02", end="2026-12-31", seed=1):
    days = pd.bdate_range(start, end)
    rng = np.random.default_rng(seed)
    wti = 60 * np.exp(np.cumsum(rng.normal(0, .02, len(days))))
    henry_hub = 3 * np.exp(np.cumsum(rng.normal(0, .04, len(days))))
    return pd.DataFrame({"date": days, "available_at": new_york(days, 17), "wti_spot": wti, "brent_spot": wti * 1.05,
                         "henry_hub_spot": henry_hub})


