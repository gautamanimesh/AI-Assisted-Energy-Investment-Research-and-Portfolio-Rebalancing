"""Shared machinery for the LLM agents: settings, pinning, independent sampling, records.

Every agent (specialists, synthesizer, critic) follows the same rules:
- settings name a provider, an exact model and its documented training cutoff,
  and a real run refuses until all three are recorded;
- the model answers the same prompt N times, as independent calls;
- every reply is validated against the agent's own pydantic schema, and failures are
  recorded with their reason, never retried silently;
- the same rule decides whether the valid answers support a result at all.
"""
import json
import math
from datetime import datetime, timedelta
from hashlib import sha256
from pathlib import Path

from pydantic import ValidationError

from stat_core.timing import utc
from .llm_clients import PROVIDERS, make_client


def validate_settings(settings, required, name):
    missing = [key for key in required if key not in settings]
    if missing:
        raise ValueError(f"{name} settings miss {missing}")
    if not 2 <= settings["min_valid_samples"] <= settings["samples"]:
        raise ValueError(f"{name}: need 2 <= min_valid_samples <= samples (a spread needs two answers)")
    if not 0 <= settings["abstain_share"] < 1:
        raise ValueError(f"{name}: abstain_share must be in [0, 1)")
    if settings["provider"] is not None and settings["provider"] not in PROVIDERS:
        raise ValueError(f"{name}: provider must be one of {PROVIDERS}, or null until the team chooses")
    settings.setdefault("temperature", None)  # None = the provider's default sampling
    settings.setdefault("effort", None)       # Claude only; None = the model's default
    settings.setdefault("max_tokens", 16000)
    if settings["temperature"] is not None and settings["temperature"] <= 0:
        raise ValueError(f"{name}: temperature must be above zero, or every answer is the same and the spread means nothing")
    cutoff = settings.get("model_training_cutoff")
    if isinstance(cutoff, datetime):  # YAML reads ISO times as datetimes
        settings["model_training_cutoff"] = cutoff.isoformat()
    if settings.get("model_training_cutoff"):
        utc(settings["model_training_cutoff"])  # must carry a timezone
    return settings


def pinned(settings):
    """True only when the provider, the exact model version and its documented cutoff are all recorded."""
    return all(bool(settings.get(key)) for key in ("provider", "model_id", "model_training_cutoff"))


def require_pinned(settings, name, smoke):
    if not smoke and not pinned(settings):
        raise ValueError(f"Pin provider, model_id and model_training_cutoff for the {name} before a real run "
                         "(use --smoke to test the plumbing; smoke runs never become views)")


def clean_test(settings_list, decision_at, smoke=False):
    """A decision is a clean test only if every model involved is pinned and its cutoff is before it.

    ``clean_margin_days`` in an agent's settings (default 0) pushes its cutoff later, as a
    buffer for a cutoff that is documented only to the month (PROJECT_LOG entry 47).
    """
    if smoke or not all(pinned(s) for s in settings_list):
        return False
    return all(utc(decision_at) > utc(s["model_training_cutoff"]) + timedelta(days=s.get("clean_margin_days", 0))
               for s in settings_list)


def settings_hash(settings):
    return sha256(json.dumps(settings, sort_keys=True, default=str).encode()).hexdigest()


def text_hash(*parts):
    return sha256("\n".join(parts).encode()).hexdigest()


def json_hash(value):
    return sha256(json.dumps(value, sort_keys=True, default=str).encode()).hexdigest()


def client_for(settings, schema, provider=None, model=None):
    return make_client(provider or settings["provider"], model or settings["model_id"], schema,
                       temperature=settings["temperature"], effort=settings["effort"], max_tokens=settings["max_tokens"])


def sample(client, prompt, n, schema):
    """N independent calls of the same prompt, each reply validated against ``schema``.

    Failures (schema mismatches, refusals, cut-off replies, provider errors) are
    recorded, never retried silently; the provider SDKs themselves retry rate limits
    and server errors a couple of times.
    """
    samples = []
    for index in range(n):
        record = {"index": index, "raw": None, "answer": None, "error": None}
        try:
            record["raw"] = client.answer(prompt)
            record["answer"] = schema.model_validate_json(record["raw"]).model_dump()
        except ValidationError as error:
            record["error"] = f"answer does not match the schema ({error.error_count()} problems)"
        except Exception as error:  # refusals, cut-off replies, provider, network or quota errors
            record["error"] = f"{type(error).__name__}: {error}"[:500]
        samples.append(record)
    return samples


def screen(samples, schema, check):
    """Split sampled records into valid parsed answers and rejected records with reasons."""
    valid, rejected = [], []
    for record in samples:
        if record["answer"] is None:
            rejected.append({"index": record["index"], "problems": [record["error"]]})
            continue
        answer = schema(**record["answer"])
        problems = check(answer)
        if problems:
            rejected.append({"index": record["index"], "problems": problems})
        else:
            valid.append(answer)
    return valid, rejected


def answer_status(n_valid, n_used, settings):
    """The shared rule for whether the valid answers support a result."""
    if n_valid < settings["min_valid_samples"]:
        return "too_few_valid"
    if (n_valid - n_used) / n_valid > settings["abstain_share"]:
        return "abstain"
    if n_used < 2:
        return "too_few_valid"
    return "ok"


def finite(*numbers):
    return all(isinstance(x, (int, float)) and math.isfinite(x) for x in numbers)


def summarize_drivers(answers, public, max_claims=3, max_chars=300):
    """Evidence the answers cited: how often, in which direction, with a few example claims."""
    summary = {}
    for answer in answers:
        for driver in answer.drivers:
            entry = summary.setdefault(driver.evidence_id, {"evidence_id": driver.evidence_id,
                                                            "available_at": public[driver.evidence_id],
                                                            "bullish": 0, "bearish": 0, "neutral": 0, "claims": []})
            entry[driver.effect] += 1
            claim = " ".join(driver.claim.split())[:max_chars]
            if claim and claim not in entry["claims"] and len(entry["claims"]) < max_claims:
                entry["claims"].append(claim)
    return sorted(summary.values(), key=lambda e: (-(e["bullish"] + e["bearish"] + e["neutral"]), e["evidence_id"]))


def write_json(path, value):
    with Path(path).open("x", encoding="utf-8") as target:
        json.dump(value, target, indent=2, allow_nan=False, default=str)


def write_jsonl(path, records):
    with Path(path).open("x", encoding="utf-8") as target:
        for record in records:
            target.write(json.dumps(record, default=str) + "\n")
