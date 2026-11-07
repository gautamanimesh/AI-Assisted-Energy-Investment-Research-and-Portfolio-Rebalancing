"""Data pulling script for the commodities agent project.

Pulls: (1) prices (yfinance), (2) FRED macro, (3) EIA energy data, (4) SEC EDGAR filing index.
Everything is saved to data/raw/ with a manifest (source, time, rows) for traceability.

Usage (run from project root):
    python -m src.data.pull_data                  # pull everything
    python -m src.data.pull_data --only prices    # prices | fred | eia | edgar
"""
import argparse
import json
import logging
import os
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import requests
import yaml

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw"
CONFIG = ROOT / "config" / "universe.yaml"
MANIFEST = RAW / "manifest.json"

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("pull_data")


def load_config():
    with open(CONFIG) as f:
        return yaml.safe_load(f)


def load_env():
    """Read .env if python-dotenv is installed; otherwise use normal environment variables."""
    try:
        from dotenv import load_dotenv
        load_dotenv(ROOT / ".env")
    except ImportError:
        pass


def update_manifest(name, source, df):
    RAW.mkdir(parents=True, exist_ok=True)
    manifest = json.loads(MANIFEST.read_text()) if MANIFEST.exists() else {}
    manifest[name] = {
        "source": source,
        "pulled_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "rows": int(len(df)),
        "start": str(df.index.min()) if len(df) else None,
        "end": str(df.index.max()) if len(df) else None,
    }
    MANIFEST.write_text(json.dumps(manifest, indent=2))


def get_with_retry(url, params=None, headers=None, tries=3):
    for i in range(tries):
        try:
            r = requests.get(url, params=params, headers=headers, timeout=30)
            if r.status_code == 429:  # rate limited
                time.sleep(2 ** (i + 1))
                continue
            r.raise_for_status()
            return r
        except requests.RequestException as e:
            log.warning("request failed (%s), try %d/%d", e, i + 1, tries)
            time.sleep(2 ** i)
    raise RuntimeError(f"Failed to fetch {url}")


# ---------------------------------------------------------------- prices
def pull_prices(cfg):
    import yfinance as yf

    tickers = []
    for group in list(cfg["equities"].values()) + list(cfg["commodity_etfs"].values()):
        tickers += group
    tickers = sorted(set(tickers))
    start, end = cfg["dates"]["start"], cfg["dates"]["end"]
    log.info("Downloading %d tickers from yfinance", len(tickers))

    # auto_adjust=True gives split/dividend adjusted prices
    raw = yf.download(tickers, start=start, end=end, auto_adjust=True, progress=False)
    close = raw["Close"].dropna(how="all")
    volume = raw["Volume"].reindex(close.index)

    missing = [t for t in tickers if t not in close.columns or close[t].dropna().empty]
    if missing:
        log.warning("No data for: %s", missing)

    close.to_csv(RAW / "prices_adj_close.csv")
    volume.to_csv(RAW / "prices_volume.csv")
    update_manifest("prices_adj_close", "yfinance (adjusted close)", close)

    # Simple data-quality report: missing share and largest 1-day move per ticker
    rets = close.pct_change()
    qc = pd.DataFrame({
        "first_date": close.apply(lambda s: s.first_valid_index()),
        "missing_pct": close.isna().mean().round(4),
        "max_abs_1d_ret": rets.abs().max().round(4),
    })
    qc.to_csv(RAW / "prices_quality_report.csv")
    log.info("Prices saved: %s", close.shape)


# ---------------------------------------------------------------- FRED
def pull_fred(cfg):
    key = os.getenv("FRED_API_KEY")
    if not key:
        raise SystemExit("FRED_API_KEY missing. Get a free key at fred.stlouisfed.org and put it in .env")
    frames = {}
    for sid in cfg["fred_series"]:
        r = get_with_retry(
            "https://api.stlouisfed.org/fred/series/observations",
            params={
                "series_id": sid, "api_key": key, "file_type": "json",
                "observation_start": cfg["dates"]["start"],
            },
        )
        obs = r.json()["observations"]
        s = pd.Series(
            {o["date"]: pd.to_numeric(o["value"], errors="coerce") for o in obs}, name=sid
        )
        frames[sid] = s
        log.info("FRED %s: %d obs", sid, len(s))
    df = pd.DataFrame(frames)
    df.index = pd.to_datetime(df.index)
    df.to_csv(RAW / "fred_macro.csv")
    update_manifest("fred_macro", "FRED API", df)


# ---------------------------------------------------------------- EIA
def pull_eia(cfg):
    key = os.getenv("EIA_API_KEY")
    if not key:
        raise SystemExit("EIA_API_KEY missing. Get a free key at eia.gov/opendata and put it in .env")
    frames = {}
    for name, spec in cfg["eia_series"].items():
        params = {
            "api_key": key,
            "frequency": spec["frequency"],
            "data[0]": "value",
            "start": cfg["dates"]["start"],
            "sort[0][column]": "period",
            "sort[0][direction]": "asc",
            "length": 5000,
        }
        for facet, values in spec.get("facets", {}).items():
            for i, v in enumerate(values):
                params[f"facets[{facet}][{i}]"] = v
        r = get_with_retry(f"https://api.eia.gov/v2/{spec['route']}/data/", params=params)
        rows = r.json().get("response", {}).get("data", [])
        if not rows:
            log.warning("EIA %s returned no rows. Check route/facets in config.", name)
            continue
        df = pd.DataFrame(rows)
        df["period"] = pd.to_datetime(df["period"])
        df["value"] = pd.to_numeric(df["value"], errors="coerce")
        frames[name] = df.set_index("period")["value"].rename(name)
        log.info("EIA %s: %d rows", name, len(df))
    if frames:
        out = pd.concat(frames.values(), axis=1).sort_index()
        out.to_csv(RAW / "eia_energy.csv")
        update_manifest("eia_energy", "EIA Open Data API v2", out)


# ---------------------------------------------------------------- EDGAR
def pull_edgar(cfg):
    """Downloads a filing index (not full text) per equity ticker. Full text is fetched later by the RAG step."""
    ua = os.getenv("SEC_USER_AGENT")
    if not ua:
        raise SystemExit("SEC_USER_AGENT missing. Use format 'Your Name your_email@domain' in .env (SEC requires this).")
    headers = {"User-Agent": ua}

    tickers = sorted({t for grp in cfg["equities"].values() for t in grp})
    mapping = get_with_retry("https://www.sec.gov/files/company_tickers.json", headers=headers).json()
    cik_by_ticker = {v["ticker"]: str(v["cik_str"]).zfill(10) for v in mapping.values()}

    rows = []
    for t in tickers:
        cik = cik_by_ticker.get(t)
        if not cik:
            log.warning("No CIK for %s", t)
            continue
        time.sleep(0.2)  # SEC limit: 10 requests/sec
        sub = get_with_retry(f"https://data.sec.gov/submissions/CIK{cik}.json", headers=headers).json()
        recent = pd.DataFrame(sub["filings"]["recent"])
        recent = recent[recent["form"].isin(cfg["edgar"]["forms"])].head(cfg["edgar"]["max_filings_per_ticker"])
        for _, f in recent.iterrows():
            acc = f["accessionNumber"].replace("-", "")
            rows.append({
                "ticker": t, "cik": cik, "form": f["form"], "filing_date": f["filingDate"],
                "accession": f["accessionNumber"],
                "url": f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{acc}/{f['primaryDocument']}",
            })
        log.info("EDGAR %s: %d filings indexed", t, len(recent))
    df = pd.DataFrame(rows)
    df.to_csv(RAW / "edgar_filings_index.csv", index=False)
    update_manifest("edgar_filings_index", "SEC EDGAR submissions API", df.set_index("filing_date") if len(df) else df)


STEPS = {"prices": pull_prices, "fred": pull_fred, "eia": pull_eia, "edgar": pull_edgar}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", choices=STEPS.keys(), help="run one step only")
    args = ap.parse_args()

    load_env()
    RAW.mkdir(parents=True, exist_ok=True)
    cfg = load_config()
    for name, fn in STEPS.items():
        if args.only and args.only != name:
            continue
        try:
            fn(cfg)
        except SystemExit as e:  # missing key: report and continue with other steps
            log.error("%s skipped: %s", name, e)
        except Exception:
            log.exception("%s failed", name)


if __name__ == "__main__":
    main()
