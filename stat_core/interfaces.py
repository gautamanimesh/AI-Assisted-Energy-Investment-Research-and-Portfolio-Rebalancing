"""Provisional research-to-engine view contract. No field accepts proposed portfolio weights."""

from dataclasses import asdict, dataclass, field
import math
import numpy as np
from .timing import utc


@dataclass(frozen=True)
class View:
    view_id: str
    agent_id: str
    assets: dict[str, float]  # P row: 1 for absolute; +1/-1 for relative
    expected_return: float  # cumulative arithmetic excess-return forecast
    sample_std: float  # dispersion of that same forecast, NOT standard error
    horizon_days: int
    available_at: str
    evidence_ids: list[str]
    evidence_available_at: list[str]
    gate_passed: bool
    origin: str = "statistical"
    model_id: str | None = None
    model_training_cutoff: str | None = None

    def validate(self, decision_at, allowed, horizon):
        if not self.view_id or not self.agent_id or not self.assets or set(self.assets) - set(allowed):
            raise ValueError("View has missing identity or unsupported alpha assets")
        coeff = np.array(list(self.assets.values()), dtype=float)
        long, short = coeff[coeff > 0], coeff[coeff < 0]
        absolute = len(coeff) == 1 and np.allclose(coeff, [1.0])
        # Relative: one equal-weighted group against another, +1/m on each long name and
        # -1/n on each short name; a pair is m = n = 1. Equal weights within each side
        # mean the coefficients carry group membership only, never position sizes.
        relative = (len(long) and len(short) and len(long) + len(short) == len(coeff)
                    and np.allclose(long, 1 / len(long)) and np.allclose(short, -1 / len(short)))
        if not (absolute or relative):
            raise ValueError("P must be an absolute (+1) view or equal-weighted groups (+1/m vs -1/n), not weights")
        if not isinstance(self.horizon_days, int) or self.horizon_days != horizon:
            raise ValueError("View horizons must match the requested forecast horizon")
        if not all(math.isfinite(x) for x in (self.expected_return, self.sample_std)) or self.sample_std < 0:
            raise ValueError("Invalid view return or dispersion")
        if self.gate_passed is not True or utc(self.available_at) > utc(decision_at):
            raise ValueError("View is unapproved or not yet available")
        if not self.evidence_ids or len(self.evidence_ids) != len(self.evidence_available_at):
            raise ValueError("Every evidence ID requires an availability timestamp")
        if any(utc(t) > utc(self.available_at) for t in self.evidence_available_at):
            raise ValueError("Evidence cannot become public after the view")
        if self.origin not in {"statistical", "llm", "human"}:
            raise ValueError("Unknown view origin")
        if self.origin == "llm":
            if not self.model_id or not self.model_training_cutoff:
                raise ValueError("LLM views require a pinned model ID and training cutoff")
            if utc(self.available_at) <= utc(self.model_training_cutoff):
                raise ValueError("LLM view predates the model cutoff; clean testing is disallowed")


@dataclass(frozen=True)
class ViewSet:
    available_at: str
    views: list[View] = field(default_factory=list)
    regime_flags: list[str] = field(default_factory=list)
    disagreement: float = 0.0
    gate_passed: bool = True
    origin: str = "statistical"
    model_id: str | None = None
    model_training_cutoff: str | None = None

    @classmethod
    def from_dict(cls, value):
        # Dataclass constructors reject extra fields, including supplied weights.
        return cls(**{**value, "views": [View(**v) for v in value.get("views", [])]})

    def validate(self, decision_at, allowed, horizon):
        if self.gate_passed is not True or utc(self.available_at) > utc(decision_at):
            raise ValueError("View set has not passed its gate or is from the future")
        if not 0 <= self.disagreement <= 1:
            raise ValueError("Disagreement must be in [0,1]")
        if self.origin not in {"statistical", "llm", "human"}:
            raise ValueError("Unknown synthesis origin")
        if self.origin == "llm" and (not self.model_id or not self.model_training_cutoff or utc(self.available_at) <= utc(self.model_training_cutoff)):
            raise ValueError("Synthesis and flags also require a model ID and clean cutoff")
        ids = [v.view_id for v in self.views]
        if len(ids) != len(set(ids)):
            raise ValueError("Duplicate view IDs")
        for view in self.views:
            view.validate(self.available_at, allowed, horizon)


@dataclass(frozen=True)
class CalibrationOutcome:
    agent_id: str
    predicted_at: str
    matured_at: str
    probability_up: float
    realized_up: bool


@dataclass
class Proposal:
    decision_at: str
    data_through: str
    config_sha256: str
    equity_weights: dict[str, float]
    hedge_ratios: dict[str, float]
    base_hedge_ratios: dict[str, float]
    target_positions: dict[str, float]
    trade_deltas: dict[str, float]
    expected_returns_daily: dict[str, float]
    net_commodity_betas: dict[str, float]
    trust_scores: dict[str, float]
    turnover: float
    estimated_cost_fraction: float
    checks: dict[str, dict]
    status: str
    diagnostics: dict
    execution_policy: str = "PM approval required; next available close fill; returns accrue after that close"
    simulated_only: bool = True

    def to_dict(self):
        return asdict(self)
