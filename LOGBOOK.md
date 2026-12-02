# Logbook

What has changed in this repository, newest first, and where things stand now. Read this first if you're new to the repo or have been away.

- This logbook says **what** changed and **where** (pull requests, branches, files).
- [`docs/PROJECT_LOG.md`](docs/PROJECT_LOG.md) says **why**: every decision, finding and test, numbered, with the report section each one feeds. Entries here point to it.
- **Rule:** every pull request adds a dated entry at the top of the log below, and updates "Where things stand" if it changes them.

## Where things stand (2 December 2026)

**Deadlines** (course assignment statement):
- Final presentation and live demo: Thursday 3 Dec or Tuesday 8 Dec, 15–20 minutes.
- Final report: Tuesday 8 Dec. At most 15 pages plus appendices, with an executive summary.

**`master` has:**
- the versioned data snapshot;
- the hedging engine (`stat_core/`) and its frozen stress-test results;
- the EIA statistical views;
- the crude-oil specialist agent.

**Waiting for review, in order** (each PR is built on the one above it):

| Order | PR | What it adds | Base |
|---|---|---|---|
| 1 | [#7](https://github.com/gautamanimesh/AI-Assisted-Energy-Investment-Research-and-Portfolio-Rebalancing/pull/7) | Synthesizer, critic, natural-gas specialist, and the research pipeline command | `master` |
| 2 | [#8](https://github.com/gautamanimesh/AI-Assisted-Energy-Investment-Research-and-Portfolio-Rebalancing/pull/8) | Experiments: frozen flag rule, weekly hedge experiment, full-engine backtest, agent replay and scoring, plus first results | #7 |
| 3 | [#9](https://github.com/gautamanimesh/AI-Assisted-Energy-Investment-Research-and-Portfolio-Rebalancing/pull/9) | One main pipeline: the notebook (`FINAL_PIPELINE.ipynb`), dashboard and PM gate, running on the agents and experiments above | #8 |

Merge them in that order. GitHub moves each one onto `master` when the PR below it merges.

- **Branch `final_pipeline_generation`** (the first notebook and dashboard) is **superseded by #9.** Its commits are inside #9. Please build on #9's branch, `pipeline/integrated-main`, not on it.
- **To run the demo before the merges,** check out `pipeline/integrated-main`, then open `FINAL_PIPELINE.ipynb` or run `python dashboard.py`. `RUN_DEMO.md` on that branch explains the setup.

**Open team decisions:**
1. **τ for Black-Litterman in daily units.** Runs use a provisional 0.05/252 (PROJECT_LOG entry 35).
2. **Which model to pin, and its documented training cutoff.** The proposal is Claude Opus 4.6; the first real run used Gemini (entries 38, 46).
3. **Adopting the recommended two-layer view format** (entry 21; the progress report, section 4.2).
4. **Where the build departs from the workflow report** (entry 22).

**Still to do:**
- Rerun the real-model replay through #9's pipeline, with the full 8/8/5 sampling.
- Collect dated news history before 7 Nov 2026.
- Write the final report from `docs/PROJECT_LOG.md`.

## Log

### 2026-12-02 · PR #9 · One main pipeline (open)
**By** Narender Senthil, merging Inderjeet Singh Bhullar's `final_pipeline_generation`.
- **Core:** the project's agents and experiments from #7–#8.
- **On top:** the notebook, dashboard, PM approval gate, archived GDELT news in the agents' evidence packets, a Gemini client fix, and a 30-day buffer after each model's training cutoff.
- **Removed:** the duplicate agent code.
- **Fixed:**
  - The dashboard's Run button crashed on every run.
  - Scripted test runs no longer feed views into the engine.
  - Forecast uncertainty now has a floor, so identical answers don't make a view look certain.
  - A GJR-DCC run that took about 10 hours now takes about 2½ minutes, with identical results.
- **Tests:** 135 pass.
- **Project log:** entries 46–47. Item-by-item comparison: `docs/INTEGRATION_NOTES.md`.

### 2026-12-01 · Branch `final_pipeline_generation` (superseded by #9)
**By** Inderjeet Singh Bhullar.
- **Added:** `FINAL_PIPELINE.ipynb`, `dashboard.py`, a PM gate, news packets, and the course source material in `docs/source_material/`.
- **First real model run:** Gemini, 2 Fridays, reduced sampling. It ran end to end.
- **Duplication:** it was built before #7–#8, so it re-implemented them. #9 resolves this.

### 2026-12-01 · PR #8 · Experiments (open)
**By** Narender Senthil.
- **Pre-registered experiment rules:** `stat_core/experiments.yaml`.
- **Flag rule:** fitted on 2011–2013 only. Hedge 12.5% less when the energy stocks' link to oil weakens.
- **Built:** the weekly hedge experiment, the full-engine backtest, and agent replay with Brier-score scoring.
- **Result:** on the three crisis windows, the statistical flag rule adds a small gain that is not significant.
- **Results:** `results/flag_rules_2026-11-30/`, `results/hedge_experiment_stress_2026-11-30/`.
- **Project log:** entries 42–45. Entry 45 is the progress report for the team.

### 2026-11-21 · PR #7 · Synthesizer, critic, gas specialist (open)
**By** Narender Senthil.
- **Gas specialist:** a natural-gas (Henry Hub) agent.
- **Synthesizer:** reconciles oil and gas through a fixed mechanism map.
- **Critic:** passes, flags or drops each view and fails closed.
- **Pipeline command:** `python -m src.research.pipeline`.
- **Project log:** entries 39–41.

### 2026-11-16 · PR #6 · Crude-oil specialist (merged)
**By** Narender Senthil.
- **Agent:** a crude-oil (WTI) agent that works with Gemini or Claude, plus a formula that turns its forecast into one engine view.
- **Models are chosen by training cutoff.**
- **Project log:** entries 36–38.

### 2026-11-15 · PR #5 · EIA statistical views (merged)
**By** Narender Senthil.
- **Rules:** four pre-registered rules from EIA data: crude stocks, gas storage, WTI curve slope, crack spread.
- **Finding:** in daily units, τ = 0.05 gives the views almost all the weight.
- **Project log:** entries 32–35.

### 2026-11-15 · PR #4 · Naming (merged)
**By** Narender Senthil.
- **Rename:** the engine is "the hedging engine" everywhere. The return file is `data/processed/hedging_engine/returns.csv`.
- **Project log:** entry 31.

### 2026-11-14 · PR #3 · Hedging engine and stress-test results (merged)
**By** Narender Senthil.
- **Engine:** `stat_core/` with 46 tests.
- **Frozen stress-test results:** `results/stress_test_2026-11-14/`. Hedging works, but no dynamic method beat the static hedge.
- **Security:** API keys exposed in `.env.example` were replaced with placeholders. They are still in git history and must be revoked.
- **Project log:** entries 24–30.

### 2026-11-14 · PR #2 · Status review (merged)
**By** Narender Senthil.
- **Reviewed:** view-format gaps, where the build differs from the workflow report, and the stress-test findings.
- **Project log:** entries 21–28.

### 2026-11-14 · PR #1 · Data snapshot and project log (merged)
**By** Narender Senthil.
- **Data:** dated, hashed snapshots from Yahoo, EIA and FRED, with a public time (`available_at`) on every row. See `data/DATA_INDEX.md` and `data/catalog.csv`.
- **Started** `docs/PROJECT_LOG.md`.
- **Project log:** entries 1–20.

### 2026-11-07 · `master` · News pipeline and instrument directory
- **News pipeline** (Nallajarla Gautam Animesh): GDELT news fetching, ranking and Gemini analysis of news.
- **Instrument directory** (Narender Senthil): the 23 configured instruments.

### 2026-11-06 · `master` · Initial scaffolding
**By** Nallajarla Gautam Animesh: the repository structure and README.
