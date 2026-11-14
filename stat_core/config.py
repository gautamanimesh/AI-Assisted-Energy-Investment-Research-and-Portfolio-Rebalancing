"""Explicit provisional configuration, with immutable run snapshots."""

from dataclasses import asdict, dataclass, field
from hashlib import sha256
import json
from pathlib import Path
import math
import yaml


@dataclass(frozen=True)
class Settings:
    equities: dict[str, str]
    hedges: list[str]
    benchmarks: list[str] = field(default_factory=list)
    sample_start: str = "2010-01-04"
    risk_window: int = 252
    min_history: int = 126
    risk_model: str = "ledoit_wolf"
    hedge_method: str = "rolling_ols_126"
    static_window: int = 504
    ewma_lambda: float = .94
    annualization: int = 252
    risk_aversion: float = 2.5
    tau: float = .05
    name_cap: float = .15
    subsector_cap: float = .40
    turnover_cap: float = .20
    net_beta_cap: float = .20
    hedge_band: float = .25
    cost_bps: float = 5
    trust_min_observations: int = 20
    omega_floor: float = 1e-8
    high_vol_multiplier: float = 1.25
    flag_adjustments: dict[str, dict[str, float]] = field(default_factory=dict)
    bootstrap_block: int = 20
    bootstrap_reps: int = 5000
    seed: int = 8803
    stress_windows: dict[str, list[str]] = field(default_factory=dict)

    def __post_init__(self):
        if not self.equities or not self.hedges:
            raise ValueError("An equity and hedge universe are required")
        names = list(self.equities) + self.hedges
        if len(set(names)) != len(names):
            raise ValueError("Instrument names must be unique across sleeves")
        for key in ("risk_window", "min_history", "static_window", "annualization", "bootstrap_reps", "bootstrap_block", "trust_min_observations"):
            if not isinstance(getattr(self, key), int) or getattr(self, key) < 2:
                raise ValueError(f"{key} must be an integer >= 2")
        for key in ("name_cap", "subsector_cap", "tau", "ewma_lambda"):
            if not 0 < getattr(self, key) <= 1:
                raise ValueError(f"Invalid {key}")
        if self.ewma_lambda == 1 or not 0 <= self.hedge_band < 1:
            raise ValueError("Invalid decay or hedge band")
        for key in ("risk_aversion", "omega_floor"):
            if not math.isfinite(getattr(self, key)) or getattr(self, key) <= 0:
                raise ValueError(f"Invalid {key}")
        for key in ("cost_bps", "turnover_cap", "net_beta_cap"):
            if not math.isfinite(getattr(self, key)) or getattr(self, key) < 0:
                raise ValueError(f"Invalid {key}")
        if self.risk_model not in {"ledoit_wolf", "gjr_dcc"}:
            raise ValueError("Unsupported risk model")
        if not math.isfinite(self.high_vol_multiplier) or self.high_vol_multiplier < 1:
            raise ValueError("High-volatility flag may only widen risk")
        if self.hedge_method not in {"none", "static_ols", "rolling_ols_126", "rolling_ols_252", "ewma_094", "gjr_dcc"}:
            raise ValueError("Unsupported hedge method")
        for changes in self.flag_adjustments.values():
            if set(changes) - set(self.hedges) or any(not math.isfinite(v) or abs(v) > self.hedge_band for v in changes.values()):
                raise ValueError("Flag adjustments must name hedges and stay within the band")


def load_config(path=None):
    path = Path(path) if path else Path(__file__).with_name("config.yaml")
    return Settings(**yaml.safe_load(path.read_text(encoding="utf-8")))


def config_hash(config):
    payload = json.dumps(asdict(config), sort_keys=True, separators=(",", ":"), allow_nan=False)
    return sha256(payload.encode()).hexdigest()


def freeze_config(config, path):
    """Exclusive creation: never silently replace a previous preregistration."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as out:
        json.dump({"sha256": config_hash(config), "config": asdict(config), "status": "PROVISIONAL"}, out, indent=2)
