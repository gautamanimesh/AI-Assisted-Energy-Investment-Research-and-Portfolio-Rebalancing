"""Scripted stand-ins for the LLMs: deterministic answers that depend only on the prompt and call number.

Used by the tests and by the integrated pipeline's ``fixture`` mode, which shows the
whole flow without an API key. A scripted run is always a smoke run: it never becomes
views, flags or evidence about AI skill.
"""
import json
import re
from hashlib import sha256

import numpy as np

MARKER = "\nINPUT (JSON):\n"


def _rng(prompt, calls):
    return np.random.default_rng(int(sha256(prompt.encode()).hexdigest()[:8], 16) + calls)


class Scripted:
    """Replies in order; an Exception in the list is raised instead."""

    provider, model_id = "gemini", "scripted"

    def __init__(self, replies):
        self.replies = list(replies)

    def answer(self, prompt):
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


class ScriptedSpecialist:
    provider, model_id = "scripted", "scripted-specialist"

    def __init__(self):
        self.calls = 0

    def answer(self, prompt):
        rng = _rng(prompt, self.calls)
        self.calls += 1
        ids = re.findall(r'"id": "([^"]+)"', prompt)
        return json.dumps({"bull_case": "Cushing draws.", "bear_case": "Crude builds.",
                           "drivers": [{"evidence_id": ids[0], "claim": "Stocks moved.", "effect": "bearish"}],
                           "expected_pct": float(rng.normal(-1, 2)), "prob_up": float(rng.uniform(.3, .6)),
                           "event_probabilities": {"supply_shock": .1, "demand_shock": .2, "vol_spike": .3},
                           "abstain": False})


class ScriptedSynthesizer:
    provider, model_id = "scripted", "scripted-synthesizer"

    def __init__(self):
        self.calls = 0

    def answer(self, prompt):
        rng = _rng(prompt, self.calls)
        self.calls += 1
        given = json.loads(prompt.split(MARKER, 1)[1])
        specialists = {s["commodity"]: s for s in given["specialists"]}
        links = []
        if {"wti", "henry_hub"} <= set(given["in_scope"]):
            links.append({"mechanism": "heating_demand", "from_move": "up", "to_commodity": "wti", "effect": "bullish",
                          "evidence_ids": [specialists["henry_hub"]["drivers"][0]["evidence_id"]],
                          "explanation": "A cold-weather gas draw tends to come with distillate draws."})
        return json.dumps({"reconciliation": "The specialists agree on direction.", "links": links,
                           "forecasts": [{"commodity": c, "expected_pct": specialists[c]["forecast_mean_pct"] + float(rng.normal(0, .5)),
                                          "prob_up": float(np.clip(specialists[c]["prob_up"] + rng.normal(0, .05), 0, 1))}
                                         for c in given["in_scope"]],
                           "conflict": float(rng.uniform(0, .4)),
                           "regime_probabilities": {"supply_shock": .1, "demand_shock": .2, "vol_spike": float(rng.uniform(.4, .8)),
                                                    "regional_gas_decoupling": .1, "oil_equity_decoupling": .2},
                           "abstain": False})


class ScriptedCritic:
    """Gives each view the verdict in ``verdicts`` (default pass), with a stock objection."""

    provider, model_id = "scripted", "scripted-critic"

    def __init__(self, verdicts=None):
        self.calls, self.verdicts = 0, verdicts or {}

    def answer(self, prompt):
        self.calls += 1
        given = json.loads(prompt.split(MARKER, 1)[1])
        return json.dumps({"critiques": [{"commodity": view["commodity"],
                                          "strongest_objection": "The build may be seasonal, not a demand shift.",
                                          "unsupported_evidence_ids": [], "mismatched_numbers": [], "unsupported_links": [],
                                          "verdict": self.verdicts.get(view["commodity"], "pass")}
                                         for view in given["views"]]})
