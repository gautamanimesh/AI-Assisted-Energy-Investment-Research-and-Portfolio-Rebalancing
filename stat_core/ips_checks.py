"""Independent numerical checks, returned as pass/reason records."""

import numpy as np


def check_proposal(weights, h, base_h, exposures, current, groups, config, initial_allocation=False):
    positions = np.r_[weights, -h]
    turnover = float(np.abs(positions - current).sum())
    tolerance = 1e-6
    low = np.minimum((1 - config.hedge_band) * base_h, (1 + config.hedge_band) * base_h)
    high = np.maximum((1 - config.hedge_band) * base_h, (1 + config.hedge_band) * base_h)
    rules = {
        "finite": (bool(np.isfinite(positions).all()), "All proposed positions must be finite"),
        "equity_budget": (bool(abs(weights.sum() - 1) <= tolerance), "Equity sleeve must sum to one"),
        "long_only": (bool(np.min(weights) >= -tolerance), "Equities must be long only"),
        "name_cap": (bool(np.max(weights) <= config.name_cap + tolerance), f"Each equity <= {config.name_cap:.0%}"),
        "subsector_cap": (bool(all(sum(weights[i] for i, g in enumerate(groups) if g == group) <= config.subsector_cap + tolerance for group in set(groups))), f"Each subsector <= {config.subsector_cap:.0%}"),
        "net_beta": (bool(np.max(np.abs(exposures @ weights - h)) <= config.net_beta_cap + tolerance), f"Absolute net commodity betas <= {config.net_beta_cap}"),
        "hedge_band": (bool(np.all(h >= low - tolerance) and np.all(h <= high + tolerance)), "Adjusted h must stay inside the configured band"),
        "turnover": (bool(initial_allocation or turnover <= config.turnover_cap + tolerance), "Initial funding exemption explicitly requested" if initial_allocation else f"Sum of absolute equity and hedge trades <= {config.turnover_cap:.0%}"),
    }
    return {name: {"passed": passed, "reason": reason} for name, (passed, reason) in rules.items()}
