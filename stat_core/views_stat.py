"""Offline statistical-view adapter. Economic series require upstream release times."""

import numpy as np
from .interfaces import View, ViewSet
from .timing import history_asof, utc


def momentum_views(returns, decision_at, assets, horizon_days=21):
    """12-1 momentum: trailing 252 sessions, exclude the most recent 21.

    PROVISIONAL mapping: mean daily excess return projected over the requested
    horizon. Dispersion is the sampling uncertainty of that historical mean.
    It is a transparent baseline, not a calibrated forward-return forecast.
    """
    history = history_asof(returns, decision_at, assets, 252).iloc[-252:-21]
    views = []
    for asset in assets:
        sample = history[asset]
        views.append(View(view_id=f"momentum:{asset}:{utc(decision_at).isoformat()}", agent_id="momentum",
                          assets={asset: 1.0}, expected_return=float(sample.mean() * horizon_days),
                          sample_std=float(sample.std(ddof=1) / np.sqrt(len(sample)) * horizon_days),
                          horizon_days=horizon_days, available_at=utc(decision_at).isoformat(),
                          evidence_ids=[f"returns:{asset}:{history.index[0].isoformat()}:{history.index[-1].isoformat()}"],
                          evidence_available_at=[history.index[-1].isoformat()], gate_passed=True))
    return ViewSet(available_at=utc(decision_at).isoformat(), views=views)
