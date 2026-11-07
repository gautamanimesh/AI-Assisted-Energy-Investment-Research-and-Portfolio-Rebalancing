# AI-Assisted Energy Investment Research and Portfolio Rebalancing

Governed flow: **Propose (LLM) -> Verify -> Constraints -> Optimize -> Gate (PM) -> Act (simulated)**

## Folder layout

| Path | Purpose | Owner |
|---|---|---|
| `config/universe.yaml` | Tickers, sleeves, FRED/EIA series, dates | all |
| `config/ips.yaml` (to add) | Synthetic IPS: instrument list, weight caps, turnover limit | Portfolio |
| `src/data/pull_data.py` | Pulls prices, FRED, EIA, EDGAR index into `data/raw/` | Research & Data |
| `src/data/clean.py` (to add) | Raw -> `data/processed/` (returns, aligned panel) | Research & Data |
| `src/research/signals.py` (to add) | Market signals: momentum, inventory surprise, curve proxies | Ideas & Signals |
| `src/research/llm_agent.py` (to add) | LLM reads filings/reports, proposes views WITH source citations | Ideas & Signals |
| `src/research/verify.py` (to add) | Checks each LLM claim against the data/filing text | Ideas & Signals |
| `src/portfolio/hedge.py` (to add) | Rolling hedge ratios / correlations between the two sleeves | Portfolio |
| `src/portfolio/optimizer.py` (to add) | cvxpy optimizer: views + constraints -> weights | Portfolio |
| `src/risk/checks.py` (to add) | Deterministic checks: caps, concentration, turnover | Portfolio |
| `src/governance/gate.py` (to add) | PM approval step, override log | Portfolio |
| `src/governance/audit_log.py` (to add) | Append-only JSONL audit trail | all |
| `src/evaluation/backtest.py` (to add) | Baseline vs automated vs human-in-loop | all |
| `src/evaluation/security_tests.py` (to add) | Prompt-injection and missing-data tests | all |
| `notebooks/` | Exploration and demo | all |
| `tests/` | Unit tests for risk checks and optimizer | all |
| `logs/` | Audit logs, run outputs (not committed) | |
| `docs/` | Slides, architecture diagram, report drafts | all |

## Setup

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env     # then fill keys
python -m src.data.pull_data
```

Free keys: FRED (fred.stlouisfed.org), EIA (eia.gov/opendata). SEC needs only a User-Agent.

## Outputs of the data step (`data/raw/`)
`prices_adj_close.csv`, `prices_volume.csv`, `prices_quality_report.csv`, `fred_macro.csv`,
`eia_energy.csv`, `edgar_filings_index.csv`, `manifest.json` (source, time, rows per file).

## Notes
- USO/UNG/DBA etc. are futures-linked ETFs, not spot. Returns use ETF prices.
- Only energy has EIA data. Metals/agri research inputs come from prices, FRED, and filings for now.
