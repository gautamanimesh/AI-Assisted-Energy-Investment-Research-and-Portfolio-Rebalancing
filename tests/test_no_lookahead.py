from dataclasses import replace
import numpy as np
import pandas as pd
import pytest
from stat_core.engine import propose
from stat_core.hedges import hedge_schedule
from stat_core.meta_allocator import trust_scores
from stat_core.interfaces import CalibrationOutcome
from stat_core.regime import statistical_flags
from stat_core.views_stat import momentum_views


@pytest.mark.parametrize("method", ["none", "static_ols", "rolling_ols_126", "rolling_ols_252", "ewma_094", "gjr_dcc"])
def test_future_returns_cannot_change_earlier_hedges(returns, config, method):
    config = replace(config, static_window=100)
    # Keep the expensive monthly GJR test short; still spans several refits.
    sample = returns[["XOM", "USO", "UNG"]].rename(columns={"XOM": "equity"})
    if method == "gjr_dcc":
        sample = sample.iloc[:180]
        cutoff = sample.index[149]
    else:
        cutoff = sample.index[289]
    altered = sample.copy()
    future = altered.index > cutoff
    altered.loc[future] = np.random.default_rng(9).normal(0, .10, size=(future.sum(), 3))
    training_end = sample.index[110]
    first = hedge_schedule(sample, sample.index[-1], config, method, static_training_end=training_end)
    second = hedge_schedule(altered, sample.index[-1], config, method, static_training_end=training_end)
    next_session = sample.index[sample.index > cutoff][0]
    compared = first.loc[:next_session]
    assert len(compared) > 0
    pd.testing.assert_frame_equal(compared, second.loc[:next_session], atol=1e-10, rtol=0)


def test_future_data_cannot_change_weights_or_hedges(returns, config):
    cutoff = returns.index[299]
    current = {name: 0 for name in returns}
    view_set = momentum_views(returns, cutoff, list(config.equities))
    baseline = propose(returns, cutoff, current, config, view_set=view_set, initial_allocation=True)
    altered = returns.copy()
    altered.loc[altered.index > cutoff] = np.nan  # even invalid FUTURE data is ignored
    changed = propose(altered, cutoff, current, config, view_set=view_set, initial_allocation=True)
    assert baseline.equity_weights == changed.equity_weights
    assert baseline.hedge_ratios == changed.hedge_ratios
    truncated = propose(returns.loc[:cutoff], cutoff, current, config, view_set=view_set, initial_allocation=True)
    assert baseline.equity_weights == truncated.equity_weights


def test_future_outcomes_are_excluded():
    future = CalibrationOutcome("agent", "2025-01-01T00:00:00Z", "2025-03-01T00:00:00Z", .99, True)
    assert trust_scores(["agent"], [future] * 50, "2025-02-01T00:00:00Z") == {"agent": 1.0}


def test_regime_and_statistical_views_ignore_future(returns, config):
    cutoff = returns.index[299]
    altered = returns.copy()
    altered.loc[altered.index > cutoff] = .40
    assert momentum_views(returns, cutoff, list(config.equities)) == momentum_views(altered, cutoff, list(config.equities))
    assert statistical_flags(returns, cutoff, "XOM") == statistical_flags(altered, cutoff, "XOM")
