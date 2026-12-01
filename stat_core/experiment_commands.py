"""Command-line entry points for the experiments (called from ``python -m stat_core``).

    calibrate-flags    fit the flag rule on the training window, freeze it with the spec hash
    hedge-experiment   the weekly hedge arms over one window (optionally with AI flags)
    engine-backtest    the weekly full-engine backtest for one arm

Every run writes a NEW output folder with the frozen config and the experiment spec's hash.
"""
from dataclasses import replace
import json
from pathlib import Path

from .config import freeze_config
from .data import read_returns
from .engine_backtest import config_with_rules, load_view_sets, run_engine_backtest, summarize_backtest, with_flags
from .flags import NEW_YORK, ai_rules, calibrate, load_spec, sleeve_inputs, spec_hash
from .hedge_experiment import run_hedge_experiment
from .regime import statistical_flags

COMMANDS = ("calibrate-flags", "hedge-experiment", "engine-backtest")


def add_arguments(parser):
    parser.add_argument("--rules", help="hedge-experiment/engine-backtest: flag_rules.json from calibrate-flags")
    parser.add_argument("--window", nargs=2, metavar=("START", "END"), help="Experiment window, YYYY-MM-DD YYYY-MM-DD")
    parser.add_argument("--ai-flags", help="hedge-experiment: ai_flags.json from the research replay")
    parser.add_argument("--arm", choices=["none", "momentum", "eia", "ai"], default="none",
                        help="engine-backtest: which views the engine gets")
    parser.add_argument("--flags", choices=["none", "statistical", "ai"], default="none",
                        help="engine-backtest: which regime flags adjust the hedge")
    parser.add_argument("--views-root", help="engine-backtest: replay folder holding <date>/views.json")


def _day(stamp):
    return stamp.tz_convert(NEW_YORK).strftime("%Y-%m-%d")


def run(args, config, output, parser):
    if not args.returns:
        parser.error(f"{args.command} requires --returns")
    returns, spec = read_returns(args.returns), load_spec()
    output = Path(output)
    if args.command == "calibrate-flags":
        found = calibrate(returns, config, spec)
        output.mkdir(parents=True, exist_ok=False)
        freeze_config(config, output / "frozen_config.json")
        found["table"].to_csv(output / "calibration_table.csv", index=False)
        record = {key: value for key, value in found.items() if key != "table"}
        record.update(spec_sha256=spec_hash(spec), ai_rules=ai_rules(spec, found["rules"]))
        with (output / "flag_rules.json").open("x", encoding="utf-8") as target:
            json.dump(record, target, indent=2)
        print(f"Rules {found['rules']} (HE {found['he_with_rules']:.4f} vs {found['he_without_flags']:.4f} without flags, "
              f"{found['n_decisions']} decisions). Output: {output.resolve()}")
        return
    if not args.window:
        parser.error(f"{args.command} requires --window START END")
    rules = json.loads(Path(args.rules).read_text(encoding="utf-8"))["rules"] if args.rules else \
        {flag: 0.0 for flag in spec["statistical_flags"]}
    if args.command == "hedge-experiment":
        ai_flags = json.loads(Path(args.ai_flags).read_text(encoding="utf-8")) if args.ai_flags else None
        found = run_hedge_experiment(returns, config, spec, rules, args.window, output=output, ai_flags=ai_flags)
        print(found["results"][["arm", "he", "delta_vs_static", "delta_vs_dynamic"]].to_string(index=False))
        print(f"Output: {output.resolve()}")
        return
    # engine-backtest
    ai_sets = load_view_sets(args.views_root) if args.views_root else {}
    if (args.arm == "ai" or args.flags == "ai") and not ai_sets:
        parser.error("The AI arm and AI flags need --views-root from a finished replay")
    ruled = config_with_rules(config, {**rules, **ai_rules(spec, rules)}) if args.flags != "none" else \
        replace(config, flag_adjustments={})

    def views_for(stamp):
        view_set = None
        if args.arm == "momentum":
            from .views_stat import momentum_views
            view_set = momentum_views(returns, stamp, list(config.equities))
        elif args.arm == "eia":
            from .views_eia import eia_views, load_eia
            view_set = eia_views(returns, views_for.eia, stamp, config)
        elif args.arm == "ai":
            if _day(stamp) not in ai_sets:
                raise ValueError(f"No AI views for {_day(stamp)}; finish the replay")
            view_set = ai_sets[_day(stamp)]
        if view_set is not None:
            view_set = replace(view_set, regime_flags=[])  # flags come only from --flags
        if args.flags == "statistical":
            raised = statistical_flags(sleeve_inputs(returns, config, stamp), stamp, "equity", "USO")["flags"]
            view_set = with_flags(view_set, raised, stamp)
        elif args.flags == "ai":
            if _day(stamp) not in ai_sets:
                raise ValueError(f"No AI flags for {_day(stamp)}; finish the replay")
            view_set = with_flags(view_set, ai_sets[_day(stamp)].regime_flags, stamp)
        return view_set

    if args.arm == "eia":
        from .views_eia import load_eia
        views_for.eia = load_eia(args.eia)
    daily, decisions = run_engine_backtest(returns, ruled, args.window[0], args.window[1], views_for=views_for)
    output.mkdir(parents=True, exist_ok=False)
    freeze_config(ruled, output / "frozen_config.json")
    daily.to_csv(output / "daily.csv")
    decisions.to_csv(output / "decisions.csv", index=False)
    summary = {"arm": args.arm, "flags": args.flags, "window": args.window, "rules": rules,
               "spec_sha256": spec_hash(spec), **summarize_backtest(daily, decisions)}
    with (output / "summary.json").open("x", encoding="utf-8") as target:
        json.dump(summary, target, indent=2)
    print(json.dumps(summary, indent=2))
