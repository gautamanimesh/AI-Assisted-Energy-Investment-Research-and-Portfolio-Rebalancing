"""Turn the oil-event agent's candidates into portfolio views (the handoff to the optimizer).

Run from project root:
    python -m src.research.views

Input : data/processed/news/oil_research_candidates.csv (written by run_news.py)
        Use --input to point to another file, e.g. the CSV from the original notebook.
Output: data/processed/views.json, views.csv, views_dropped.csv ; entries in logs/audit_log.jsonl

One agent event -> one WTI view -> one row per energy asset:
    expected_return = direction x severity_return x sensitivity(asset)
Sensitivity = beta of the asset's daily return on USO (estimated from returns.csv).

IMPORTANT: this file does NOT verify anything. Every view leaves here with verified=False.
Verification (verify.py) or the analyst must set the status before the optimizer uses a view.
Source text is untrusted: it is cleaned and truncated, and never sent to an LLM here.
"""
import argparse
import json
import re
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from src.governance.audit_log import log_event

ROOT = Path(__file__).resolve().parents[2]
PROC = ROOT / "data" / "processed"
CFG_PATH = ROOT / "config" / "view_mapping.yaml"
DEFAULT_INPUT = ROOT / "data" / "processed" / "news" / "oil_research_candidates.csv"

DIRECTION = {"bullish": 1, "bearish": -1}
CLAIM = re.compile(r"\b(claims?|claimed|alleged(?:ly)?|reportedly|unconfirmed|says|warns?|threatens?)\b", re.I)


def clean_text(x, n=300):
    """Remove control characters and truncate. Source text may contain injected instructions."""
    s = re.sub(r"[\x00-\x1f\x7f]", " ", str(x))
    return " ".join(s.split())[:n]


def pick(row, revised, original):
    """Use the audit-revised value if present, else the original."""
    v = row.get(revised)
    if v is not None and pd.notna(v) and str(v).strip():
        return str(v).strip().lower()
    return str(row.get(original, "")).strip().lower()


def estimate_sensitivities(cfg):
    a = cfg["assets"]
    out, source = dict(a["default_sensitivity"]), "config defaults"
    path = PROC / "returns.csv"
    if path.exists():
        r = pd.read_csv(path, index_col=0, parse_dates=True)
        proxy = a["proxy"]
        if proxy in r:
            lo, hi = a["sensitivity_clip"]
            for t in a["energy"]:
                if t in r and t != proxy:
                    d = r[[t, proxy]].dropna()
                    if len(d) > 250:
                        out[t] = float(np.clip(d[t].cov(d[proxy]) / d[proxy].var(), lo, hi))
            out[proxy] = 1.0
            source = f"OLS beta on {proxy} daily returns (data/processed/returns.csv)"
    return out, source


def parse_urls(x):
    try:
        urls = json.loads(x) if isinstance(x, str) else list(x)
    except Exception:
        return []
    return [clean_text(u, 400) for u in urls if str(u).startswith("http")][:6]


def build_views(df, cfg, sens, now):
    views, dropped = [], []
    for row in df.to_dict("records"):
        cid = row.get("cluster_id")

        def drop(reason):
            dropped.append({"cluster_id": cid, "reason": reason, "summary": clean_text(row.get("summary", ""), 120)})

        if bool(row.get("is_demonstration", False)):
            drop("synthetic demonstration data"); continue
        if "eligible_candidate" in row and not bool(row["eligible_candidate"]):
            drop("not an eligible oil candidate"); continue
        etype = str(row.get("event_type", "")).strip()
        if etype not in cfg["allowed_event_types"]:
            drop(f"event type not allowed: {clean_text(etype, 40)}"); continue
        bias = pick(row, "revised_wti_bias", "wti_bias")
        if bias not in DIRECTION:
            drop(f"no clear direction ({clean_text(bias, 20)})"); continue
        sev = pick(row, "revised_severity", "severity")
        if sev not in cfg["severity_to_return"]:
            drop(f"severity unknown ({clean_text(sev, 20)})"); continue
        urls = parse_urls(row.get("source_urls", "[]"))
        if not urls:
            drop("no source URLs"); continue

        d = DIRECTION[bias]
        base_ret = cfg["severity_to_return"][sev]
        ext = str(row.get("confidence_in_extraction", "low")).lower()
        conf = cfg["extraction_confidence"].get(ext, cfg["extraction_confidence"]["low"])
        evidence = str(row.get("evidence_status", ""))
        url_derived = "GKG" in evidence or "URL" in evidence
        conf *= cfg["evidence_factor"]["gkg_url_derived" if url_derived else "doc_headline"]

        text = f"{row.get('summary', '')} {row.get('headline', '')}"
        is_claim = bool(CLAIM.search(text))
        if is_claim:
            conf *= cfg["claim_penalty"]
        conf = min(conf, cfg["max_confidence"])

        reasons = []
        if is_claim: reasons.append("claim or warning wording")
        if etype in cfg["always_review_event_types"]: reasons.append("direction ambiguous for crude")
        if int(row.get("timestamp_conflicts", 0) or 0) > 0: reasons.append("timestamp conflict")
        if str(row.get("processing_mode", "")) == "rules fallback": reasons.append("rules fallback, not LLM")
        status = "needs_review" if reasons else "unverified"

        event_id = f"oil-{cid}-{now[:10]}"
        for asset in cfg["assets"]["energy"]:
            s = sens.get(asset, 0.0)
            if s <= 0:
                continue
            views.append({
                "view_id": f"{event_id}-{asset}",
                "event_id": event_id,
                "created_at_utc": now,
                "asset": asset,
                "direction": d,
                "expected_return": round(d * base_ret * s, 6),
                "horizon_days": cfg["horizon_days"],
                "confidence": round(conf, 3),
                "sensitivity": round(s, 3),
                "event_type": etype,
                "severity": sev,
                "summary": clean_text(row.get("summary", "")),
                "mechanism": clean_text(row.get("mechanism", "")),
                "source_urls": urls,
                "evidence_kind": "URL-derived (GKG)" if url_derived else "DOC headline",
                "n_headline_variants": int(row.get("unique_headline_variants", 0) or 0),
                "n_domains": int(row.get("distinct_domains", 0) or 0),
                "extraction_confidence": ext,
                "verification_status": status,
                "review_reasons": reasons,
                "verified": False,
            })
    return views, dropped


def as_matrices(views, assets, statuses=("verified",)):
    """Return P (K x N), Q (K), conf (K) for the optimizer. Only views whose status is allowed."""
    use = [v for v in views if v["verification_status"] in statuses and v["asset"] in assets]
    P = np.zeros((len(use), len(assets)))
    for i, v in enumerate(use):
        P[i, assets.index(v["asset"])] = 1.0
    Q = np.array([v["expected_return"] for v in use])
    conf = np.array([v["confidence"] for v in use])
    return P, Q, conf


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default=str(DEFAULT_INPUT))
    args = ap.parse_args()

    cfg = yaml.safe_load(open(CFG_PATH))
    df = pd.read_csv(args.input)
    sens, sens_source = estimate_sensitivities(cfg)
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    views, dropped = build_views(df, cfg, sens, now)

    PROC.mkdir(parents=True, exist_ok=True)
    (PROC / "views.json").write_text(json.dumps(views, indent=2))
    flat = pd.DataFrame(views)
    if len(flat):
        flat.assign(source_urls=flat["source_urls"].map(json.dumps),
                    review_reasons=flat["review_reasons"].map("; ".join)).to_csv(PROC / "views.csv", index=False)
    pd.DataFrame(dropped).to_csv(PROC / "views_dropped.csv", index=False)

    n_events = flat["event_id"].nunique() if len(flat) else 0
    log_event("views", "run_finished", input=args.input, candidates=len(df), events_kept=n_events,
              views=len(views), dropped=len(dropped), sensitivity_source=sens_source,
              needs_review=int((flat["verification_status"] == "needs_review").sum()) if len(flat) else 0)

    print(f"Candidates read: {len(df)} | events kept: {n_events} | per-asset views: {len(views)} | dropped: {len(dropped)}")
    print("Sensitivities:", {k: round(v, 2) for k, v in sens.items()}, f"({sens_source})")
    if dropped:
        print("\nDropped:\n" + pd.DataFrame(dropped).groupby("reason").size().to_string())
    if len(flat):
        show = flat[flat["asset"] == cfg["assets"]["proxy"]][
            ["event_id", "event_type", "direction", "expected_return", "confidence", "verification_status", "summary"]]
        print("\nWTI-proxy rows (one per event):\n" + show.to_string(index=False, max_colwidth=60))
    print("\nAll views have verified=False. Set status via verify.py or analyst review before the optimizer uses them.")


if __name__ == "__main__":
    main()