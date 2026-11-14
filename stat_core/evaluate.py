"""Paired stationary-bootstrap inference and descriptive hedge statistics."""

import numpy as np


def effectiveness(unhedged, hedged):
    variance = np.var(unhedged, ddof=1)
    if len(unhedged) < 2 or variance <= 0:
        raise ValueError("Nonzero baseline variance and at least two observations required")
    return float(1 - np.var(hedged, ddof=1) / variance)


def max_drawdown(returns):
    values = np.asarray(returns)
    if np.any(values <= -1):
        raise ValueError("Portfolio insolvency prevents simple wealth compounding")
    wealth = np.r_[1, np.cumprod(1 + values)]
    return float(np.min(wealth / np.maximum.accumulate(wealth) - 1))


def stationary_indices(n, mean_block, rng):
    indices = np.empty(n, dtype=int)
    indices[0] = rng.integers(n)
    restart = rng.random(n) < 1 / mean_block
    starts = rng.integers(n, size=n)
    for i in range(1, n):
        indices[i] = starts[i] if restart[i] else (indices[i - 1] + 1) % n
    return indices


def bootstrap_intervals(unhedged, hedged, static_hedged, reps=5000, mean_block=20, seed=8803):
    arrays = [np.asarray(x, dtype=float) for x in (unhedged, hedged, static_hedged)]
    if any(x.shape != arrays[0].shape or x.ndim != 1 or not np.isfinite(x).all() for x in arrays) or len(arrays[0]) < 3:
        raise ValueError("Paired bootstrap inputs need equal finite one-dimensional observations")
    if reps < 2 or mean_block < 1:
        raise ValueError("Invalid bootstrap settings")
    rng = np.random.default_rng(seed)
    he, delta = [], []
    for _ in range(reps):
        idx = stationary_indices(len(arrays[0]), mean_block, rng)
        base, candidate, static = [a[idx] for a in arrays]
        value = effectiveness(base, candidate)
        he.append(value)
        delta.append(value - effectiveness(base, static))
    return {"he_ci": np.quantile(he, [.025, .975]).tolist(), "delta_he_ci": np.quantile(delta, [.025, .975]).tolist()}


def summarize(frame, annualization=252):
    # Include zero-trade weeks; dividing by number of fills inflates static turnover.
    weekly_turnover = frame.turnover.resample("W-FRI").sum()
    return {"he": effectiveness(frame.unhedged, frame.net_hedged),
            "drawdown_hedged": max_drawdown(frame.net_hedged), "drawdown_unhedged": max_drawdown(frame.unhedged),
            "annualized_volatility": float(frame.net_hedged.std(ddof=1) * np.sqrt(annualization)),
            "mean_weekly_hedge_turnover": float(weekly_turnover.mean()),
            "cost_drag": float(frame.cost.sum()), "observations": len(frame)}
