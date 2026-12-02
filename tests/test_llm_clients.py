"""Provider clients tested against stand-in SDK objects: nothing is sent over the network."""
import json
from types import SimpleNamespace as NS
import pytest
from src.research.crude_specialist import CrudeAnswer, aggregate, load_settings, run_samples
from src.research.llm_clients import (AnthropicClient, GeminiClient, IncompleteAnswer, ModelRefusal, WrongModel,
                                      make_client)

MODEL = "claude-opus-4-6"
VALID = json.dumps({"bull_case": "b", "bear_case": "b", "drivers": [{"evidence_id": "EIA:RWTC:x", "claim": "c", "effect": "bearish"}],
                    "expected_pct": -1.5, "prob_up": .4,
                    "event_probabilities": {"supply_shock": .1, "demand_shock": .1, "vol_spike": .2}, "abstain": False})


class FakeAnthropicSDK:
    """Stands in for anthropic.Anthropic(): records each request, returns scripted replies."""

    def __init__(self, replies):
        self.calls, self.replies, self.messages = [], list(replies), self

    def create(self, **request):
        self.calls.append(request)
        return self.replies.pop(0)


class FakeGenai:
    def __init__(self, text, version="gemini-test-001"):
        self.calls, self.text, self.version, self.models = [], text, version, self

    def generate_content(self, **request):
        self.calls.append(request)
        return NS(text=self.text, model_version=self.version)


def reply(text=VALID, stop="end_turn", model=MODEL, category=None, thinking=False):
    content = ([NS(type="thinking", thinking="")] if thinking else []) + ([NS(type="text", text=text)] if text is not None else [])
    return NS(stop_reason=stop, model=model, content=content,
              stop_details=NS(category=category) if stop == "refusal" else None)


def test_claude_request_uses_structured_output_and_sends_no_temperature():
    sdk = FakeAnthropicSDK([reply(thinking=True)])
    text = AnthropicClient(MODEL, CrudeAnswer, client=sdk).answer("the prompt")
    assert CrudeAnswer.model_validate_json(text).expected_pct == -1.5  # the text block, not the thinking block
    request = sdk.calls[0]
    assert request["model"] == MODEL and request["messages"] == [{"role": "user", "content": "the prompt"}]
    assert "temperature" not in request and "effort" not in request["output_config"]
    schema = request["output_config"]["format"]["schema"]
    assert request["output_config"]["format"]["type"] == "json_schema"
    assert list(schema["properties"])[:2] == ["bull_case", "bear_case"] and schema["additionalProperties"] is False
    assert set(schema["required"]) == set(CrudeAnswer.model_fields)


def test_claude_effort_is_sent_only_when_set():
    sdk = FakeAnthropicSDK([reply()])
    AnthropicClient(MODEL, CrudeAnswer, effort="high", client=sdk).answer("p")
    assert sdk.calls[0]["output_config"]["effort"] == "high"


@pytest.mark.parametrize("bad, error", [
    (reply(text="", stop="refusal", category="cyber"), ModelRefusal),
    (reply(text='{"bull_case": "cut', stop="max_tokens"), IncompleteAnswer),
    (reply(model="claude-opus-4-8"), WrongModel),  # e.g. a server-side fallback: different model, different cutoff
    (reply(text=None), IncompleteAnswer),
])
def test_claude_refusals_cut_offs_and_other_models_are_rejected(bad, error):
    with pytest.raises(error):
        AnthropicClient(MODEL, CrudeAnswer, client=FakeAnthropicSDK([bad])).answer("p")


def test_claude_refuses_a_temperature_instead_of_dropping_it():
    with pytest.raises(ValueError):
        AnthropicClient(MODEL, CrudeAnswer, temperature=.7, client=FakeAnthropicSDK([]))
    with pytest.raises(ValueError):
        make_client("anthropic", MODEL, CrudeAnswer, temperature=.7)
    with pytest.raises(ValueError):
        make_client("openai", "x", CrudeAnswer)


def test_gemini_request_uses_the_schema_and_an_optional_temperature():
    for temperature in (None, .7):
        sdk = FakeGenai(VALID)
        text = GeminiClient("gemini-test-001", CrudeAnswer, temperature=temperature, client=sdk).answer("p")
        config = sdk.calls[0]["config"]
        assert text == VALID and sdk.calls[0]["model"] == "gemini-test-001" and sdk.calls[0]["contents"] == "p"
        assert config.response_json_schema == CrudeAnswer.model_json_schema() and config.temperature == temperature
    with pytest.raises(WrongModel):  # a reply from another model version is rejected, as for Claude
        GeminiClient("gemini-test-001", CrudeAnswer, client=FakeGenai(VALID, version="gemini-other")).answer("p")


def test_both_providers_feed_the_same_checks():
    packet = {"decision_at": "2026-01-09T21:00:00+00:00", "items": [{"id": "EIA:RWTC:x", "available_at": "2026-01-08T22:00:00+00:00"}]}
    settings = load_settings()
    claude = AnthropicClient(MODEL, CrudeAnswer, client=FakeAnthropicSDK(
        [reply(text=VALID.replace("-1.5", str(x))) for x in (-2, -1, 0, 1, 2)] + [reply(text="", stop="refusal")]))
    gemini = GeminiClient("g", CrudeAnswer, client=FakeGenai(VALID, version="g"))
    from_claude = aggregate(run_samples(claude, "p", 6), packet, settings)
    from_gemini = aggregate(run_samples(gemini, "p", 5), packet, settings)
    assert from_claude["status"] == from_gemini["status"] == "ok"
    assert from_claude["n_valid"] == 5 and "ModelRefusal" in from_claude["rejected"][0]["problems"][0]
    assert from_claude["wti_21d_mean_pct"] == pytest.approx(0) and from_gemini["wti_21d_std_pct"] == 0
