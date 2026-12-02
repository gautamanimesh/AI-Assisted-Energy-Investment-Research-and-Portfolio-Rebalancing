import json
import numpy as np
import pandas as pd
import pytest
from fakes import FakeCritic, FakeCrude, FakeSynthesizer, Scripted, prices_daily
from stat_core.config import load_config
from stat_core.demo import synthetic_eia, synthetic_returns
from stat_core.engine import propose
from stat_core.timing import utc, weekly_decisions
from stat_core.views_eia import basket
from stat_core.views_llm import spread_beta, unified_view_set
from src.research.agent_common import sample
from src.research.critic import CriticAnswer, aggregate, build_input, check_answer, load_settings, render_prompt
from src.research.pipeline import load_all_settings, run_pipeline
from src.research.synthesizer import load_settings as load_synthesizer_settings

STAMP = "2026-01-09T21:00:00+00:00"
EVIDENCE = "EIA:WPSR:2026-01-02"
PUBLIC = "2026-01-07T15:30:00+00:00"
PINS = {"crude_specialist": ("crude-001", "2024-01-31T23:59:59Z"), "gas_specialist": ("gas-001", "2024-01-31T23:59:59Z"),
        "synthesizer": ("synth-001", "2024-03-31T23:59:59Z"), "critic": ("critic-001", "2024-02-29T23:59:59Z")}


def forecast(stamp=STAMP):
    return {"agent_id": "crude_specialist", "commodity": "wti", "decision_at": stamp, "status": "ok",
            "wti_21d_mean_pct": -2.0, "wti_21d_std_pct": 1.5, "prob_up": .4,
            "drivers": [{"evidence_id": EVIDENCE, "available_at": PUBLIC, "bullish": 0, "bearish": 5, "neutral": 0,
                         "claims": ["Crude stocks rose 4.6 million barrels."]}]}


def synthesis(stamp=STAMP, status="ok", with_gas=False):
    commodities = {"wti": {"mean_pct": -1.5, "combined_std_pct": 1.7, "prob_up": .4, "evidence": {EVIDENCE: PUBLIC}}}
    if with_gas:
        commodities["henry_hub"] = {"mean_pct": 3.0, "combined_std_pct": 4.0, "prob_up": .6, "evidence": {EVIDENCE: PUBLIC}}
    return {"agent_id": "synthesizer", "decision_at": stamp, "status": status, "commodities": commodities, "links": [],
            "conflict": .3, "regime_probabilities": {"supply_shock": .1, "demand_shock": .1, "vol_spike": .7,
                                                     "regional_gas_decoupling": .1, "oil_equity_decoupling": .1}}


def packet(available_at=PUBLIC, item_id=EVIDENCE):
    return {"items": [{"id": item_id, "available_at": available_at, "values": {"crude_stocks_ex_spr": {"value": 414417.0}}}]}


def critique(verdicts=None, objection="The build may be seasonal.", unsupported=(), links=()):
    verdicts = {"wti": "pass"} if verdicts is None else verdicts
    return json.dumps({"critiques": [{"commodity": c, "strongest_objection": objection,
                                      "unsupported_evidence_ids": list(unsupported), "mismatched_numbers": [],
                                      "unsupported_links": list(links), "verdict": v} for c, v in verdicts.items()]})


@pytest.fixture
def settings():
    return {**load_settings(), "provider": "gemini", "model_id": "critic-001", "model_training_cutoff": "2024-02-29T23:59:59Z"}


def decide(settings, verdict_list, given=None):
    given = given or build_input(synthesis(), [forecast()], [packet()], STAMP)
    replies = [critique({"wti": v}) for v in verdict_list]
    return aggregate(sample(Scripted(replies), "p", len(replies), CriticAnswer), given, settings)


def test_critic_sees_each_view_with_its_claims_and_evidence_items():
    given = build_input(synthesis(), [forecast()], [packet()], STAMP)
    view = given["views"][0]
    assert view["evidence"][0]["id"] == EVIDENCE and view["claims"][0]["claims"] == ["Crude stocks rose 4.6 million barrels."]
    assert view["reconciled_forecast"]["std_pct"] == 1.7 and given["problems"] == {"wti": []}
    assert '"problems"' not in render_prompt(given)  # code's own checks are not shown to the model


@pytest.mark.parametrize("bad_packet", [packet(item_id="EIA:OTHER"), packet(available_at="2026-01-10T15:30:00+00:00")])
def test_code_drops_views_whose_evidence_is_missing_or_late_whatever_the_critics_say(settings, bad_packet):
    given = build_input(synthesis(), [forecast()], [bad_packet], STAMP)
    result = decide(settings, ["pass"] * 5, given)
    assert result["verdicts"]["wti"]["decision"] == "drop" and result["verdicts"]["wti"]["code_problems"]


@pytest.mark.parametrize("verdicts, decision", [
    (["drop", "drop", "drop", "pass", "pass"], "drop"),
    (["drop", "drop", "flag", "pass", "pass"], "flag"),   # 2/5 say drop, but 3/5 say flag or drop
    (["flag", "flag", "pass", "pass", "pass"], "pass"),   # 2/5 is not a majority
    (["drop", "drop", "pass", "pass", "pass"], "pass"),
])
def test_majority_rule(settings, verdicts, decision):
    assert decide(settings, verdicts)["verdicts"]["wti"]["decision"] == decision


@pytest.mark.parametrize("bad", [
    critique({}),                                    # misses the view
    critique({"wti": "pass", "henry_hub": "pass"}),  # critiques a view that isn't there
    critique(unsupported=["EIA:MADE_UP"]),           # names evidence the view doesn't use
    critique(links=["associated_gas"]),              # names a link the view doesn't use
    critique(objection="  "),                        # no objection: the devil's advocate must argue
])
def test_bad_critiques_are_rejected_and_too_few_give_no_verdict(settings, bad):
    given = build_input(synthesis(), [forecast()], [packet()], STAMP)
    assert check_answer(CriticAnswer.model_validate_json(critique()), given) == []
    assert check_answer(CriticAnswer.model_validate_json(bad), given)
    result = aggregate(sample(Scripted([critique()] * 2 + [bad] * 3), "p", 5, CriticAnswer), given, settings)
    assert result["status"] == "too_few_valid" and result["verdicts"] == {}


@pytest.fixture(scope="module")
def returns():
    return synthetic_returns(periods=900, config=load_config())


def test_final_views_follow_the_verdicts_and_fail_closed(returns, settings):
    config, stamp = load_config(), weekly_decisions(returns.index)[-1]
    synth_settings = load_synthesizer_settings()
    models = {name: {"model_id": m, "model_training_cutoff": c} for name, (m, c) in PINS.items()}
    kwargs = dict(commodities=synth_settings["commodities"], models=models, window=252, flag_threshold=.5,
                  flag_std_multiplier=1.5, horizon_days=21)
    synth = synthesis(stamp.isoformat(), with_gas=True)

    def critic_result(wti, henry_hub, status="ok"):
        return {"decision_at": stamp.isoformat(), "status": status,
                "verdicts": {"wti": {"decision": wti}, "henry_hub": {"decision": henry_hub}}}

    passed = unified_view_set(synth, critic_result("pass", "flag"), returns, config, **kwargs)
    oil, gas = passed.views
    oil_beta = spread_beta(returns, stamp, basket(config, {"long": "oil_ep", "short": "refiners"}), "USO", 252)[0]
    gas_beta = spread_beta(returns, stamp, basket(config, {"long": "gas_ep", "short": "oil_ep"}), "UNG", 252)[0]
    assert oil.expected_return == pytest.approx(oil_beta * -.015) and oil.sample_std == pytest.approx(abs(oil_beta) * .017)
    assert gas.expected_return == pytest.approx(gas_beta * .03) and gas.sample_std == pytest.approx(abs(gas_beta) * .04 * 1.5)
    assert gas.assets == basket(config, {"long": "gas_ep", "short": "oil_ep"})
    assert passed.disagreement == .3 and passed.regime_flags == ["llm_vol_spike"]
    assert passed.model_training_cutoff == utc("2024-03-31T23:59:59Z").isoformat()  # the latest cutoff of the three
    assert all(name in passed.model_id for name in ("crude-001", "gas-001", "synth-001", "critic-001"))
    dropped = unified_view_set(synth, critic_result("drop", "pass"), returns, config, **kwargs)
    assert [v.agent_id for v in dropped.views] == ["synthesis_henry_hub"]
    closed = unified_view_set(synth, critic_result("pass", "pass", status="too_few_valid"), returns, config, **kwargs)
    assert closed.views == [] and closed.regime_flags == []
    proposal = propose(returns, stamp, {n: 0.0 for n in returns}, config, view_set=passed, initial_allocation=True)
    assert proposal.status == "ready_for_risk_and_pm_review"
    with pytest.raises(ValueError):
        unified_view_set(synth, critic_result("pass", "pass"), returns, config, **{**kwargs, "flag_std_multiplier": .5})


def pinned_settings():
    settings = load_all_settings()
    for name, (model, cutoff) in PINS.items():
        settings[name] = {**settings[name], "provider": "gemini", "model_id": model, "model_training_cutoff": cutoff}
    return settings


def stand_ins(critic_verdicts=None):
    return {"crude_specialist": FakeCrude(), "gas_specialist": FakeCrude(), "synthesizer": FakeSynthesizer(),
            "critic": FakeCritic(critic_verdicts)}


def test_pipeline_end_to_end_ignores_future_data(returns):
    config, settings = load_config(), pinned_settings()
    eia = {**synthetic_eia(), "prices_daily": prices_daily()}
    cutoff = weekly_decisions(returns.index)[-15]
    first = run_pipeline(returns, eia, cutoff, stand_ins(), settings, config)
    assert first["clean_test"] and first["synthesizer"]["result"]["status"] == "ok"
    assert first["synthesizer"]["result"]["in_scope"] == ["wti", "henry_hub"]
    assert [l["mechanism"] for l in first["synthesizer"]["result"]["links"]] == ["heating_demand"]
    assert [v.agent_id for v in first["view_set"].views] == ["synthesis_wti", "synthesis_henry_hub"]
    altered_returns = returns.copy()
    altered_returns.loc[altered_returns.index > cutoff] = .40
    altered = {}
    for name, frame in eia.items():
        frame = frame.copy()
        later = frame["available_at"] > cutoff
        values = [c for c in frame if c not in ("period_end", "date", "available_at")]
        frame.loc[later, values] = frame.loc[later, values] * 10
        altered[name] = frame
    second = run_pipeline(altered_returns, altered, cutoff, stand_ins(), settings, config)
    assert second["view_set"] == first["view_set"]
    for stage in ("crude_specialist", "gas_specialist"):
        assert second[stage]["packet"] == first[stage]["packet"] and second[stage]["forecast"] == first[stage]["forecast"]
    for stage in ("synthesizer", "critic"):
        assert second[stage]["result"] == first[stage]["result"]
    current = {name: 0.0 for name in returns}
    a = propose(returns, cutoff, current, config, view_set=first["view_set"], initial_allocation=True)
    b = propose(altered_returns, cutoff, current, config, view_set=second["view_set"], initial_allocation=True)
    assert a.equity_weights == b.equity_weights and a.hedge_ratios == b.hedge_ratios


def test_pipeline_writes_no_views_unless_the_decision_is_a_clean_test(returns):
    config, settings = load_config(), pinned_settings()
    eia = {**synthetic_eia(), "prices_daily": prices_daily()}
    stamp = weekly_decisions(returns.index)[-1]
    late = {**settings, "critic": {**settings["critic"], "model_training_cutoff": "2030-01-01T00:00:00Z"}}
    assert run_pipeline(returns, eia, stamp, stand_ins(), late, config)["view_set"] is None
    unpinned = {name: {**s, **{"provider": None, "model_id": None, "model_training_cutoff": None}} for name, s in load_all_settings().items()}
    smoke = run_pipeline(returns, eia, stamp, stand_ins(), unpinned, config, smoke=True)
    assert smoke["view_set"] is None and smoke["critic"]["result"]["status"] == "ok"
    with pytest.raises(ValueError):
        run_pipeline(returns, eia, stamp, stand_ins(), unpinned, config)
    dropped = run_pipeline(returns, eia, stamp, stand_ins({"wti": "drop"}), settings, config)
    assert [v.agent_id for v in dropped["view_set"].views] == ["synthesis_henry_hub"]


def test_identical_answers_never_make_a_view_certain(returns, settings):
    """A forecast whose answers all agree (std 0) is floored before it becomes a view (PROJECT_LOG entry 47)."""
    config, stamp = load_config(), weekly_decisions(returns.index)[-1]
    models = {name: {"model_id": m, "model_training_cutoff": c} for name, (m, c) in PINS.items()}
    kwargs = dict(commodities=load_synthesizer_settings()["commodities"], models=models, window=252, flag_threshold=.5,
                  flag_std_multiplier=1.5, horizon_days=21)
    synth = synthesis(stamp.isoformat(), with_gas=True)
    synth["commodities"]["wti"]["combined_std_pct"] = 0.0
    verdict = {"decision_at": stamp.isoformat(), "status": "ok",
               "verdicts": {"wti": {"decision": "pass"}, "henry_hub": {"decision": "flag"}}}
    unfloored = unified_view_set(synth, verdict, returns, config, **kwargs).views[0]
    floored, gas = unified_view_set(synth, verdict, returns, config, **kwargs, min_std_pct=1.0).views
    beta = spread_beta(returns, stamp, basket(config, {"long": "oil_ep", "short": "refiners"}), "USO", 252)[0]
    assert unfloored.sample_std == 0 and floored.sample_std == pytest.approx(abs(beta) * .01)
    gas_beta = spread_beta(returns, stamp, basket(config, {"long": "gas_ep", "short": "oil_ep"}), "UNG", 252)[0]
    assert gas.sample_std == pytest.approx(abs(gas_beta) * .04 * 1.5)  # above the floor, then widened by the flag
