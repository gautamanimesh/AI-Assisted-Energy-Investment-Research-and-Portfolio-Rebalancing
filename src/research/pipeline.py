"""The research pipeline at one decision: specialists -> synthesizer -> critic -> engine views.

    python -m src.research.pipeline --decision-at 2026-11-13T21:00:00Z --output outputs/pipeline_<date>
    python -m src.research.pipeline --decision-at ... --smoke --provider anthropic --model <id> --output ...

- Every agent's provider, model and training cutoff must be pinned in its settings file
  (config/crude_specialist.yaml, synthesizer.yaml, critic.yaml). The decision is a clean
  test only if it falls after the LATEST of those cutoffs; only then are views written.
- --smoke runs every agent on one unpinned model to test the plumbing; it never writes views.
- Every intermediate record is written to the output folder, which must be new.

Specialists run so far: crude oil. The gas specialist is not built yet, so Henry Hub is
out of scope and the synthesizer reconciles one commodity.
"""
import argparse
from dataclasses import asdict
from pathlib import Path

from stat_core.config import load_config
from stat_core.views_llm import unified_view_set
from . import critic as critic_agent
from . import crude_specialist
from . import synthesizer as synthesis_agent
from .agent_common import clean_test, client_for, pinned, settings_hash, write_json, write_jsonl
from .llm_clients import PROVIDERS

ROOT = Path(__file__).resolve().parents[2]


def load_all_settings(crude=None, synthesizer=None, critic=None):
    return {"crude_specialist": crude_specialist.load_settings(crude),
            "synthesizer": synthesis_agent.load_settings(synthesizer), "critic": critic_agent.load_settings(critic)}


def run_pipeline(returns, eia, decision_at, clients, settings, config, smoke=False):
    """All stages at one decision. ``clients`` maps agent name -> a client with ``answer(prompt)``."""
    crude = settings["crude_specialist"]
    packet, crude_prompt, crude_samples, forecast = crude_specialist.run_agent(
        returns, eia, decision_at, clients["crude_specialist"], crude, smoke=smoke)
    forecasts, packets = [forecast], [packet]
    synthesis_input, synthesis_prompt, synthesis_samples, synthesis = synthesis_agent.run_synthesizer(
        forecasts, decision_at, clients["synthesizer"], settings["synthesizer"], smoke=smoke)
    critic_input, critic_prompt, critic_samples, critique = critic_agent.run_critic(
        synthesis, forecasts, packets, decision_at, clients["critic"], settings["critic"], smoke=smoke)
    clean = clean_test(list(settings.values()), decision_at, smoke)
    view_set = None
    if clean:
        models = {name: {"model_id": s["model_id"], "model_training_cutoff": s["model_training_cutoff"]}
                  for name, s in settings.items()}
        synth = settings["synthesizer"]
        view_set = unified_view_set(synthesis, critique, returns, config, commodities=synth["commodities"], models=models,
                                    window=synth["beta_window"], flag_threshold=synth["regime_flag_threshold"],
                                    flag_std_multiplier=settings["critic"]["flag_std_multiplier"],
                                    horizon_days=synth["horizon_days"])
    return {"clean_test": clean, "smoke": smoke,
            "crude_specialist": {"packet": packet, "prompt": crude_prompt, "samples": crude_samples, "forecast": forecast},
            "synthesizer": {"input": synthesis_input, "prompt": synthesis_prompt, "samples": synthesis_samples,
                            "result": synthesis},
            "critic": {"input": critic_input, "prompt": critic_prompt, "samples": critic_samples, "result": critique},
            "view_set": view_set}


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
    schemas = {"crude_specialist": crude_specialist.CrudeAnswer, "synthesizer": synthesis_agent.SynthesisAnswer,
               "critic": critic_agent.CriticAnswer}
    clients = {name: client_for(settings[name], schemas[name], args.provider if args.smoke else None,
                                args.model if args.smoke else None) for name in schemas}
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=False)
    run = run_pipeline(read_returns(args.returns), crude_specialist.load_frames(args.eia), args.decision_at, clients,
                       settings, load_config(), smoke=args.smoke)
    stage = run["crude_specialist"]
    write_json(output / "crude_packet.json", stage["packet"])
    write_jsonl(output / "crude_samples.jsonl", stage["samples"])
    write_json(output / "crude_forecast.json", stage["forecast"])
    for name in ("synthesizer", "critic"):
        write_json(output / f"{name}_input.json", run[name]["input"])
        write_jsonl(output / f"{name}_samples.jsonl", run[name]["samples"])
        write_json(output / f"{name}_result.json", run[name]["result"])
    if run["view_set"] is not None:
        write_json(output / "views.json", asdict(run["view_set"]))  # input for: python -m stat_core propose --views
    write_json(output / "run_manifest.json", {
        "decision_at": args.decision_at, "clean_test": run["clean_test"], "smoke": args.smoke,
        "settings": settings, "settings_sha256": {name: settings_hash(s) for name, s in settings.items()},
        "prompt_sha256": {"crude_specialist": crude_specialist.prompt_hash(), "synthesizer": synthesis_agent.prompt_hash(),
                          "critic": critic_agent.prompt_hash()}})
    verdicts = {c: v["decision"] for c, v in run["critic"]["result"]["verdicts"].items()}
    print(f"crude {stage['forecast']['status']}, synthesis {run['synthesizer']['result']['status']}, "
          f"critic {run['critic']['result']['status']} {verdicts}; clean_test={run['clean_test']}; "
          f"views written: {run['view_set'] is not None}. Output: {output.resolve()}")


if __name__ == "__main__":
    main()
