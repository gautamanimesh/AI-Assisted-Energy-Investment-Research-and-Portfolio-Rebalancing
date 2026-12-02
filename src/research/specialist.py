"""What every commodity specialist shares. A specialist module supplies only its commodity,
its evidence packet and its prompt; everything else is here:

- the answer schema: a bull case and a bear case before any number, cited drivers, a
  21-day forecast in percent, the probability of a rise, and three event probabilities;
- the checks on each answer (numbers in range, every citation in the packet);
- aggregation: the mean of the valid answers is the forecast, their spread its uncertainty;
- the run (packet -> N independent answers -> forecast) and the command line;
- packet helpers both specialists use: daily EIA price items and ETF volatility.

The model is never shown a portfolio and never proposes a weight or a size. A formula
(stat_core.views_llm) turns the commodity forecast into an equity view.
"""
import argparse
import json
import math
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Callable, Literal

import numpy as np
import pandas as pd
import yaml
from pydantic import BaseModel

from stat_core.timing import history_asof
from .agent_common import (answer_status, clean_test, client_for, json_hash, require_pinned, sample, screen,
                           settings_hash, summarize_drivers, text_hash, validate_settings, write_json, write_jsonl)
from .news_evidence import load_news
from .llm_clients import PROVIDERS

ROOT = Path(__file__).resolve().parents[2]
NEW_YORK = "America/New_York"
PACKET_HEADER = "\nEVIDENCE PACKET (JSON):\n"
REQUIRED = ("agent_id", "provider", "samples", "horizon_days", "min_valid_samples", "abstain_share",
            "max_abs_expected_pct", "max_drivers", "event_flag_threshold", "view_group", "hedge_proxy",
            "beta_window", "packet")


# ---------------------------------------------------------------- answers

class Driver(BaseModel):
    evidence_id: str
    claim: str
    effect: Literal["bullish", "bearish", "neutral"]


class EventProbabilities(BaseModel):
    supply_shock: float
    demand_shock: float
    vol_spike: float


class SpecialistAnswer(BaseModel):
    """Field order is deliberate: both cases are written before any number."""
    bull_case: str
    bear_case: str
    drivers: list[Driver]
    expected_pct: float
    prob_up: float
    event_probabilities: EventProbabilities
    abstain: bool


def check_answer(answer, packet_ids, settings):
    """Problems with one parsed answer; an empty list means it is usable."""
    problems = []
    events = answer.event_probabilities.model_dump()
    numbers = [answer.expected_pct, answer.prob_up, *events.values()]
    if not all(math.isfinite(x) for x in numbers):
        return ["non-finite number"]
    if abs(answer.expected_pct) > settings["max_abs_expected_pct"]:
        problems.append(f"expected_pct {answer.expected_pct} outside +-{settings['max_abs_expected_pct']}")
    if not all(0 <= x <= 1 for x in [answer.prob_up, *events.values()]):
        problems.append("a probability outside [0, 1]")
    if not answer.bull_case.strip() or not answer.bear_case.strip():
        problems.append("missing the bull or the bear case")
    if not 1 <= len(answer.drivers) <= settings["max_drivers"]:
        problems.append(f"{len(answer.drivers)} drivers; need 1 to {settings['max_drivers']}")
    unknown = sorted({driver.evidence_id for driver in answer.drivers} - set(packet_ids))
    if unknown:
        problems.append(f"cites evidence not in the packet: {unknown}")
    return problems


# ---------------------------------------------------------------- packet helpers

def num(value, digits=4):
    if value is None or not math.isfinite(float(value)):
        return None
    return float(round(float(value), digits))


def new_york_day(stamp):
    return pd.Timestamp(stamp).tz_convert(NEW_YORK).date().isoformat()


def daily_item(frame, column, series_id, unit, change, stamp, window_days):
    """Latest published value of a daily EIA series, with its 5- and 21-observation changes.

    None if the series has no value published within ``window_days`` of the decision.
    """
    if frame is None or column not in frame:
        return None
    rows = frame[["date", "available_at", column]].dropna(subset=[column]).reset_index(drop=True)
    if not len(rows):
        return None
    last = rows.iloc[-1]
    decision_day = stamp.tz_convert(NEW_YORK).tz_localize(None).normalize()
    if (decision_day - last["date"]).days > window_days:
        return None
    value = float(last[column])

    def moved(back):
        if len(rows) <= back:
            return None
        past = float(rows[column].iloc[-1 - back])
        if change == "percent":
            return num(100 * (value / past - 1), 2) if past > 0 and value > 0 else None
        return num(value - past)

    return {"id": f"EIA:{series_id}:{last['date'].date().isoformat()}", "source": "EIA daily prices", "series": column,
            "unit": unit, "date": last["date"].date().isoformat(), "available_at": last["available_at"].isoformat(),
            "value": num(value), "change_unit": "percent" if change == "percent" else unit,
            "change_5_obs": moved(5), "change_21_obs": moved(21)}


def volatility_item(returns, stamp, proxy, sessions):
    tail = history_asof(returns, stamp, [proxy], sessions + 1)[proxy].iloc[-sessions:]
    annual = float(tail.std(ddof=1) * math.sqrt(252) * 100)
    last = tail.index[-1]
    return {"id": f"returns:{proxy}:vol{sessions}:{new_york_day(last)}", "source": "adjusted ETF returns",
            "series": f"{proxy} realised volatility over the last {sessions} sessions", "unit": "percent",
            "available_at": last.isoformat(), "annualised_pct": num(annual, 2),
            "typical_21_session_move_pct": num(annual * math.sqrt(21 / 252), 2)}


# ---------------------------------------------------------------- one specialist

@dataclass(frozen=True)
class Specialist:
    name: str                 # also the settings file's stem: config/<name>.yaml
    commodity: str            # forecast keys are <commodity>_21d_mean_pct and _std_pct
    label: str
    schema: type
    prompt_version: str
    instructions: str
    build_packet: Callable    # (returns, eia, decision_at, settings) -> packet
    periods: dict             # processed EIA files it reads -> their period column

    @property
    def settings_path(self):
        return ROOT / "config" / f"{self.name}.yaml"

    def load_settings(self, path=None):
        settings = validate_settings(yaml.safe_load(Path(path or self.settings_path).read_text(encoding="utf-8")),
                                     REQUIRED, self.label)
        if not 0 < settings["event_flag_threshold"] < 1:
            raise ValueError("event_flag_threshold must be in (0, 1)")
        return settings

    def prompt_hash(self):
        return text_hash(self.prompt_version, self.instructions)

    def render_prompt(self, packet):
        return self.instructions + PACKET_HEADER + json.dumps(packet, indent=1, sort_keys=True, ensure_ascii=False)

    def load_frames(self, directory):
        directory = Path(directory)
        frames = {name: pd.read_csv(directory / f"{name}.csv") for name in self.periods if (directory / f"{name}.csv").exists()}
        frames["news"] = load_news()
        return frames

    def run_samples(self, client, prompt, n):
        """N independent calls of the same prompt (see agent_common.sample)."""
        return sample(client, prompt, n, self.schema)

    def aggregate(self, samples, packet, settings, model_id=None, model_training_cutoff=None):
        """Drop unusable answers; the mean of the rest is the forecast and their spread its uncertainty."""
        public = {item["id"]: item["available_at"] for item in packet["items"]}
        valid, rejected = screen(samples, self.schema, lambda answer: check_answer(answer, public, settings))
        used = [answer for answer in valid if not answer.abstain]
        mean_key, std_key = f"{self.commodity}_21d_mean_pct", f"{self.commodity}_21d_std_pct"
        forecast = {"agent_id": settings["agent_id"], "commodity": self.commodity, "decision_at": packet["decision_at"],
                    "model_id": model_id, "model_training_cutoff": model_training_cutoff,
                    "prompt_version": self.prompt_version, "prompt_sha256": self.prompt_hash(),
                    "packet_sha256": json_hash(packet), "n_requested": len(samples), "n_valid": len(valid),
                    "n_abstain": len(valid) - len(used), "rejected": rejected,
                    "status": answer_status(len(valid), len(used), settings), mean_key: None, std_key: None,
                    "prob_up": None, "share_up": None, "event_probabilities": None, "evidence": {}, "drivers": []}
        if forecast["status"] == "ok":
            pct = np.array([answer.expected_pct for answer in used])
            events = [answer.event_probabilities.model_dump() for answer in used]
            drivers = summarize_drivers(used, public)
            forecast.update({mean_key: float(pct.mean()), std_key: float(pct.std(ddof=1)),
                             "prob_up": float(np.mean([answer.prob_up for answer in used])),
                             "share_up": float(np.mean(pct > 0)),
                             "event_probabilities": {key: float(np.mean([e[key] for e in events])) for key in events[0]},
                             "evidence": {d["evidence_id"]: d["available_at"]
                                          for d in sorted(drivers, key=lambda d: d["evidence_id"])},
                             "drivers": drivers})
        return forecast

    def run_agent(self, returns, eia, decision_at, client, settings, smoke=False):
        """Packet -> N answers -> forecast. Real runs need a pinned model; smoke runs only test the plumbing."""
        require_pinned(settings, f"{self.label.lower()} (config/{self.name}.yaml)", smoke)
        packet = self.build_packet(returns, eia, decision_at, settings)
        prompt = self.render_prompt(packet)
        samples = self.run_samples(client, prompt, settings["samples"])
        forecast = self.aggregate(samples, packet, settings, settings.get("model_id") or getattr(client, "model_id", None),
                                  settings.get("model_training_cutoff"))
        forecast.update(provider=getattr(client, "provider", settings.get("provider")),
                        temperature=settings.get("temperature"), effort=settings.get("effort"))
        # A decision on or before the cutoff can only ever be an upper bound: the model may remember the outcome.
        forecast.update(smoke=smoke, clean_test=clean_test([settings], decision_at, smoke))
        return packet, prompt, samples, forecast

    def main(self):
        parser = argparse.ArgumentParser(description=f"{self.label} agent: evidence packet -> N answers -> forecast")
        parser.add_argument("--decision-at", required=True, help="Timezone-aware decision time, e.g. 2026-11-13T21:00:00Z")
        parser.add_argument("--output", required=True, help="New output folder (never overwritten)")
        parser.add_argument("--returns", default=str(ROOT / "data/processed/hedging_engine/returns.csv"))
        parser.add_argument("--eia", default=str(ROOT / "data/processed/eia"))
        parser.add_argument("--settings", help=f"Settings file (default config/{self.name}.yaml)")
        parser.add_argument("--dry-run", action="store_true", help="Write the packet and prompt only; no model call")
        parser.add_argument("--smoke", action="store_true", help="Call the model without a pinned cutoff; never makes views")
        parser.add_argument("--provider", choices=PROVIDERS, help="Provider for --smoke runs only (real runs use the settings)")
        parser.add_argument("--model", help="Model for --smoke runs only (real runs use the pinned model_id)")
        args = parser.parse_args()

        from stat_core.config import load_config
        from stat_core.data import read_returns
        settings = self.load_settings(args.settings)
        returns, eia = read_returns(args.returns), self.load_frames(args.eia)
        output = Path(args.output)
        output.mkdir(parents=True, exist_ok=False)
        packet = self.build_packet(returns, eia, args.decision_at, settings)
        write_json(output / "packet.json", packet)
        with (output / "prompt.txt").open("x", encoding="utf-8") as target:
            target.write(self.render_prompt(packet))
        manifest = {"settings": settings, "settings_sha256": settings_hash(settings), "prompt_version": self.prompt_version,
                    "prompt_sha256": self.prompt_hash(), "packet_sha256": json_hash(packet), "dry_run": args.dry_run,
                    "smoke": args.smoke}
        if args.dry_run:
            write_json(output / "run_manifest.json", manifest)
            print(f"Packet with {len(packet['items'])} items written; no model was called. Output: {output.resolve()}")
            return
        try:
            from dotenv import load_dotenv
            load_dotenv(ROOT / ".env")
        except ImportError:
            pass
        provider = settings.get("provider") or (args.provider if args.smoke else None)
        model = settings.get("model_id") or (args.model if args.smoke else None)
        if not provider or not model:
            parser.error("No provider or model: pin them in the settings, or pass --provider and --model with --smoke")
        client = client_for(settings, self.schema, provider, model)
        _, _, samples, forecast = self.run_agent(returns, eia, args.decision_at, client, settings, smoke=args.smoke)
        write_jsonl(output / "samples.jsonl", samples)
        write_json(output / "forecast.json", forecast)
        if forecast["status"] == "ok" and forecast["clean_test"]:
            from stat_core.views_llm import specialist_view_set
            view_set = specialist_view_set(forecast, returns, load_config(), group=settings["view_group"],
                                           proxy=settings["hedge_proxy"], window=settings["beta_window"],
                                           flag_threshold=settings["event_flag_threshold"],
                                           horizon_days=settings["horizon_days"],
                                           min_std_pct=settings.get("min_forecast_std_pct", 1.0))
            write_json(output / "views.json", asdict(view_set))  # input for: python -m stat_core propose --views
        write_json(output / "run_manifest.json", manifest)
        print(f"Status {forecast['status']}: {forecast['n_valid']}/{forecast['n_requested']} valid answers; "
              f"clean_test={forecast['clean_test']}. Output: {output.resolve()}")
