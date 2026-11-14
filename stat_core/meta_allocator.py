"""Trust from already-matured direction forecasts; never contemporaneous outcomes."""

import numpy as np
from .timing import utc


def trust_scores(agent_ids, outcomes, decision_at, min_observations=20):
    grouped = {agent: [] for agent in agent_ids}
    for item in outcomes:
        if utc(item.matured_at) <= utc(item.predicted_at):
            raise ValueError("Calibration outcomes must mature after prediction")
        if not 0 <= item.probability_up <= 1 or not isinstance(item.realized_up, bool):
            raise ValueError("Invalid probability or realized direction")
        # Strictly prior outcomes, not outcomes arriving at this decision time.
        if item.agent_id in grouped and utc(item.matured_at) < utc(decision_at):
            grouped[item.agent_id].append(item)
    result = {}
    for agent, observations in grouped.items():
        if len(observations) < min_observations:
            result[agent] = 1.0
            continue
        observations = sorted(observations, key=lambda o: utc(o.matured_at))[-100:]
        p = np.array([o.probability_up for o in observations])
        y = np.array([o.realized_up for o in observations], dtype=float)
        brier = np.mean((p - y)**2)
        hit = np.mean((p >= .5) == y)
        # PROVISIONAL bounded reliability proxy, not calibrated uncertainty.
        result[agent] = float(np.clip((.25 / max(brier, .05)) * (hit / .5), .25, 2.0))
    return result


def view_matrices(view_set, assets, trust, horizon_days, omega_floor):
    p, q, variances = [], [], []
    for view in view_set.views:
        p.append([view.assets.get(name, 0) for name in assets])
        q.append(view.expected_return / horizon_days)
        # Convert spread of cumulative MEAN forecasts to daily mean units.
        # Std is divided by trust; Omega is variance, so square afterwards.
        daily_std = view.sample_std / horizon_days / trust[view.agent_id]
        variances.append(max(daily_std**2, omega_floor) * (1 + view_set.disagreement))
    return np.asarray(p).reshape(-1, len(assets)), np.asarray(q), np.diag(variances)
