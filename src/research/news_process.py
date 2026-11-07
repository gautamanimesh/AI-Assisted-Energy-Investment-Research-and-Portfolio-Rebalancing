"""Quality gate, SQLite archive and story clustering for the oil news pipeline.

raw GDELT records -> qualified articles -> story clusters (syndication-aware)
"""
import hashlib
import re
import sqlite3
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from src.research.gdelt_fetch import STRONG_OIL_TERMS
from src.research.news_common import OUT_DIR, utc_now

OIL_TERMS = {"oil", "crude", "wti", "brent", "opec", "petroleum", "refinery", "refineries", "refining",
             "tanker", "tankers", "oilfield", "oilfields", "hormuz", "aramco", "pemex", "petrobras",
             "gasoline", "diesel", "shale"}
CATALYST_TERMS = {"outage", "shutdown", "halts", "halt", "attack", "sanctions", "closure", "fire", "explosion",
                  "production", "exports", "cuts", "quota", "strike", "inventories", "inventory", "suspend",
                  "disruption", "reopen", "restart", "delay"}
PLACEHOLDER_TITLE = r"(?i)^Oil-related GKG record \(URL has no descriptive slug\)$"


def canonical_url(value):
    try:
        p = urlsplit(str(value).strip())
        query = urlencode([(k, v) for k, v in parse_qsl(p.query) if not k.lower().startswith("utm_")])
        return urlunsplit((p.scheme.lower(), p.netloc.lower(), p.path.rstrip("/"), query, ""))
    except Exception:
        return str(value).strip()


def title_relevance(title):
    tokens = set(re.findall(r"[a-z]+", str(title).lower()))
    return 2 * len(tokens & OIL_TERMS) + len(tokens & CATALYST_TERMS)


def parse_gdelt_datetime(series):
    text = series.fillna("").astype(str).str.strip()
    text = text.str.replace(r"^(\d{8})(\d{6})Z$", r"\1T\2Z", regex=True)
    return pd.to_datetime(text, errors="coerce", utc=True, format="mixed")


def qualify_articles(raw_records):
    """Apply the quality gate. Returns (articles_df, stats_dict). Rejects opaque, off-topic, undated rows."""
    raw_df = pd.DataFrame(raw_records)
    if raw_df.empty:
        raise RuntimeError("No GDELT records to analyze; no synthetic fallback enabled.")
    for field in ["title", "url", "domain", "seendate", "query_topic", "language", "sourcecountry",
                  "retrieved_at_utc", "evidence_kind", "gdelt_themes", "gdelt_locations",
                  "gdelt_organizations", "gdelt_tone"]:
        if field not in raw_df:
            raw_df[field] = ""
    raw_count = len(raw_df)
    raw_df["title"] = raw_df["title"].fillna("").astype(str).str.strip()
    raw_df["url"] = raw_df["url"].map(canonical_url)
    raw_df["seen_at_utc"] = parse_gdelt_datetime(raw_df["seendate"])
    raw_df["retrieved_datetime_utc"] = pd.to_datetime(raw_df["retrieved_at_utc"], errors="coerce", utc=True)
    raw_df["title_available"] = (
        ~raw_df["title"].str.contains(PLACEHOLDER_TITLE, regex=True) & (raw_df["title"].str.len() >= 16)
    )
    raw_df["relevance"] = raw_df["title"].map(title_relevance)
    raw_df["is_gkg"] = raw_df["evidence_kind"].fillna("").str.contains("GKG", case=False)
    raw_df["oil_title_evidence"] = raw_df["title"].str.contains(STRONG_OIL_TERMS, na=False)
    raw_df["qualified"] = (
        raw_df["title_available"] & raw_df["seen_at_utc"].notna()
        & (~raw_df["is_gkg"] | raw_df["oil_title_evidence"])
        & (raw_df["relevance"] >= 2)
    )
    # GDELT first-seen later than retrieval time is inconsistent: flag, do not trust for backtests.
    raw_df["timestamp_conflict"] = (
        raw_df["seen_at_utc"].notna() & raw_df["retrieved_datetime_utc"].notna()
        & (raw_df["seen_at_utc"] > raw_df["retrieved_datetime_utc"] + pd.Timedelta(minutes=2))
    )
    stats = {
        "raw_rows": raw_count,
        "rejected_generic_or_opaque": int((~raw_df["title_available"]).sum()),
        "rejected_by_any_check": int((~raw_df["qualified"]).sum()),
        "timestamp_conflicts": int(raw_df["timestamp_conflict"].sum()),
    }
    articles = raw_df.loc[raw_df["qualified"]].copy()
    articles = articles.sort_values("seen_at_utc", ascending=False).drop_duplicates("url").reset_index(drop=True)
    if articles.empty:
        raise RuntimeError("No sufficiently evidenced oil stories in this time window. "
                           "Increase gkg_download_slots or use DOC headlines; do not fabricate events.")
    articles["article_id"] = articles["url"].map(lambda u: hashlib.sha256(u.encode()).hexdigest()[:16])
    # Conservative availability time for backtesting: never earlier than either known timestamp.
    articles["available_at_utc"] = articles[["seen_at_utc", "retrieved_datetime_utc"]].max(axis=1)
    stats["qualified_articles"] = len(articles)
    return articles, stats


def open_db():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(OUT_DIR / "oil_intelligence.sqlite")
    conn.execute("""CREATE TABLE IF NOT EXISTS articles (
        article_id TEXT PRIMARY KEY, url TEXT, title TEXT, domain TEXT,
        seen_at_utc TEXT, first_ingested_at_utc TEXT, source_mode TEXT)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS agent_runs (
        run_id TEXT PRIMARY KEY, generated_at_utc TEXT, data_source TEXT,
        article_count INTEGER, story_count INTEGER, agent_count INTEGER, results_json TEXT)""")
    return conn


def persist_articles(conn, articles, data_source):
    """Insert new articles into the archive; mark which ones are new in this run."""
    new_ids = set()
    for row in articles.itertuples(index=False):
        cur = conn.execute("INSERT OR IGNORE INTO articles VALUES (?, ?, ?, ?, ?, ?, ?)",
                           (row.article_id, row.url, row.title, row.domain,
                            str(row.seen_at_utc), utc_now(), data_source))
        if cur.rowcount:
            new_ids.add(row.article_id)
    conn.commit()
    articles["new_this_run"] = articles["article_id"].isin(new_ids)
    return len(new_ids)


def cluster_headlines(frame, threshold=0.55, max_gap_hours=48):
    """Group near-duplicate headlines (TF-IDF cosine) that were seen within max_gap_hours."""
    if frame.empty:
        return np.array([], dtype=int)
    titles = frame["title"].fillna("").astype(str).tolist()
    vectors = TfidfVectorizer(stop_words="english", ngram_range=(1, 2)).fit_transform(titles)
    sim = cosine_similarity(vectors)
    parent = list(range(len(titles)))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    dates = pd.to_datetime(frame["available_at_utc"], utc=True).tolist()
    for i in range(len(titles)):
        for j in range(i + 1, len(titles)):
            gap = (abs((dates[i] - dates[j]).total_seconds()) / 3600
                   if pd.notna(dates[i]) and pd.notna(dates[j]) else 10000)
            if sim[i, j] >= threshold and gap <= max_gap_hours:
                a, b = root(i), root(j)
                if a != b:
                    parent[b] = a
    ids, mapped = [], {}
    for i in range(len(titles)):
        k = root(i)
        if k not in mapped:
            mapped[k] = len(mapped) + 1
        ids.append(mapped[k])
    return np.array(ids)


def normalized_headline(title):
    title = re.sub(r"\b(?:article|story)\s+\d+\b", "", str(title).lower())
    title = re.sub(r"[^a-z0-9 ]", " ", title)
    return " ".join(title.split())


def build_stories(articles, cfg):
    """Adds cluster_id to articles and returns one row per story cluster, ranked by triage score.

    Syndicated copies are NOT independent confirmations: the score uses distinct headline
    variants, capped, never the raw article or domain count."""
    articles["cluster_id"] = cluster_headlines(articles, cfg["cluster"]["threshold"], cfg["cluster"]["max_gap_hours"])
    articles["headline_signature"] = articles["title"].map(normalized_headline)
    stories = (articles.groupby("cluster_id", as_index=False)
               .agg(headline=("title", "first"), article_count=("url", "size"),
                    distinct_domains=("domain", "nunique"),
                    unique_headline_variants=("headline_signature", "nunique"),
                    first_seen=("available_at_utc", "min"), last_seen=("available_at_utc", "max"),
                    first_gdelt_seen=("seen_at_utc", "min"), last_gdelt_seen=("seen_at_utc", "max"),
                    max_relevance=("relevance", "max"), fresh_article_count=("new_this_run", "sum"),
                    timestamp_conflicts=("timestamp_conflict", "sum"),
                    uses_gkg=("is_gkg", "any")))
    stories["possible_syndicated_copies"] = (stories["article_count"] - stories["unique_headline_variants"]).clip(lower=0)
    now_utc = pd.Timestamp.now(tz="UTC")
    # GDELT first-seen is not the original publication time.
    stories["age_hours"] = ((now_utc - stories["last_gdelt_seen"]).dt.total_seconds() / 3600).clip(lower=0)
    stories["triage_score"] = (
        1.8 * np.log1p(stories["unique_headline_variants"].clip(upper=5))
        + 1.0 * stories["max_relevance"].clip(upper=10)
        + 2.0 * np.exp(-stories["age_hours"] / 36)
    )
    return stories.sort_values("triage_score", ascending=False).reset_index(drop=True)