"""Replay the research pipeline over past Fridays, then collect its flags and score its forecasts.

    python -m src.research.replay --start 2025-10-03 --end 2026-10-09 --root outputs/replay_<model>
    python -m src.research.replay --collect --root outputs/replay_<model>          # flags + scores only

- One folder per decision date, ``<root>/YYYY-MM-DD``. A date is written to ``<date>.partial``
  and renamed only when complete, so an interrupted run never leaves a half-written date;
  dates already done are skipped, so a long replay can be resumed.
- Each date uses only data public at that Friday's close: the pipeline cuts every input
  itself, and the look-ahead tests cover it.
- ``collect`` writes ``ai_flags.json`` (``{date: [flags]}``, the input for the hedge
  experiment) and ``forecast_scores.csv``. A date that isn't a clean test (a model cutoff
  on or after it) has no views; collecting it raises unless ``allow_unclean`` is set.
- Scores: each forecast's probability that the price rises, against whether the proxy ETF
  (USO for WTI, UNG for Henry Hub) actually rose over the same 21 sessions after the
  next-close fill. Brier score (lower is better; 0.25 is a coin flip) and hit rate.
"""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from stat_core.config import load_config
from stat_core.timing import utc, weekly_decisions
from stat_core.views_llm import matured_outcomes
from .agent_common import client_for, pinned
from .llm_clients import PROVIDERS
from .pipeline import SPECIALISTS, load_all_settings, load_eia_frames, run_pipeline, schemas, write_run

ROOT = Path(__file__).resolve().parents[2]
NEW_YORK = "America/New_York"
PROXIES = {"wti": "USO", "henry_hub": "UNG"}


def decision_dates(returns, start, end):
    days = returns.index.tz_convert(NEW_YORK).strftime("%Y-%m-%d")
    return weekly_decisions(returns.index[(days >= start) & (days <= end)])


def replay(returns, eia, decisions, clients, settings, config, root, smoke=False, progress=None):
    """Run the pipeline at each decision not yet done; returns the dates run this time."""
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    ran = []
    for stamp in decisions:
        day = stamp.tz_convert(NEW_YORK).strftime("%Y-%m-%d")
        final, partial = root / day, root / f"{day}.partial"
        if final.exists():
            continue
        if partial.exists():
            raise FileExistsError(f"{partial} is left from an interrupted run; inspect it, then delete it to rerun {day}")
        partial.mkdir()
        run = run_pipeline(returns, eia, stamp, clients, settings, config, smoke=smoke)
        write_run(partial, run, settings, stamp.isoformat())
        partial.rename(final)
        ran.append(day)
        if progress:
            progress(day, run)
    return ran


def collect_flags(root, allow_unclean=False):
    """{date: [AI regime flags]} from each date's views.json; a failed critic leaves []."""
    flags = {}
    for folder in sorted(p for p in Path(root).iterdir() if p.is_dir() and not p.name.endswith(".partial")):
        manifest = json.loads((folder / "run_manifest.json").read_text(encoding="utf-8"))
        views = folder / "views.json"
        if not manifest["clean_test"]:
            if not allow_unclean:
                raise ValueError(f"{folder.name} is not a clean test; its flags can't be evaluated")
            continue
        flags[folder.name] = json.loads(views.read_text(encoding="utf-8"))["regime_flags"] if views.exists() else []
    return flags


def forecast_records(root):
    """Every specialist and synthesizer forecast, as records matured_outcomes can score."""
    records = []
    for folder in sorted(p for p in Path(root).iterdir() if p.is_dir() and not p.name.endswith(".partial")):
        for name in SPECIALISTS:
            forecast = json.loads((folder / f"{name}_forecast.json").read_text(encoding="utf-8"))
            records.append({"agent_id": forecast["agent_id"], "commodity": forecast["commodity"],
                            "decision_at": forecast["decision_at"], "status": forecast["status"], "prob_up": forecast["prob_up"]})
        synthesis = json.loads((folder / "synthesizer_result.json").read_text(encoding="utf-8"))
        for commodity, reconciled in synthesis.get("commodities", {}).items():
            records.append({"agent_id": f"synthesis_{commodity}", "commodity": commodity,
                            "decision_at": synthesis["decision_at"], "status": synthesis["status"],
                            "prob_up": reconciled["prob_up"]})
    return records


def score(records, returns, as_of):
    """Brier score and hit rate per agent, over forecasts whose 21-session window has closed."""
    rows = []
    for agent in sorted({r["agent_id"] for r in records}):
        mine = [r for r in records if r["agent_id"] == agent]
        outcomes = matured_outcomes(mine, returns, as_of, proxy=PROXIES[mine[0]["commodity"]])
        if not outcomes:
            rows.append({"agent_id": agent, "matured": 0, "brier": None, "hit_rate": None, "share_up_realized": None})
            continue
        p = np.array([o.probability_up for o in outcomes])
        y = np.array([o.realized_up for o in outcomes], dtype=float)
        rows.append({"agent_id": agent, "matured": len(outcomes), "brier": float(np.mean((p - y) ** 2)),
                     "hit_rate": float(np.mean((p >= .5) == y)), "share_up_realized": float(y.mean())})
    return pd.DataFrame(rows)


def outcomes_provider(records, returns):
    """For the engine backtest's trust scores: matured outcomes known at each decision."""
    def outcomes_for(stamp):
        found = []
        for agent in {r["agent_id"] for r in records}:
            mine = [r for r in records if r["agent_id"] == agent]
            found += matured_outcomes(mine, returns, stamp, proxy=PROXIES[mine[0]["commodity"]])
        return found
    return outcomes_for


def main():
    parser = argparse.ArgumentParser(description="Replay the research pipeline over past Fridays")
    parser.add_argument("--root", required=True, help="Folder holding one subfolder per decision date")
    parser.add_argument("--start", help="First decision date, YYYY-MM-DD (New York)")
    parser.add_argument("--end", help="Last decision date, YYYY-MM-DD")
    parser.add_argument("--collect", action="store_true", help="Only collect flags and scores from finished dates")
    parser.add_argument("--returns", default=str(ROOT / "data/processed/hedging_engine/returns.csv"))
    parser.add_argument("--eia", default=str(ROOT / "data/processed/eia"))
    parser.add_argument("--smoke", action="store_true", help="One unpinned model for every agent; never writes views")
    parser.add_argument("--provider", choices=PROVIDERS)
    parser.add_argument("--model")
    args = parser.parse_args()
    from stat_core.data import read_returns
    returns = read_returns(args.returns)
    root = Path(args.root)
    if not args.collect:
        if not (args.start and args.end):
            parser.error("Give --start and --end, or --collect")
        settings = load_all_settings()
        unpinned = [name for name, agent in settings.items() if not pinned(agent)]
        if unpinned and not args.smoke:
            parser.error(f"Pin provider, model_id and model_training_cutoff for: {', '.join(unpinned)}, or use --smoke")
        if args.smoke and not (args.provider and args.model):
            parser.error("--smoke needs --provider and --model")
        try:
            from dotenv import load_dotenv
            load_dotenv(ROOT / ".env")
        except ImportError:
            pass
        clients = {name: client_for(settings[name], schema, args.provider if args.smoke else None,
                                    args.model if args.smoke else None) for name, schema in schemas().items()}
        decisions = decision_dates(returns, args.start, args.end)
        ran = replay(returns, load_eia_frames(args.eia), decisions, clients, settings, load_config(), root, smoke=args.smoke,
                     progress=lambda day, run: print(f"{day}: synthesis {run['synthesizer']['result']['status']}, "
                                                     f"views {run['view_set'] is not None}"))
        print(f"Ran {len(ran)} of {len(decisions)} decisions; the rest were already done.")
        if args.smoke:
            return
    flags = collect_flags(root)
    with (root / "ai_flags.json").open("w", encoding="utf-8") as target:  # regenerated from the dated folders
        json.dump(flags, target, indent=2)
    scores = score(forecast_records(root), returns, returns.index[-1])
    scores.to_csv(root / "forecast_scores.csv", index=False)
    print(scores.to_string(index=False))


if __name__ == "__main__":
    main()
