"""WRDS pull for the project: RavenPack news analytics, CRSP daily, OptionMetrics implied vol.

    python -m src.data.wrds_pull explore --user <your WRDS username>      # step 1: what your account can see
    python -m src.data.wrds_pull pull --user <your WRDS username>         # step 2: everything below
    python -m src.data.wrds_pull pull --user <name> --only ravenpack      # or one source at a time

You type your WRDS password (and approve Duo) when the connection asks; nothing here stores
it. The first login offers to create a .pgpass file so later runs don't ask again.

What it pulls (spec and reasons: docs/WRDS_PULL.md):
1. RavenPack News Analytics (MUST, if Georgia Tech subscribes): every story record for the 11
   stocks and the commodities crude oil and natural gas, from 2024-09-01, relevance >= 50.
   Timestamps are to the second (UTC), so it is look-ahead safe news history.
2. CRSP daily stock file (SHOULD): prices, returns, shares and volume for the 11 stocks plus
   USO, UNG, XLE, SPY, from 2011-06-01. A second price source and market caps.
3. OptionMetrics volatility surface (OPTIONAL, if Bloomberg's implied vol fails): 30-day,
   delta-50 call implied vol for USO, UNG, XLE, from 2011-06-01.

Table names differ between WRDS versions and subscriptions, so each pull finds its tables first
(``explore`` prints them). Output goes to data/licensed/wrds/ (git-ignored). Licensed data: never
commit or upload it, and never paste RavenPack headlines into an LLM prompt; use the numeric fields.
"""
import argparse
import re
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data/licensed/wrds"
MARKET_START, NEWS_START, END = "2011-06-01", "2024-09-01", "2026-12-01"
EQUITIES = ["XOM", "CVX", "COP", "EOG", "OXY", "DVN", "EQT", "SLB", "HAL", "VLO", "MPC"]
FUNDS = ["USO", "UNG", "XLE", "SPY"]
# RavenPack entity names (used only if the ticker mapping table isn't available).
COMPANY_NAMES = {"XOM": "Exxon Mobil", "CVX": "Chevron", "COP": "ConocoPhillips", "EOG": "EOG Resources",
                 "OXY": "Occidental Petroleum", "DVN": "Devon Energy", "EQT": "EQT", "SLB": "Schlumberger|SLB",
                 "HAL": "Halliburton", "VLO": "Valero Energy", "MPC": "Marathon Petroleum"}
COMMODITIES = ["Crude Oil", "Natural Gas"]
RP_COLUMNS = ["timestamp_utc", "rp_story_id", "rp_entity_id", "entity_type", "entity_name", "relevance",
              "event_relevance", "event_sentiment_score", "event_similarity_days", "event_similarity_key",
              "topic", "group", "type", "sub_type", "category", "news_type", "source_name", "headline",
              "css", "nip", "peq", "bee", "bmq", "bam", "bca", "ber", "anl_chg", "mcq"]


def connect(user):
    import wrds  # pip install wrds
    return wrds.Connection(wrds_username=user)


def tables(db, library):
    try:
        return sorted(db.list_tables(library=library))
    except Exception as error:  # not subscribed, or no such library
        print(f"  {library}: not available ({type(error).__name__})")
        return []


def explore(db):
    """What this account can see: the libraries and tables the pulls need, with their columns."""
    OUT.mkdir(parents=True, exist_ok=True)
    lines = []
    libraries = sorted(db.list_libraries())
    lines.append("Libraries matching ravenpack/rpna/crsp/optionm:")
    for library in libraries:
        if re.search(r"raven|rpna|^crsp|optionm", library, re.I):
            names = tables(db, library)
            lines.append(f"\n[{library}] {len(names)} tables: {', '.join(names[:60])}{' ...' if len(names) > 60 else ''}")
    for library, pattern in (("crsp", r"^(dsf|dsf_v2|stocknames|stocknames_v2)$"), ("optionm", r"^(secnmd|vsurfd2025)$")):
        for name in tables(db, library):
            if re.match(pattern, name):
                columns = db.describe_table(library=library, table=name)["name"].tolist()
                lines.append(f"\n{library}.{name} columns: {', '.join(columns)}")
    for library in [l for l in libraries if re.search(r"raven|rpna", l, re.I)]:
        sample = [t for t in tables(db, library) if re.search(r"2025", t)][:3]
        for name in sample:
            columns = db.describe_table(library=library, table=name)["name"].tolist()
            lines.append(f"\n{library}.{name} columns: {', '.join(columns)}")
    text = "\n".join(lines)
    (OUT / "wrds_catalog.txt").write_text(text, encoding="utf-8")
    print(text)
    print(f"\nSaved: {OUT / 'wrds_catalog.txt'} (send this file if a pull can't find its tables)")


# ------------------------------------------------------------------ RavenPack

def ravenpack_library(db):
    candidates = [l for l in db.list_libraries() if re.search(r"raven|rpna", l, re.I)]
    if not candidates:
        raise RuntimeError("No RavenPack library on this account: Georgia Tech may not subscribe. Use Bloomberg 03 instead.")
    # Prefer the Dow Jones edition library if both exist.
    return sorted(candidates, key=lambda l: (not re.search(r"dj", l, re.I), l))[0]


def ravenpack_tables(db, library, years):
    """The yearly event tables for equities and for global macro (where commodities live)."""
    names = tables(db, library)
    chosen = []
    for year in years:
        for kind in ("equities", "global_macro"):
            hits = [n for n in names if str(year) in n and kind in n and "map" not in n]
            chosen += hits[:1]
    if not chosen:  # single-table layouts
        chosen = [n for n in names if re.search(r"rpa|rpna|event", n) and not re.search(r"map|entity", n)][:2]
    return chosen


def ravenpack_entities(db, library):
    """rp_entity_id for the 11 companies (by ticker mapping if available) and the two commodities."""
    names = tables(db, library)
    ids = {}
    mapping = next((n for n in names if re.search(r"map", n)), None)
    if mapping:
        columns = db.describe_table(library=library, table=mapping)["name"].tolist()
        if {"rp_entity_id", "data_type", "data_value"} <= set(columns):
            frame = db.raw_sql(
                f"select distinct rp_entity_id, data_value from {library}.{mapping} "
                f"where data_type = 'TICKER' and data_value in ({','.join(repr(t) for t in EQUITIES)})")
            ids.update({row.data_value: row.rp_entity_id for row in frame.itertuples()})
    return ids


def pull_ravenpack(db):
    library = ravenpack_library(db)
    years = range(int(NEWS_START[:4]), int(END[:4]) + 1)
    chosen = ravenpack_tables(db, library, years)
    if not chosen:
        raise RuntimeError(f"Found library {library} but no yearly event tables; run explore and send wrds_catalog.txt")
    ids = ravenpack_entities(db, library)
    print(f"RavenPack: {library}, tables {chosen}; mapped tickers: {sorted(ids)}")
    frames = []
    for name in chosen:
        available = db.describe_table(library=library, table=name)["name"].tolist()
        columns = [c for c in RP_COLUMNS if c in available]
        quoted = ", ".join(f'"{c}"' if c == "group" else c for c in columns)
        names = [n for t, n in COMPANY_NAMES.items() if t not in ids]
        clauses = [f"entity_name ilike '%{part}%'" for n in names for part in n.split("|")]
        clauses += [f"entity_name ilike '{c}'" for c in COMMODITIES]
        if ids:
            clauses.append(f"rp_entity_id in ({','.join(repr(i) for i in ids.values())})")
        sql = (f"select {quoted} from {library}.{name} where timestamp_utc >= '{NEWS_START}' "
               f"and timestamp_utc < '{END}'::date + 1 and relevance >= 50 and ({' or '.join(clauses)})")
        frame = db.raw_sql(sql)
        print(f"  {name}: {len(frame):,} rows")
        frames.append(frame)
    import pandas as pd
    result = pd.concat(frames, ignore_index=True).drop_duplicates()
    result.to_csv(OUT / "ravenpack_events.csv", index=False)
    summary = result.groupby("entity_name").size().sort_values(ascending=False)
    summary.to_csv(OUT / "ravenpack_entity_counts.csv")
    print(f"  saved {len(result):,} rows; per entity:\n{summary.head(20).to_string()}")


# ------------------------------------------------------------------ CRSP

def pull_crsp(db):
    names = tables(db, "crsp")
    legacy = "dsf" in names and "stocknames" in names
    tickers = ",".join(repr(t) for t in EQUITIES + FUNDS)
    if legacy:
        ids = db.raw_sql(f"select permno, ticker, comnam, namedt, nameenddt, ncusip from crsp.stocknames "
                         f"where ticker in ({tickers}) and nameenddt >= '{MARKET_START}'")
        permnos = ",".join(str(int(p)) for p in ids["permno"].unique())
        frame = db.raw_sql(f"select permno, date, prc, ret, retx, shrout, vol, cfacpr, cfacshr from crsp.dsf "
                           f"where permno in ({permnos}) and date >= '{MARKET_START}'", date_cols=["date"])
    elif "dsf_v2" in names:
        names_table = "stocknames_v2" if "stocknames_v2" in names else "stocknames"
        ids = db.raw_sql(f"select * from crsp.{names_table} where ticker in ({tickers})")
        permnos = ",".join(str(int(p)) for p in ids["permno"].unique())
        frame = db.raw_sql(f"select * from crsp.dsf_v2 where permno in ({permnos}) and dlycaldt >= '{MARKET_START}'")
    else:
        raise RuntimeError("No CRSP daily stock table found; run explore and send wrds_catalog.txt")
    # Ticker reuse: keep only the PERMNO rows whose name record covers the date (checked in the report).
    ids.to_csv(OUT / "crsp_ids.csv", index=False)
    frame.to_csv(OUT / "crsp_daily.csv", index=False)
    last = frame.iloc[:, 1].max()
    print(f"CRSP: {len(frame):,} rows for {frame['permno'].nunique()} PERMNOs, through {last}; ids in crsp_ids.csv")


# ------------------------------------------------------------------ OptionMetrics

def pull_optionmetrics(db):
    names = tables(db, "optionm")
    if not names:
        raise RuntimeError("No OptionMetrics library on this account")
    ids = db.raw_sql("select distinct secid, ticker, issuer, effect_date from optionm.secnmd "
                     "where ticker in ('USO','UNG','XLE')")
    secids = ",".join(str(int(s)) for s in ids["secid"].unique())
    yearly = sorted(n for n in names if re.match(r"vsurfd\d{4}$", n) and n[-4:] >= MARKET_START[:4])
    import pandas as pd
    frames = []
    for name in yearly:
        frames.append(db.raw_sql(f"select secid, date, days, delta, cp_flag, impl_volatility from optionm.{name} "
                                 f"where secid in ({secids}) and days = 30 and delta = 50 and cp_flag = 'C'",
                                 date_cols=["date"]))
    frame = pd.concat(frames, ignore_index=True)
    ids.to_csv(OUT / "optionmetrics_ids.csv", index=False)
    frame.to_csv(OUT / "optionmetrics_iv30.csv", index=False)
    print(f"OptionMetrics: {len(frame):,} rows from {yearly[0]}..{yearly[-1]}, through {frame['date'].max()}")


PULLS = {"ravenpack": pull_ravenpack, "crsp": pull_crsp, "optionmetrics": pull_optionmetrics}


def main():
    parser = argparse.ArgumentParser(description="WRDS pulls for the project (RavenPack, CRSP, OptionMetrics)")
    parser.add_argument("command", choices=["explore", "pull"])
    parser.add_argument("--user", required=True, help="your WRDS username")
    parser.add_argument("--only", nargs="*", choices=list(PULLS), help="pull only these sources")
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    db = connect(args.user)
    try:
        if args.command == "explore":
            explore(db)
            return
        for name in args.only or list(PULLS):
            try:
                PULLS[name](db)
            except Exception as error:  # one source failing must not stop the others
                print(f"{name}: FAILED - {type(error).__name__}: {str(error)[:300]}")
        print(f"Output folder (git-ignored): {OUT}  ({date.today()})")
    finally:
        db.close()


if __name__ == "__main__":
    main()
