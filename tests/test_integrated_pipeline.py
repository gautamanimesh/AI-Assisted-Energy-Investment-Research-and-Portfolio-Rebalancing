"""The integrated pipeline (notebook and dashboard entry point), archived news in packets, and the PM gate."""
import collections
import copy
import json
from dataclasses import replace

import pandas as pd
import pytest

import src.evaluation.integrated_pipeline as integrated
from src.evaluation.integrated_pipeline import data_inputs, run_pipeline
from src.governance.pm_gate import authorize
from src.research import crude_specialist
from src.research.news_evidence import load_news, news_items
from src.research.scripted import ScriptedCritic, ScriptedSpecialist, ScriptedSynthesizer
from stat_core.config import load_config
from stat_core.engine import propose

LAST = pd.Timestamp("2026-11-13T21:00:00Z")


def future_record(records):
    record = copy.deepcopy(records[0])
    record.update(title="Oil supply shock and crude oil shortage", url="https://example.org/new-oil",
                  seendate="20261114200000Z", retrieved_at_utc="2026-11-14T20:30:00Z")
    return record


def test_news_after_the_decision_never_enters_a_packet():
    records = load_news()
    items = news_items(records, LAST, "wti")
    assert items and all(pd.Timestamp(i["available_at"]) <= LAST for i in items)
    assert news_items(records + [future_record(records)], LAST, "wti") == items  # filtered before clustering
    returns, eia = data_inputs(news=True)
    settings = crude_specialist.load_settings()
    packet = crude_specialist.build_packet(returns, eia, LAST, settings)
    later = crude_specialist.build_packet(returns, {**eia, "news": eia["news"] + [future_record(records)]}, LAST, settings)
    assert packet == later and any(i["id"].startswith("NEWS:") for i in packet["items"])
    early = crude_specialist.build_packet(returns, eia, pd.Timestamp("2026-10-02T20:00:00Z"), settings)
    assert not any(i["id"].startswith("NEWS:") for i in early["items"])  # the archive starts on 7 Nov
    assert any("news headlines (none archived" in note for note in early["not_in_packet"])
    _, without = data_inputs()  # the default: no news, so every packet says so
    plain = crude_specialist.build_packet(returns, without, LAST, settings)
    assert not any(i["id"].startswith("NEWS:") for i in plain["items"])
    assert "news headlines (not used in this run)" in plain["not_in_packet"]


def test_pm_gate_needs_a_human_and_never_orders_for_a_scripted_run():
    returns, _ = data_inputs()
    config = replace(load_config(), hedge_method="rolling_ols_252")
    proposal = propose(returns, LAST, {n: 0.0 for n in list(config.equities) + list(config.hedges)}, config,
                       initial_allocation=True)
    assert proposal.status == "ready_for_risk_and_pm_review"
    assert authorize(proposal)["status"] == "pending_pm"
    with pytest.raises(ValueError):
        authorize(proposal, decision="approve")  # no reviewer named
    assert authorize(proposal, decision="approve", reviewer="test", fixture=True)["orders"] == []
    assert authorize(proposal, decision="reject", reviewer="test")["orders"] == []
    approved = authorize(proposal, decision="approve", reviewer="test")
    assert approved["status"] == "approved_simulation_only" and approved["orders"] and approved["simulated_only"]


def test_scripted_run_writes_the_dashboard_files_and_never_makes_ai_views(tmp_path):
    out = tmp_path / "fixture"
    run = run_pipeline(mode="fixture", start="2026-09-04", end="2026-10-09", method="rolling_ols_252", samples=3,
                       critic_samples=3, output=out, log=lambda message: None)
    for name in ["manifest.json", "coverage.csv", "flag_calibration.json", "daily_returns.csv", "hedge_ratios.csv",
                 "hedge_metrics.csv", "forecast_scores.csv", "portfolio_metrics.csv", "portfolio_trace.json"]:
        assert (out / name).exists(), name
    assert set(run["metrics"]["method"]) == {"unhedged", "static_ols", "dynamic", "dynamic_stat_flags"}  # no AI arm
    assert all(r["status"] == "scripted_no_views" and r["view_set"] is None and not r["flags"] for r in run["runs"].values())
    assert json.loads((out / "manifest.json").read_text())["research_protocol"] is False
    assert list(run["portfolio_metrics"]["method"]) == ["statistical_eia"]
    import dashboard
    events = []
    dashboard.replay(out, lambda kind, payload: events.append(kind))
    counts = collections.Counter(events)
    assert counts["decision_end"] == len(run["runs"]) == 6 and counts["complete"] == 1


def test_clean_model_run_adds_the_ai_arms(tmp_path, monkeypatch):
    """A pinned model whose cutoff is well before the decisions: views, flags and both AI arms exist."""
    def scripted(mode, settings):
        return {"crude_specialist": ScriptedSpecialist(), "gas_specialist": ScriptedSpecialist(),
                "synthesizer": ScriptedSynthesizer(), "critic": ScriptedCritic()}
    monkeypatch.setattr(integrated, "agent_clients", scripted)
    run = run_pipeline(mode="model", provider="gemini", model="test-model", cutoff="2025-01-31T23:59:59Z",
                       start="2026-09-04", end="2026-10-09", method="rolling_ols_252", samples=3, critic_samples=3,
                       output=tmp_path / "model", log=lambda message: None)
    assert all(r["clean_test"] and r["status"] == "approved_evidence" for r in run["runs"].values())
    assert "dynamic_ai_flags" in set(run["metrics"]["method"])
    assert list(run["portfolio_metrics"]["method"]) == ["statistical_eia", "ai_assisted"]
    assert (run["coverage"]["agent_flags"] != "NOT AVAILABLE").all()


def test_a_model_inside_the_margin_gives_no_ai_arm(tmp_path, monkeypatch):
    """Cutoff 10 days before the first decision: inside the 30-day margin, so nothing counts."""
    monkeypatch.setattr(integrated, "agent_clients", lambda mode, settings: {
        "crude_specialist": ScriptedSpecialist(), "gas_specialist": ScriptedSpecialist(),
        "synthesizer": ScriptedSynthesizer(), "critic": ScriptedCritic()})
    run = run_pipeline(mode="model", provider="gemini", model="test-model", cutoff="2026-08-25T00:00:00Z",
                       start="2026-09-04", end="2026-09-18", method="rolling_ols_252", samples=3, critic_samples=3,
                       full_engine=False, output=tmp_path / "early", log=lambda message: None)
    assert not any(r["clean_test"] for r in run["runs"].values())
    assert "dynamic_ai_flags" not in set(run["metrics"]["method"])
    with pytest.raises(ValueError):
        run_pipeline(mode="model", provider="gemini", model="test-model", start="2026-09-04", end="2026-09-18",
                     output=tmp_path / "unpinned", log=lambda message: None)  # no cutoff: refused


def test_a_gjr_dcc_schedule_started_near_a_window_equals_the_full_schedule():
    """Monthly refits from scratch make the shortcut exact (it is what keeps GJR-DCC runs to minutes)."""
    from stat_core.demo import synthetic_returns
    from stat_core.flags import sleeve_inputs
    from stat_core.hedges import hedge_schedule
    config = load_config()
    returns = synthetic_returns(periods=420, config=config)
    inputs = sleeve_inputs(returns, config, returns.index[-1])
    start = inputs.index[330]
    full = hedge_schedule(inputs, inputs.index[-1], config, "gjr_dcc")
    short = hedge_schedule(inputs, inputs.index[-1], config, "gjr_dcc", start=start)
    assert len(short) < len(full)
    pd.testing.assert_frame_equal(short, full.loc[short.index], check_exact=False, rtol=1e-10, atol=1e-12)


def test_a_rerun_reuses_finished_decisions_and_reproduces_the_evaluation(tmp_path):
    """Reusing an earlier run's decisions (and rerunning one) gives the same evaluation as a fresh run."""
    first = run_pipeline(mode="fixture", start="2026-09-04", end="2026-10-09", method="rolling_ols_252", samples=3,
                         critic_samples=3, output=tmp_path / "first", log=lambda message: None)
    again = run_pipeline(mode="fixture", start="2026-09-04", end="2026-10-09", method="rolling_ols_252", samples=3,
                         critic_samples=3, output=tmp_path / "again", reuse_agents=tmp_path / "first" / "agents",
                         rerun=["2026-09-11"], pace_seconds=0.01, log=lambda message: None)
    assert sorted(again["runs"]) == sorted(first["runs"]) and len(again["runs"]) == 6
    pd.testing.assert_frame_equal(again["metrics"], first["metrics"])
    assert json.loads((tmp_path / "again" / "manifest.json").read_text())["rerun"] == ["2026-09-11"]
