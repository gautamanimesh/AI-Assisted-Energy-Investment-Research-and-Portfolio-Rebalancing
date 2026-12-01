# Run the integrated demo

Start here: **`FINAL_PIPELINE.ipynb`** (repository root). It is already executed in fixture mode, but Run All reproduces it. No API key is needed for the offline fixture. The original engine, data, frozen stress results and legacy news scripts remain available.

## 1. Setup (Python 3.11 or 3.12 recommended)

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements-demo.txt
jupyter lab FINAL_PIPELINE.ipynb
```

In Jupyter choose the Python environment you just created, then **Run All Cells**. On Windows, use `python -m jupyterlab FINAL_PIPELINE.ipynb` if the jupyter command is unavailable. The portable install uses the original rolling OLS hedge and a SciPy implementation of the same constrained objective if CVXPY is missing. Full installation: `pip install -r requirements.txt` (adds `arch` and CVXPY; use `HEDGE_METHOD='gjr_dcc'` for the report's intended dynamic benchmark). Full GJR-DCC expanding fits are compute-intensive; run in advance, not on stage. No dependency is silently substituted for GJR-DCC.

## 2. Real model (Gemini or Claude)

1. Get your own Google AI Studio API key and select an available exact Gemini model version; free-tier availability and quotas vary. Never paste the key in a cell. Copy `.env.example` to `.env` (`cp .env.example .env`; Windows `copy .env.example .env`).
2. Set `GEMINI_API_KEY`, `GEMINI_MODEL`, and `MODEL_TRAINING_CUTOFF` in `.env`. Use the provider-documented training cutoff in timezone-aware ISO format; if only a month is documented, use its final instant. If unknown, leave blank: real agents can run, but they cannot supply clean-test views/flags. The client rejects a different or unreported returned model version; choose the exact version reported by the API, not an alias. Do not guess a cutoff. Claude is optional and usually paid (`PROVIDER='anthropic'`, `MODEL` set manually to its exact version, `ANTHROPIC_API_KEY` set).
3. In notebook settings set `MODE='model'`, keep `SAMPLES=8`, `CRITIC_SAMPLES=5` for the report protocol. There are 29 independent calls per decision (8 oil + 8 gas + 8 synthesis + 5 critic). For an inexpensive plumbing preview use `SAMPLES=2`, `CRITIC_SAMPLES=1`; that is not the registered research protocol. For a short two-Friday replay choose dates before the frozen end. Quota errors/invalid replies are recorded; blocked dates never count as successful AI decisions. Start with only section 7 if demonstrating one real model decision: run setup/settings, section 2, then either section 3 to obtain `run['k']` or use the saved fixture calibration for the **same method**. The notebook by default calls both replay and proposal.
4. For actual live news and market prices set `LIVE_NEWS=True`, `REFRESH_MARKET=True` and rerun the proposal cell. Live GDELT collection may hit rate limits; cached news is labeled and never backdated. The live price refresh requires yfinance and internet. EIA remains the bundled historical snapshot, so this is a prototype, not production-quality live data. If news or prices cannot be retrieved, show the frozen proposal instead (explicitly dated Nov 13). The frozen archive is from Nov 7 and covers a few hours, not a complete history.

## 3. Demo flow

- Section 2: show the date, real archived GDELT metadata/URLs and quality gate.
- Sections 3–4: show oil/gas specialists, synthesis, critic, valid sample counts, directional forecasts, uncertainty and citations. `agents_*.json` contains every accepted response and failure.
- Sections 5–6: show common-sleeve hedge comparison (unhedged, static OLS, dynamic, statistical flags and fixture/AI flags), cumulative performance, hedge ratios, portfolio replay and forecast scoring. A missing or ineligible real agent decision suppresses the entire AI comparison arm; the baseline remains.
- Section 7: show portfolio weights, base vs adjusted USO/UNG hedges, residual betas, independent IPS checks.
- Section 8: explicitly approve/reject only after review; the default is pending. Scripted fixtures and non-clean model runs cannot generate simulated order instructions. Historical replay authorization is hypothetical, not human approval.
- Section 9: show the original real statistical stress-test results. No claim that an AI arm beats static is supported by the fixture.

## 4. Dashboard integration

Call `src.evaluation.integrated_pipeline.run_pipeline()` for comparison or `latest_proposal()` for a single decision. Each creates a new `outputs/` directory; `results/integrated_fixture_example/` includes a tested frozen example. Artifacts: `manifest.json`, `news_manifest.json`, `news_raw.json`, `agents_YYYY-MM-DD.json`, `coverage.csv`, `flag_calibration.json`, `hedge_metrics.csv`, `daily_returns.csv`, `hedge_ratios.csv`, `forecast_scores.csv`, `portfolio_metrics.csv`, `portfolio_daily.csv`, `portfolio_trace.json`; proposal folder: `agents.json`, `views.json`, `proposal.json`, `pm_gate.json`, `manifest.json`. Dashboard should load these files rather than replicate finance calculations. Display the `mode`, data date, model cutoff, coverage and approval status prominently. No dashboard UI is included in this delivery.

## 5. Tests

```bash
python -m pytest -q tests/test_integrated_pipeline.py
python -m pytest -q  # full suite requires full requirements
```

See `docs/INTEGRATION_NOTES.md` for scope and caveats. Do not commit `.env`, `.git` copied from either upload, environments or local logs. The project report notes previously exposed keys; revoke/rotate those independently.
