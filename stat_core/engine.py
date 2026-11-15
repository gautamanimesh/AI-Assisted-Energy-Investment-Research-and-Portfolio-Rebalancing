"""Hedging-engine entry point: validated as-of inputs -> formula-generated proposal."""

import numpy as np
import pandas as pd
from .bl import equilibrium_returns, posterior
from .config import config_hash
from .hedges import hedge_matrix
from .interfaces import Proposal, ViewSet
from .ips_checks import check_proposal
from .meta_allocator import trust_scores, view_matrices
from .optimizer import optimize
from .risk import ledoit_wolf, gjr_dcc_covariance
from .timing import history_asof, utc


def propose(returns, decision_at, current_positions, config, view_set=None, outcomes=(),
            reference_weights=None, reference_available_at=None, horizon_days=21,
            initial_allocation=False, static_training_end=None):
    """Amounts are fractions of equity-sleeve capital, not total gross exposure.

    Current positions are observed at decision time, including drift. The
    caller is responsible for that portfolio state and its public-data vintage.
    Nothing in this function approves trades or touches a broker.
    """
    equities, hedges = list(config.equities), config.hedges
    names = equities + hedges
    if not isinstance(horizon_days, int) or horizon_days < 1:
        raise ValueError("Positive integer forecast horizon required")
    history = history_asof(returns, decision_at, names, max(config.risk_window, config.min_history))
    if utc(decision_at) - history.index[-1] > pd.Timedelta(days=4):
        raise ValueError("Market history is stale by more than four calendar days")
    if set(current_positions) != set(names):
        raise ValueError("Current positions must explicitly include every instrument")
    current = np.array([current_positions[name] for name in names], dtype=float)
    if not np.isfinite(current).all() or np.any(current[:len(equities)] < 0):
        raise ValueError("Invalid current positions")
    if initial_allocation and not np.allclose(current, 0):
        raise ValueError("Initial allocation exemption only applies to an all-cash book")
    if reference_weights is None:
        reference = np.full(len(equities), 1 / len(equities))
        prior_source = "equal-weight reference (not market-cap equilibrium)"
    else:
        if set(reference_weights) != set(equities) or reference_available_at is None or utc(reference_available_at) > utc(decision_at):
            raise ValueError("Reference weights require matching assets and an as-of timestamp")
        reference = np.array([reference_weights[name] for name in equities])
        if not np.isfinite(reference).all() or np.min(reference) < 0 or not np.isclose(reference.sum(), 1):
            raise ValueError("Reference weights must be nonnegative and sum to one")
        prior_source = "caller-supplied dated reference weights"
    views = view_set or ViewSet(available_at=utc(decision_at).isoformat())
    views.validate(decision_at, equities, horizon_days)
    scores = trust_scores({view.agent_id for view in views.views}, outcomes, decision_at, config.trust_min_observations)
    p, q, omega = view_matrices(views, equities, scores, horizon_days, config.omega_floor)
    risk = ledoit_wolf(history, config.risk_window) if config.risk_model == "ledoit_wolf" else gjr_dcc_covariance(history, config.min_history)
    covariance = risk.loc[equities, equities].to_numpy()
    # A flag may widen uncertainty, never narrow it or pick weights.
    risk_multiplier = config.high_vol_multiplier if "high_vol" in views.regime_flags else 1.0
    covariance = covariance * risk_multiplier
    prior = equilibrium_returns(covariance, reference, config.risk_aversion)
    mu = posterior(covariance, prior, p, q, omega, config.tau)
    base_map = hedge_matrix(history, equities, hedges, config.hedge_method, config, static_training_end)
    # Exposure measured independently by trailing OLS, allowing risk-model mismatch.
    exposure = hedge_matrix(history, equities, hedges, "rolling_ols_126", config)
    adjustments = np.zeros(len(hedges))
    for flag in set(views.regime_flags):
        rule = config.flag_adjustments.get(flag, {})
        adjustments += [rule.get(name, 0) for name in hedges]
    adjustments = np.clip(adjustments, -config.hedge_band, config.hedge_band)
    adjusted_map = (1 + adjustments[:, None]) * base_map
    weights, solver_status = optimize(mu, covariance, adjusted_map, exposure, list(config.equities.values()), current[:len(equities)], current[len(equities):], config, initial_allocation)
    base_h, h = base_map @ weights, adjusted_map @ weights
    positions = np.r_[weights, -h]
    trades = positions - current
    turnover = float(np.abs(trades).sum())
    checks = check_proposal(weights, h, base_h, exposure, current, list(config.equities.values()), config, initial_allocation)
    ready = all(item["passed"] for item in checks.values())
    def mapping(labels, values):
        return {label: float(value) for label, value in zip(labels, values)}
    return Proposal(
        decision_at=utc(decision_at).isoformat(), data_through=history.index[-1].isoformat(), config_sha256=config_hash(config),
        equity_weights=mapping(equities, weights), hedge_ratios=mapping(hedges, h), base_hedge_ratios=mapping(hedges, base_h),
        target_positions=mapping(names, positions), trade_deltas=mapping(names, trades), expected_returns_daily=mapping(equities, mu),
        net_commodity_betas=mapping(hedges, exposure @ weights - h), trust_scores=scores,
        turnover=turnover, estimated_cost_fraction=turnover * config.cost_bps / 10000, checks=checks,
        status="ready_for_risk_and_pm_review" if ready else "blocked_by_checks",
        diagnostics={"observations": len(history), "risk_model": config.risk_model, "hedge_method": config.hedge_method,
                     "prior_source": prior_source, "solver_status": solver_status, "view_ids": [v.view_id for v in views.views],
                     "forecast_horizon_days": horizon_days, "risk_multiplier": risk_multiplier,
                     "flag_adjustments": mapping(hedges, adjustments), "unmapped_flags": sorted(set(views.regime_flags) - set(config.flag_adjustments) - {"high_vol"}),
                     "initial_funding_exemption": initial_allocation,
                     "cost_model": "linear notional costs; no extra ETF roll charge; borrow/financing excluded"})
