"""Bloomberg pull kit: workbooks of =BDH() formulas, filled at a terminal, converted back to CSV.

Same pattern as the EIC replication kit. Python writes .xlsx files that already hold the
Bloomberg formulas; someone opens each on a terminal, waits for every cell to load, and
saves. openpyxl then reads the saved values (data_only=True) into tidy CSV.

    python -m src.data.bloomberg_kit request [--out data/bloomberg_request_<date>]
    python -m src.data.bloomberg_kit request --only 02 03 04 05 --max-blocks 4   # smaller files if a pull sticks
    python -I src/data/bloomberg_kit.py convert <folder with the saved workbooks>
    python -m src.data.bloomberg_kit check <folder>      # formulas and IDs, before the terminal

Layout of every workbook's ``data`` sheet: one block of two columns per (security, field).
    row 3  field mnemonic | dataset key (our name for the series)
    row 4  Bloomberg ID   | description
    row 5  start date     | end date
    row 6  =BDH(id, field, start, end, "Dir=V", "Dts=S")  -> date | value, spilling down
A block's field or ID is one cell, so a wrong one is a one-cell fix at the terminal.

Licensed data: the filled workbooks and every CSV made from them stay in git-ignored folders
(data/bloomberg_request*/, data/licensed/). Never commit or upload them, and don't paste raw
Bloomberg text into an LLM prompt. Treat returned workbooks as untrusted downloads: openpyxl
only, never macros; run the converter with ``python -I``.
"""
import argparse
import csv
import math
import re
import zipfile
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
END = date(2026, 12, 1)            # last full session before the pull
MARKET_START = date(2011, 6, 1)    # the engine's sample starts 2011-06-27
NEWS_START = date(2024, 9, 1)      # a year of lead-in before the clean AI window (from about Oct 2025)
EQUITIES = ["XOM", "CVX", "COP", "EOG", "OXY", "DVN", "EQT", "SLB", "HAL", "VLO", "MPC"]
PLACEHOLDERS = {-134217.7, -134217.728}  # Bloomberg fill values seen in earlier pulls

# PX_LAST is the plainest historical field on an ECO ticker: a fallback if ACTUAL_RELEASE won't load.
EIA_FIELDS = (("actual", "ACTUAL_RELEASE"), ("px_last", "PX_LAST"), ("survey_median", "BN_SURVEY_MEDIAN"),
              ("release_date", "ECO_RELEASE_DT"))

# (file stem, priority, title, [(key, Bloomberg ID, field, start, description)])
WORKBOOKS = [
    ("01_futures_curve", "MUST", "Futures curves: WTI and Henry Hub contracts 1-4, Brent, RBOB, heating oil",
     [(f"{root.lower()}_c{n}", f"{root}{n} Comdty", "PX_LAST", MARKET_START, f"{label} generic contract {n}")
      for root, label in (("CL", "WTI"), ("NG", "Henry Hub")) for n in range(1, 5)]
     + [("brent_c1", "CO1 Comdty", "PX_LAST", MARKET_START, "Brent generic contract 1"),
        ("rbob_c1", "XB1 Comdty", "PX_LAST", MARKET_START, "RBOB gasoline generic contract 1"),
        ("heating_oil_c1", "HO1 Comdty", "PX_LAST", MARKET_START, "NY heating oil (ULSD) generic contract 1")]),
    ("02_eia_consensus", "MUST", "EIA weekly reports: actual vs Bloomberg survey median, and release date",
     [(f"eia_crude_{name}", "DOESCRUD Index", field, MARKET_START, f"EIA crude inventory change: {name}")
      for name, field in EIA_FIELDS]
     + [(f"eia_gas_{name}", "FIND IN ECO: EIA natural gas storage change", field, MARKET_START,
         f"EIA gas storage change: {name}")
        for name, field in EIA_FIELDS]),
    ("03_news_attention", "SHOULD", "Daily news readership and sentiment, the 11 stocks and XLE, USO, UNG",
     [(f"{t.lower()}_{short}", f"{t} US Equity", field, NEWS_START, f"{t} {label}")
      for t in EQUITIES + ["XLE", "USO", "UNG"]
      for short, field, label in (("news_heat", "NEWS_HEAT_READ_DMAX", "daily max readership, 0-4"),
                                  ("news_sentiment", "NEWS_SENTIMENT_DAILY_AVG", "daily average news sentiment"))]),
    ("04_market_caps", "SHOULD", "Market capitalisation of the 11 stocks (Black-Litterman reference weights)",
     [(f"{t.lower()}_mkt_cap", f"{t} US Equity", "CUR_MKT_CAP", MARKET_START, f"{t} market cap") for t in EQUITIES]),
    ("05_implied_vol", "SHOULD", "30-day at-the-money implied volatility: USO, UNG, XLE",
     [(f"{t.lower()}_iv30", f"{t} US Equity", "30DAY_IMPVOL_100.0%MNY_DF", MARKET_START, f"{t} 30-day ATM implied vol")
      for t in ("USO", "UNG", "XLE")]),
]

FIELDS_TO_VERIFY = {
    "NEWS_SENTIMENT_DAILY_AVG": "FLDS on XOM US Equity, search 'news sentiment'",
    "30DAY_IMPVOL_100.0%MNY_DF": "FLDS on USO US Equity, search '30 day implied volatility'",
    "ACTUAL_RELEASE": "FLDS on DOESCRUD Index, search 'actual release'",
    "BN_SURVEY_MEDIAN": "FLDS on DOESCRUD Index, search 'survey median'",
    "ECO_RELEASE_DT": "FLDS on DOESCRUD Index, search 'release date'",
}


def column(n):
    """1 -> A, 27 -> AA."""
    letters = ""
    while n:
        n, rest = divmod(n - 1, 26)
        letters = chr(65 + rest) + letters
    return letters


def write_workbook(path, title, priority, blocks):
    from openpyxl import Workbook
    from openpyxl.styles import Font
    book = Workbook()
    sheet = book.active
    sheet.title = "data"
    sheet["A1"] = f"{priority}: {title}"
    sheet["A1"].font = Font(bold=True)
    sheet["A2"] = ("Wait until every block below has loaded (no '#N/A Requesting Data...'), then File > Save "
                   "with the same name. Fix a failed ID or field in its own cell (rows 3-4).")
    for i, (key, security, field, start, description) in enumerate(blocks):
        a, b = column(2 * i + 1), column(2 * i + 2)
        sheet[f"{a}3"], sheet[f"{b}3"] = field, key
        sheet[f"{a}4"], sheet[f"{b}4"] = security, description
        sheet[f"{a}5"], sheet[f"{b}5"] = start, END
        sheet[f"{a}5"].number_format = sheet[f"{b}5"].number_format = "yyyy-mm-dd"
        sheet[f"{a}6"] = f'=BDH({a}$4,{a}$3,{a}$5,{b}$5,"Dir=V","Dts=S")'
        sheet[f"{a}3"].font = sheet[f"{b}3"].font = Font(bold=True)
    listing = book.create_sheet("series")
    listing.append(["key", "bloomberg_id", "field", "start", "end", "description", "data_columns"])
    for i, (key, security, field, start, description) in enumerate(blocks):
        listing.append([key, security, field, start, END, description, f"{column(2 * i + 1)}:{column(2 * i + 2)}"])
    book.save(path)


def guide(folder, split=False):
    lines = ["# How to pull these workbooks at the Bloomberg terminal", "",
             "Open them in order: **01 and 02 are must-haves**; 03–05 are useful if time allows.", ""]
    if split:
        lines += ["**This is the split set:** each file holds one field and a few series (EIA: one series per file).",
                  "Have **only one file open at a time**: open, let it load, save, close, then the next.",
                  "If a file still sticks on `#N/A Requesting Data...` after a Refresh, save it anyway, close it and move on;",
                  "the converter reports exactly which series came back empty.", ""]
    lines += [
             "## Before the first workbook", "",
             "1. Log in to the terminal, then open Excel and check the **Bloomberg** tab is there.",
             "   - If it's missing: close Excel, run *Install Office Add-ins* from the Bloomberg folder in the Start menu, and reopen Excel.",
             "   - Still missing: File > Options > Add-ins > COM Add-ins, and tick the Bloomberg add-in.",
             "2. Check the fields once with `FLDS <GO>` (load the security, then search):"]
    lines += [f"   - `{field}`: {how}" for field, how in FIELDS_TO_VERIFY.items()]
    lines += ["   If a field has a different name, change it in row 3 of its blocks (one cell each).",
              "3. **EIA tickers** (workbook 02), in `ECO <GO>`, United States:",
              "   - Search \"crude oil inventories\" (DOE/EIA). If its ticker isn't `DOESCRUD Index`, paste the right one into row 4 of the three crude blocks.",
              "   - Search \"natural gas storage\" (EIA). Paste its ticker (for example `XXXXXX Index`) into row 4 of the three gas blocks, replacing the \"FIND IN ECO\" text.", "",
              "## For each workbook", "",
              "1. Open it. The formulas start loading on their own; if not, Bloomberg tab > Refresh Workbook.",
              "2. Wait until **no cell** says `#N/A Requesting Data...`. Then File > Save with the same name.",
              "3. If a block shows `#N/A Invalid Security` or `#N/A Invalid Field`, fix the ID or field in its own cell, wait, then save.",
              "   - A security that truly has no data for a field (for example sentiment on an ETF) can stay as `#N/A`; the converter records it.",
              "4. Bloomberg's Excel add-in has daily data limits. If you hit one, save what loaded and continue the next day.", "",
              "## Bring them back", "",
              "Zip the saved workbooks and send them to yourself (email or OneDrive). Keep them out of git and out of any shared or public folder: the data is licensed.",
              "On the project PC, unzip them into their own folder, then run:", "",
              "```", "python -I src/data/bloomberg_kit.py convert <that folder>", "```", "",
              "It writes `data/licensed/bloomberg/<workbook>.csv` and a load report showing which series loaded and how many days.", ""]
    (folder / "HOW_TO_PULL.md").write_text("\n".join(lines), encoding="utf-8")


def split_workbooks(workbooks, max_blocks):
    """Smaller files: one field per file, at most ``max_blocks`` series each; EIA one series per file.

    Parts are named <stem>_partNN; the converter merges them back into one CSV per dataset.
    """
    parts = []
    for stem, priority, title, blocks in workbooks:
        size = 1 if stem.startswith("02_") else max_blocks
        groups = {}
        for block in blocks:
            groups.setdefault(block[2], []).append(block)  # by field
        chunks = [group[i:i + size] for group in groups.values() for i in range(0, len(group), size)]
        for n, chunk in enumerate(chunks, 1):
            parts.append((f"{stem}_part{n:02d}", priority, f"{title} (part {n} of {len(chunks)})", chunk))
    return parts


def request(out, only=None, max_blocks=None):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    workbooks = [w for w in WORKBOOKS if not only or w[0][:2] in only]
    if max_blocks:
        workbooks = split_workbooks(workbooks, max_blocks)
    with (out / "request_list.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["workbook", "priority", "key", "bloomberg_id", "field", "start", "end", "description"])
        for stem, priority, title, blocks in workbooks:
            write_workbook(out / f"{stem}.xlsx", title, priority, blocks)
            for key, security, field, start, description in blocks:
                writer.writerow([stem, priority, key, security, field, start, END, description])
    guide(out, split=bool(max_blocks))
    archive = out.with_suffix(".zip")
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as zipped:
        for path in sorted(out.iterdir()):
            zipped.write(path, f"{out.name}/{path.name}")
    print(f"{len(workbooks)} workbooks, {sum(len(b) for *_, b in workbooks)} series -> {out}\nzip: {archive}")


def as_date(value):
    """Saved BDH dates come back as datetime, an Excel serial number or a string."""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, (int, float)) and 20000 < value < 80000:
        return (datetime(1899, 12, 30) + timedelta(days=float(value))).date()
    if isinstance(value, str):
        for form in ("%Y-%m-%d", "%m/%d/%Y", "%d/%m/%Y", "%Y-%m-%d %H:%M:%S"):
            try:
                return datetime.strptime(value.strip(), form).date()
            except ValueError:
                continue
    return None


def read_blocks(path):
    """(key, id, field, rows, error) per block of one saved workbook."""
    from openpyxl import load_workbook
    book = load_workbook(path, data_only=True, read_only=True)
    try:
        grid = list(book["data"].iter_rows(values_only=True))
    finally:
        book.close()
    width = max(len(row) for row in grid)
    grid = [list(row) + [None] * (width - len(row)) for row in grid]
    blocks = []
    for left in range(0, width - 1, 2):
        field, key = grid[2][left], grid[2][left + 1]
        if not key:
            continue
        security, rows, error = grid[3][left], [], None
        for row in grid[5:]:
            when, value = row[left], row[left + 1]
            if when is None and value is None:
                break
            if isinstance(when, str) and when.startswith("#N/A"):
                error = when
                break
            day = as_date(when)
            if day is None:
                error = f"unreadable date {when!r}"
                break
            if isinstance(value, str) and value.startswith("#N/A"):
                continue
            rows.append((day, value))
        if not rows and error is None:
            error = "no data (block empty: not loaded before saving?)"
        blocks.append((key, security, field, rows, error))
    return blocks


def clean(field, value):
    """None for a value that can't be used; release dates stay dates."""
    if field == "ECO_RELEASE_DT":
        day = as_date(value)
        return day.isoformat() if day else None
    if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value):
        return None
    if round(float(value), 3) in PLACEHOLDERS:
        return None
    if field == "NEWS_HEAT_READ_DMAX" and not (0 <= value <= 4):
        return None
    return float(value)


def convert(folder, out=ROOT / "data/licensed/bloomberg"):
    folder, out = Path(folder), Path(out)
    out.mkdir(parents=True, exist_ok=True)
    report, datasets = [], {}
    for path in sorted(folder.glob("*.xlsx")):
        base = re.sub(r"_part\d+$", "", path.stem)  # split parts merge back into one dataset
        rows, kept = datasets.setdefault(base, {}), 0
        for key, security, field, values, error in read_blocks(path):
            good = [(day, clean(field, value)) for day, value in values]
            good = [(day, value) for day, value in good if value is not None]
            for day, value in good:
                rows[(key, day)] = (security, field, value)
            kept += len(good)
            report.append({"workbook": path.stem, "key": key, "bloomberg_id": security, "field": field,
                           "days": len(good), "dropped": len(values) - len(good),
                           "first": good[0][0].isoformat() if good else "", "last": good[-1][0].isoformat() if good else "",
                           "error": error or ""})
        print(f"{path.name}: {kept} values")
    for base, rows in datasets.items():
        target = out / f"{base}.csv"
        with target.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(["key", "date", "value", "bloomberg_id", "field"])
            for (key, day), (security, field, value) in sorted(rows.items()):
                writer.writerow([key, day.isoformat(), value, security, field])
        print(f"{base}: {len(rows)} values -> {target}")
    with (out / "bloomberg_load_report.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(report[0]) if report else ["workbook"])
        writer.writeheader()
        writer.writerows(report)
    failed = [r for r in report if r["error"] or not r["days"]]
    print(f"{len(report) - len(failed)}/{len(report)} series loaded; report: {out / 'bloomberg_load_report.csv'}")
    for r in failed:
        print(f"  {r['workbook']} {r['key']} ({r['bloomberg_id']}, {r['field']}): {r['error'] or 'no rows'}")


def check(folder):
    """Before the terminal: every block has a formula pointing at its own cells."""
    from openpyxl import load_workbook
    for path in sorted(Path(folder).glob("*.xlsx")):
        book = load_workbook(path)
        sheet = book["data"]
        n = 0
        while sheet[f"{column(2 * n + 2)}3"].value:
            a, b = column(2 * n + 1), column(2 * n + 2)
            expected = f'=BDH({a}$4,{a}$3,{a}$5,{b}$5,"Dir=V","Dts=S")'
            assert sheet[f"{a}6"].value == expected, (path.name, a, sheet[f"{a}6"].value)
            n += 1
        print(f"{path.name}: {n} blocks OK, last formula in {column(2 * n - 1)}6")


def main():
    parser = argparse.ArgumentParser(description="Bloomberg BDH workbooks: request, check, convert")
    sub = parser.add_subparsers(dest="command", required=True)
    req = sub.add_parser("request")
    req.add_argument("--out", default=str(ROOT / f"data/bloomberg_request_{date.today():%Y-%m-%d}"))
    req.add_argument("--only", nargs="*", help="workbook numbers to include, e.g. 02 03 04 05")
    req.add_argument("--max-blocks", type=int, help="split: at most this many series per file, one field per file")
    sub.add_parser("check").add_argument("folder")
    conv = sub.add_parser("convert")
    conv.add_argument("folder")
    conv.add_argument("--out", default=str(ROOT / "data/licensed/bloomberg"))
    args = parser.parse_args()
    if args.command == "request":
        request(args.out, args.only, args.max_blocks)
    elif args.command == "check":
        check(args.folder)
    else:
        convert(args.folder, args.out)


if __name__ == "__main__":
    main()
