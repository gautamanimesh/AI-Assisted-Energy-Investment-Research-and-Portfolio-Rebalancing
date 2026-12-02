# Integration: one main pipeline (1 December 2026)

Two pipelines existed:

- the project's own, in PRs #7–#8 (agents, experiments);
- the teammate branch `final_pipeline_generation` (notebook, dashboard, PM gate). It was built from `master` before those PRs, so it re-implemented the agents and experiments in `src/research/integrated_agents.py`.

This branch keeps the project's pipeline as the core and takes everything the teammate branch added on top. Details: `docs/PROJECT_LOG.md`, entries 46–47.

## What each version did better

| Area | Kept from | Why |
|---|---|---|
| Specialists, synthesizer, critic | PRs #6–#7 | Mechanism map with direction rules; per-claim evidence checks; critic sees claims and evidence items, with code checks it can't overrule; prompts hashed and pinned; 120+ tests |
| Flag rule, hedge experiment, engine backtest, replay, scoring | PR #8 | Pre-registered rules (`experiments.yaml`), joint fit on GJR-DCC, resumable atomic replay, AI-coverage check |
| Notebook, dashboard, one-call orchestration | teammate branch | The demo front end; kept, now running on the core above |
| PM approval gate with simulated orders | teammate branch | Fills the workflow's "Gate / Authorize" step, which had no owner |
| Archived GDELT news in packets | teammate branch | Conservative public time (later of first-seen and retrieval), filtered before clustering. Ported to `src/research/news_evidence.py` |
| Gemini client fix | teammate branch | `response_json_schema` worked on real calls, where the pydantic-class form did not. Plus the model-version check, now always on |
| Lazy `arch` import and SciPy optimizer fallback | teammate branch | Runs on machines without `arch` or CVXPY; the solver used is recorded |
| 30-day margin after the training cutoff | teammate branch | A buffer for cutoffs documented only to the month (`clean_margin_days`) |

## What changed in the merge

- `src/research/integrated_agents.py` is removed; its news functions live in `news_evidence.py`.
- `src/evaluation/integrated_pipeline.py` is rewritten on the project's modules. It keeps the same function names and output files, so the notebook and dashboard read it unchanged:
  - `run_pipeline`, `latest_proposal`, `data_inputs`, `read_news`, `news_asof`;
  - `manifest.json`, `coverage.csv`, `agents_<date>.json`, `hedge_metrics.csv`, and so on.
- **The default hedge is GJR-DCC with the frozen flag rule.** Any other method gets a 2011–2013 refit, labelled as not pre-registered.
  - GJR-DCC drives only the sleeve-level hedge experiment.
  - The full engine keeps its configured hedge model. GJR-DCC over all 13 assets took minutes per proposal.
  - The experiment's GJR-DCC path now starts in the month before the window. That is exact, because each month refits from scratch: the frozen COVID result reproduces to 1e-16. A scripted run takes about 2½ minutes.
- **Fixture mode now uses the scripted stand-ins** in `src/research/scripted.py`, which the tests use too. It is always a smoke run: no views, no flags, no AI arm. The old fixture labelled scripted momentum views as "statistical" and let them into the engine.
- **The dashboard's Run button was broken.** It passed an `event` argument `run_pipeline` didn't accept. It now runs the pipeline and then plays the saved records.
- **New:** a floor of 1 percentage point on each forecast's uncertainty (`min_forecast_std_pct`). The teammate's real run showed identical answers (std 0) making a view nearly certain.
- **The specialists' prompts** now say news items are unverified leads (`crude_specialist_v2`, `gas_specialist_v2`).
- **τ is provisional:** 0.05/252 in daily units, the teammate's choice, recorded in every manifest. The team still has to decide it (entry 35).

## Still open

- **No historical news archive before 7 Nov 2026.** Weather, LNG and EIA text aren't collected either.
- **The teammate's real Gemini run** (`gemini-3.1-flash-lite`, 2 Fridays, 2/2/2/1 samples) used the old pipeline. It needs rerunning here, with the full protocol and a documented cutoff.
- **τ and the model choice** are still team decisions.
