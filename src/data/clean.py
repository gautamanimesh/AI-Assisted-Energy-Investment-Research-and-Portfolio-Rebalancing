"""Clean raw prices into aligned returns. Run from project root:  python -m src.data.clean

Inputs : data/raw/prices_adj_close.csv, data/raw/fred_macro.csv (optional)
Outputs: data/processed/prices_clean.csv, returns.csv, sleeve_returns.csv, macro_daily.csv, clean_report.txt
"""
import logging
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parents[2]
RAW, PROC = ROOT / "data" / "raw", ROOT / "data" / "processed"
MAX_MISSING = 0.20     # drop tickers missing more than 20% of days
FFILL_LIMIT = 3        # fill gaps of at most 3 days (holidays); longer gaps stay missing

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
log = logging.getLogger("clean")

# Pairing of equity groups with the ETF groups that should hedge them
PAIRS = {
    "energy": (["energy"], ["energy"]),
    "metals": (["metals"], ["precious_metals", "industrial_metals"]),
    "agriculture": (["agriculture"], ["agriculture"]),
}


def load_cfg():
    return yaml.safe_load(open(ROOT / "config" / "universe.yaml"))


def build_sleeves(rets, cfg):
    """Equal-weight daily return of each equity group and each ETF group (simple baseline)."""
    out = {}
    for name, (eq_groups, etf_groups) in PAIRS.items():
        eq = [t for g in eq_groups for t in cfg["equities"].get(g, []) if t in rets.columns]
        etf = [t for g in etf_groups for t in cfg["commodity_etfs"].get(g, []) if t in rets.columns]
        if eq:
            out[f"{name}_equities"] = rets[eq].mean(axis=1)
        if etf:
            out[f"{name}_etfs"] = rets[etf].mean(axis=1)
    return pd.DataFrame(out)


def main():
    PROC.mkdir(parents=True, exist_ok=True)
    cfg = load_cfg()
    px = pd.read_csv(RAW / "prices_adj_close.csv", index_col=0, parse_dates=True).sort_index()
    report = [f"Raw price panel: {px.shape[0]} days x {px.shape[1]} tickers"]

    miss = px.isna().mean()
    dropped = miss[miss > MAX_MISSING].index.tolist()
    if dropped:
        report.append(f"Dropped (>{MAX_MISSING:.0%} missing): {dropped}")
    px = px.drop(columns=dropped)

    px = px.ffill(limit=FFILL_LIMIT)
    px = px[px.notna().sum(axis=1) >= 0.8 * px.shape[1]]  # keep days where most tickers trade
    rets = np.log(px).diff().iloc[1:]
    # Flag extreme days instead of silently deleting them (e.g. April 2020 USO)
    extreme = (rets.abs() > 0.25).sum()
    extreme = extreme[extreme > 0]
    if len(extreme):
        report.append(f"Days with |log return| > 25% (kept, check manually): {extreme.to_dict()}")

    sleeves = build_sleeves(rets, cfg)
    px.to_csv(PROC / "prices_clean.csv")
    rets.to_csv(PROC / "returns.csv")
    sleeves.to_csv(PROC / "sleeve_returns.csv")

    fred_path = RAW / "fred_macro.csv"
    if fred_path.exists():
        macro = pd.read_csv(fred_path, index_col=0, parse_dates=True).sort_index()
        macro = macro.reindex(px.index).ffill(limit=5)
        macro.to_csv(PROC / "macro_daily.csv")
        report.append(f"Macro aligned: {list(macro.columns)}")
    else:
        report.append("No FRED file found; stress tests will be skipped.")

    report.append(f"Clean returns: {rets.shape[0]} days, {rets.index.min().date()} to {rets.index.max().date()}")
    report.append(f"Sleeve series: {list(sleeves.columns)}")
    (PROC / "clean_report.txt").write_text("\n".join(report))
    print("\n".join(report))


if __name__ == "__main__":
    main()