"""Formula adapter: an LLM specialist's commodity forecast -> engine views and flags.

The LLM forecasts a commodity (here WTI over 21 trading days). It never names an
equity, a weight or a size. This module maps that forecast onto ONE equity group
view by formula:

    Q = beta x forecast,    sample_std = |beta| x spread of the N answers

beta is the OLS beta of the group spread's daily return on the hedge ETF (USO),
from returns public at the decision. The ETF stands in for WTI, which is an
approximation. Mean event probabilities above a preset threshold become
``llm_<event>`` regime flags. The engine logs flags it has no rule for and changes
nothing, until a flag rule is calibrated (``config.flag_adjustments``).
"""

import numpy as np
import pandas as pd
from .interfaces import CalibrationOutcome, View, ViewSet
from .timing import history_asof, utc
from .views_eia import basket, basket_targets


def spread_beta(returns, decision_at, coefficients, proxy, window):
    """OLS beta of the basket spread on the proxy over the last ``window`` public sessions."""
    names = list(coefficients)
    tail = history_asof(returns, decision_at, names + [proxy], window).iloc[-window:]
    spread = tail[names].to_numpy() @ np.array([coefficients[name] for name in names])
    proxy_returns = tail[proxy].to_numpy()
    beta = np.cov(spread, proxy_returns, ddof=1)[0, 1] / np.var(proxy_returns, ddof=1)
    return float(beta), tail.index[-1]


def specialist_view_set(forecast, returns, config, *, group, proxy, window, flag_threshold, horizon_days):
    """One aggregated specialist forecast -> a validated LLM ViewSet (one group view plus flags)."""
    if forecast.get("smoke"):
        raise ValueError("Smoke runs test the plumbing only; they never become views")
    stamp = utc(forecast["decision_at"])
    model_id, cutoff = forecast.get("model_id"), forecast.get("model_training_cutoff")
    if not model_id or not cutoff:
        raise ValueError("LLM views need a pinned model ID and training cutoff")
    common = {"available_at": stamp.isoformat(), "origin": "llm", "model_id": model_id,
              "model_training_cutoff": str(cutoff)}
    views, flags = [], []
    if forecast["status"] == "ok":
        coefficients = basket(config, group)
        beta, through = spread_beta(returns, stamp, coefficients, proxy, window)
        evidence = dict(forecast["evidence"])
        evidence[f"returns:{proxy}~{'+'.join(coefficients)}:beta{window}:through:{through.isoformat()}"] = through.isoformat()
        views.append(View(view_id=f"{forecast['agent_id']}:{stamp.isoformat()}", agent_id=forecast["agent_id"],
                          assets=coefficients, expected_return=beta * forecast["wti_21d_mean_pct"] / 100,
                          sample_std=abs(beta) * forecast["wti_21d_std_pct"] / 100, horizon_days=horizon_days,
                          available_at=stamp.isoformat(), evidence_ids=list(evidence),
                          evidence_available_at=[utc(t).isoformat() for t in evidence.values()],
                          # gate = the packet citation check; the critic and analyst gate are not built yet
                          gate_passed=True, **{k: v for k, v in common.items() if k != "available_at"}))
        flags = sorted(f"llm_{name}" for name, p in forecast["event_probabilities"].items() if p > flag_threshold)
    view_set = ViewSet(views=views, regime_flags=flags, **common)
    view_set.validate(stamp, list(config.equities), horizon_days)
    return view_set


def matured_outcomes(forecasts, returns, as_of, proxy="USO", horizon_days=21, lag=1):
    """Direction outcomes for trust scores, only for forecasts whose window has closed by ``as_of``.

    The window is the same as the views': sessions t+lag+1 .. t+lag+horizon after
    the decision. "Up" means the proxy's buy-and-hold return over it was positive.
    """
    stamp = utc(as_of)
    history = returns.loc[returns.index <= stamp]
    usable = [f for f in forecasts if f["status"] == "ok" and utc(f["decision_at"]) < stamp]
    if not usable:
        return []
    decisions = pd.DatetimeIndex([utc(f["decision_at"]) for f in usable])
    targets = basket_targets(history, {proxy: 1.0}, decisions, horizon_days, lag)
    outcomes = []
    for forecast, (_, row) in zip(usable, targets.iterrows()):
        if pd.isna(row["complete_at"]) or row["complete_at"] > stamp:
            continue
        outcomes.append(CalibrationOutcome(agent_id=forecast["agent_id"], predicted_at=utc(forecast["decision_at"]).isoformat(),
                                           matured_at=row["complete_at"].isoformat(), probability_up=forecast["prob_up"],
                                           realized_up=bool(row["target"] > 0)))
    return outcomes
