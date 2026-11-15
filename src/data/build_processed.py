"""Build data/processed/ from raw snapshots, then write data/catalog.csv and the
generated table inside data/DATA_INDEX.md.

Usage (from the repo root):
    python -m src.data.build_processed                    # latest snapshot of each source
    python -m src.data.build_processed --snapshot 2026-11-14

Raw files are only read. Processed files are derived, so a rebuild replaces them;
_build_manifest.json records which raw snapshots and which script version made them.
Every time-series file carries an `available_at` column (UTC, ISO 8601): the earliest
moment the value was public. See "Timing rules" in data/DATA_INDEX.md.
"""
import argparse
import hashlib
import io
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import yaml
from pandas.tseries.holiday import USFederalHolidayCalendar

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
RAW, PROC = DATA / "raw", DATA / "processed"
REGISTRY = ROOT / "config" / "data_sources.yaml"
NY = "America/New_York"


# ---------------------------------------------------------------- helpers
def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def latest_snapshot(source, requested=None):
    folders = sorted(p.name for p in (RAW / source).iterdir() if p.is_dir() and not p.name.endswith(".partial"))
    if not folders:
        raise FileNotFoundError(f"No raw snapshot for {source}; run src.data.snapshot_pull first")
    if requested:
        if requested not in folders:
            raise FileNotFoundError(f"{source} has no snapshot {requested}; have {folders}")
        return RAW / source / requested
    return RAW / source / folders[-1]


def ny_time(dates, hour, minute=0):
    """Local New York wall-clock time on each date, converted to UTC."""
    local = pd.DatetimeIndex(pd.to_datetime(dates)).normalize() + pd.Timedelta(hours=hour, minutes=minute)
    return local.tz_localize(NY).tz_convert("UTC")


def iso(stamps):
    return pd.DatetimeIndex(stamps).strftime("%Y-%m-%dT%H:%M:%SZ")


class Calendar:
    """US federal holidays plus one-off closures; used only for public-release timing."""

    def __init__(self, extra):
        holidays = USFederalHolidayCalendar().holidays("2000-01-01", "2040-12-31")
        self.holidays = set(holidays.normalize()) | {pd.Timestamp(d) for d in extra}

    def is_business(self, day):
        return day.weekday() < 5 and day.normalize() not in self.holidays

    def next_business(self, day, strictly_after=True):
        day = day.normalize() + pd.Timedelta(days=1 if strictly_after else 0)
        while not self.is_business(day):
            day += pd.Timedelta(days=1)
        return day


def release_times(dates, rule, cal):
    """Earliest public time for values dated `dates` under a named release rule."""
    dates = pd.DatetimeIndex(pd.to_datetime(dates)).normalize()
    if rule == "market_close":            # NYSE close; early-close days are still stamped 16:00 (later = safe)
        return ny_time(dates, 16)
    if rule == "cboe_close":
        return ny_time(dates, 16, 15)
    if rule == "daily_price":             # NYMEX settles ~14:30 ET; spot assessments end of day
        return ny_time(dates, 17)
    if rule == "futures_close":           # Yahoo continuous futures bar; CME day session ends 17:00 ET
        return ny_time(dates, 18)
    if rule == "fed_h15":                 # H.15 posts the previous business day's rates at 16:15 ET
        return ny_time([cal.next_business(d) for d in dates], 16, 15)
    if rule == "fed_h10_weekly":          # H.10 posts the previous week's daily values on Monday 16:15 ET
        mondays = [d + pd.Timedelta(days=7 - d.weekday()) for d in dates]
        return ny_time([cal.next_business(m, strictly_after=False) for m in mondays], 16, 15)
    if rule in ("eia_wpsr", "eia_wngsr"):
        if (dates.weekday != 4).any():
            raise ValueError(f"EIA weekly period dates must be Fridays: {dates[dates.weekday != 4][:5]}")
        offset, hour, minute = (5, 10, 30) if rule == "eia_wpsr" else (6, 10, 30)
        out = []
        for d in dates:
            monday = d + pd.Timedelta(days=3)
            week = [monday + pd.Timedelta(days=k) for k in range(4)]          # Mon..Thu of release week
            if any(not cal.is_business(x) for x in week):
                day = cal.next_business(monday + pd.Timedelta(days=4), strictly_after=False)  # Friday or later
                out.append(ny_time([day], 12)[0])
            else:
                out.append(ny_time([d + pd.Timedelta(days=offset)], hour, minute)[0])
        return pd.DatetimeIndex(out)
    raise ValueError(f"Unknown release rule {rule}")


def write_csv(frame, relpath, **kwargs):
    path = PROC / relpath
    path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(path, float_format="%.10g", lineterminator="\n", **kwargs)
    return path


# ---------------------------------------------------------------- market (Yahoo)
def build_market(reg, snap, cal, checks):
    groups = reg["yfinance"]["groups"]
    futures = groups["futures_front_month"]
    group_of = {t: g for g, ts in groups.items() for t in ts}
    listed = [t for g, ts in groups.items() if g != "futures_front_month" for t in ts]
    raw = pd.read_parquet(snap / "prices_daily.parquet")
    if raw.duplicated(["date", "ticker"]).any():
        raise ValueError("Duplicate (date, ticker) rows in raw prices")

    def panel(field, tickers):
        return raw[raw.ticker.isin(tickers)].pivot(index="date", columns="ticker", values=field).reindex(columns=tickers)

    # NYSE calendar = SPY trading days (futures trade on some NYSE holidays; they get their own file).
    calendar = panel("adj_close", ["SPY"]).dropna().index
    adj = panel("adj_close", listed).reindex(calendar)
    close = panel("close", listed).reindex(calendar)
    adj_open = (panel("open", listed) * panel("adj_close", listed) / panel("close", listed)).reindex(calendar)
    volume = panel("volume", listed).reindex(calendar)

    masked = []
    for key, reason in (reg.get("bad_prints") or {}).items():
        ticker, day = key.split("|")
        day = pd.Timestamp(day)
        if day not in adj.index or pd.isna(adj.at[day, ticker]):
            raise ValueError(f"bad_prints entry {key} not found in data")
        adj.at[day, ticker] = adj_open.at[day, ticker] = np.nan
        masked.append(key)

    coverage = []
    for t in listed:
        s = panel("adj_close", [t])[t].reindex(calendar)
        first, last = s.first_valid_index(), s.last_valid_index()
        missing = int(s.loc[first:last].isna().sum())
        coverage.append({"ticker": t, "group": group_of[t], "first_date": first.date(), "last_date": last.date(),
                         "trading_days": int(s.loc[first:last].notna().sum()), "missing_days_in_life": missing})
        if missing:
            raise ValueError(f"{t} has {missing} missing NYSE days within its life; inspect before building")
    returns = adj.pct_change(fill_method=None)
    returns = returns.iloc[1:]

    jumps = []
    explained = reg.get("known_jumps") or {}
    threshold = reg["jump_review_threshold"]
    broad = (returns.abs() > 0.10).sum(axis=1)       # same-day context helps a reviewer tell news from bad data
    for (day, ticker), value in returns.stack().items():
        if abs(value) > threshold:
            key = f"{ticker}|{day.date()}"
            status = "explained_real_move" if key in explained else "unreviewed"
            nxt = returns[ticker].shift(-1).get(day)
            jumps.append({"date": day.date(), "ticker": ticker, "simple_return": value, "status": status,
                          "next_day_return": nxt, "spy_same_day": returns.at[day, "SPY"],
                          "tickers_over_10pct_same_day": int(broad[day]), "note": explained.get(key, "")})
    for key in masked:
        ticker, day = key.split("|")
        jumps.append({"date": pd.Timestamp(day).date(), "ticker": ticker, "simple_return": np.nan,
                      "status": "bad_print_masked", "note": reg["bad_prints"][key]})
    for key, note in (reg.get("actions_to_check") or {}).items():
        ticker, day = key.split("|")
        jumps.append({"date": pd.Timestamp(day).date(), "ticker": ticker, "simple_return": np.nan,
                      "status": "corporate_action_to_check", "note": note})
    jump_log = pd.DataFrame(jumps).sort_values(["date", "ticker"])

    stamp = iso(release_times(calendar, "market_close", cal))
    for frame in (adj, adj_open, close, volume):
        frame.index = frame.index.strftime("%Y-%m-%d")
        frame.index.name = "date"
    returns.insert(0, "available_at", iso(release_times(returns.index, "market_close", cal)))
    returns.index = returns.index.strftime("%Y-%m-%d")
    returns.index.name = "date"
    adj.insert(0, "available_at", stamp)
    adj_open.insert(0, "available_at", stamp)
    volume.insert(0, "available_at", stamp)

    actions = raw[(raw.dividends != 0) | (raw.stock_splits != 0)][["date", "ticker", "dividends", "stock_splits"]]
    actions = actions.rename(columns={"dividends": "dividend_per_share", "stock_splits": "split_factor"})
    actions["date"] = actions.date.dt.strftime("%Y-%m-%d")

    fut = panel("close", futures).dropna(how="all")
    fut.insert(0, "available_at", iso(release_times(fut.index, "futures_close", cal)))
    fut.index = fut.index.strftime("%Y-%m-%d")
    fut.index.name = "date"

    write_csv(adj, "market/prices_adj_close.csv")
    write_csv(adj_open, "market/prices_adj_open.csv")
    write_csv(volume, "market/volume.csv")
    write_csv(returns, "market/returns_daily.csv")
    write_csv(actions.sort_values(["date", "ticker"]), "market/corporate_actions.csv", index=False)
    write_csv(pd.DataFrame(coverage), "market/instrument_coverage.csv", index=False)
    write_csv(jump_log, "market/jump_log.csv", index=False)
    write_csv(fut, "market/futures_front_month_close.csv")
    checks["market"] = {"nyse_days": len(calendar), "tickers": len(listed), "masked_bad_prints": masked,
                        "unreviewed_jumps": int((jump_log.status == "unreviewed").sum())}

    # ---- Hedging-engine input (stat_core Input A): only the configured 13, from their common start, no gaps.
    universe = reg["hedging_engine_universe"]["equities"] + reg["hedging_engine_universe"]["hedges"]
    engine = returns[["available_at"] + universe].dropna(subset=universe, how="any")
    first = engine.index[0]
    tail = returns.loc[first:, universe]
    if tail.isna().any().any():
        raise ValueError("Hedging-engine universe has missing returns after its common start")
    too_big = [f"{t}|{d}" for (d, t), v in tail.stack().items() if abs(v) > 0.40 and f"{t}|{d}" not in explained]
    if too_big:
        raise ValueError(f"Unexplained |return| > 40% in hedging-engine universe: {too_big}")
    engine = engine.reset_index(drop=True)
    write_csv(engine, "hedging_engine/returns.csv", index=False)
    checks["hedging_engine"] = {"rows": len(engine), "first_return_date": first, "last_return_date": returns.index[-1],
                                "columns": universe}
    return calendar


# ---------------------------------------------------------------- EIA
def read_eia(path):
    sheet = pd.read_excel(path, sheet_name="Data 1", header=None, engine="xlrd")
    data = sheet.iloc[3:, :2].dropna()
    return pd.Series(pd.to_numeric(data[1]).to_numpy(), index=pd.to_datetime(data[0]).dt.normalize())


def build_eia(reg, snap, cal, checks):
    specs = reg["eia"]
    series = {s["name"]: read_eia(snap / f"{s['id']}{s['freq']}.xls") for s in specs}
    daily = [s["name"] for s in specs if s["freq"] == "d"]
    wpsr = [s["name"] for s in specs if s["release"] == "eia_wpsr"]
    wngsr = [s["name"] for s in specs if s["release"] == "eia_wngsr"]

    prices = pd.DataFrame({n: series[n] for n in daily}).sort_index()
    prices = prices.loc[prices.index >= reg["snapshot_start"]]
    holiday_rows = int(sum(d.normalize() in cal.holidays for d in prices.index))

    derived = pd.DataFrame(index=prices.index)
    # 3-2-1 crack (USD/bbl of crude): (2 gasoline + 1 distillate - 3 crude) / 3, products converted at 42 gal/bbl.
    derived["crack_321_nyh_spot"] = (2 * 42 * prices.nyh_conv_gasoline_spot + 42 * prices.nyh_ulsd_spot - 3 * prices.wti_spot) / 3
    for name, c1, c2 in [("wti", "wti_fut_c1", "wti_fut_c2"), ("ng", "ng_fut_c1", "ng_fut_c2")]:
        derived[f"{name}_c1_minus_c2"] = prices[c1] - prices[c2]
        positive = (prices[c1] > 0) & (prices[c2] > 0)
        derived[f"{name}_log_c1_over_c2"] = np.log(prices[c1].where(positive) / prices[c2].where(positive))
    derived = derived.dropna(how="all")

    def stamp(frame, rule, time_name):
        frame = frame.copy()
        frame.insert(0, "available_at", iso(release_times(frame.index, rule, cal)))
        frame.index = frame.index.strftime("%Y-%m-%d")
        frame.index.name = time_name
        return frame

    weekly_p = pd.DataFrame({n: series[n] for n in wpsr}).sort_index()
    weekly_g = pd.DataFrame({n: series[n] for n in wngsr}).sort_index()
    write_csv(stamp(prices, "daily_price", "date"), "eia/prices_daily.csv")
    write_csv(stamp(derived, "daily_price", "date"), "eia/derived_daily.csv")
    write_csv(stamp(weekly_p, "eia_wpsr", "period_end"), "eia/weekly_petroleum.csv")
    write_csv(stamp(weekly_g, "eia_wngsr", "period_end"), "eia/weekly_gas_storage.csv")
    last = {n: str(s.index.max().date()) for n, s in series.items()}
    stale = sorted(n for n, d in last.items() if pd.Timestamp(d) < pd.Timestamp(snap.name) - pd.Timedelta(days=30))
    checks["eia"] = {"last_dates": last, "stale_series_over_30d": stale,
                     "daily_rows_on_federal_holidays": holiday_rows}


# ---------------------------------------------------------------- FRED
def build_fred(reg, snap, cal, checks):
    rows = []
    for spec in reg["fred"]:
        frame = pd.read_csv(snap / f"{spec['id']}.csv", parse_dates=["observation_date"]).dropna()
        frame = frame[frame.observation_date >= reg["snapshot_start"]]
        rows.append(pd.DataFrame({
            "series_id": spec["id"], "name": spec["name"], "unit": spec["unit"],
            "date": frame.observation_date.dt.strftime("%Y-%m-%d").to_numpy(),
            "value": frame[spec["id"]].to_numpy(),
            "available_at": iso(release_times(frame.observation_date, spec["release"], cal))}))
    out = pd.concat(rows, ignore_index=True)
    write_csv(out, "fred/observations.csv", index=False)
    checks["fred"] = {s: str(g.date.max()) for s, g in out.groupby("series_id")}


# ---------------------------------------------------------------- catalog + index
PROCESSED_INFO = {
    "market/prices_adj_close.csv": ("Adjusted close (splits + dividends), NYSE days, all listed tickers", "date", "market_close"),
    "market/prices_adj_open.csv": ("Open on the adjusted-close basis (open x adj_close / close)", "date", "market_close"),
    "market/volume.csv": ("Share volume as reported by Yahoo", "date", "market_close"),
    "market/returns_daily.csv": ("Daily simple returns from adjusted close; NaN before inception and after masked bad prints", "date", "market_close"),
    "market/corporate_actions.csv": ("Dividends and split factors (Yahoo); spin-offs can appear as splits", "date", "event"),
    "market/instrument_coverage.csv": ("Per ticker: group, first/last date, trading days, gaps", "-", "-"),
    "market/jump_log.csv": ("Moves above the review threshold, masked bad prints and corporate actions to check", "date", "-"),
    "market/futures_front_month_close.csv": ("Yahoo continuous front-month futures closes (CL, BZ, NG, RB, HO); roll jumps, CME calendar", "date", "futures_close"),
    "hedging_engine/returns.csv": ("stat_core Input A: available_at + 11 equities + USO, UNG simple returns, no gaps", "available_at", "market_close"),
    "eia/prices_daily.csv": ("EIA daily spot and NYMEX futures prices (futures end 2024-04-05)", "date", "daily_price"),
    "eia/derived_daily.csv": ("3-2-1 NYH spot crack spread; WTI and NG contract 1 vs 2 slopes", "date", "daily_price"),
    "eia/weekly_petroleum.csv": ("Weekly Petroleum Status Report stocks, production, refinery use", "period_end", "eia_wpsr"),
    "eia/weekly_gas_storage.csv": ("Weekly Lower-48 working gas in storage", "period_end", "eia_wngsr"),
    "fred/observations.csv": ("FRED macro series in long format, one row per series and date", "date", "per series"),
}


def file_range(path, time_column):
    if time_column in ("-",) or path.suffix != ".csv":
        return None, None
    frame = pd.read_csv(path, usecols=[time_column])
    return str(frame[time_column].min())[:10], str(frame[time_column].max())[:10]


def build_catalog(snaps, built_at):
    rows = []
    for source, snap in snaps.items():
        meta = json.loads((snap / "_meta.json").read_text(encoding="utf-8"))
        for name, info in meta["files"].items():
            first = info.get("first") or (min(v["first"] for v in info["tickers"].values()) if "tickers" in info else None)
            last = info.get("last") or (max(v["last"] for v in info["tickers"].values()) if "tickers" in info else None)
            rows.append({"path": (snap / name).relative_to(ROOT).as_posix(), "layer": "raw", "source": source,
                         "description": info.get("description") or info.get("notes", ""),
                         "series_or_tickers": info.get("series_id") or f"{len(info.get('tickers', {}))} tickers",
                         "time_column": "date", "availability_rule": "see processed", "rows": info["rows"],
                         "first": first, "last": last, "retrieved_or_built_at": meta["retrieved_at_utc"],
                         "built_from": info.get("url", "yfinance"), "bytes": info["bytes"], "sha256": info["sha256"]})
    for rel, (description, time_column, rule) in PROCESSED_INFO.items():
        path = PROC / rel
        frame = pd.read_csv(path, nrows=0)
        first, last = file_range(path, time_column)
        rows.append({"path": path.relative_to(ROOT).as_posix(), "layer": "processed", "source": rel.split("/")[0],
                     "description": description, "series_or_tickers": f"{len(frame.columns)} columns",
                     "time_column": time_column, "availability_rule": rule,
                     "rows": sum(1 for _ in path.open(encoding="utf-8")) - 1, "first": first, "last": last,
                     "retrieved_or_built_at": built_at,
                     "built_from": ", ".join(s.relative_to(ROOT).as_posix() for s in snaps.values()),
                     "bytes": path.stat().st_size, "sha256": sha256(path)})
    catalog = pd.DataFrame(rows)
    catalog.to_csv(DATA / "catalog.csv", index=False, lineterminator="\n")
    return catalog


def refresh_index_table(catalog):
    index = DATA / "DATA_INDEX.md"
    text = index.read_text(encoding="utf-8")
    start, end = "<!-- CATALOG:START -->", "<!-- CATALOG:END -->"
    if start not in text or end not in text:
        raise ValueError("DATA_INDEX.md lacks the CATALOG markers")
    lines = ["| Path | Layer | Rows | First | Last | What |", "|---|---|---:|---|---|---|"]
    for row in catalog.itertuples():
        what = row.description if row.layer == "processed" else row.series_or_tickers
        lines.append(f"| `{row.path}` | {row.layer} | {row.rows:,} | {row.first or ''} | {row.last or ''} | {what} |")
    block = start + "\n" + "\n".join(lines) + "\n" + end
    text = text[:text.index(start)] + block + text[text.index(end) + len(end):]
    index.write_text(text, encoding="utf-8", newline="\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--snapshot", help="YYYY-MM-DD raw snapshot to use for every source (default: latest each)")
    args = parser.parse_args()
    reg = yaml.safe_load(REGISTRY.read_text(encoding="utf-8"))
    cal = Calendar(reg.get("extra_federal_closures", []))
    snaps = {s: latest_snapshot(s, args.snapshot) for s in ("yfinance", "eia", "fred")}
    checks = {}
    build_market(reg, snaps["yfinance"], cal, checks)
    build_eia(reg, snaps["eia"], cal, checks)
    build_fred(reg, snaps["fred"], cal, checks)
    built_at = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    manifest = {"built_at_utc": built_at, "raw_snapshots": {k: v.relative_to(ROOT).as_posix() for k, v in snaps.items()},
                "script_sha256": sha256(__file__), "registry_sha256": sha256(REGISTRY), "checks": checks}
    # LF on every OS: processed/ is kept byte-exact in git.
    (PROC / "_build_manifest.json").write_text(json.dumps(manifest, indent=2, default=str), encoding="utf-8", newline="\n")
    catalog = build_catalog(snaps, built_at)
    refresh_index_table(catalog)
    print(json.dumps(checks, indent=2, default=str))


if __name__ == "__main__":
    main()
