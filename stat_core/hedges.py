"""Direct portfolio hedge ratios: r_hedged = r_equity - h @ r_ETF.

No second multiplication by commodity beta, no extra ETF roll charge.
"""

import numpy as np
import pandas as pd
from .risk import gjr_dcc_path, gjr_dcc_covariance
from .timing import history_asof, weekly_decisions, utc


def ols_coefficients(y, x):
    design = np.column_stack([np.ones(len(x)), np.asarray(x)])
    coefficients, _, rank, _ = np.linalg.lstsq(design, np.asarray(y), rcond=None)
    if rank != design.shape[1]:
        raise ValueError("Hedge regressors are rank deficient")
    return coefficients[1:]


def covariance_hedge(covariance, equity_names, hedge_names):
    return np.linalg.solve(covariance.loc[hedge_names, hedge_names], covariance.loc[hedge_names, equity_names])


def ewma_covariance(history, decay=.94):
    """RiskMetrics zero-mean second moment; no future full-sample centering."""
    values = history.to_numpy()
    cov = np.outer(values[0], values[0])
    for value in values[1:]:
        cov = decay * cov + (1 - decay) * np.outer(value, value)
    return pd.DataFrame(cov, index=history.columns, columns=history.columns)


def hedge_matrix(history, equities, hedges, method, config, static_training_end=None):
    """H maps equity weights to hedge notionals, with joint oil/gas estimation."""
    if method == "none":
        return np.zeros((len(hedges), len(equities)))
    if method.startswith("rolling_ols_"):
        window = int(method.rsplit("_", 1)[1])
        if len(history) < window:
            raise ValueError(f"{method} requires {window} observations")
        sample = history.iloc[-window:]
    elif method == "static_ols":
        if static_training_end is None or utc(static_training_end) > history.index[-1]:
            raise ValueError("Static hedge needs a past training end")
        sample = history.loc[:utc(static_training_end)].tail(config.static_window)
        if len(sample) < config.static_window:
            raise ValueError("Insufficient static training history")
    elif method in {"ewma_094", "gjr_dcc"}:
        cov = ewma_covariance(history, config.ewma_lambda) if method == "ewma_094" else gjr_dcc_covariance(history, config.min_history)
        return covariance_hedge(cov, equities, hedges)
    else:
        raise ValueError(f"Unknown hedge method: {method}")
    return ols_coefficients(sample[equities], sample[hedges])


def bounded_adjustment(base, multipliers, band=.25):
    # min/max are essential for negative hedge ratios; zero stays zero.
    low = np.minimum((1 - band) * base, (1 + band) * base)
    high = np.maximum((1 - band) * base, (1 + band) * base)
    return np.clip(base * np.asarray(multipliers), low, high)


def hedge_schedule(returns, decision_at, config, method, portfolio_column="equity", static_training_end=None,
                   start=None):
    """Weekly desired h, indexed by first following session (eligibility).

    ``start`` skips decisions before it; rows from ``start`` on are identical to a full schedule.

    For next-close fills, backtest.py earns that session with OLD holdings.
    No schedule is emitted before enough observations exist.
    """
    columns = [portfolio_column] + config.hedges
    history = history_asof(returns, decision_at, columns, config.min_history)
    predictions = dict(gjr_dcc_path(history, config.min_history, start)) if method == "gjr_dcc" else None
    rows, dates = [], []
    for stamp in weekly_decisions(history.index):
        if start is not None and stamp < utc(start):
            continue
        position = history.index.get_loc(stamp)
        if position < config.min_history - 1 or position + 1 >= len(history):
            continue
        sample = history.loc[:stamp]
        needed = int(method.rsplit("_", 1)[1]) if method.startswith("rolling_ols_") else config.min_history
        if len(sample) < needed:
            continue
        if method == "static_ols" and (static_training_end is None or stamp < utc(static_training_end)):
            continue
        h = covariance_hedge(predictions[stamp], [portfolio_column], config.hedges) if predictions is not None else hedge_matrix(sample, [portfolio_column], config.hedges, method, config, static_training_end)
        rows.append(h[:, 0])
        dates.append(history.index[position + 1])
    return pd.DataFrame(rows, index=pd.DatetimeIndex(dates, tz=history.index.tz), columns=config.hedges)
