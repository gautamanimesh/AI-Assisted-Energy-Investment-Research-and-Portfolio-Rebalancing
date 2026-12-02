"""The research pipeline at one decision: specialists -> synthesizer -> critic -> engine views.

    python -m src.research.pipeline --decision-at 2026-11-13T21:00:00Z --output outputs/pipeline_<date>
    python -m src.research.pipeline --decision-at ... --smoke --provider anthropic --model <id> --output ...

- Specialists: crude oil (WTI) and natural gas (Henry Hub), run independently of each
  other on their own evidence packets. The synthesizer then reconciles and links them,
  and the critic passes, flags or drops each reconciled view.
- Every agent's provider, model and training cutoff must be pinned in its settings file
  (config/crude_specialist.yaml, gas_specialist.yaml, synthesizer.yaml, critic.yaml). The
  decision is a clean test only if it falls after the LATEST of those cutoffs; only then
  are views written.
- --smoke runs every agent on one unpinned model to test the plumbing; it never writes views.
- Every intermediate record is written to the output folder, which must be new.
"""
import argparse
from dataclasses import asdict
from pathlib import Path

import pandas as pd

from stat_core.config import load_config
from stat_core.views_llm import unified_view_set
from . import critic as critic_agent
from . import crude_specialist, gas_specialist
from . import synthesizer as synthesis_agent
from .agent_common import clean_test, client_for, pinned, settings_hash, write_json, write_jsonl
from .llm_clients import PROVIDERS
from .news_evidence import load_news

ROOT = Path(__file__).resolve().parents[2]
SPECIALISTS = {"crude_specialist": crude_specialist.SPECIALIST, "gas_specialist": gas_specialist.SPECIALIST}


def load_all_settings():
    settings = {name: specialist.load_settings() for name, specialist in SPECIALISTS.items()}
    settings.update(synthesizer=synthesis_agent.load_settings(), critic=critic_agent.load_settings())
    return settings


def load_eia_frames(directory):
    """Every processed EIA file any specialist reads."""
    directory = Path(directory)
    names = {name for specialist in SPECIALISTS.values() for name in specialist.periods}
    frames = {name: pd.read_csv(directory / f"{name}.csv") for name in sorted(names) if (directory / f"{name}.csv").exists()}
    frames["news"] = load_news()  # archived GDELT snapshots; each packet keeps only items public at its decision
    return frames


def schemas():
    return {**{name: specialist.schema for name, specialist in SPECIALISTS.items()},
            "synthesizer": synthesis_agent.SynthesisAnswer, "critic": critic_agent.CriticAnswer}


def run_pipeline(returns, eia, decision_at, clients, settings, config, smoke=False):
    """All stages at one decision. ``clients`` maps agent name -> a client with ``answer(prompt)``."""
    run = {"smoke": smoke}
    forecasts, packets = [], []
    for name, specialist in SPECIALISTS.items():
        packet, prompt, samples, forecast = specialist.run_agent(returns, eia, decision_at, clients[name], settings[name],
                                                                 smoke=smoke)
        run[name] = {"packet": packet, "prompt": prompt, "samples": samples, "forecast": forecast}
        forecasts.append(forecast)
        packets.append(packet)
    synthesis_input, synthesis_prompt, synthesis_samples, synthesis = synthesis_agent.run_synthesizer(
        forecasts, decision_at, clients["synthesizer"], settings["synthesizer"], smoke=smoke)
    critic_input, critic_prompt, critic_samples, critique = critic_agent.run_critic(
        synthesis, forecasts, packets, decision_at, clients["critic"], settings["critic"], smoke=smoke)
    run["synthesizer"] = {"input": synthesis_input, "prompt": synthesis_prompt, "samples": synthesis_samples,
                          "result": synthesis}
    run["critic"] = {"input": critic_input, "prompt": critic_prompt, "samples": critic_samples, "result": critique}
    run["clean_test"] = clean_test(list(settings.values()), decision_at, smoke)
    run["view_set"] = None
    if run["clean_test"]:
        models = {name: {"model_id": s["model_id"], "model_training_cutoff": s["model_training_cutoff"]}
                  for name, s in settings.items()}
        synth = settings["synthesizer"]
        run["view_set"] = unified_view_set(synthesis, critique, returns, config, commodities=synth["commodities"],
                                           models=models, window=synth["beta_window"],
                                           flag_threshold=synth["regime_flag_threshold"],
                                           flag_std_multiplier=settings["critic"]["flag_std_multiplier"],
                                           horizon_days=synth["horizon_days"],
                                           min_std_pct=synth["min_forecast_std_pct"])
    return run


def write_run(output, run, settings, decision_at):
    """Every record of one pipeline run, into an existing empty folder (files are never overwritten)."""
    output = Path(output)
    for name in SPECIALISTS:
        write_json(output / f"{name}_packet.json", run[name]["packet"])
        write_jsonl(output / f"{name}_samples.jsonl", run[name]["samples"])
        write_json(output / f"{name}_forecast.json", run[name]["forecast"])
    for name in ("synthesizer", "critic"):
        write_json(output / f"{name}_input.json", run[name]["input"])
        write_jsonl(output / f"{name}_samples.jsonl", run[name]["samples"])
        write_json(output / f"{name}_result.json", run[name]["result"])
    if run["view_set"] is not None:
        write_json(output / "views.json", asdict(run["view_set"]))  # input for: python -m stat_core propose --views
    prompts = {name: specialist.prompt_hash() for name, specialist in SPECIALISTS.items()}
    prompts.update(synthesizer=synthesis_agent.prompt_hash(), critic=critic_agent.prompt_hash())
    write_json(output / "run_manifest.json", {
        "decision_at": str(decision_at), "clean_test": run["clean_test"], "smoke": run["smoke"], "settings": settings,
        "settings_sha256": {name: settings_hash(s) for name, s in settings.items()}, "prompt_sha256": prompts})


def main():
    parser = argparse.ArgumentParser(description="Research pipeline: specialists -> synthesizer -> critic -> views")
    parser.add_argument("--decision-at", required=True, help="Timezone-aware decision time, e.g. 2026-11-13T21:00:00Z")
    parser.add_argument("--output", required=True, help="New output folder (never overwritten)")
    parser.add_argument("--returns", default=str(ROOT / "data/processed/hedging_engine/returns.csv"))
    parser.add_argument("--eia", default=str(ROOT / "data/processed/eia"))
    parser.add_argument("--smoke", action="store_true", help="One unpinned model for every agent; never writes views")
    parser.add_argument("--provider", choices=PROVIDERS, help="Provider for --smoke runs only")
    parser.add_argument("--model", help="Model for --smoke runs only")
    args = parser.parse_args()
    from stat_core.data import read_returns
    settings = load_all_settings()
    if args.smoke and not (args.provider and args.model):
        parser.error("--smoke needs --provider and --model")
    unpinned = [name for name, agent in settings.items() if not pinned(agent)]
    if unpinned and not args.smoke:
        parser.error(f"Pin provider, model_id and model_training_cutoff for: {', '.join(unpinned)} "
                     "(config/<agent>.yaml), or use --smoke to test the plumbing")
    try:
        from dotenv import load_dotenv
        load_dotenv(ROOT / ".env")
    except ImportError:
        pass
    clients = {name: client_for(settings[name], schema, args.provider if args.smoke else None,
                                args.model if args.smoke else None) for name, schema in schemas().items()}
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=False)
    run = run_pipeline(read_returns(args.returns), load_eia_frames(args.eia), args.decision_at, clients, settings,
                       load_config(), smoke=args.smoke)
    write_run(output, run, settings, args.decision_at)
    statuses = ", ".join(f"{name} {run[name]['forecast']['status']}" for name in SPECIALISTS)
    verdicts = {c: v["decision"] for c, v in run["critic"]["result"]["verdicts"].items()}
    print(f"{statuses}; synthesis {run['synthesizer']['result']['status']}; critic {run['critic']['result']['status']} "
          f"{verdicts}; clean_test={run['clean_test']}; views written: {run['view_set'] is not None}. "
          f"Output: {output.resolve()}")


if __name__ == "__main__":
    main()
