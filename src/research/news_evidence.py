"""Archived GDELT news as packet evidence (ported from the final_pipeline_generation branch).

- Records come only from saved snapshots: data/news_seed/*.json and data/raw/gdelt/gdelt_*.json.
  No live fetch happens here, so a historical decision can never see today's news.
- Public time is conservative: the later of GDELT's first-seen time and our retrieval time.
  A record seen after it was retrieved is a timestamp conflict and is dropped.
- Records are filtered to the decision window BEFORE de-duplication and clustering, so a
  later article can never change which earlier one represents a story.
- Items are URL-derived titles and GDELT metadata, not verified article text. Each item says so.
"""
import json
import re
from hashlib import sha256
from pathlib import Path

import pandas as pd

from stat_core.timing import utc
from .news_process import canonical_url, cluster_headlines, parse_gdelt_datetime

ROOT = Path(__file__).resolve().parents[2]
PATTERNS = {
    "wti": re.compile(r"\b(oil|crude|wti|brent|opec|petroleum|refiner\w*|tanker\w*|hormuz|diesel|gasoline)\b", re.I),
    "henry_hub": re.compile(r"\b(natural gas|henry hub|lng|gas storage|gas pipeline|gas exports|gas prices|"
                            r"gas production|gas demand|gas supply|gas futures|gas market|gas-fired)\b", re.I),
}
LIMITATION = "Headline or URL slug only; claims not verified. Treat as a lead, not a fact."


def load_news(root=ROOT):
    """Every archived snapshot record (a list of GDELT dicts). Empty when none are saved."""
    root = Path(root)
    files = sorted((root / "data/news_seed").glob("*.json")) + sorted((root / "data/raw/gdelt").glob("gdelt_*.json"))
    records = []
    for path in files:
        if path.name != "gdelt_latest.json":
            records.extend(json.loads(path.read_text(encoding="utf-8")))
    return records


def news_items(records, decision_at, commodity, window_days=7, limit=12):
    """Packet items for one commodity: public in the ``window_days`` before the decision, one per story."""
    stamp, pattern, rows = utc(decision_at), PATTERNS[commodity], []
    for record in records or []:
        title, url = str(record.get("title") or "").strip(), canonical_url(record.get("url", ""))
        if len(title) < 16 or not pattern.search(title) or not url.startswith(("https://", "http://")):
            continue
        if "URL has no descriptive slug" in title:
            continue
        kind = str(record.get("evidence_kind", "unknown"))
        if "DOC" not in kind and "GKG" not in kind:
            continue
        seen = parse_gdelt_datetime(pd.Series([record.get("seendate")])).iloc[0]
        retrieved = pd.to_datetime(record.get("retrieved_at_utc"), utc=True, errors="coerce")
        if pd.isna(seen) or pd.isna(retrieved) or seen > retrieved + pd.Timedelta(minutes=2):
            continue
        public = max(seen, retrieved)
        if stamp - pd.Timedelta(days=window_days) <= public <= stamp:
            rows.append({"title": title, "url": url, "available_at_utc": public, "kind": kind, "seen": seen})
    if not rows:
        return []
    frame = pd.DataFrame(rows).sort_values("available_at_utc").drop_duplicates("url", keep="first")
    frame["cluster"] = cluster_headlines(frame)
    frame = (frame.sort_values(["available_at_utc", "url"], ascending=[False, True])
             .drop_duplicates("cluster").head(limit))
    return [{"id": "NEWS:" + sha256(row.url.encode()).hexdigest()[:16], "source": "GDELT news (archived snapshot)",
             "available_at": row.available_at_utc.isoformat(), "first_seen": row.seen.isoformat(),
             "headline": row.title[:300], "url": row.url, "evidence_kind": row.kind, "limitation": LIMITATION}
            for row in frame.itertuples()]


def add_news(items, missing, eia, stamp, commodity, options):
    """Append archived news to a packet, or record that none was available."""
    if "news" not in eia:
        missing.append("news headlines (not used in this run)")
        return
    found = news_items(eia["news"], stamp, commodity, options.get("news_window_days", 7), options.get("news_limit", 12))
    items += found
    if not found:
        missing.append(f"news headlines (none archived in the {options.get('news_window_days', 7)} days before the decision)")
