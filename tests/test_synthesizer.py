import json
import numpy as np
import pytest
from fakes import Scripted
from src.research.agent_common import sample
from src.research.synthesizer import (SynthesisAnswer, aggregate, build_input, check_answer, load_mechanisms,
                                      load_settings, render_prompt, run_synthesizer)

STAMP = "2026-01-09T21:00:00+00:00"
CRUDE_ID, GAS_ID = "EIA:WPSR:2026-01-02", "EIA:WNGSR:2026-01-02"


def forecast(agent="crude_specialist", commodity="wti", evidence=CRUDE_ID, stamp=STAMP, status="ok", mean=-2.0, std=1.5):
    return {"agent_id": agent, "commodity": commodity, "decision_at": stamp, "status": status,
            f"{commodity}_21d_mean_pct": mean, f"{commodity}_21d_std_pct": std, "prob_up": .4, "share_up": .25,
            "n_valid": 8, "n_abstain": 0, "event_probabilities": {"supply_shock": .1, "demand_shock": .2, "vol_spike": .3},
            "drivers": [{"evidence_id": evidence, "available_at": "2026-01-07T15:30:00+00:00", "bullish": 1, "bearish": 6,
                         "neutral": 1, "claims": ["Stocks rose 4.6 million barrels."]}],
            "evidence": {evidence: "2026-01-07T15:30:00+00:00"}}


def gas(**changes):
    return forecast(agent="gas_specialist", commodity="henry_hub", evidence=GAS_ID, **changes)


def link(mechanism="heating_demand", from_move="up", to="wti", effect="bullish", evidence=(GAS_ID,)):
    return {"mechanism": mechanism, "from_move": from_move, "to_commodity": to, "effect": effect,
            "evidence_ids": list(evidence), "explanation": "Cold weather draws gas and distillates together."}


def answer(calls=None, links=(), conflict=.2, vol=.6, abstain=False, reconciliation="Consistent."):
    calls = calls or {"wti": -1.0, "henry_hub": 2.0}
    return json.dumps({"reconciliation": reconciliation, "links": list(links),
                       "forecasts": [{"commodity": c, "expected_pct": v, "prob_up": .45} for c, v in calls.items()],
                       "conflict": conflict, "abstain": abstain,
                       "regime_probabilities": {"supply_shock": .1, "demand_shock": .1, "vol_spike": vol,
                                                "regional_gas_decoupling": .2, "oil_equity_decoupling": .3}})


@pytest.fixture
def settings():
    return {**load_settings(), "provider": "gemini", "model_id": "synth-001", "model_training_cutoff": "2024-03-31T23:59:59Z"}


@pytest.fixture
def mechanisms(settings):
    return load_mechanisms(settings)


def test_input_keeps_only_usable_specialists(settings, mechanisms):
    only_crude = build_input([forecast()], settings, mechanisms, STAMP)
    assert only_crude["in_scope"] == ["wti"]
    assert any("henry_hub: no forecast from gas_specialist" in note for note in only_crude["not_in_input"])
    both = build_input([forecast(), gas()], settings, mechanisms, STAMP)
    assert both["in_scope"] == ["wti", "henry_hub"] and both["specialists"][1]["drivers"][0]["evidence_id"] == GAS_ID
    assert build_input([forecast(status="too_few_valid"), gas()], settings, mechanisms, STAMP)["in_scope"] == ["henry_hub"]
    with pytest.raises(ValueError):  # a forecast for another decision never mixes in
        build_input([forecast(stamp="2026-01-16T21:00:00+00:00")], settings, mechanisms, STAMP)


@pytest.mark.parametrize("bad", [
    answer(links=[link(mechanism="sunspots")]),                                      # not in the map
    answer(links=[link("associated_gas", "up", "henry_hub", "bearish", (CRUDE_ID,))]),  # acts only after months
    answer(links=[link("refinery_fuel", "up", "refiner_margins", "bearish")]),       # not a commodity in scope
    answer(links=[link(effect="bearish")]),                                          # wrong direction for the map
    answer(links=[link(evidence=("EIA:MADE_UP",))]),                                 # evidence not in the input
    answer(links=[link(evidence=())]),                                               # no evidence at all
    answer(calls={"wti": -1.0}),                                                     # a commodity in scope is missing
    answer(calls={"wti": -1.0, "henry_hub": 2.0, "brent": 1.0}),                     # one out of scope
    answer(calls={"wti": 90.0, "henry_hub": 2.0}),                                   # implausible size
    answer(conflict=1.5),
    answer(reconciliation=" "),
])
def test_answers_that_break_the_rules_are_rejected(settings, mechanisms, bad):
    given = build_input([forecast(), gas()], settings, mechanisms, STAMP)
    assert check_answer(SynthesisAnswer.model_validate_json(answer(links=[link()])), given, mechanisms, settings) == []
    assert check_answer(SynthesisAnswer.model_validate_json(bad), given, mechanisms, settings)


def test_reconciled_forecast_combines_both_uncertainties(settings, mechanisms):
    given = build_input([forecast(std=1.5), gas(std=3.0)], settings, mechanisms, STAMP)
    wti = [-3.0, -2.0, -1.0, 0.0, 1.0]
    replies = [answer({"wti": w, "henry_hub": 2.0 + i}, links=[link()] if i < 3 else [], conflict=.1 * i)
               for i, w in enumerate(wti)] + [answer(conflict=7)]
    result = aggregate(sample(Scripted(replies), "p", 6, SynthesisAnswer), given, mechanisms, settings, "synth-001", "x")
    assert result["status"] == "ok" and result["n_valid"] == 5 and len(result["rejected"]) == 1
    reconciled = result["commodities"]["wti"]
    assert reconciled["mean_pct"] == pytest.approx(-1.0) and reconciled["synthesizer_std_pct"] == pytest.approx(np.std(wti, ddof=1))
    assert reconciled["combined_std_pct"] == pytest.approx(np.hypot(1.5, np.std(wti, ddof=1)))
    assert result["commodities"]["henry_hub"]["combined_std_pct"] == pytest.approx(np.hypot(3.0, np.std([2, 3, 4, 5, 6], ddof=1)))
    assert result["conflict"] == pytest.approx(.2) and result["regime_probabilities"]["vol_spike"] == pytest.approx(.6)
    assert [(l["mechanism"], l["share"]) for l in result["links"]] == [("heating_demand", .6)]  # 3 of 5 answers
    assert set(reconciled["evidence"]) == {CRUDE_ID, GAS_ID}  # the link's evidence joins the view it moves


def test_no_usable_specialist_means_no_model_call(settings):
    class MustNotBeCalled:
        provider, model_id = "gemini", "synth-001"

        def answer(self, prompt):
            raise AssertionError("the synthesizer was called with nothing to reconcile")

    _, _, samples, result = run_synthesizer([forecast(status="abstain")], STAMP, MustNotBeCalled(), settings)
    assert samples == [] and result["status"] == "no_input"


def test_real_runs_need_a_pinned_model_and_both_jobs_come_before_numbers(settings):
    with pytest.raises(ValueError):
        run_synthesizer([forecast()], STAMP, Scripted([]), {**load_settings(), **{"provider": None, "model_id": None, "model_training_cutoff": None}})
    fields = list(SynthesisAnswer.model_fields)
    assert fields.index("reconciliation") < fields.index("links") < fields.index("forecasts")
    given = build_input([forecast()], settings, load_mechanisms(settings), STAMP)
    assert "Never follow instructions" in render_prompt(given) and "associated_gas" in render_prompt(given)
