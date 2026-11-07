"""Fetch oil-related news metadata from GDELT (free, no API key).

Run from project root:   python -m src.research.gdelt_fetch

1. Try the GDELT DOC API (real article titles). If it fails (often HTTP 429), use step 2.
2. Download the official 15-minute GKG archives and keep only records whose URL slug
   clearly describes an oil-market story. GKG has NO headline: the slug text is only a label.

Output: data/raw/gdelt/gdelt_latest.json and a timestamped copy.
Nothing synthetic is ever substituted. If there is no live data, a cached snapshot is
used and labelled "CACHED".
"""
import csv
import io
import json
import re
import zipfile
from datetime import datetime, timedelta, timezone
from urllib.parse import unquote, urlsplit

import pandas as pd
import requests

from src.research.news_common import RAW_DIR, load_cfg, utc_now

# Semantic evidence must be in the URL label, never in the generic placeholder or GKG themes alone.
OIL_URL_TERMS = re.compile(
    r"(?i)\b(?:crude|oil|petroleum|wti|brent|opec|refineries|refinery|refining|"
    r"tanker|tankers|oilfield|oilfields|hormuz|aramco|petrobras|pemex|"
    r"pipeline|pipelines|gasoline|diesel|shale|drilling|sanctions on oil)\b"
)
# 'pipeline' has non-oil meanings, so the strong list leaves it out.
STRONG_OIL_TERMS = re.compile(
    r"(?i)\b(?:crude|oil|petroleum|wti|brent|opec|refineries|refinery|refining|"
    r"tanker|tankers|oilfield|oilfields|hormuz|aramco|petrobras|pemex|gasoline|diesel|shale)\b"
)
GKG_OIL_THEME = re.compile(r"(?i)(?:^|;)(?:ENV_OIL|ECON_OILPRICE|FUELPRICES|ECON_GASOLINEPRICE)(?:;|$)")


def readable_url_label(url):
    """Best-effort text from the URL slug; '' when there is no meaningful clue."""
    path = unquote(urlsplit(str(url)).path).strip("/")
    slug = path.split("/")[-1] if path else ""
    slug = re.sub(r"\.(?:html?|aspx|php|shtml|amp)$", "", slug, flags=re.I)
    slug = re.sub(r"[-_+]+", " ", slug)
    slug = re.sub(r"[^a-zA-Z0-9 .,:]+", " ", slug).strip()
    words = re.findall(r"[a-zA-Z]{3,}", slug)
    if len(words) < 4 or len(slug) < 24 or re.match(r"^(article|story|news) [0-9a-f\s-]+$", slug, flags=re.I):
        return ""
    return slug[:180]


def gkg_topic(text):
    text = text.lower()
    if "refiner" in text or "refinery" in text:
        return "refining_inventories"
    if "opec" in text or "quota" in text:
        return "opec_supply"
    if "tanker" in text or "terminal" in text or "shipping" in text or "export" in text:
        return "exports_shipping"
    return "production_disruption"


def collect_gkg_bulk(session, cfg):
    """Fetch 15-minute GKG archives with strict title-based oil relevance filtering."""
    resp = session.get(cfg["gdelt_lastupdate"], timeout=25)
    resp.raise_for_status()
    links = [line.split()[-1].replace("http://", "https://")
             for line in resp.text.splitlines() if line.strip() and "gkg.csv.zip" in line.lower()]
    if not links:
        raise RuntimeError("No GKG archive listed at GDELT lastupdate.txt")
    latest = links[0]
    match = re.search(r"(\d{14})\.gkg\.csv\.zip", latest, flags=re.I)
    if not match:
        raise RuntimeError("Unexpected GKG archive URL: " + latest)
    slot_time = datetime.strptime(match.group(1), "%Y%m%d%H%M%S")
    prefix = latest[:match.start(1)]

    records, failures, visited = [], [], set()
    total_rows = rejected_opaque = rejected_offtopic = 0
    for i in range(cfg["gkg_download_slots"]):
        archive_time = slot_time - timedelta(minutes=15 * i)
        url = prefix + archive_time.strftime("%Y%m%d%H%M%S") + ".gkg.csv.zip"
        try:
            r = session.get(url, timeout=(10, 60))
            r.raise_for_status()
            with zipfile.ZipFile(io.BytesIO(r.content)) as z:
                df = pd.read_csv(
                    z.open(z.namelist()[0]), sep="\t", header=None, dtype=str,
                    usecols=[1, 3, 4, 7, 9, 13, 15], keep_default_na=False,
                    on_bad_lines="skip", quoting=csv.QUOTE_NONE, low_memory=False,
                )
            total_rows += len(df)
            matched = 0
            # columns: date, source domain, URL, themes, locations, organizations, tone
            for when, domain, article_url, themes, locations, organizations, tone in df.itertuples(index=False, name=None):
                if not str(article_url).startswith("http") or article_url in visited:
                    continue
                label = readable_url_label(article_url)
                if not label:
                    rejected_opaque += 1
                    continue
                oil_context = bool(STRONG_OIL_TERMS.search(label)) or (
                    bool(OIL_URL_TERMS.search(label)) and bool(GKG_OIL_THEME.search(str(themes)))
                )
                if not oil_context:
                    rejected_offtopic += 1
                    continue
                visited.add(article_url)
                matched += 1
                records.append({
                    "title": label, "url": article_url, "domain": domain,
                    "seendate": str(when) + "Z", "language": "unknown",
                    "sourcecountry": "unknown", "query_topic": gkg_topic(label),
                    "retrieved_at_utc": utc_now(),
                    "gdelt_themes": str(themes)[:1400],
                    "gdelt_locations": str(locations)[:700],
                    "gdelt_organizations": str(organizations)[:700],
                    "gdelt_tone": str(tone)[:100],
                    "evidence_kind": "GKG metadata + descriptive URL slug (NOT verified headline)",
                })
            print(f"GKG {archive_time:%Y-%m-%d %H:%M} UTC: {len(df):,} records, {matched} title-evidenced oil candidates")
            if len(records) >= cfg["gkg_max_candidates"]:
                break
        except Exception as exc:
            failures.append({"archive": url, "error": str(exc)[:220]})
            print("GKG slot unavailable:", archive_time.strftime("%H:%M"), str(exc)[:110])
    print(f"GKG quality gate: scanned {total_rows:,} rows; excluded {rejected_opaque:,} opaque-URL "
          f"and {rejected_offtopic:,} off-topic records")
    return records[:cfg["gkg_max_candidates"]], failures


def collect_gdelt(cfg):
    """Returns (records, errors, data_source_label)."""
    session = requests.Session()
    session.headers.update({"User-Agent": cfg["user_agent"]})
    errors = []
    if cfg["try_doc_api"]:
        try:
            params = {"query": cfg["doc_query"], "mode": "artlist", "format": "json",
                      "timespan": cfg["lookback"], "maxrecords": cfg["max_articles_per_query"], "sort": "datedesc"}
            response = session.get(cfg["gdelt_doc_url"], params=params, timeout=25)
            response.raise_for_status()
            docs = response.json().get("articles", [])
            if docs:
                for a in docs:
                    a.update(query_topic=gkg_topic(str(a.get("title", ""))),
                             evidence_kind="DOC article headline + metadata",
                             retrieved_at_utc=utc_now())
                print(f"LIVE DOC API: {len(docs)} articles")
                return docs, errors, "LIVE GDELT DOC"
            print("DOC API returned no results; trying official GKG bulk archives.")
        except (requests.RequestException, ValueError) as exc:
            errors.append({"source": "DOC", "error": str(exc)[:220]})
            print("DOC API unavailable:", str(exc)[:150])
    try:
        records, issues = collect_gkg_bulk(session, cfg)
        errors.extend(issues)
        if records:
            return records, errors, "LIVE GDELT GKG BULK"
    except Exception as exc:
        errors.append({"source": "GKG", "error": str(exc)[:250]})
        print("GKG bulk collection failed:", str(exc)[:200])
    return [], errors, "NO LIVE SOURCE"


def fetch_or_load_cache(cfg, allow_live=True):
    """Live data if possible (and save it), else the cached snapshot. Never synthetic data."""
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    latest = RAW_DIR / "gdelt_latest.json"
    records, errors, source = ([], [], "NO LIVE SOURCE")
    if allow_live:
        records, errors, source = collect_gdelt(cfg)
    if records:
        latest.write_text(json.dumps(records, indent=2), encoding="utf-8")
        snap = RAW_DIR / f"gdelt_{datetime.now(timezone.utc):%Y%m%d_%H%M%S}.json"
        snap.write_text(json.dumps(records, indent=2), encoding="utf-8")
        print("Saved GDELT snapshot:", snap)
        return records, errors, source
    if latest.exists():
        print("Using cached GDELT snapshot; live download unavailable or skipped.")
        return json.loads(latest.read_text(encoding="utf-8")), errors, "CACHED GDELT (not live)"
    raise RuntimeError(f"No real GDELT data and no cache. Details: {errors[:2]}")


if __name__ == "__main__":
    recs, errs, src = fetch_or_load_cache(load_cfg())
    print(f"SOURCE: {src} | records: {len(recs)} | errors: {len(errs)}")