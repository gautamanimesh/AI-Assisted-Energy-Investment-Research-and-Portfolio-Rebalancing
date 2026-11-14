"""Offline statistical stress experiment. Config frozen before result generation."""

from pathlib import Path
import json
import pandas as pd
from .config import freeze_config
from .backtest import equal_weight_monthly, simulate_hedges
from .hedges import hedge_schedule, hedge_matrix
from .evaluate import summarize, bootstrap_intervals
from .timing import history_asof


METHODS = ["none", "static_ols", "rolling_ols_126", "rolling_ols_252", "ewma_094", "gjr_dcc"]


def run_stress(returns, config, output, methods=None):
    """Requires a NEW output directory and already aligned, cached return inputs."""
    methods = METHODS if methods is None else methods
    if "static_ols" not in methods:
        raise ValueError("Static OLS comparator required")
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    freeze_config(config, output / "frozen_config.json")
    rows = []
    for name, (start, end) in config.stress_windows.items():
        # Session-date windows use NY timezone, not UTC midnight assumptions.
        dates = returns.index.tz_convert("America/New_York").strftime("%Y-%m-%d")
        selected = returns.index[(dates >= start) & (dates <= end)]
        before = returns.index[dates < start]
        if len(selected) < 3 or len(before) < max(config.static_window, config.risk_window) + 10:
            raise ValueError(f"Insufficient history for stress window {name}")
        # Static estimate ends on the final observation strictly before stress.
        training_end = before[-1]
        available = history_asof(returns, selected[-1], list(config.equities) + config.hedges)
        equity = equal_weight_monthly(available[list(config.equities)])
        inputs = pd.concat([equity[["equity"]], available[config.hedges]], axis=1)
        simulations = {}
        for method in methods:
            if method == "static_ols":
                h = hedge_matrix(inputs.loc[:training_end], ["equity"], config.hedges, method, config, training_end)
                schedule = pd.DataFrame([h[:, 0]], index=selected[:1], columns=config.hedges)
            else:
                schedule = hedge_schedule(inputs, selected[-1], config, method)
            simulations[method], active = simulate_hedges(inputs, schedule, config.hedges, config.cost_bps)
            schedule.to_csv(output / f"{name}_{method}_target_hedges.csv")
            active.to_csv(output / f"{name}_{method}_active_hedges.csv")
            simulations[method].loc[selected].to_csv(output / f"{name}_{method}_returns.csv")
        static = simulations["static_ols"].loc[selected, "net_hedged"]
        for method in methods:
            frame = simulations[method].loc[selected]
            row = {"window": name, "method": method, **summarize(frame, config.annualization)}
            intervals = bootstrap_intervals(frame.unhedged, frame.net_hedged, static, config.bootstrap_reps, config.bootstrap_block, config.seed)
            row.update(he_ci_low=intervals["he_ci"][0], he_ci_high=intervals["he_ci"][1],
                       delta_he_vs_static=row["he"] - summarize(simulations["static_ols"].loc[selected])["he"],
                       delta_he_ci_low=intervals["delta_he_ci"][0], delta_he_ci_high=intervals["delta_he_ci"][1])
            rows.append(row)
    result = pd.DataFrame(rows)
    result.to_csv(output / "hedge_stress_results.csv", index=False)
    (output / "assumptions.json").write_text(json.dumps({
        "llm_used": False, "execution": "next observed close; new hedge earns returns from following row",
        "static_training": "504 sessions (configurable) ending on final observation strictly before stress; first fill at first stress close",
        "financing": "excluded", "roll": "already embedded in ETF returns; no extra deduction",
        "equity_rebalance_costs": "excluded symmetrically to isolate hedge costs",
        "hedge_positions": "constant-ratio research overlay; not a margin/borrow/share ledger",
        "data_vintage": "upstream responsibility; adjusted histories may be revised"}, indent=2), encoding="utf-8")
    return result
