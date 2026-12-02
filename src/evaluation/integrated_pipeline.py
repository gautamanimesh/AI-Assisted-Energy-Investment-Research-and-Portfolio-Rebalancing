"""One entry point for the notebook and the dashboard, built on the project's own pipeline.

    news + EIA packets -> crude and gas specialists -> synthesizer -> critic      (src/research)
    -> formula views and regime flags (stat_core/views_llm.py)
    -> weekly hedge experiment with the frozen flag rule (stat_core/hedge_experiment.py)
    -> weekly full-engine backtest (stat_core/engine_backtest.py)
    -> forecast scores, and a live proposal behind the PM gate (src/governance/pm_gate.py)

The notebook and dashboard from the final_pipeline_generation branch read the files this
writes (manifest.json, coverage.csv, agents_<date>.json, ...). Everything quantitative comes
from the modules above, so this file only runs them in order and records the results.

Modes:
- ``model``: real LLM calls with one pinned provider, model and training cutoff for all four
  agents. A decision counts only if it is clean (after the cutoff plus the margin in each
  agent's settings), and only then do views and flags exist.
- ``fixture``: scripted stand-ins (src/research/scripted.py) so the flow can be shown with no
  API key. A scripted run is a smoke run: no views, no flags, no AI arm.
"""
from dataclasses import asdict, replace
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
import json
import shutil
import time

import numpy as np
import pandas as pd

from stat_core.config import config_hash, load_config
from stat_core.data import read_returns
from stat_core.engine import propose
from stat_core.engine_backtest import config_with_rules, run_engine_backtest, summarize_backtest, with_flags
from stat_core.flags import ai_rules, calibrate, load_spec, sleeve_inputs, spec_hash, statistical_flag_series
from stat_core.hedge_experiment import run_hedge_experiment
from stat_core.timing import utc, weekly_decisions
from stat_core.views_eia import eia_views
from src.governance.pm_gate import authorize
from src.research.agent_common import client_for
from src.research.news_evidence import load_news, news_items
from src.research.pipeline import load_all_settings, load_eia_frames, run_pipeline as run_agents, schemas
from src.research.replay import (NEW_YORK, collect_flags, decision_dates, forecast_records, outcomes_provider, replay,
                                 score)
from src.research.scripted import ScriptedCritic, ScriptedSpecialist, ScriptedSynthesizer

ROOT = Path(__file__).resolve().parents[2]
RETURNS = ROOT / "data/processed/hedging_engine/returns.csv"
EIA = ROOT / "data/processed/eia"
FROZEN_RULES = ROOT / "results/flag_rules_2026-11-30/flag_rules.json"
PROVISIONAL_TAU = 0.05 / 252   # the team has not chosen tau yet (PROJECT_LOG entry 35); recorded in every manifest
ROLES = {"crude_specialist": "oil specialist (WTI)", "gas_specialist": "gas specialist (Henry Hub)",
         "synthesizer": "synthesizer", "critic": "critic"}            # the dashboard's role names
SHORT = {"wti": "oil", "henry_hub": "gas"}                           # the dashboard's commodity keys


def write_json(path, value):
    Path(path).write_text(json.dumps(value, indent=2, default=str, allow_nan=False), encoding="utf-8")


def data_inputs(news=False):
    """Frozen returns and EIA files; with ``news``, also the archived news snapshots (key ``news``).

    News is off by default (PROJECT_LOG entry 50): there is no news history before 7 Nov 2026, so
    evaluation runs use EIA data and market statistics only, the same for every decision.
    """
    eia = load_eia_frames(EIA)
    if not news:
        eia.pop("news", None)
    return read_returns(RETURNS), eia


def read_news(live=False):
    """Archived snapshots only. Live collection belongs to src/research/gdelt_fetch.py and is never used historically."""
    if live:
        raise ValueError("Live news is not part of a historical run; collect a dated snapshot first")
    records = load_news(ROOT)
    return records, "archived GDELT snapshots", []


def news_asof(records, decision_at, commodity):
    """News items a packet would carry (commodity: 'oil'/'wti' or 'gas'/'henry_hub')."""
    return news_items(records, decision_at, {"oil": "wti", "gas": "henry_hub"}.get(commodity, commodity))


# ------------------------------------------------------------------ agents

def agent_settings(mode, provider=None, model=None, cutoff=None, samples=8, critic_samples=5):
    """The four agents' settings, with one pinned model for all of them in model mode.

    Fewer samples than the registered 8/8/5 are allowed for a quick look, and the manifest
    says so (``research_protocol`` false). Two is the minimum: a spread needs two answers.
    """
    if samples < 2 or critic_samples < 2:
        raise ValueError("Use at least 2 samples per agent and 2 critic samples (a spread needs two answers)")
    if mode == "model" and not (provider and model and cutoff):
        raise ValueError("Model mode needs a provider, an exact model ID and its documented training cutoff")
    settings = load_all_settings()
    for name, agent in settings.items():
        n = critic_samples if name == "critic" else samples
        agent = {**agent, "samples": n, "min_valid_samples": min(agent["min_valid_samples"], n)}
        if mode == "model":
            agent.update(provider=provider, model_id=model, model_training_cutoff=cutoff)
        settings[name] = agent
    return settings


class Paced:
    """Spaces calls to one shared clock, so a per-minute rate limit isn't hit. It doesn't retry."""

    _last = [0.0]

    def __init__(self, client, gap):
        self.client, self.gap = client, gap

    def __getattr__(self, name):  # provider, model_id, ...
        return getattr(self.client, name)

    def answer(self, prompt):
        wait = Paced._last[0] + self.gap - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        Paced._last[0] = time.monotonic()
        return self.client.answer(prompt)


def load_run(folder):
    """A finished decision's records (as write_run saved them), in the shape run_pipeline returns."""
    folder = Path(folder)
    read = lambda name: json.loads((folder / name).read_text(encoding="utf-8"))
    lines = lambda name: [json.loads(line) for line in (folder / name).read_text(encoding="utf-8").splitlines() if line.strip()]
    run = {"smoke": read("run_manifest.json")["smoke"], "clean_test": read("run_manifest.json")["clean_test"]}
    for name in ("crude_specialist", "gas_specialist"):
        run[name] = {"packet": read(f"{name}_packet.json"), "samples": lines(f"{name}_samples.jsonl"),
                     "forecast": read(f"{name}_forecast.json")}
    for name in ("synthesizer", "critic"):
        run[name] = {"input": read(f"{name}_input.json"), "samples": lines(f"{name}_samples.jsonl"),
                     "result": read(f"{name}_result.json")}
    run["view_set"] = None
    if (folder / "views.json").exists():
        from stat_core.interfaces import View, ViewSet
        saved = read("views.json")
        run["view_set"] = ViewSet(**{**saved, "views": [View(**view) for view in saved["views"]]})
    return run


def agent_clients(mode, settings):
    if mode == "fixture":
        return {"crude_specialist": ScriptedSpecialist(), "gas_specialist": ScriptedSpecialist(),
                "synthesizer": ScriptedSynthesizer(), "critic": ScriptedCritic()}
    if mode != "model":
        raise ValueError("mode must be 'model' or 'fixture'")
    return {name: client_for(settings[name], schema) for name, schema in schemas().items()}


def _display_answer(stage, answer):
    """An agent's answer in the shape the dashboard renders (display only; the records keep the original)."""
    if answer is None:
        return None
    if stage in ("crude_specialist", "gas_specialist"):
        return {"expected_pct": answer["expected_pct"], "prob_up": answer["prob_up"], "bull_case": answer["bull_case"],
                "bear_case": answer["bear_case"], "evidence_ids": [d["evidence_id"] for d in answer["drivers"]]}
    if stage == "synthesizer":
        calls = {SHORT[f["commodity"]]: f for f in answer["forecasts"]}
        return {**{c: {"expected_pct": f["expected_pct"], "prob_up": f["prob_up"], "bull_case": answer["reconciliation"],
                       "bear_case": ""} for c, f in calls.items()},
                "conflict": answer["conflict"], "mechanisms": [link["mechanism"] for link in answer["links"]]}
    verdicts = {SHORT[c["commodity"]]: c for c in answer["critiques"]}
    return {"oil": verdicts.get("oil", {}).get("verdict", "-"), "gas": verdicts.get("gas", {}).get("verdict", "-"),
            "reason": " | ".join(c["strongest_objection"] for c in answer["critiques"]),
            "oil_evidence_ids": verdicts.get("oil", {}).get("unsupported_evidence_ids", []),
            "gas_evidence_ids": verdicts.get("gas", {}).get("unsupported_evidence_ids", [])}


def _trace(run):
    trace = []
    for stage, role in ROLES.items():
        record = run[stage]
        result = record.get("forecast") or record.get("result") or {}
        rejected = {r["index"] for r in result.get("rejected", [])}
        samples = []
        for s in record["samples"]:
            ok = s["answer"] is not None and s["index"] not in rejected
            row = {"sample": s["index"], "accepted": ok}
            if ok:
                row["answer"] = _display_answer(stage, s["answer"])
            else:
                problems = next((r["problems"] for r in result.get("rejected", []) if r["index"] == s["index"]), [s["error"]])
                row["error"] = "; ".join(str(p) for p in problems)[:300]
            samples.append(row)
        trace.append({"role": role, "requested": len(samples), "valid": sum(x["accepted"] for x in samples),
                      "samples": samples, "prompt_sha256": result.get("prompt_sha256")})
    return trace


def _packet_for_display(packet):
    items = [{**item, "text": item.get("headline", ""), "source": "GDELT"} if item["id"].startswith("NEWS:") else item
             for item in packet["items"]]
    return {**packet, "items": items}


def summarize_run(run, mode, model, cutoff):
    """One decision's record for the dashboard and notebook."""
    synthesis, critique, views = run["synthesizer"]["result"], run["critic"]["result"], run["view_set"]
    forecasts = {}
    for commodity, reconciled in synthesis.get("commodities", {}).items():
        verdict = critique.get("verdicts", {}).get(commodity, {}).get("decision", "none")
        forecasts[SHORT[commodity]] = {"expected_pct": reconciled["mean_pct"], "std_pct": reconciled["combined_std_pct"],
                                       "prob_up": reconciled["prob_up"], "verdict": verdict,
                                       "evidence_ids": sorted(reconciled.get("evidence", {}))}
    if views is not None and views.views:
        status = "approved_evidence"
    elif mode == "fixture":
        status = "scripted_no_views"
    elif not run["clean_test"]:
        status = "not_clean_no_views"
    else:
        status = "no_view_passed"
    return {"decision_at": synthesis.get("decision_at"), "mode": mode, "model_id": model if mode == "model" else "SCRIPTED",
            "model_training_cutoff": cutoff, "clean_test": run["clean_test"], "status": status,
            "packets": {"oil": _packet_for_display(run["crude_specialist"]["packet"]),
                        "gas": _packet_for_display(run["gas_specialist"]["packet"])},
            "trace": _trace(run), "forecasts": forecasts, "flags": list(views.regime_flags) if views else [],
            "conflict": synthesis.get("conflict"), "view_set": asdict(views) if views else None}


# ------------------------------------------------------------------ evaluation pieces

def flag_rules(returns, config, spec, method):
    """The pre-registered rule when the method matches; otherwise a training-window refit, labelled as such."""
    if method == load_spec()["dynamic_method"]:  # the pre-registered method (gjr_dcc), not the run's override
        frozen = json.loads(FROZEN_RULES.read_text(encoding="utf-8"))
        return frozen["rules"], {"source": str(FROZEN_RULES.relative_to(ROOT)), "spec_sha256": frozen["spec_sha256"]}
    fitted = calibrate(returns, config, {**spec, "dynamic_method": method})
    return fitted["rules"], {"source": f"refit on 2011-2013 for {method}; NOT the pre-registered rule", "spec_sha256": None}


def _day(stamp):
    return stamp.tz_convert(NEW_YORK).strftime("%Y-%m-%d")


def _window(returns, decisions):
    """From the first decision's fill to the next, untested decision (its own fill falls outside)."""
    index = returns.index
    first = index[index.get_loc(decisions[0]) + 1]
    later = [d for d in weekly_decisions(index) if d > decisions[-1]]
    last = later[0] if later else index[-1]
    return _day(first), _day(last), last


def _engine_arms(returns, eia, config, rules, spec, decisions, start, end, ai_views, records):
    """Statistical EIA views + statistical flags, against AI views + AI flags (when every decision is clean)."""
    inputs = sleeve_inputs(returns, config, returns.index[-1])
    stat_flags = statistical_flag_series(inputs, list(decisions))
    arms = {"statistical_eia": (config_with_rules(config, rules),
                                lambda t: with_flags(eia_views(returns, eia, t, config), stat_flags.get(t, []), t))}
    if ai_views is not None:
        arms["ai_assisted"] = (config_with_rules(config, ai_rules(spec, rules)), lambda t: ai_views.get(t))
    metrics, daily, trace = [], {}, []
    outcomes_for = outcomes_provider(records, returns) if records else None
    for arm, (cfg, views_for) in arms.items():
        frame, log = run_engine_backtest(returns, cfg, start, end, views_for=views_for, outcomes_for=outcomes_for)
        daily[arm] = frame["book_return"]
        try:
            metrics.append({"method": arm, **summarize_backtest(frame, log)})
        except ValueError as error:
            metrics.append({"method": arm, "note": str(error)})
        trace += [{"arm": arm, "decision_at": row["decision"], **row} for row in log.to_dict("records")]
    return pd.DataFrame(metrics), pd.DataFrame(daily), trace


# ------------------------------------------------------------------ the run

def run_pipeline(*, mode="fixture", model=None, provider="gemini", cutoff=None, start="2026-09-04", end="2026-10-09",
                 method="gjr_dcc", samples=8, critic_samples=5, live_news=False, full_engine=True, output=None,
                 tau=PROVISIONAL_TAU, news=False, reuse_agents=None, rerun=(), pace_seconds=0.0, log=print, event=None):
    """Replay the Fridays from ``start`` to ``end`` and evaluate them. Never places a trade.

    ``reuse_agents``: the ``agents`` folder of an earlier run with the same settings. Its finished
    decisions are copied, except the dates in ``rerun`` (YYYY-MM-DD), which are run again; the
    evaluation then covers every decision. ``pace_seconds``: the least time between model calls.
    """
    returns, eia = data_inputs(news)
    if live_news:
        raise ValueError("A historical run uses archived news only")
    # ``method`` is the dynamic hedge of the sleeve-level hedge experiment (pre-registered: gjr_dcc).
    # The full engine keeps its configured hedge model: GJR-DCC over all 13 assets takes minutes per decision.
    config = replace(load_config(), tau=tau)
    spec = {**load_spec(), "dynamic_method": method}
    settings = agent_settings(mode, provider, model, cutoff, samples, critic_samples)
    clients = agent_clients(mode, settings)
    if pace_seconds:
        clients = {name: Paced(client, pace_seconds) for name, client in clients.items()}
    decisions = [t for t in decision_dates(returns, start, end) if returns.index.get_loc(t) + 1 < len(returns.index)]
    if len(decisions) < 2:
        raise ValueError("Choose at least two Friday decisions that have a following session")
    out = Path(output or ROOT / "outputs" / datetime.now(timezone.utc).strftime("integrated_%Y%m%d_%H%M%S_%f"))
    out.mkdir(parents=True, exist_ok=False)
    manifest = {"mode": mode, "provider": provider if mode == "model" else None, "model_id": model, "cutoff": cutoff,
                "start": start, "end": end, "news": news, "method": method, "engine_hedge_method": config.hedge_method, "samples": samples, "critic_samples": critic_samples,
                "research_protocol": samples == 8 and critic_samples == 5, "tau": tau,
                "tau_decision": "provisional 0.05/252 (daily units); the team has not chosen tau (entry 35)",
                "config_sha256": config_hash(config), "experiment_spec_sha256": spec_hash(spec),
                "returns_sha256": sha256(RETURNS.read_bytes()).hexdigest(),
                "evaluation_status": "scripted plumbing check, not AI evidence" if mode == "fixture"
                else "real-model replay; counts only on clean decisions",
                "execution": "Friday close decision, next-close fill, returns from the following session",
                "run_started_at": datetime.now(timezone.utc).isoformat()}
    write_json(out / "manifest.json", manifest)
    write_json(out / "news_manifest.json", {"used": news, "source": "archived GDELT snapshots" if news else "none",
                                            "records": len(eia.get("news", []))})

    rules, rule_source = flag_rules(returns, config, spec, method)
    write_json(out / "flag_calibration.json", {"k": rules, "ai_k": ai_rules(spec, rules), **rule_source})
    log(f"Flag rule: {rules} ({rule_source['source']})")

    runs, view_sets = {}, {}

    def progress(day, run):
        record = summarize_run(run, mode, model, cutoff)
        stamp = pd.Timestamp(record["decision_at"])
        runs[stamp], view_sets[stamp] = record, run["view_set"]
        write_json(out / f"agents_{day}.json", record)
        log(f"{day} | {record['status']} | flags {record['flags']} | clean {record['clean_test']}")

    if reuse_agents:
        for folder in sorted(Path(reuse_agents).iterdir()):
            if folder.is_dir() and not folder.name.endswith(".partial") and folder.name not in set(rerun):
                shutil.copytree(folder, out / "agents" / folder.name)
                progress(folder.name, load_run(folder))
        log(f"Reused {len(runs)} decisions from {reuse_agents}; running {', '.join(rerun) or 'none'} again")
        manifest["reused_from"], manifest["rerun"] = str(reuse_agents), list(rerun)
        (out / "manifest.json").unlink()
        write_json(out / "manifest.json", manifest)
    log(f"Running the agents on {len(decisions) - len(runs)} Fridays ({mode})...")
    tick = time.monotonic()
    replay(returns, eia, decisions, clients, settings, config, out / "agents", smoke=(mode == "fixture"), progress=progress)
    log(f"Agents finished in {time.monotonic() - tick:.0f} s")

    clean = [r for r in runs.values() if r["clean_test"]]
    ai_usable = mode == "model" and len(clean) == len(decisions)
    ai_flags = collect_flags(out / "agents") if ai_usable else None
    first, last_day, last = _window(returns, decisions)
    log("Hedge experiment: none, static, dynamic, dynamic + statistical flags" + (", dynamic + AI flags" if ai_usable else ""))
    experiment = run_hedge_experiment(returns, config, spec, rules, [first, last_day], ai_flags=ai_flags, min_sessions=5)
    results = experiment["results"].rename(columns={"arm": "method"}).replace({"method": {"none": "unhedged"}})
    results.to_csv(out / "hedge_metrics.csv", index=False)
    daily = pd.DataFrame({arm: frame.net_hedged for arm, frame in experiment["simulated"].items()}).rename(
        columns={"none": "unhedged"})
    daily.to_csv(out / "daily_returns.csv")
    actives = {("unhedged" if arm == "none" else arm): frame for arm, frame in experiment["active"].items()}
    pd.concat(actives, axis=1).to_csv(out / "hedge_ratios.csv")

    coverage, stat = [], dict(zip(experiment["flags"]["decision"], experiment["flags"]["statistical_flags"]))
    for t in decisions:
        r = runs[t]
        coverage.append({"decision_at": t, "fill_at": returns.index[returns.index.get_loc(t) + 1],
                         "agent_usable": ai_usable, "status": r["status"],
                         "news_items": sum(i["id"].startswith("NEWS:") for p in r["packets"].values() for i in p["items"]),
                         "statistical_flags": stat.get(t.isoformat(), "").replace(";", ","),
                         "agent_flags": ",".join(r["flags"]) if ai_usable else "NOT AVAILABLE"})
    coverage = pd.DataFrame(coverage)
    coverage.to_csv(out / "coverage.csv", index=False)

    records = forecast_records(out / "agents")
    scores = score(records, returns, last)
    scores.to_csv(out / "forecast_scores.csv", index=False)

    portfolio_metrics = None
    if full_engine:
        log("Full-engine backtest: EIA views + statistical flags" + (" vs AI views + AI flags" if ai_usable else ""))
        ai_views = view_sets if ai_usable else None
        portfolio_metrics, portfolio_daily, trace = _engine_arms(returns.loc[:last], eia, config, rules, spec, decisions,
                                                                 _day(decisions[0]), last_day, ai_views,
                                                                 records if ai_usable else None)
        portfolio_metrics.to_csv(out / "portfolio_metrics.csv", index=False)
        portfolio_daily.to_csv(out / "portfolio_daily.csv")
        write_json(out / "portfolio_trace.json", trace)
    log(f"Artifacts: {out}")
    return {"output": out, "metrics": results, "daily": daily, "coverage": coverage, "actives": actives, "runs": runs,
            "k": rules, "forecast_scores": scores, "portfolio_metrics": portfolio_metrics, "config": config,
            "source": "archived GDELT snapshots"}


def latest_proposal(*, mode="fixture", provider="gemini", model=None, cutoff=None, samples=8, critic_samples=5,
                    live_news=False, refresh_market=False, reviewer="", pm_decision="pending", method="gjr_dcc", k=None,
                    tau=PROVISIONAL_TAU, news=False, output=None):
    """A proposal at the latest close: agents -> views (or EIA views when no clean AI view exists) -> engine -> PM gate."""
    returns, eia = data_inputs(news)
    stamp = returns.index[-1]
    if live_news:
        raise ValueError("Collect a dated news snapshot first; proposals read archived news only")
    if refresh_market:
        import yfinance as yf
        now = pd.Timestamp.now(tz="UTC")
        names = list(returns.columns)
        prices = yf.download(names, start=(now - pd.Timedelta(days=550)).date().isoformat(), auto_adjust=True,
                             progress=False)["Close"][names].dropna()
        index = pd.DatetimeIndex(prices.index).tz_localize(None).normalize().tz_localize(NEW_YORK) + pd.Timedelta(hours=16)
        prices.index = index.tz_convert("UTC")
        prices = prices.loc[prices.index <= now - pd.Timedelta(minutes=15)]
        fresh = prices.pct_change(fill_method=None).dropna()
        returns = pd.concat([returns.loc[returns.index < fresh.index[0]], fresh]).sort_index()
        stamp = returns.index[-1]
        if now - stamp > pd.Timedelta(days=4):
            raise ValueError("Live market prices are stale; proposal blocked")
    spec = {**load_spec(), "dynamic_method": method}
    rules = k if k is not None else flag_rules(returns, load_config(), spec, method)[0]
    settings = agent_settings(mode, provider, model, cutoff, samples, critic_samples)
    run = run_agents(returns, eia, stamp, agent_clients(mode, settings), settings,
                     replace(load_config(), tau=tau), smoke=(mode == "fixture"))
    record = summarize_run(run, mode, model, cutoff)
    views = run["view_set"]
    source = "approved AI views"
    if views is None or not views.views:
        views, source = eia_views(returns, eia, stamp, load_config()), "EIA statistical views (no clean AI view)"
    config = config_with_rules(replace(load_config(), tau=tau), {**rules, **ai_rules(spec, rules)})
    positions = {name: 0.0 for name in list(config.equities) + list(config.hedges)}
    proposal = propose(returns, stamp, positions, config, view_set=views, initial_allocation=True)
    gate = authorize(proposal, decision=pm_decision, reviewer=reviewer,
                     fixture=(mode == "fixture" or not record["clean_test"] or record["status"] != "approved_evidence"))
    out = Path(output or ROOT / "outputs" / datetime.now(timezone.utc).strftime("proposal_%Y%m%d_%H%M%S_%f"))
    out.mkdir(parents=True, exist_ok=False)
    for name, value in [("agents", record), ("views", asdict(views)), ("proposal", proposal.to_dict()), ("pm_gate", gate),
                        ("manifest", {"decision_at": utc(stamp).isoformat(), "market_through": returns.index[-1].isoformat(),
                                      "view_source": source, "refresh_market": refresh_market, "method": method,
                                      "tau": tau, "eia_source": "frozen snapshot, not refreshed"})]:
        write_json(out / f"{name}.json", value)
    return {"output": out, "agent": record, "views": views, "proposal": proposal, "gate": gate, "source": source}
