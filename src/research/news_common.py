"""Shared paths and helpers for the oil news pipeline."""
from datetime import datetime, timezone
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT / "data" / "raw" / "gdelt"
OUT_DIR = ROOT / "data" / "processed" / "news"
DOCS_DIR = ROOT / "docs"
CFG_PATH = ROOT / "config" / "news.yaml"


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def load_cfg():
    with open(CFG_PATH) as f:
        return yaml.safe_load(f)


def load_env():
    """Read .env if python-dotenv is installed; otherwise rely on normal environment variables."""
    try:
        from dotenv import load_dotenv
        load_dotenv(ROOT / ".env")
    except ImportError:
        pass