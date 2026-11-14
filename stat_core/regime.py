"""Causal statistical diagnostics. No fitted adjustment direction is assumed."""

from .timing import history_asof


def statistical_flags(returns, decision_at, equity_column="equity", oil_column="USO"):
    history = history_asof(returns, decision_at, [equity_column, oil_column], 84)
    vol = history[equity_column].rolling(21).std()
    # Today's volatility is compared against PRIOR observations only.
    comparison = vol.iloc[:-1].tail(756).dropna()
    corr = history[equity_column].rolling(63).corr(history[oil_column])
    prior_corr = corr.iloc[:-1].tail(252).dropna()
    flags = []
    if len(comparison) >= 63 and vol.iloc[-1] > comparison.quantile(.8):
        flags.append("high_vol")
    if len(prior_corr) and corr.iloc[-1] < prior_corr.mean():
        flags.append("oil_correlation_drop")
    return {"flags": flags, "volatility_21d": float(vol.iloc[-1]), "correlation_63d": float(corr.iloc[-1]),
            "volatility_reference_count": len(comparison), "correlation_reference_count": len(prior_corr),
            "provisional": True}
