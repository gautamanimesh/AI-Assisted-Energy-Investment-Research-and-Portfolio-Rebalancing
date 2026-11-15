# Historical hedge stress test, 14 Nov 2026

This folder holds the frozen-config run of the hedging engine's stress test on real data. The reasoning and findings are in `docs/PROJECT_LOG.md`, entries 24–28.

## What was run

- **Data:** `data/processed/hedging_engine/returns.csv` (SHA-256 `76eea7862b4985f479cbf7f8dc84842805b06207534be7bf41ea32f9a5419600`), built from the 2026-11-14 raw snapshots. It covers 3,870 days, from 2011-06-27 to 2026-11-13. The frozen record gives the path the file had when the test ran, `data/processed/step3/returns_step3.csv`. The file was renamed on 2026-11-15, and its bytes are unchanged.
- **Config:** `stat_core/config.yaml`, frozen at 2026-11-14 18:48:37 UTC before any result existed. Its SHA-256 is `1b65d95cda502245db53ddb4abea9ede31d3ac61fb16bd0ea66d954d83c1b086`. The runner's own copy, `run/frozen_config.json`, carries the same hash.
- **Sleeve:** the 11 equities in equal weights, rebalanced monthly, hedged with USO and UNG.
- **Methods:** six hedge methods across three stress windows (oil crash 2014-06-20 to 2016-02-11; COVID 2020-02-19 to 2020-06-30; Ukraine 2022-02-24 to 2022-12-30).
- **Trading:** decisions on Fridays, filled at the next close, with 5 bp per change in h.
- **Intervals:** paired stationary bootstrap with mean block 20, 5,000 resamples and seed 8803.
- **Command:** `python -m stat_core stress --returns data/processed/hedging_engine/returns.csv --output <run folder>`. Runtime 1,137 s. No LLM was used.

## Files

| File | What it holds |
|---|---|
| `frozen_config.json` | The pre-registration record: the config, its hash, the data hash, and which settings the test uses |
| `hedge_stress_results.csv` | One row per window and method: HE with its 95% interval, gain over static with its interval, drawdowns, volatility, turnover, cost |
| `run/` | Everything the runner wrote, per window and method: weekly target hedges, daily active hedges and daily returns (unhedged, gross, net, cost, turnover). Also `assumptions.json` and the runner's `frozen_config.json` |
| `figures/stress_hedge_ratios.png` | Weekly oil and gas hedge ratios for each method, 2012–2022, with the stress windows shaded and the static hedge dashed |
| `figures/stress_cumulative.png` | Growth of $1 in each window, unhedged and under each method |
| `make_figures.py` | Rebuilds both figures from `run/` into a new folder |

## Results

| Window | Static HE [95%] | Best dynamic method, gain over static [95%] | Max drawdown, unhedged → static |
|---|---|---|---|
| Oil crash 2014–16 | 0.468 [0.359, 0.546] | GJR-DCC +0.002 [−0.021, +0.037] | −39.8% → −15.8% |
| COVID 2020 | 0.293 [−0.142, 0.531] | GJR-DCC +0.005 [−0.086, +0.058] | −58.6% → −36.1% |
| Ukraine 2022 | 0.472 [0.383, 0.557] | GJR-DCC −0.014 [−0.054, +0.016] | −29.2% → −18.7% |

1. **Hedging works**, but no dynamic method beat the static hedge. Across 12 comparisons no interval lies above zero, and both rolling regressions were significantly worse in COVID.
2. **Static was near the ceiling.** A constant hedge fitted on each window's own days, which needs hindsight, reaches HE 0.470, 0.307 and 0.474. Static reached 0.468, 0.293 and 0.472.
3. **COVID broke the relationship.** The sleeve's correlation with USO fell from 0.65 to 0.54 while its volatility rose from 24% to 94%. On 21 April 2020 USO fell 25% while the stocks fell 2%.
4. **A lead to test:** EWMA had the shallowest drawdown and the highest ending value in every window, but these are single-path numbers with no interval.

## Limits

- **One history per window:** each window happened once, and the intervals resample that history.
- **Survivors only:** the sleeve is today's 11 stocks.
- **USO changed in April 2020:** it restructured that month.
- **Costs:** financing of the short is excluded, and costs are charged only on changes in h.
- **Multiple comparisons:** twelve comparisons at 95% would give about 0.6 false positives by chance.
