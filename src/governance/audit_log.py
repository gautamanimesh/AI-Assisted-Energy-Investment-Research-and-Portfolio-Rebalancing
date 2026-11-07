"""Append-only JSONL audit trail shared by all steps.

Usage:
    from src.governance.audit_log import log_event
    log_event("views", "run_finished", n_views=12)
"""
import json
from datetime import datetime, timezone
from pathlib import Path

LOG = Path(__file__).resolve().parents[2] / "logs" / "audit_log.jsonl"


def log_event(stage, event, **details):
    LOG.parent.mkdir(exist_ok=True)
    record = {
        "ts_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "stage": stage,
        "event": event,
        "details": details,
    }
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, default=str) + "\n")