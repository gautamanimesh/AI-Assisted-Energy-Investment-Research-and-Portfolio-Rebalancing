from dataclasses import replace
import numpy as np
import pytest
from stat_core.engine import propose
from stat_core.interfaces import ViewSet, View
from stat_core.optimizer import InfeasiblePortfolio


def test_end_to_end_proposal_satisfies_constraints(returns, config):
    result = propose(returns, returns.index[-1], {x: 0 for x in returns}, config, initial_allocation=True)
    assert result.status == "ready_for_risk_and_pm_review"
    assert all(x["passed"] for x in result.checks.values())
    assert sum(result.equity_weights.values()) == pytest.approx(1)
    assert min(result.equity_weights.values()) >= 0
    for name, h in result.hedge_ratios.items():
        assert result.target_positions[name] == -h
    assert result.simulated_only


def test_rebalance_respects_combined_turnover(returns, config):
    first = propose(returns, returns.index[299], {x: 0 for x in returns}, config, initial_allocation=True)
    # Explicit supplied state, with shock views testing a constrained rebalance.
    stamp = returns.index[-1].isoformat()
    view = View("v", "a", {"XOM": 1}, .20, .001, 21, stamp, ["e"], [stamp], True)
    result = propose(returns, stamp, first.target_positions, config, ViewSet(stamp, [view]))
    assert result.turnover <= config.turnover_cap + 1e-6
    assert result.estimated_cost_fraction == pytest.approx(result.turnover * .0005)


def test_infeasible_caps_do_not_get_relaxed(returns, config):
    with pytest.raises(InfeasiblePortfolio):
        propose(returns, returns.index[-1], {x: 0 for x in returns}, replace(config, name_cap=.01), initial_allocation=True)


def test_initial_funding_exemption_is_explicit(returns, config):
    with pytest.raises(InfeasiblePortfolio):
        propose(returns, returns.index[-1], {x: 0 for x in returns}, config)


def test_flags_bound_signed_hedges(returns, config):
    stamp = returns.index[-1].isoformat()
    cfg = replace(config, flag_adjustments={"supply_shock": {"USO": .25}})
    views = ViewSet(stamp, regime_flags=["supply_shock"])
    result = propose(returns, stamp, {x: 0 for x in returns}, cfg, views, initial_allocation=True)
    assert result.hedge_ratios["USO"] == pytest.approx(1.25 * result.base_hedge_ratios["USO"])
    assert result.checks["hedge_band"]["passed"]


@pytest.mark.parametrize("component", ["risk", "hedge"])
def test_gjr_dcc_integrates_with_proposal(returns, config, component):
    sample = returns.iloc[:126]
    kwargs = {"risk_window": 126}
    kwargs["risk_model" if component == "risk" else "hedge_method"] = "gjr_dcc"
    cfg = replace(config, **kwargs)
    proposal = propose(sample, sample.index[-1], {name: 0 for name in sample}, cfg, initial_allocation=True)
    assert proposal.status == "ready_for_risk_and_pm_review"
    assert np.isfinite(list(proposal.hedge_ratios.values())).all()
