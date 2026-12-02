# Clean-window run on Gemini, 2 December 2026

The project's main pipeline (`src/evaluation/integrated_pipeline.py`) on a real model, over every clean Friday the model allows. The reasoning is in `docs/PROJECT_LOG.md`, entries 53–56.

- **Model:** `gemini-3.1-flash-lite` (version `3.1-flash-lite-05-2026`), all four agents. The training cutoff is bounded by the release month, 2026-05-31, plus the 30-day margin.
- **Decisions:** 14 Fridays, 10 Jul to 9 Oct 2026, all clean. Registered sampling: 8 answers per specialist and synthesizer, 5 critic votes.
- **Evidence:** EIA data and market statistics only; no news (entry 50).
- **Hedge:** GJR-DCC with the frozen flag rule (`results/flag_rules_2026-11-30/`). The engine uses its configured `rolling_ols_126`. τ is provisional at 0.05/252.
- **How it was produced:**
  - The first pass ran all 14 Fridays. 3 of them (31 Jul, 7 Aug, 11 Sep) hit Google's rate limit (429) and failed closed.
  - The run in this folder reused the 11 finished decisions unchanged and reran those 3, with at least 6 seconds between calls. `manifest.json` records `reused_from` and `rerun`.

## Results

| | |
|---|---|
| Decisions that produced views | **14 of 14** |
| Critic verdicts | WTI: 3 pass, 11 flag. Henry Hub: 3 pass, 8 flag, 1 drop |
| AI regime flags | **None.** The decoupling probability ranged 0.11–0.20 and the volatility-spike probability 0.18–0.24, all below the 0.5 threshold |
| Statistical flags | `high_vol` 5 times (k = 0, no effect); `oil_correlation_drop` never |
| Hedge experiment (sleeve HE) | static 0.369 [0.139, 0.546]; dynamic 0.407 [0.287, 0.501]. Dynamic + statistical flags and dynamic + AI flags are identical to dynamic. Dynamic − static +0.038, interval crossing zero |
| Full-engine backtest (68 days) | EIA views: annualised return 48.4%, volatility 18.5%, max drawdown −7.9%, HE 0.327. AI views: 50.7%, 18.4%, −7.6%, 0.311. Too short to infer anything |
| Forecast accuracy (matured forecasts) | Brier 0.250–0.257 (a coin flip scores 0.25), hit rate 0.40–0.56 on 9–10 forecasts per agent, while 67–80% of outcomes were up |

**Reading:** the system ran end to end on a real model, and every control worked on real failures: rate limits, rejected answers, critic flags and drops, the uncertainty floor and the model-version check. There is no evidence of forecasting skill, and the AI raised no regime flag, so the AI arms equal their baselines. With 14 decisions this is a demonstration, not a test.

`agents/<date>/` holds every packet, answer, rejection and verdict.
