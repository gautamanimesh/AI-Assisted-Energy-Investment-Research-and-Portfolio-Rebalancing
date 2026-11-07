"""Run the whole oil news pipeline (same steps as the GDELT notebook).

    python -m src.research.run_news                 # live fetch + Gemini agent (needs GEMINI_API_KEY in .env)
    python -m src.research.run_news --rules-only    # keyword baseline, no LLM
    python -m src.research.run_news --skip-fetch    # reuse the cached snapshot in data/raw/gdelt/
    python -m src.research.run_news --no-plots

Steps: download -> validate -> filter -> deduplicate -> cluster -> LLM classify -> audit -> rank -> export
Outputs: data/processed/news/ (CSV, SQLite, brief) and docs/ (charts).
The main hand-off file is data/processed/news/oil_research_candidates.csv (input of src.research.views).
"""
import argparse
import os

import pandas as pd

from src.governance.audit_log import log_event
from src.research.event_agent import EventAgent
from src.research.gdelt_fetch import fetch_or_load_cache
from src.research.news_common import OUT_DIR, load_cfg, load_env
from src.research.news_process import build_stories, open_db, persist_articles, qualify_articles
from src.research.news_rank import export_outputs, make_plots, rank_events


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-fetch", action="store_true", help="use the cached GDELT snapshot")
    ap.add_argument("--rules-only", action="store_true", help="do not call Gemini")
    ap.add_argument("--no-plots", action="store_true")
    args = ap.parse_args()

    load_env()
    cfg = load_cfg()
    api_key = "" if args.rules_only else os.getenv("GEMINI_API_KEY", "")
    if not api_key and not args.rules_only:
        print("GEMINI_API_KEY not set: running the rules-only baseline (NOT an LLM).")

    records, errors, data_source = fetch_or_load_cache(cfg, allow_live=not args.skip_fetch)
    print(f"SOURCE: {data_source} | raw rows: {len(records)}")
    if data_source.startswith("CACHED"):
        print("NOTE: cached data is not live.")

    articles, stats = qualify_articles(records)
    print("Quality gate:", stats)
    conn = open_db()
    n_new = persist_articles(conn, articles, data_source)
    stories = build_stories(articles, cfg)
    print(f"{len(articles)} quality-filtered articles ({n_new} new in archive) -> {len(stories)} story clusters; "
          f"possible syndicated copies: {int(stories['possible_syndicated_copies'].sum())}")

    agent = EventAgent(cfg, api_key)
    analysis, llm_count = agent.classify(articles, stories)
    audit_rows = agent.audit(analysis, articles)

    news_alerts, valid_alerts = rank_events(analysis, stories, articles, cfg)
    export_outputs(conn, articles, stories, news_alerts, valid_alerts, stats["raw_rows"],
                   data_source, agent.mode, llm_count)
    if not args.no_plots:
        make_plots(valid_alerts, articles, data_source)

    log_event("news", "run_finished", data_source=data_source, mode=agent.mode, raw_rows=stats["raw_rows"],
              articles=len(articles), clusters=len(stories), analyzed=len(news_alerts),
              candidates=len(valid_alerts), llm_findings=llm_count, audited=len(audit_rows),
              fetch_errors=len(errors), model=agent.model if agent.client else None)

    print(f"\nAgent analyzed {len(news_alerts)} clusters; {len(valid_alerts)} specific oil-event research "
          f"candidates; {len(news_alerts) - len(valid_alerts)} excluded")
    cols = ["priority_score", "summary", "event_type", "wti_bias", "severity", "unique_headline_variants",
            "confidence_in_extraction", "processing_mode"]
    if len(valid_alerts):
        print(valid_alerts[cols].head(15).to_string(index=False, max_colwidth=70))
    print("\nWARNING: Repeated news-wire headlines are coverage, NOT independent confirmation; article bodies were not read.")
    print("WARNING: Heuristic research rankings are NOT calibrated probabilities or trading signals.")
    print("Files in", OUT_DIR)
    for f in sorted(OUT_DIR.iterdir()):
        print(" ", f.name, f"({f.stat().st_size / 1024:.1f} KB)")


if __name__ == "__main__":
    main()