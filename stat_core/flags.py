"""Regime-flag rules for the hedge: how a raised flag changes the hedge ratio.

    h_adj = clip(h_dyn x (1 + sum of k for each raised flag), 0.75 h_dyn, 1.25 h_dyn)

- Statistical flags (stat_core/regime.py) are computed at each Friday close from data
  public then: ``high_vol`` and ``oil_correlation_drop`` for the equal-weight sleeve vs USO.
- ``calibrate`` picks k for each flag on the training window ONLY (2011-06-27 to
  2013-12-31), by the highest after-cost hedge effectiveness of the dynamic hedge with
  the rule applied. Ties go to the smaller |k|, so "no adjustment" wins unless a flag helps.
- AI flags reuse the statistical rule they map to (experiments.yaml ``ai_flag_map``),
  so the two arms differ only in who raises the flag.
Rules live in experiments.yaml and are hashed before anything runs on real data.
"""
from hashlib import sha256
from itertools import product
import json
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from .backtest import equal_weight_monthly, simulate_hedges
from .evaluate import effectiveness
from .hedges import bounded_adjustment, hedge_schedule
from .regime import statistical_flags
from .timing import history_asof, utc

NEW_YORK = "America/New_York"


def load_spec(path=None):
    spec = yaml.safe_load(Path(path or Path(__file__).with_name("experiments.yaml")).read_text(encoding="utf-8"))
    if spec["sleeve"] != "equal_weight_monthly" or not spec["flag_grid"] or 0.0 not in spec["flag_grid"]:
        raise ValueError("Experiments need the equal-weight sleeve and a flag grid that includes 0")
    if set(spec["ai_flag_map"].values()) - set(spec["statistical_flags"]):
        raise ValueError("Every AI flag must map to a calibrated statistical flag")
    return spec


def spec_hash(spec):
    return sha256(json.dumps(spec, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def sleeve_inputs(returns, config, through):
    """Equal-weight monthly sleeve plus the hedge ETFs, from returns public by ``through``."""
    available = history_asof(returns, through, list(config.equities) + config.hedges)
    equity = equal_weight_monthly(available[list(config.equities)])
    return pd.concat([equity[["equity"]], available[config.hedges]], axis=1)


def statistical_flag_series(inputs, decisions):
    """Statistical flags raised at each decision, from the sleeve and USO up to that close."""
    flags = {}
    for stamp in decisions:
        try:
            flags[stamp] = statistical_flags(inputs, stamp, "equity", "USO")["flags"]
        except ValueError:  # not enough history yet: no flag
            flags[stamp] = []
    return flags


def decision_before(index, fill):
    """The decision session for a fill: the session just before it (next-close execution)."""
    return index[index.get_loc(fill) - 1]


def apply_rules(schedule, index, flags_at, rules, band):
    """Adjust each scheduled hedge row by the flags raised at its decision."""
    adjusted = schedule.copy()
    for fill in schedule.index:
        raised = flags_at.get(decision_before(index, fill), [])
        multiplier = 1 + sum(rules.get(flag, 0.0) for flag in set(raised))
        adjusted.loc[fill] = bounded_adjustment(schedule.loc[fill].to_numpy(), multiplier, band)
    return adjusted


def _window_sessions(index, start, end):
    days = index.tz_convert(NEW_YORK).strftime("%Y-%m-%d")
    return index[(days >= start) & (days <= end)]


def calibrate(returns, config, spec, base_schedule=None):
    """Choose k per statistical flag on the training window; nothing after it is read."""
    start, end = spec["training_window"]
    sessions = _window_sessions(returns.index, start, end)
    inputs = sleeve_inputs(returns, config, sessions[-1])  # cut at the window's last close
    if base_schedule is None:
        base_schedule = hedge_schedule(inputs, sessions[-1], config, spec["dynamic_method"])
    schedule = base_schedule.loc[base_schedule.index.isin(sessions)]
    if len(schedule) < spec["min_training_decisions"]:
        raise ValueError(f"Only {len(schedule)} training decisions; need {spec['min_training_decisions']}")
    decisions = [decision_before(inputs.index, fill) for fill in schedule.index]
    flags_at = statistical_flag_series(inputs, decisions)
    evaluated = inputs.index[(inputs.index > schedule.index[0]) & (inputs.index <= sessions[-1])]
    rows = []
    for ks in product(spec["flag_grid"], repeat=len(spec["statistical_flags"])):
        rules = dict(zip(spec["statistical_flags"], ks))
        adjusted = apply_rules(schedule, inputs.index, flags_at, rules, config.hedge_band)
        result, _ = simulate_hedges(inputs, adjusted, config.hedges, config.cost_bps)
        frame = result.loc[evaluated]
        rows.append({**{f"k_{f}": k for f, k in rules.items()}, "he": effectiveness(frame.unhedged, frame.net_hedged),
                     "abs_k": float(np.sum(np.abs(ks)))})
    table = pd.DataFrame(rows)
    best = table.sort_values(["he", "abs_k"], ascending=[False, True], kind="mergesort")
    top = best[best["he"] >= best["he"].iloc[0] - 1e-12].sort_values("abs_k", kind="mergesort").iloc[0]
    rules = {flag: float(top[f"k_{flag}"]) for flag in spec["statistical_flags"]}
    frequency = {flag: float(np.mean([flag in flags_at[d] for d in decisions])) for flag in spec["statistical_flags"]}
    return {"rules": rules, "table": table, "n_decisions": len(schedule), "flag_frequency": frequency,
            "first_fill": schedule.index[0].isoformat(), "last_session": sessions[-1].isoformat(),
            "he_with_rules": float(top["he"]),
            "he_without_flags": float(table.loc[table["abs_k"] == 0, "he"].iloc[0])}


def ai_rules(spec, statistical_rules):
    """The rule each AI flag inherits from the statistical flag it maps to."""
    return {ai_flag: statistical_rules[stat_flag] for ai_flag, stat_flag in spec["ai_flag_map"].items()}
