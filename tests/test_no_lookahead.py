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
from stat_core.demo import synthetic_eia, synthetic_returns
from stat_core.timing import weekly_decisions
from stat_core.views_eia import eia_view_report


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


def test_future_data_cannot_change_eia_views_or_weights(config):
    returns = synthetic_returns(periods=900, config=config)
    eia = synthetic_eia()
    cutoff = weekly_decisions(returns.index)[-20]
    altered_returns = returns.copy()
    altered_returns.loc[altered_returns.index > cutoff] = .40
    altered = {}
    for name, frame in eia.items():
        frame = frame.copy()
        later = frame["available_at"] > cutoff
        values = [c for c in frame if c not in ("period_end", "date", "available_at")]
        frame.loc[later, values] = frame.loc[later, values] * 10
        altered[name] = frame
    # The report for the week ending on the cutoff Friday exists but is not public until the next Wednesday.
    petroleum = eia["weekly_petroleum"]
    assert ((petroleum["period_end"] <= cutoff.tz_convert(None)) & (petroleum["available_at"] > cutoff)).any()
    baseline = eia_view_report(returns, eia, cutoff, config)
    assert len(baseline[0].views) >= 2
    assert baseline == eia_view_report(altered_returns, altered, cutoff, config)
    current = {name: 0.0 for name in returns}
    first = propose(returns, cutoff, current, config, view_set=baseline[0], initial_allocation=True)
    second = propose(altered_returns, cutoff, current, config,
                     view_set=eia_view_report(altered_returns, altered, cutoff, config)[0], initial_allocation=True)
    assert first.equity_weights == second.equity_weights and first.hedge_ratios == second.hedge_ratios
