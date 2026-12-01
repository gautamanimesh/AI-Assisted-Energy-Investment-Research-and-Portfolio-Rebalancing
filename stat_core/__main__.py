"""Offline command-line entry points: demo, propose and stress."""

import argparse
from dataclasses import asdict
from datetime import datetime, timezone
import importlib.metadata
import json
from pathlib import Path
from hashlib import sha256

from .config import load_config, freeze_config
from .data import read_returns
from .demo import synthetic_returns
from .engine import propose
from .interfaces import ViewSet, CalibrationOutcome


def save_json(path, value):
    with Path(path).open("x", encoding="utf-8") as target:
        json.dump(value, target, indent=2, allow_nan=False)


def main():
    parser = argparse.ArgumentParser(description="Offline hedging-engine research and proposal tool")
    from .experiment_commands import COMMANDS, add_arguments, run as run_experiment
    parser.add_argument("command", choices=["demo", "propose", "stress", "eia-views", *COMMANDS])
    parser.add_argument("--config")
    parser.add_argument("--returns", help="Wide CSV of decimal returns, with available_at timestamps")
    parser.add_argument("--state", help="JSON: decision_at, current_positions and optional engine arguments")
    parser.add_argument("--views", help="Approved ViewSet JSON")
    parser.add_argument("--eia", default="data/processed/eia", help="eia-views: folder of processed EIA files")
    parser.add_argument("--eia-rules", help="eia-views: rules file (default stat_core/eia_views.yaml)")
    parser.add_argument("--decision-at", help="eia-views: one timezone-aware decision time; omit for every Friday close")
    parser.add_argument("--output", help="New output directory (never overwrites)")
    add_arguments(parser)
    args = parser.parse_args()
    config = load_config(args.config)
    suffix = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    output = Path(args.output or f"outputs/{args.command}_{suffix}")
    if args.command in COMMANDS:
        run_experiment(args, config, output, parser)
        return
    if args.command == "eia-views":
        if not args.returns:
            parser.error("eia-views requires --returns")
        from .views_eia import eia_view_history, eia_view_report, freeze_spec, load_eia, load_spec
        spec = load_spec(args.eia_rules)
        returns, eia = read_returns(args.returns), load_eia(args.eia)
        output.mkdir(parents=True, exist_ok=False)
        freeze_spec(spec, output / "frozen_eia_views.json")
        if args.decision_at:
            view_set, details = eia_view_report(returns, eia, args.decision_at, config, spec)
            save_json(output / "views.json", asdict(view_set))  # input for: propose --views
            save_json(output / "details.json", details)
            print(f"{len(view_set.views)} EIA views at {view_set.available_at}")
        else:
            history = eia_view_history(returns, eia, config, spec)
            with (output / "views_history.csv").open("x", encoding="utf-8", newline="") as target:
                history.to_csv(target, index=False)
            print(f"{int((history.status == 'view').sum())} views over {history.decision_at.nunique()} Friday decisions")
    elif args.command == "stress":
        if not args.returns:
            parser.error("stress requires --returns")
        from .stress import run_stress
        run_stress(read_returns(args.returns), config, output)
    else:
        if args.command == "demo":
            returns = synthetic_returns(config=config)
            state = {"decision_at": returns.index[-1].isoformat(), "current_positions": {name: 0.0 for name in returns}, "initial_allocation": True}
            from .views_stat import momentum_views
            views = momentum_views(returns, state["decision_at"], list(config.equities))
        else:
            if not args.returns or not args.state:
                parser.error("propose requires --returns and --state")
            returns = read_returns(args.returns)
            state = json.loads(Path(args.state).read_text(encoding="utf-8"))
            views = ViewSet.from_dict(json.loads(Path(args.views).read_text(encoding="utf-8"))) if args.views else None
        output.mkdir(parents=True, exist_ok=False)
        freeze_config(config, output / "frozen_config.json")
        returns.to_csv(output / "input_returns.csv")
        save_json(output / "input_state.json", state)
        if views is not None:
            save_json(output / "input_views.json", asdict(views))
        if "outcomes" in state:
            state["outcomes"] = [CalibrationOutcome(**x) for x in state["outcomes"]]
        proposal = propose(returns=returns, config=config, view_set=views, **state)
        save_json(output / "proposal.json", {"data_kind": "SYNTHETIC" if args.command == "demo" else "USER_SUPPLIED", **proposal.to_dict()})
        versions = {name: importlib.metadata.version(name) for name in ["numpy", "pandas", "scipy", "scikit-learn", "arch", "cvxpy"]}
        save_json(output / "run_manifest.json", {"versions": versions,
                  "input_sha256": {p.name: sha256(p.read_bytes()).hexdigest() for p in output.glob("input_*")},
                  "code_sha256": {p.name: sha256(p.read_bytes()).hexdigest() for p in Path(__file__).parent.glob("*.py")}})
        print(f"Status: {proposal.status}; data_kind={'SYNTHETIC' if args.command == 'demo' else 'USER_SUPPLIED'}")
    print(f"Output: {output.resolve()}")


if __name__ == "__main__":
    main()
