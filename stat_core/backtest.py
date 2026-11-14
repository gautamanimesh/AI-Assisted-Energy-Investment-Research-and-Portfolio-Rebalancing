"""Statistical hedge experiments with explicit next-close execution latency."""

import numpy as np
import pandas as pd


def equal_weight_monthly(equity_returns):
    """Hold shares between monthly close rebalances; no daily equal-weight reset.

    First row begins with an already-funded equal-weight book. A changed month
    triggers a rebalance at its first observed close, effective the next row.
    """
    weights = np.full(equity_returns.shape[1], 1 / equity_returns.shape[1])
    previous_month = None
    values, turnover = [], []
    for stamp, row in equity_returns.iterrows():
        r = row.to_numpy()
        portfolio_return = float(weights @ r)
        values.append(portfolio_return)
        drifted = weights * (1 + r) / (1 + portfolio_return)
        month = (stamp.year, stamp.month)
        if previous_month is not None and month != previous_month:
            target = np.full(len(weights), 1 / len(weights))
            turnover.append(float(np.abs(target - drifted).sum()))
            weights = target
        else:
            turnover.append(0.0)
            weights = drifted
        previous_month = month
    return pd.DataFrame({"equity": values, "equity_turnover": turnover}, index=equity_returns.index)


def simulate_hedges(returns, schedule, hedge_names, cost_bps=5, portfolio_column="equity"):
    """Schedule index is next-close fill date; new h earns returns AFTER fill.

    h is a constant exposure ratio between decision trades, a research overlay
    rather than a share/borrow ledger. Only changes in target h incur costs.
    All methods should be compared on a common post-warm-up evaluation window.
    """
    if schedule.empty or not schedule.index.is_unique or not schedule.index.is_monotonic_increasing:
        raise ValueError("Nonempty, sorted, unique hedge schedule required")
    if set(schedule.columns) != set(hedge_names) or not schedule.index.isin(returns.index).all() or not np.isfinite(schedule.to_numpy()).all():
        raise ValueError("Schedule does not match market sessions/instruments")
    target = schedule[hedge_names].reindex(returns.index).ffill().fillna(0.0)
    active = target.shift(1, fill_value=0.0)
    traded = target.diff().fillna(target.iloc[0]).abs().sum(axis=1)
    cost = traded * cost_bps / 10000
    gross = returns[portfolio_column] - (active * returns[hedge_names]).sum(axis=1)
    result = pd.DataFrame({"unhedged": returns[portfolio_column], "gross_hedged": gross,
                           "net_hedged": gross - cost, "cost": cost, "turnover": traded,
                           "decision_fill": returns.index.isin(schedule.index)}, index=returns.index)
    return result, active
