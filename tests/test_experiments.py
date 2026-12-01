import json
from dataclasses import replace
import numpy as np
import pandas as pd
import pytest
from fakes import FakeCritic, FakeCrude, FakeSynthesizer, prices_daily
from stat_core.config import load_config
from stat_core.demo import synthetic_eia, synthetic_returns
from stat_core.engine import propose
from stat_core.engine_backtest import config_with_rules, run_engine_backtest, summarize_backtest, with_flags
from stat_core.flags import apply_rules, calibrate, load_spec, sleeve_inputs, spec_hash
from stat_core.hedge_experiment import run_hedge_experiment
from stat_core.hedges import hedge_schedule
from stat_core.timing import weekly_decisions
from stat_core.views_eia import basket_targets
from stat_core.views_stat import momentum_views
from src.research.pipeline import load_all_settings
from src.research.replay import collect_flags, decision_dates, forecast_records, replay, score

PINS = {"crude_specialist": "2024-01-31T23:59:59Z", "gas_specialist": "2024-01-31T23:59:59Z",
        "synthesizer": "2024-03-31T23:59:59Z", "critic": "2024-02-29T23:59:59Z"}


@pytest.fixture(scope="module")
def config():
    return replace(load_config(), bootstrap_reps=200)


@pytest.fixture(scope="module")
def returns(config):
    return synthetic_returns(periods=900, config=config)


@pytest.fixture(scope="module")
def spec():
    # The real spec, with windows moved into the synthetic data's dates and a fast dynamic method.
    return {**load_spec(), "training_window": ["2023-06-01", "2024-12-31"], "min_training_decisions": 20,
            "dynamic_method": "rolling_ols_126"}


def future_altered(returns, after):
    altered = returns.copy()
    altered.loc[altered.index > after] = np.random.default_rng(3).normal(0, .1, size=altered.loc[altered.index > after].shape)
    return altered


def test_rules_scale_the_hedge_inside_the_band_and_zero_rules_change_nothing(returns, config):
    inputs = sleeve_inputs(returns, config, returns.index[-1])
    schedule = hedge_schedule(inputs, returns.index[400], config, "rolling_ols_126")
    decision = inputs.index[inputs.index.get_loc(schedule.index[-1]) - 1]
    flags = {decision: ["high_vol", "oil_correlation_drop"]}
    same = apply_rules(schedule, inputs.index, flags, {"high_vol": 0.0, "oil_correlation_drop": 0.0}, config.hedge_band)
    pd.testing.assert_frame_equal(same, schedule)
    wide = apply_rules(schedule, inputs.index, flags, {"high_vol": .25, "oil_correlation_drop": .25}, config.hedge_band)
    ratio = (wide.iloc[-1] / schedule.iloc[-1]).to_numpy()
    assert np.allclose(ratio, 1.25)  # 1 + 0.5 is clipped to the 25% band
    assert np.allclose(wide.iloc[:-1], schedule.iloc[:-1])  # other weeks had no flags


def test_calibration_reads_only_the_training_window(returns, config, spec):
    first = calibrate(returns, config, spec)
    second = calibrate(future_altered(returns, pd.Timestamp("2024-12-31 23:59", tz="UTC")), config, spec)
    assert first["rules"] == second["rules"] and first["he_with_rules"] == second["he_with_rules"]
    assert len(first["table"]) == len(spec["flag_grid"]) ** 2 and first["n_decisions"] >= 20
    assert first["he_with_rules"] >= first["he_without_flags"]
    assert set(first["rules"].values()) <= set(spec["flag_grid"])


def test_hedge_experiment_arms_and_ai_flag_coverage(returns, config, spec, tmp_path):
    window = ["2025-07-01", "2026-05-29"]
    rules = {"high_vol": .25, "oil_correlation_drop": 0.0}
    none = run_hedge_experiment(returns, config, spec, rules, window)
    days = [pd.Timestamp(d).tz_convert("America/New_York").strftime("%Y-%m-%d") for d in none["flags"]["decision"]]
    with pytest.raises(ValueError):  # an unfinished replay must not pass as "no flags"
        run_hedge_experiment(returns, config, spec, rules, window, ai_flags={days[0]: []})
    silent = run_hedge_experiment(returns, config, spec, rules, window, ai_flags={d: [] for d in days})
    results = silent["results"].set_index("arm")
    assert list(results.index) == ["none", "static_ols", "dynamic", "dynamic_stat_flags", "dynamic_ai_flags"]
    assert results.loc["dynamic_ai_flags", "he"] == pytest.approx(results.loc["dynamic", "he"])  # no AI flags raised
    loud = run_hedge_experiment(returns, config, spec, rules, window, ai_flags={d: ["llm_vol_spike"] for d in days},
                                output=tmp_path / "exp")
    assert loud["results"].set_index("arm").loc["dynamic_ai_flags", "he"] != results.loc["dynamic", "he"]
    saved = json.loads((tmp_path / "exp" / "experiment.json").read_text())
    assert saved["ai_rules"] == {"llm_vol_spike": .25, "llm_oil_equity_decoupling": 0.0}
    assert saved["spec_sha256"] == spec_hash(spec)


def test_hedge_experiment_ignores_data_after_the_window(returns, config, spec):
    window = ["2025-07-01", "2026-03-31"]
    rules = {"high_vol": .125, "oil_correlation_drop": -.125}
    first = run_hedge_experiment(returns, config, spec, rules, window)["results"]
    second = run_hedge_experiment(future_altered(returns, pd.Timestamp("2026-04-01", tz="UTC")), config, spec, rules,
                                  window)["results"]
    pd.testing.assert_frame_equal(first, second)


def test_engine_backtest_trades_next_close_and_ignores_the_future(returns, config):
    start, end, cut = "2025-09-01", "2025-12-31", pd.Timestamp("2025-11-01", tz="UTC")
    views = lambda stamp: momentum_views(returns, stamp, list(config.equities))
    daily, decisions = run_engine_backtest(returns, config, start, end, views_for=views)
    first_decision = pd.Timestamp(decisions["decision"].iloc[0])
    assert not daily.loc[:first_decision, "invested"].any()       # nothing invested until the first fill
    assert daily["invested"].sum() > 0 and (decisions["status"] == "ready_for_risk_and_pm_review").any()
    altered = future_altered(returns, cut)
    views2 = lambda stamp: momentum_views(altered, stamp, list(config.equities))
    daily2, decisions2 = run_engine_backtest(altered, config, start, end, views_for=views2)
    pd.testing.assert_frame_equal(daily.loc[:cut], daily2.loc[:cut])
    early = decisions["decision"].map(pd.Timestamp) <= cut
    pd.testing.assert_frame_equal(decisions[early], decisions2[early])
    summary = summarize_backtest(daily, decisions)
    assert summary["decisions"] == len(decisions) and summary["days"] == daily["invested"].sum()


def test_flag_rules_reach_the_engine_through_the_view_set(returns, config):
    stamp = weekly_decisions(returns.index)[-1]
    ruled = config_with_rules(config, {"high_vol": .25, "oil_correlation_drop": 0.0})
    plain = propose(returns, stamp, {n: 0.0 for n in returns}, ruled, initial_allocation=True)
    flagged = propose(returns, stamp, {n: 0.0 for n in returns}, ruled, view_set=with_flags(None, ["high_vol"], stamp),
                      initial_allocation=True)
    assert ruled.flag_adjustments == {"high_vol": {"USO": .25, "UNG": .25}}
    assert flagged.diagnostics["flag_adjustments"] == {"USO": .25, "UNG": .25}
    assert plain.diagnostics["flag_adjustments"] == {"USO": 0.0, "UNG": 0.0}


def pinned_settings():
    settings = load_all_settings()
    for name, cutoff in PINS.items():
        settings[name] = {**settings[name], "provider": "gemini", "model_id": f"{name}-001", "model_training_cutoff": cutoff}
    return settings


def test_replay_resumes_collects_flags_and_scores(returns, config, tmp_path):
    eia = {**synthetic_eia(), "prices_daily": prices_daily()}
    decisions = decision_dates(returns, "2025-09-01", "2025-09-30")
    clients = {"crude_specialist": FakeCrude(), "gas_specialist": FakeCrude(), "synthesizer": FakeSynthesizer(),
               "critic": FakeCritic()}
    root = tmp_path / "replay"
    ran = replay(returns, eia, decisions, clients, pinned_settings(), config, root)
    assert len(ran) == len(decisions) >= 4
    assert replay(returns, eia, decisions, clients, pinned_settings(), config, root) == []  # resumes: nothing left
    (root / "2099-01-01.partial").mkdir()
    flags = collect_flags(root)
    assert sorted(flags) == ran and all(isinstance(f, list) for f in flags.values())
    records = forecast_records(root)
    assert {r["agent_id"] for r in records} == {"crude_specialist", "gas_specialist", "synthesis_wti", "synthesis_henry_hub"}
    scores = score(records, returns, returns.index[-1]).set_index("agent_id")
    crude = [r for r in records if r["agent_id"] == "crude_specialist" and r["status"] == "ok"]
    stamps = pd.DatetimeIndex([pd.Timestamp(r["decision_at"]) for r in crude])
    up = basket_targets(returns, {"USO": 1.0}, stamps, 21, 1)["target"].to_numpy() > 0
    p = np.array([r["prob_up"] for r in crude])
    assert scores.loc["crude_specialist", "matured"] == len(crude)
    assert scores.loc["crude_specialist", "brier"] == pytest.approx(np.mean((p - up) ** 2))


def test_replay_refuses_a_half_written_date(returns, config, tmp_path):
    eia = {**synthetic_eia(), "prices_daily": prices_daily()}
    decisions = decision_dates(returns, "2025-09-01", "2025-09-12")
    root = tmp_path / "replay"
    root.mkdir()
    (root / f"{decisions[0].tz_convert('America/New_York'):%Y-%m-%d}.partial").mkdir()
    clients = {"crude_specialist": FakeCrude(), "gas_specialist": FakeCrude(), "synthesizer": FakeSynthesizer(),
               "critic": FakeCritic()}
    with pytest.raises(FileExistsError):
        replay(returns, eia, decisions, clients, pinned_settings(), config, root)
