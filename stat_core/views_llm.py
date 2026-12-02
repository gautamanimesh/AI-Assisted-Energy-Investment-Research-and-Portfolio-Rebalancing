"""Formula adapter: LLM commodity forecasts -> engine views and flags.

The LLMs forecast commodities (WTI, Henry Hub) over 21 trading days. They never
name an equity, a weight or a size. This module maps each commodity forecast onto
ONE equity group view by formula:

    Q = beta x forecast,    sample_std = |beta| x the forecast's uncertainty

beta is the OLS beta of the group spread's daily return on the commodity's ETF
(USO for WTI, UNG for Henry Hub), from returns public at the decision. The ETF
stands in for the commodity, which is an approximation. Mean probabilities above a
preset threshold become ``llm_<name>`` regime flags. The engine logs flags it has no
rule for and changes nothing, until a flag rule is calibrated (``config.flag_adjustments``).

Two entry points:
- ``specialist_view_set``: one specialist alone (the specialists-only arm);
- ``unified_view_set``: the full pipeline. Synthesizer forecasts pass the critic's
  verdicts: dropped views are removed, flagged views keep their forecast with wider
  uncertainty, and with no critic verdict nothing passes.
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


def group_view(*, view_id, agent_id, mean_pct, std_pct, evidence, returns, config, stamp, group, proxy, window,
               horizon_days, model_id, model_training_cutoff, min_std_pct=0.0):
    """One commodity forecast (in percent over the horizon) -> one equity group View, by formula.

    ``min_std_pct`` floors the forecast's uncertainty: answers that happen to agree exactly
    (std 0) would otherwise make the view look certain and take almost all the weight.
    """
    std_pct = max(std_pct, min_std_pct)
    coefficients = basket(config, group)
    beta, through = spread_beta(returns, stamp, coefficients, proxy, window)
    evidence = dict(evidence)
    evidence[f"returns:{proxy}~{'+'.join(coefficients)}:beta{window}:through:{through.isoformat()}"] = through.isoformat()
    return View(view_id=view_id, agent_id=agent_id, assets=coefficients, expected_return=beta * mean_pct / 100,
                sample_std=abs(beta) * std_pct / 100, horizon_days=horizon_days, available_at=stamp.isoformat(),
                evidence_ids=list(evidence), evidence_available_at=[utc(t).isoformat() for t in evidence.values()],
                gate_passed=True, origin="llm", model_id=model_id, model_training_cutoff=model_training_cutoff)


def specialist_view_set(forecast, returns, config, *, group, proxy, window, flag_threshold, horizon_days, min_std_pct=0.0):
    """One aggregated specialist forecast -> a validated LLM ViewSet (one group view plus flags).

    The specialists-only arm: its gate is the packet citation check alone, with no critic.
    """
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
        commodity = forecast.get("commodity", "wti")
        views.append(group_view(view_id=f"{forecast['agent_id']}:{stamp.isoformat()}", agent_id=forecast["agent_id"],
                                mean_pct=forecast[f"{commodity}_21d_mean_pct"], std_pct=forecast[f"{commodity}_21d_std_pct"],
                                evidence=forecast["evidence"], returns=returns, config=config, stamp=stamp, group=group,
                                proxy=proxy, window=window, horizon_days=horizon_days, model_id=model_id,
                                model_training_cutoff=str(cutoff), min_std_pct=min_std_pct))
        flags = sorted(f"llm_{name}" for name, p in forecast["event_probabilities"].items() if p > flag_threshold)
    view_set = ViewSet(views=views, regime_flags=flags, **common)
    view_set.validate(stamp, list(config.equities), horizon_days)
    return view_set


def unified_view_set(synthesis, critique, returns, config, *, commodities, models, window, flag_threshold,
                     flag_std_multiplier, horizon_days, min_std_pct=0.0):
    """Synthesizer forecasts that pass the critic -> one validated LLM ViewSet.

    - drop: the view is removed. flag: same forecast, uncertainty x ``flag_std_multiplier``
      (at least 1, so it only ever widens). pass: unchanged. No critic verdict: no views
      and no flags (fails closed).
    - ``models`` maps every agent that touched the views to its pinned model and cutoff.
      The views carry all the IDs and the LATEST cutoff, so the clean-test rule covers
      every model in the pipeline.
    - The synthesizer's conflict score becomes the view set's disagreement (Omega x (1 + d)).
    """
    if synthesis.get("smoke") or critique.get("smoke"):
        raise ValueError("Smoke runs test the plumbing only; they never become views")
    if flag_std_multiplier < 1:
        raise ValueError("A flag may only widen uncertainty")
    stamp = utc(synthesis["decision_at"])
    if utc(critique["decision_at"]) != stamp:
        raise ValueError("The critique is for a different decision than the synthesis")
    if not models or not all(m.get("model_id") and m.get("model_training_cutoff") for m in models.values()):
        raise ValueError("LLM views need every agent's pinned model ID and training cutoff")
    cutoff = max((utc(m["model_training_cutoff"]) for m in models.values())).isoformat()
    model_id = ";".join(f"{agent}={m['model_id']}" for agent, m in sorted(models.items()))
    views, flags, disagreement = [], [], 0.0
    if synthesis["status"] == "ok" and critique["status"] == "ok":
        for commodity, reconciled in synthesis["commodities"].items():
            decision = critique["verdicts"][commodity]["decision"]
            if decision == "drop":
                continue
            rule = commodities[commodity]
            widen = flag_std_multiplier if decision == "flag" else 1.0
            # Floor first, then widen, so a flagged view is always less certain than a passed one.
            std_pct = max(reconciled["combined_std_pct"], min_std_pct) * widen
            views.append(group_view(view_id=f"synthesis_{commodity}:{stamp.isoformat()}", agent_id=f"synthesis_{commodity}",
                                    mean_pct=reconciled["mean_pct"], std_pct=std_pct,
                                    evidence=reconciled["evidence"], returns=returns, config=config, stamp=stamp,
                                    group=rule["group"], proxy=rule["proxy"], window=window, horizon_days=horizon_days,
                                    model_id=model_id, model_training_cutoff=cutoff))
        flags = sorted(f"llm_{name}" for name, p in synthesis["regime_probabilities"].items() if p > flag_threshold)
        disagreement = float(np.clip(synthesis["conflict"], 0, 1))
    view_set = ViewSet(available_at=stamp.isoformat(), views=views, regime_flags=flags, disagreement=disagreement,
                       origin="llm", model_id=model_id, model_training_cutoff=cutoff)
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
