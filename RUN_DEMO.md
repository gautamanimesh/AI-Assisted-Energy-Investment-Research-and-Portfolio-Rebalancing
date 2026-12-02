# Run the integrated demo

Start here: **`FINAL_PIPELINE.ipynb`** (repository root), or the dashboard (`python dashboard.py`). Both run the project's main pipeline through `src/evaluation/integrated_pipeline.py`:

- **Agents:** the crude and gas specialists, synthesizer and critic in `src/research/` (PRs #6–#7).
- **Evidence:** packets of EIA data, market statistics and archived GDELT news (`src/research/news_evidence.py`).
- **Formula layer:** views and regime flags from `stat_core/views_llm.py`.
- **Evaluation:** the frozen flag rule (`results/flag_rules_2026-11-30/`), the weekly hedge experiment and the full-engine backtest (`stat_core/`, PR #8).
- **Gate:** the PM gate in `src/governance/pm_gate.py`.

Without an API key, the notebook and dashboard run in **fixture** mode. Scripted stand-ins replace the models, so the flow can be shown, but a scripted run never produces views, flags or AI evidence.

## 1. Setup (Python 3.11–3.13)

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt    # full: arch (GJR-DCC) and CVXPY
jupyter lab FINAL_PIPELINE.ipynb
```

`requirements-demo.txt` is a lighter install without `arch` and CVXPY:

- the optimizer falls back to an equivalent SciPy solver, and says so in each proposal;
- only `HEDGE_METHOD = 'rolling_ols_252'` works, and its flag rule is a 2011–2013 refit, not the pre-registered one.

## 2. Real model (Gemini or Claude)

1. Copy `.env.example` to `.env` and set `GEMINI_API_KEY`, `GEMINI_MODEL` and `MODEL_TRAINING_CUTOFF`. Never paste a key into a cell.
2. **The cutoff** must be the provider's documented training-data cutoff, in timezone-aware ISO form. If only a month is documented, use its last instant.
   - Don't guess it. Without it, model mode refuses to run.
   - A decision counts as clean only **30 days after** the cutoff (`clean_margin_days` in each agent's settings).
3. **The model ID** must be the exact version the API reports, not an alias. A reply from another model version is rejected, as for Claude.
4. **Sampling:**
   - Keep `SAMPLES = 8` and `CRITIC_SAMPLES = 5` for the registered protocol: 29 calls per decision.
   - `2`/`2` is a cheap quick look. The manifest records `research_protocol: false`.
5. **Claude:** set `PROVIDER = 'anthropic'`, `ANTHROPIC_API_KEY`, and an exact `MODEL`.

## 3. Demo flow (notebook sections)

1. **Settings.** `gjr_dcc` is the pre-registered hedge for the hedge experiment: about 2–3 minutes for a 6-Friday window, plus the agents' calls. `rolling_ols_252` takes seconds. The full engine always uses its configured hedge model.
2. **Data and archived news.** News is **off** by default (`NEWS = False`, log entry 50): there is no news history before 7 Nov 2026, so the agents use EIA data and market statistics. The archive can still be inspected here.
3. **The weekly agent replay.** Each date is written to `<output>/agents/<date>/` (atomic and resumable), plus `agents_<date>.json` for the dashboard.
4. **Agent decisions and evidence.**
5. **Hedge experiment.** Unhedged, static, dynamic, dynamic + statistical flags, and dynamic + AI flags. The AI arm exists only when every decision is clean.
6. **Full-engine backtest and forecast scores.**
7. **Live proposal.** It falls back to EIA views when no clean AI view exists, and says so.
8. **PM gate.** The default is pending. Scripted or unclean runs can never create orders.
9. **The frozen stress-test results.**

## 4. Dashboard

```bash
python dashboard.py            # http://127.0.0.1:8765, local only
```

- **Replay saved results:** replays any `outputs/integrated_*` run, or the bundled `results/integrated_fixture_example/replay`. It makes no API calls.
- **Run:** runs the pipeline, then plays its records through the same view.

## 5. Tests

```bash
python -m pytest -q
```

See `docs/INTEGRATION_NOTES.md` for what was merged from which branch, and `docs/PROJECT_LOG.md` entries 46–47 for the decisions.
