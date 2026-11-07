"""Evidence-gated ranking, exports, research brief and charts for the oil news pipeline.

The priority score is a RESEARCH-ATTENTION score (0-100). It is not a forecast, not a calibrated
probability and not a trading signal.
"""
import json
from datetime import datetime, timezone

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from src.research.event_agent import sanitize
from src.research.news_common import DOCS_DIR, OUT_DIR, utc_now

SIGN_MAP = {"bullish": 1, "bearish": -1, "mixed": 0, "unknown": 0}
TEXT_FIELDS = ["geography", "summary", "mechanism", "uncertainty", "followup_question"]


def rank_events(analysis, stories, articles, cfg):
    """Returns (news_alerts, valid_alerts). valid_alerts = specific, oil-relevant, score > 0."""
    r = cfg["ranking"]
    news_alerts = analysis.merge(stories, how="left", on="cluster_id", validate="one_to_one")
    news_alerts["relevant_to_crude"] = news_alerts["relevant_to_crude"].fillna(False).astype(bool)
    news_alerts["uses_gkg"] = news_alerts["uses_gkg"].fillna(False).astype(bool)
    for col in TEXT_FIELDS:                      # agent text came from untrusted input: clean it
        news_alerts[col] = news_alerts[col].map(lambda x: sanitize(x, 400))

    # 'other' is excluded even if the model set relevant_to_crude=True
    news_alerts["eligible_candidate"] = news_alerts["relevant_to_crude"] & news_alerts["event_type"].ne("other")
    base_score = (
        8 + news_alerts["severity"].map(r["severity_weight"]).fillna(0)
        + 4 * np.log1p(news_alerts["unique_headline_variants"].clip(upper=5))   # copies do not add evidence
        + 1.5 * news_alerts["max_relevance"].clip(upper=8)
        + 8 * np.exp(-news_alerts["age_hours"] / 36)
    )
    score = np.where(news_alerts["eligible_candidate"], base_score, 0)
    score = np.where(news_alerts["confidence_in_extraction"].eq("low"),
                     np.minimum(score, r["low_confidence_cap"]), score)
    score = np.where(news_alerts["uses_gkg"], np.minimum(score, r["gkg_cap"]), score)
    news_alerts["priority_score"] = pd.Series(score, index=news_alerts.index).clip(0, 100).round(1)
    news_alerts["signed_attention"] = news_alerts["priority_score"] * news_alerts["wti_bias"].map(SIGN_MAP).fillna(0)
    news_alerts["evidence_status"] = np.where(
        news_alerts["uses_gkg"],
        "GKG URL-derived description and metadata only; full article unverified",
        "GDELT DOC headline; full article unverified")
    urls = articles.groupby("cluster_id")["url"].apply(lambda s: json.dumps(s.head(6).tolist()))
    news_alerts["source_urls"] = news_alerts["cluster_id"].map(urls)
    news_alerts["is_demonstration"] = False
    news_alerts = news_alerts.sort_values("priority_score", ascending=False).reset_index(drop=True)
    valid = news_alerts.loc[news_alerts["eligible_candidate"] & news_alerts["priority_score"].gt(0)].copy()
    return news_alerts, valid


def export_outputs(conn, articles, stories, news_alerts, valid_alerts, raw_count,
                   data_source, agent_mode, llm_count):
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    articles.to_csv(OUT_DIR / "oil_articles.csv", index=False)
    news_alerts.to_csv(OUT_DIR / "oil_events.csv", index=False)
    valid_alerts.to_csv(OUT_DIR / "oil_research_candidates.csv", index=False)

    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    conn.execute("INSERT OR REPLACE INTO agent_runs VALUES (?, ?, ?, ?, ?, ?, ?)", (
        run_id, utc_now(), data_source, len(articles), len(stories), llm_count,
        news_alerts.to_json(orient="records", date_format="iso")))
    conn.commit()

    brief = [
        "# Oil Market Intelligence | Research Brief",
        f"Generated (UTC): {utc_now()}",
        f"**Source:** {data_source}",
        f"**Mode:** {agent_mode}; actual LLM event assessments: {llm_count}",
        f"**Pipeline:** {raw_count} raw rows -> {len(articles)} qualified oil articles -> {len(stories)} candidate clusters "
        f"-> {len(news_alerts)} analyzed -> {len(valid_alerts)} specific oil-event candidates",
        f"**Syndication check:** {int(stories['possible_syndicated_copies'].sum())} repeated headline copies "
        "(may be syndicated, not independent corroboration)",
        "", "## Priority research alerts",
    ]
    for i, (_, row) in enumerate(valid_alerts.head(8).iterrows()):
        links = list(articles.loc[articles.cluster_id == row["cluster_id"], "url"].head(2))
        brief += [
            f"### {i + 1}. {row['summary']}",
            f"- **Category / qualitative bias:** {row['event_type']} / {row['wti_bias']}",
            f"- **Triage score:** {row['priority_score']}/100 (not a price forecast)",
            f"- **Coverage:** {row['article_count']} article URLs; {row['unique_headline_variants']} unique headline "
            "variants (not necessarily independent)",
            f"- **Transmission:** {row['mechanism']}",
            f"- **Uncertainty:** {row['uncertainty']}",
            f"- **Follow-up:** {row['followup_question']}",
            f"- **Evidence links:** {' ; '.join(links)}", "",
        ]
    brief += [
        "## Limitations and next research step",
        "- GKG provides automated themes and URL-derived descriptions (not confirmed article headlines); "
        "only descriptive oil-relevant slugs are analyzed. Full articles were not read.",
        "- GDELT first-seen time does not guarantee original publication time or pre-price timing; "
        "timestamp inconsistencies were flagged.",
        "- A story appearing on many domains can be a single syndicated report, not independent confirmation.",
        "- Ranking/market bias are research hypotheses; no calibrated probabilities, causality or profits are claimed.",
        "- Next: verify claims independently, then join timestamp-aligned WTI/USO prices to test out-of-sample value.",
    ]
    (OUT_DIR / "oil_intelligence_brief.md").write_text("\n".join(brief), encoding="utf-8")


def make_plots(valid_alerts, articles, data_source):
    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    fig, axes = plt.subplots(1, 2, figsize=(13, 4.5))
    counts = valid_alerts["event_type"].value_counts().sort_values()
    if counts.empty:
        axes[0].text(.5, .5, "No validated oil-event candidates", ha="center", va="center", transform=axes[0].transAxes)
    else:
        axes[0].barh(counts.index, counts.values)
    axes[0].set_title("Oil-related candidate event categories")
    axes[0].set_xlabel("Agent-classified clusters")
    if not valid_alerts.empty:
        axes[1].hist(valid_alerts["priority_score"], bins=min(10, max(3, len(valid_alerts))))
    else:
        axes[1].text(.5, .5, "No oil-related candidates", ha="center", va="center", transform=axes[1].transAxes)
    axes[1].set_title("Research triage scores - oil candidates only")
    axes[1].set_xlabel("Research score, NOT probability")
    axes[1].set_ylabel("Candidate count")
    fig.suptitle(f"Oil Market Intelligence | {data_source}", fontsize=12)
    fig.tight_layout()
    fig.savefig(DOCS_DIR / "oil_event_dashboard.png", dpi=160, bbox_inches="tight")
    plt.close(fig)

    seen = articles["seen_at_utc"].dropna()
    if seen.empty:
        return
    if (seen.max() - seen.min()) < pd.Timedelta(days=2):
        unit, subtitle = "15min", "15-minute GKG first-seen bins (short collection window)"
    else:
        unit, subtitle = "D", "Daily GDELT first-seen counts"
    by_slot = articles.groupby(articles["seen_at_utc"].dt.floor(unit)).size().sort_index()
    fig, ax = plt.subplots(figsize=(11, 3.5))
    ax.bar(range(len(by_slot)), by_slot.values)
    pos = np.unique(np.linspace(0, max(0, len(by_slot) - 1), min(7, len(by_slot)), dtype=int))
    ax.set_xticks(pos)
    ax.set_xticklabels([by_slot.index[i].strftime("%m-%d %H:%M UTC") for i in pos], rotation=25, ha="right")
    ax.set_title(subtitle)
    ax.set_ylabel("Quality-filtered articles (not full news coverage)")
    fig.tight_layout()
    fig.savefig(DOCS_DIR / "oil_news_by_day.png", dpi=160, bbox_inches="tight")
    plt.close(fig)
    print("Observed GDELT first-seen time range:", seen.min(), "to", seen.max())
    if articles["timestamp_conflict"].any():
        print("CAUTION:", int(articles["timestamp_conflict"].sum()), "source timestamps exceed retrieval timestamps; "
              "do not use for point-in-time backtests without reconciliation.")