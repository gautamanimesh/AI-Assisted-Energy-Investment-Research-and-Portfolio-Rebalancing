# Integrated demo: start here

Run **`FINAL_PIPELINE.ipynb`** or `python dashboard.py`. Both run the project's main pipeline:

archived news and EIA packets → crude and gas specialists → synthesizer → critic → formula views and flags → hedging engine → hedge experiment and engine backtest → PM gate.

- [LOGBOOK.md](LOGBOOK.md): what has changed and where things stand. Start here if you've been away.
- [RUN_DEMO.md](RUN_DEMO.md): setup and real-model mode.
- [Integration notes](docs/INTEGRATION_NOTES.md): what was merged from which branch.

---

# AI-Assisted Energy Investment Research and Portfolio Rebalancing

Governed flow: **Propose (LLM) -> Verify -> Constrain (IPS) -> Optimize -> Gate (PM) -> Act (simulated)**

Current focus: the **energy** sleeves (stocks XOM, CVX, COP, OXY, EOG, SLB, HAL and ETFs USO, UNG). Metals and agriculture are built as an extension test of the same code.

## Status

| Stage | Status | Notes |
|---|---|---|
| Data pull and cleaning | Built, run on real data | Prices, FRED, daily log returns, sleeve returns |
| Hedge test | Built, run on real data | Correlation, beta, hedge effectiveness (HE), calm vs stress test |
| News pipeline (GDELT -> Gemini -> ranking) | Built, tested on simulated inputs | Notebook logic ported to modules; live run of the modules still to do |
| Views (events -> per-asset views) | Built, tested on simulated inputs | All views leave with `verified=False` |
| Audit log | Built | One JSON line per run |
| EIA and EDGAR | Pull code written | Not used in any result yet |
| Hedging engine (`stat_core/`) | Built, 135 tests (with the agents, experiments and integrated pipeline); hedge stress test run on real data | Optimizer, IPS checks, hedge models, Black-Litterman. Results in `results/stress_test_2026-11-14/` |
| Statistical views (momentum, EIA) | Built, pre-registered; not yet evaluated | Four EIA rules in `stat_core/eia_views.yaml`: crude stocks, gas storage, WTI curve slope, crack spread. Command `python -m stat_core eia-views` |
| Crude-oil specialist agent (LLM) | Built, tested offline; no real model run yet | `src/research/crude_specialist.py`: 8 independent answers on a dated EIA evidence packet, from Gemini or Claude (`src/research/llm_clients.py`); a formula (`stat_core/views_llm.py`) turns the oil forecast into a group view. Needs the provider, a pinned model, its training cutoff and that provider's key |
| Synthesizer and critic (LLM) | Built, tested offline; no real model run yet | `src/research/synthesizer.py` reconciles the specialists using `config/mechanism_map.yaml`; `src/research/critic.py` passes, flags or drops each view and never changes a number; `python -m src.research.pipeline` runs the chain. Log entries 39–40 |
| Natural-gas specialist (LLM) | Built, tested offline; no real model run yet | `src/research/gas_specialist.py`: EIA storage (vs the 5-year same week), Henry Hub spot, UNG volatility; formula view "EQT vs oil producers" via UNG. Log entry 41 |
| Experiments: flag rules, weekly hedge experiment, weekly full-engine backtest, agent replay | Built; flag rule fitted on 2011–2013; hedge experiment run on the stress windows | `stat_core/flags.py`, `hedge_experiment.py`, `engine_backtest.py`, `src/research/replay.py`; rules in `stat_core/experiments.yaml`. Results in `results/flag_rules_2026-11-30/` and `results/hedge_experiment_stress_2026-11-30/`. Log entries 42–44 |
| PM gate, simulated orders | Built (`src/governance/pm_gate.py`) | A named human approves or rejects; approval yields simulated orders only, and never for scripted or unclean runs |

## Folder layout

| Path | Purpose |
|---|---|
| `config/universe.yaml` | Tickers, sleeves, FRED/EIA series, dates |
| `config/news.yaml` | News pipeline settings (GDELT window, model, caps, ranking weights) |
| `config/view_mapping.yaml` | Assumptions that map events to asset views (severity size, confidence, sensitivities) |
| `config/data_sources.yaml` | Registry of every versioned ticker and series (Yahoo, EIA, FRED), reviewed jumps and bad prints |
| `data/DATA_INDEX.md` | **Start here for data.** What each file holds, when values became public, known issues |
| `docs/PROJECT_LOG.md` | Dated log of decisions, findings and tests, with the reasoning; the source for the final report |
| `stat_core/` | Hedging engine: risk models, hedge ratios, Black-Litterman, optimizer, IPS checks, stress test. See `stat_core/README.md` |
| `tests/` | 135 pytest checks for `stat_core`, the agents and their model clients, including that future data never changes a hedge ratio, weight or view |
| `docs/hedging_engine_interface.md` | Input formats the hedging engine accepts: returns, portfolio state, views |
| `results/` | Finished results worth keeping, one folder per run with its own README |
| `data/catalog.csv` | One row per data file: rows, date range, source URL, SHA-256 |
| `src/data/snapshot_pull.py` | Keyless dated raw snapshots into `data/raw/<source>/<YYYY-MM-DD>/` (never overwrites) |
| `src/data/build_processed.py` | Raw snapshots -> `data/processed/{market,eia,fred,hedging_engine}/` with `available_at` times, plus the catalog |
| `src/data/pull_data.py` | Pulls prices, FRED, EIA, EDGAR index into `data/raw/` (`--only` to pull one source) |
| `src/data/clean.py` | Raw -> `data/processed/` (returns, sleeve returns, aligned macro) |
| `src/portfolio/hedge.py` | Hedge table and `docs/rolling_correlation.png` |
| `src/research/gdelt_fetch.py` | Downloads oil news metadata (DOC API, else 15-minute GKG archive files) |
| `src/research/news_process.py` | Quality gate, SQLite archive, syndication-aware story clustering |
| `src/research/event_agent.py` | Gemini event extraction and self-audit; rules-only fallback |
| `src/research/news_rank.py` | Research-priority ranking, CSV/SQLite/brief export, charts |
| `src/research/run_news.py` | Runs the whole news pipeline |
| `src/research/views.py` | Ranked leads -> per-asset view records (`views.json`) |
| `src/research/crude_specialist.py`, `config/crude_specialist.yaml` | Crude-oil specialist: evidence packet, N independent answers, checks, forecast; `--dry-run` calls no model |
| `src/research/gas_specialist.py`, `config/gas_specialist.yaml` | Natural-gas specialist: storage, Henry Hub and UNG evidence packet; same rules as crude |
| `src/research/specialist.py` | What every commodity specialist shares: answer schema, checks, aggregation, run, command |
| `src/research/llm_clients.py` | Provider-neutral model clients (Gemini, Claude): one `answer(prompt)` method returning JSON text |
| `src/research/agent_common.py` | What every agent shares: settings checks, model pinning, independent sampling, answer-status rule |
| `src/research/synthesizer.py`, `config/synthesizer.yaml`, `config/mechanism_map.yaml` | Synthesis agent and the cross-commodity mechanisms it may use |
| `src/research/critic.py`, `config/critic.yaml` | Critic agent: devil's advocate with a pass / flag / drop verdict per view |
| `src/research/pipeline.py` | Runs specialists -> synthesizer -> critic -> engine views at one decision |
| `src/governance/audit_log.py` | Append-only JSONL audit trail (`logs/audit_log.jsonl`) |
| `docs/midpoint_report.tex` | Midpoint checkpoint report |
| `logs/` | Audit log and run outputs (not committed) |

To add: `config/ips.yaml`, `src/research/verify.py`, `src/portfolio/optimizer.py`, `src/risk/checks.py`, `src/governance/gate.py`, `src/evaluation/backtest.py`, `src/evaluation/security_tests.py`, `tests/`.

The hedging engine's optimizer, IPS checks, hedge backtest and tests already exist in `stat_core/` and `tests/`. Build on those rather than starting new files.

## Setup

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env     # then fill keys
```

Keys in `.env` (no quotes, no spaces around `=`):

| Key | Used by | Where to get it |
|---|---|---|
| `FRED_API_KEY` | `pull_data.py` | fred.stlouisfed.org (free) |
| `EIA_API_KEY` | `pull_data.py` | eia.gov/opendata (free) |
| `SEC_USER_AGENT` | `pull_data.py` | Your name and email, e.g. `Jane Doe jane@school.edu` |
| `GEMINI_API_KEY` | `event_agent.py`; `crude_specialist.py` with `provider: gemini` | Google AI Studio (free tier) |
| `ANTHROPIC_API_KEY` | `crude_specialist.py` with `provider: anthropic` | platform.claude.com (paid); or sign in with `ant auth login` |

If the FRED key is not found, install `python-dotenv` and check that `.env` is in the project root.

## Run order

Versioned data (no API keys; see `data/DATA_INDEX.md`):

```bash
python -m src.data.snapshot_pull      # dated raw snapshot: Yahoo prices, EIA, FRED
python -m src.data.build_processed    # processed files + data/catalog.csv
```

Hedging engine (see `stat_core/README.md`):

```bash
python -m pytest -q                   # 135 tests (engine, agents, model clients, experiments, integrated pipeline)
python -m stat_core stress --returns data/processed/hedging_engine/returns.csv --output outputs/stress_<date>
```

Original pipeline (local outputs, needs keys):

```bash
python -m src.data.pull_data      # raw data -> data/raw/
python -m src.data.clean          # returns + sleeve returns -> data/processed/
python -m src.portfolio.hedge     # hedge table + docs/rolling_correlation.png
python -m src.research.run_news   # GDELT -> agent -> ranking -> data/processed/news/
python -m src.research.views      # ranked leads -> data/processed/views.json
```

Crude-oil specialist (see `config/crude_specialist.yaml`; real runs need the provider, the pinned model and its key in `.env`):

```bash
python -m src.research.crude_specialist --decision-at 2026-11-13T21:00:00Z --dry-run --output outputs/crude_packet_<date>
python -m src.research.crude_specialist --decision-at 2026-11-13T21:00:00Z --output outputs/crude_<date>
python -m src.research.gas_specialist --decision-at 2026-11-13T21:00:00Z --dry-run --output outputs/gas_packet_<date>
python -m src.research.pipeline --decision-at 2026-11-13T21:00:00Z --output outputs/pipeline_<date>   # all agents pinned
```

Useful flags for `run_news`: `--rules-only` (no LLM), `--skip-fetch` (reuse saved data), `--no-plots`.
With no live data the code uses the last saved snapshot and labels it `CACHED`. It never substitutes demo data.

## Outputs

- `data/raw/`: `prices_adj_close.csv`, `prices_volume.csv`, `prices_quality_report.csv`, `fred_macro.csv`, `eia_energy.csv`, `edgar_filings_index.csv`, `manifest.json` (source, time, rows per file).
- `data/processed/`: `returns.csv`, sleeve returns, aligned macro, hedge table.
- `data/processed/news/`: event table, `oil_research_candidates.csv`, ranked brief, SQLite archive; charts in `docs/`.
- `data/processed/`: `views.json`, `views.csv`, `views_dropped.csv` (each drop has a reason).
- `logs/audit_log.jsonl`: one line per run (time, stage, counts, data source, mode).

## How the views work

For each ranked lead: `expected_return = direction x severity_return x beta_to_USO`.

- Severity sizes (assumptions): low 0.25%, medium 0.50%, high 1.00% WTI move over 5 days.
- Confidence: agent label low/medium/high = 0.2/0.4/0.6; x0.5 if the evidence is only URL-derived; x0.5 if the text is a claim ("claims", "warns", "reportedly"); capped at 0.6.
- Dropped: event type "other", unknown direction or severity, no source URL.
- `needs_review`: claim wording, refinery events, timestamp conflicts, rules-only labels.
- `as_matrices()` returns P, Q and confidence for Black-Litterman, and by default only **verified** views. Until `verify.py` exists, the optimizer gets no views.

## Hedge test (energy, 2018-01 to 2026-11)

| Sleeve | Corr. | Beta | HE in | HE out | Calm | Stress | p (calm = stress) |
|---|---|---|---|---|---|---|---|
| Energy | 0.449 | 0.446 | 0.225 | 0.082 | 0.402 | 0.521 | 0.004 |
| Metals | 0.654 | 1.132 | 0.349 | 0.493 | 0.642 | 0.692 | 0.090 |
| Agriculture | 0.223 | 0.352 | 0.058 | 0.032 | 0.198 | 0.271 | 0.147 |

Stress = VIX above its 80th percentile. HE out of sample uses beta from the first half.
Reading: energy sleeves move together more in stress, but the hedge ratio is not stable out of sample (22.5% to 8.2%).

## Known limits

- GKG gives URL-derived labels, not headlines. Article bodies are never read.
- The self-audit is the same model re-reading its own answer. It is a consistency check, not verification.
- The live news window is about 4 hours, so no return test is possible yet. A historical GDELT pull is needed.
- Scores, view sizes and confidence factors are heuristics, not forecasts.
- USO and UNG are futures-linked ETFs, not spot. Roll cost is not modelled yet.
- The Fisher z-test ignores autocorrelation, and stress days cluster in 2020, so p-values are approximate.
- The news agent covers crude oil only. UNG has no event coverage yet.
- Only energy has EIA data.
- Three flagged price moves (ADM 2024-01, SLV 2026-01, UNG 2026-02) are being checked against a second source.