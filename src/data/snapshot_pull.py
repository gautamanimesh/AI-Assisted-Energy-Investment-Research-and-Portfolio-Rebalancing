"""Keyless raw data snapshot: Yahoo prices, EIA history spreadsheets, FRED CSVs.

Each source is written to data/raw/<source>/<YYYY-MM-DD>/ and is never overwritten.
Files are kept exactly as the source served them (EIA .xls, FRED .csv) or, for Yahoo,
as one long Parquet table. A _meta.json beside them records the retrieval time,
URLs, row counts, date ranges and SHA-256 of every file.

Usage (from the repo root):
    python -m src.data.snapshot_pull                 # all sources
    python -m src.data.snapshot_pull --only eia      # yfinance | eia | fred
Then run:  python -m src.data.build_processed
"""
import argparse
import hashlib
import io
import json
import shutil
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import requests
import yaml

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw"
REGISTRY = ROOT / "config" / "data_sources.yaml"
HEADERS = {"User-Agent": "Mozilla/5.0 (research data pull)"}


def load_registry():
    return yaml.safe_load(REGISTRY.read_text(encoding="utf-8"))


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def now_utc():
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def fetch(url, tries=4):
    for attempt in range(tries):
        try:
            response = requests.get(url, headers=HEADERS, timeout=90)
            if response.status_code == 429:
                time.sleep(5 * (attempt + 1))
                continue
            response.raise_for_status()
            return response
        except requests.RequestException as error:
            if attempt == tries - 1:
                raise RuntimeError(f"Failed to fetch {url}: {error}") from error
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"Rate-limited on {url}")


class Snapshot:
    """Writes into <stamp>.partial, renamed to <stamp> only after every file succeeded."""

    def __init__(self, source, stamp):
        self.final = RAW / source / stamp
        if self.final.exists():
            raise FileExistsError(f"{self.final} already exists. Raw snapshots are immutable; pull on a later date.")
        self.partial = RAW / source / f"{stamp}.partial"
        if self.partial.exists():
            shutil.rmtree(self.partial)
        self.partial.mkdir(parents=True)
        self.meta = {"source": source, "snapshot": stamp, "retrieved_at_utc": now_utc(), "files": {}}

    def add(self, name, info):
        info["sha256"] = sha256(self.partial / name)
        info["bytes"] = (self.partial / name).stat().st_size
        self.meta["files"][name] = info

    def commit(self):
        self.meta["completed_at_utc"] = now_utc()
        (self.partial / "_meta.json").write_text(json.dumps(self.meta, indent=2), encoding="utf-8")
        self.partial.rename(self.final)
        print(f"Saved {self.final.relative_to(ROOT)} ({len(self.meta['files'])} files)")


# ---------------------------------------------------------------- Yahoo
def pull_yfinance(registry, stamp):
    import yfinance as yf

    snap = Snapshot("yfinance", stamp)
    snap.meta["yfinance_version"] = yf.__version__
    snap.meta["settings"] = {"auto_adjust": False, "actions": True, "start": registry["snapshot_start"]}
    tickers = [t for group in registry["yfinance"]["groups"].values() for t in group]
    frames, per_ticker = [], {}
    for ticker in tickers:
        history = yf.Ticker(ticker).history(start=registry["snapshot_start"], auto_adjust=False, actions=True)
        if history.empty:
            raise RuntimeError(f"Yahoo returned no rows for {ticker}")
        history = history.rename(columns=lambda c: c.lower().replace(" ", "_"))
        history.index = pd.DatetimeIndex(history.index.tz_convert("America/New_York").date, name="date")
        history.insert(0, "ticker", ticker)
        frames.append(history.reset_index())
        per_ticker[ticker] = {"rows": len(history), "first": str(history.index.min().date()), "last": str(history.index.max().date())}
        time.sleep(0.4)
    prices = pd.concat(frames, ignore_index=True)
    columns = ["date", "ticker", "open", "high", "low", "close", "adj_close", "volume", "dividends", "stock_splits", "capital_gains"]
    prices = prices.reindex(columns=[c for c in columns if c in prices.columns])
    prices.to_parquet(snap.partial / "prices_daily.parquet", index=False)
    snap.add("prices_daily.parquet", {"rows": len(prices), "tickers": per_ticker,
                                      "columns": list(prices.columns),
                                      "notes": "close is split-adjusted only; adj_close is split- and dividend-adjusted"})
    snap.commit()


# ---------------------------------------------------------------- EIA
def parse_eia(content):
    sheet = pd.read_excel(io.BytesIO(content), sheet_name="Data 1", header=None, engine="xlrd")
    key, description = str(sheet.iloc[1, 1]).strip(), str(sheet.iloc[2, 1]).strip()
    data = sheet.iloc[3:, :2].dropna()
    data.columns = ["date", "value"]
    return key, description, pd.to_datetime(data["date"]), pd.to_numeric(data["value"])


def pull_eia(registry, stamp):
    snap = Snapshot("eia", stamp)
    for spec in registry["eia"]:
        url = f"https://www.eia.gov/dnav/{spec['area']}/hist_xls/{spec['id']}{spec['freq']}.xls"
        name = f"{spec['id']}{spec['freq']}.xls"
        content = fetch(url).content
        (snap.partial / name).write_bytes(content)
        key, description, dates, _ = parse_eia(content)
        if key != spec["id"]:
            raise ValueError(f"{url} holds series {key}, expected {spec['id']}")
        snap.add(name, {"url": url, "series_id": key, "description": description, "rows": len(dates),
                        "first": str(dates.min().date()), "last": str(dates.max().date())})
        time.sleep(0.3)
    snap.commit()


# ---------------------------------------------------------------- FRED
def pull_fred(registry, stamp):
    snap = Snapshot("fred", stamp)
    for spec in registry["fred"]:
        url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={spec['id']}"
        name = f"{spec['id']}.csv"
        content = fetch(url).content
        (snap.partial / name).write_bytes(content)
        frame = pd.read_csv(io.BytesIO(content))
        if list(frame.columns) != ["observation_date", spec["id"]]:
            raise ValueError(f"Unexpected FRED columns for {spec['id']}: {list(frame.columns)}")
        values = frame.dropna()
        snap.add(name, {"url": url, "series_id": spec["id"], "rows": len(values),
                        "first": str(values["observation_date"].min()), "last": str(values["observation_date"].max())})
        time.sleep(0.3)
    snap.commit()


STEPS = {"yfinance": pull_yfinance, "eia": pull_eia, "fred": pull_fred}


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--only", choices=STEPS)
    args = parser.parse_args()
    registry = load_registry()
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    for name, step in STEPS.items():
        if args.only in (None, name):
            step(registry, stamp)


if __name__ == "__main__":
    main()
