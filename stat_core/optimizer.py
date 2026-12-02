"""Long-only alpha allocation with constraints on the combined equity/hedge book."""

import numpy as np


class InfeasiblePortfolio(ValueError):
    """Caller must rework or reject; constraints are never relaxed silently."""


def optimize(mu, covariance, hedge_map, exposure_map, groups, current_equity, current_hedges, config, initial_allocation=False):
    try:
        import cvxpy as cp
    except ImportError:
        from .scipy_optimizer import optimize_scipy
        try:
            return optimize_scipy(mu,covariance,hedge_map,exposure_map,groups,current_equity,current_hedges,config,initial_allocation)
        except ValueError as exc:
            raise InfeasiblePortfolio(str(exc)) from exc
    n = len(mu)
    weight = cp.Variable(n)
    h = hedge_map @ weight
    equity_trades = weight - current_equity
    # Positions are -h, while h is the positive SHORT notional convention.
    hedge_trades = -h - current_hedges
    turnover = cp.norm1(equity_trades) + cp.norm1(hedge_trades)
    constraints = [cp.sum(weight) == 1, weight >= 0, weight <= config.name_cap,
                   cp.abs(exposure_map @ weight - h) <= config.net_beta_cap]
    for group in sorted(set(groups)):
        indices = [i for i, value in enumerate(groups) if value == group]
        constraints.append(cp.sum(weight[indices]) <= config.subsector_cap)
    if not initial_allocation:
        constraints.append(turnover <= config.turnover_cap)
    # Multiply daily alpha/risk by 252; compare to annualized weekly costs.
    utility = config.annualization * (mu @ weight - config.risk_aversion / 2 * cp.quad_form(weight, cp.psd_wrap(covariance)))
    utility -= 52 * config.cost_bps / 10000 * turnover
    problem = cp.Problem(cp.Maximize(utility), constraints)
    problem.solve(solver="CLARABEL")
    if problem.status not in {cp.OPTIMAL, cp.OPTIMAL_INACCURATE} or weight.value is None:
        raise InfeasiblePortfolio(f"Portfolio constraints are {problem.status}")
    result = np.asarray(weight.value).reshape(-1)
    if not np.isfinite(result).all():
        raise InfeasiblePortfolio("Non-finite optimizer output")
    # Remove solver-scale signed dust so a valid long-only proposal is also a
    # valid next-call holdings input. Material violations remain for IPS checks.
    result[np.abs(result) < 1e-8] = 0.0
    if result.sum() > 0 and abs(result.sum() - 1) < 1e-7:
        result /= result.sum()
    return result, problem.status
