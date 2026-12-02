"""Weekly hedge experiment: does a regime flag make the dynamic hedge work better?

Arms, all on the equal-weight sleeve with Friday decisions, next-close fills and 5 bp
per unit change in h (the stress test's conventions):
- none, static_ols (504 sessions ending the day before the window), dynamic (gjr_dcc);
- dynamic + statistical flags (rule fitted on 2011-2013, frozen);
- dynamic + AI flags (the same rule, applied to the AI's flags), when AI flags are given.
Each arm gets hedge effectiveness with a paired stationary-bootstrap interval, plus the
difference against static and against plain dynamic.

AI flags come from replayed pipeline runs: ``{decision date 'YYYY-MM-DD': [flags]}``.
Every decision in the window must be present (an empty list is a real "no flag"); a
missing date raises, so an unfinished replay can't pass as "the AI raised nothing".
"""
from pathlib import Path
import json

import pandas as pd

from .backtest import simulate_hedges
from .config import freeze_config
from .evaluate import bootstrap_intervals, summarize
from .flags import (NEW_YORK, ai_rules, apply_rules, decision_before, sleeve_inputs, spec_hash,
                    statistical_flag_series, _window_sessions)
from .hedges import hedge_matrix, hedge_schedule


def run_hedge_experiment(returns, config, spec, statistical_rules, window, output=None, ai_flags=None,
                         base_schedule=None, min_sessions=20):
    start, end = window
    sessions = _window_sessions(returns.index, start, end)
    before = returns.index[returns.index < sessions[0]]
    if len(sessions) < min_sessions or len(before) < config.static_window + 10:
        raise ValueError("Window too short or too little history before it")
    inputs = sleeve_inputs(returns, config, sessions[-1])
    training_end = before[-1]
    # Start 40 days early: the decision before the window sets the dynamic arms' first-day hedge.
    dynamic = base_schedule if base_schedule is not None else hedge_schedule(
        inputs, sessions[-1], config, spec["dynamic_method"], start=sessions[0] - pd.Timedelta(days=40))
    # Keep earlier rows so the dynamic arms already hold a hedge on the window's first day,
    # as in the stress test; the static arm fills at the window's first close.
    dynamic = dynamic.loc[dynamic.index <= sessions[-1]]
    static_h = hedge_matrix(inputs.loc[:training_end], ["equity"], config.hedges, "static_ols", config, training_end)
    decisions = [decision_before(inputs.index, fill) for fill in dynamic.index]
    in_window = [d for d, fill in zip(decisions, dynamic.index) if fill >= sessions[0]]
    stat_flags = statistical_flag_series(inputs, decisions)
    schedules = {"none": pd.DataFrame(0.0, index=sessions[:1], columns=config.hedges),
                 "static_ols": pd.DataFrame([static_h[:, 0]], index=sessions[:1], columns=config.hedges),
                 "dynamic": dynamic,
                 "dynamic_stat_flags": apply_rules(dynamic, inputs.index, stat_flags, statistical_rules, config.hedge_band)}
    ai_at = {}
    if ai_flags is not None:
        days = {d: d.tz_convert(NEW_YORK).strftime("%Y-%m-%d") for d in in_window}
        missing = sorted(day for day in days.values() if day not in ai_flags)
        if missing:
            raise ValueError(f"AI flags missing for {len(missing)} decisions (first {missing[0]}); finish the replay")
        ai_at = {d: list(ai_flags[day]) for d, day in days.items()}  # before the window: no AI flags
        schedules["dynamic_ai_flags"] = apply_rules(dynamic, inputs.index, ai_at, ai_rules(spec, statistical_rules),
                                                    config.hedge_band)
    simulated, active = {}, {}
    for arm, schedule in schedules.items():
        frame, held = simulate_hedges(inputs, schedule, config.hedges, config.cost_bps)
        simulated[arm], active[arm] = frame.loc[sessions], held.loc[sessions]
    rows = []
    for arm, frame in simulated.items():
        vs_static = bootstrap_intervals(frame.unhedged, frame.net_hedged, simulated["static_ols"].net_hedged,
                                        config.bootstrap_reps, config.bootstrap_block, config.seed)
        vs_dynamic = bootstrap_intervals(frame.unhedged, frame.net_hedged, simulated["dynamic"].net_hedged,
                                         config.bootstrap_reps, config.bootstrap_block, config.seed)
        row = {"arm": arm, **summarize(frame, config.annualization)}
        row.update(he_ci_low=vs_static["he_ci"][0], he_ci_high=vs_static["he_ci"][1],
                   delta_vs_static=row["he"] - summarize(simulated["static_ols"])["he"],
                   delta_vs_static_ci_low=vs_static["delta_he_ci"][0], delta_vs_static_ci_high=vs_static["delta_he_ci"][1],
                   delta_vs_dynamic=row["he"] - summarize(simulated["dynamic"])["he"],
                   delta_vs_dynamic_ci_low=vs_dynamic["delta_he_ci"][0], delta_vs_dynamic_ci_high=vs_dynamic["delta_he_ci"][1])
        rows.append(row)
    results = pd.DataFrame(rows)
    flag_log = pd.DataFrame({"decision": [d.isoformat() for d in in_window],
                             "statistical_flags": [";".join(stat_flags[d]) for d in in_window],
                             "ai_flags": [";".join(ai_at.get(d, [])) for d in in_window]})
    if output is not None:
        output = Path(output)
        output.mkdir(parents=True, exist_ok=False)
        freeze_config(config, output / "frozen_config.json")
        with (output / "experiment.json").open("x", encoding="utf-8") as target:
            json.dump({"window": window, "spec": spec, "spec_sha256": spec_hash(spec),
                       "statistical_rules": statistical_rules, "ai_rules": ai_rules(spec, statistical_rules),
                       "ai_flags_given": ai_flags is not None}, target, indent=2)
        results.to_csv(output / "hedge_experiment_results.csv", index=False)
        flag_log.to_csv(output / "flags_by_decision.csv", index=False)
        for arm, schedule in schedules.items():
            schedule.to_csv(output / f"{arm}_target_hedges.csv")
    return {"results": results, "flags": flag_log, "schedules": schedules, "simulated": simulated, "active": active}
