"""Hedge analysis between equity sleeves and commodity ETF sleeves.
Run from project root (after clean.py):  python -m src.portfolio.hedge

For each commodity group (energy, metals, agriculture) it reports:
  - full-sample correlation and hedge ratio (beta of equities on the ETF sleeve)
  - rolling 60-day correlation (chart)
  - calm vs stress correlation (stress = VIX above its 80th percentile) with a Fisher z-test
  - hedge effectiveness = 1 - Var(equity - beta*ETF) / Var(equity), in and out of sample
Outputs go to data/processed/ and docs/.
"""
import math
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
PROC, DOCS = ROOT / "data" / "processed", ROOT / "docs"
WINDOW = 60


def norm_sf(z):
    return 0.5 * math.erfc(z / math.sqrt(2))


def fisher_test(r1, n1, r2, n2):
    """Two-sided test that two correlations are equal. Ignores autocorrelation, so p-values are approximate."""
    z1, z2 = np.arctanh(r1), np.arctanh(r2)
    se = math.sqrt(1 / (n1 - 3) + 1 / (n2 - 3))
    z = (z2 - z1) / se
    return z, 2 * norm_sf(abs(z))


def hedge_effectiveness(eq, etf, beta):
    resid = eq - beta * etf
    return 1 - resid.var() / eq.var()


def analyze(sleeves, vix=None):
    rows = []
    for g in ["energy", "metals", "agriculture"]:
        e, c = f"{g}_equities", f"{g}_etfs"
        if e not in sleeves or c not in sleeves:
            continue
        d = sleeves[[e, c]].dropna()
        if len(d) < 250:
            continue
        beta = d[e].cov(d[c]) / d[c].var()
        corr = d[e].corr(d[c])
        # out-of-sample: estimate beta on first half, evaluate on second half
        half = len(d) // 2
        beta_is = d[e][:half].cov(d[c][:half]) / d[c][:half].var()
        he_is = hedge_effectiveness(d[e][:half], d[c][:half], beta_is)
        he_oos = hedge_effectiveness(d[e][half:], d[c][half:], beta_is)
        row = {"group": g, "days": len(d), "corr": corr, "beta": beta,
               "hedge_eff_in_sample": he_is, "hedge_eff_out_of_sample": he_oos}
        if vix is not None:
            v = vix.reindex(d.index).ffill()
            stress = v > v.quantile(0.8)
            calm_c, stress_c = d[~stress][e].corr(d[~stress][c]), d[stress][e].corr(d[stress][c])
            z, p = fisher_test(calm_c, int((~stress).sum()), stress_c, int(stress.sum()))
            row.update({"corr_calm": calm_c, "corr_stress": stress_c, "fisher_z": z, "p_value": p})
        rows.append(row)
    return pd.DataFrame(rows).set_index("group")


def plot_rolling(sleeves):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(10, 4.5))
    for g in ["energy", "metals", "agriculture"]:
        e, c = f"{g}_equities", f"{g}_etfs"
        if e in sleeves and c in sleeves:
            sleeves[e].rolling(WINDOW).corr(sleeves[c]).plot(ax=ax, label=g)
    ax.axhline(0, color="gray", lw=0.8)
    ax.set_title(f"Rolling {WINDOW}-day correlation: commodity equities vs commodity ETFs")
    ax.set_ylabel("correlation")
    ax.legend()
    fig.tight_layout()
    DOCS.mkdir(exist_ok=True)
    fig.savefig(DOCS / "rolling_correlation.png", dpi=150)


def main():
    sleeves = pd.read_csv(PROC / "sleeve_returns.csv", index_col=0, parse_dates=True)
    vix = None
    macro = PROC / "macro_daily.csv"
    if macro.exists():
        m = pd.read_csv(macro, index_col=0, parse_dates=True)
        vix = m["VIXCLS"] if "VIXCLS" in m else None
    res = analyze(sleeves, vix)
    res.round(3).to_csv(PROC / "hedge_summary.csv")
    print(res.round(3).to_string())
    plot_rolling(sleeves)
    print("Saved data/processed/hedge_summary.csv and docs/rolling_correlation.png")


if __name__ == "__main__":
    main()