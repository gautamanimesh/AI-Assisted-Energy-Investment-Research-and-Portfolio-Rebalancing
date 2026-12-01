# Hedging engine (`stat_core`)

The portfolio-construction and hedging engine. It takes market-return histories, current positions and approved research views, and produces a **proposal for risk and PM review**: equity weights, USO/UNG hedge ratios, trades, estimated costs, residual commodity exposure and a pass/fail result for every rule. It does not call an LLM, approve a trade or connect to a broker.

**LLMs give views and flags; formulas set the weights.** An input that tries to supply a portfolio weight is rejected.

Status on 2026-11-15:
- 128 tests pass, including the agents', their model clients' and the experiments'.
- The historical hedge stress test has been run on a frozen config. Its results are in [`results/stress_test_2026-11-14/`](../results/stress_test_2026-11-14/), and the reasoning is in `docs/PROJECT_LOG.md`, entries 24–28.
- The flag rule has been fitted on 2011–2013 and tested on the stress windows with statistical flags. The results are in [`results/flag_rules_2026-11-30/`](../results/flag_rules_2026-11-30/) and [`results/hedge_experiment_stress_2026-11-30/`](../results/hedge_experiment_stress_2026-11-30/), and the reasoning is in entries 43–44.
- Statistical views from the EIA data are built and pre-registered (`views_eia.py`, `eia_views.yaml`; log entries 32–35). They haven't been evaluated against returns yet.

## Run it

From the repo root:

```bash
pip install -r requirements.txt
python -m pytest -q                                   # 128 tests in tests/
python -m stat_core calibrate-flags --returns data/processed/hedging_engine/returns.csv --output outputs/flag_rules_<date>
python -m stat_core hedge-experiment --returns ... --rules <flag_rules.json> --window 2025-10-03 2026-10-09 [--ai-flags <replay>/ai_flags.json] --output ...
python -m stat_core engine-backtest --returns ... --window START END --arm none|momentum|eia|ai --flags none|statistical|ai [--rules ...] [--views-root <replay>] --output ...
python -m stat_core demo --output outputs/demo_example
python -m stat_core stress --returns data/processed/hedging_engine/returns.csv --output outputs/stress_<date>
python -m stat_core eia-views --returns data/processed/hedging_engine/returns.csv --decision-at 2026-11-13T21:00:00Z --output outputs/eia_views_<date>
python -m stat_core eia-views --returns data/processed/hedging_engine/returns.csv --output outputs/eia_views_history_<date>
```

**Outputs:** every output directory must be new, and runs never overwrite. `outputs/` is git-ignored. A result worth keeping gets copied into `results/<name>/` with its own README.

**Demo:** the demo uses clearly labelled synthetic returns and momentum views, and starts from cash with an explicit initial-funding exemption from the turnover cap. Its saved inputs can be fed back through the proposal command:

```bash
python -m stat_core propose --returns outputs/demo_example/input_returns.csv --state outputs/demo_example/input_state.json --views outputs/demo_example/input_views.json --output outputs/propose_example
```

**Views:** leave out `--views` to use the reference prior with no views. Pass `--config path/to/config.yaml` to use another agreed configuration.

**EIA views:** `eia-views` with `--decision-at` writes `views.json`, which `propose --views` accepts, plus `details.json`, with one record per rule saying whether a view was made and why not. Without `--decision-at` it writes `views_history.csv` for every Friday close. Either way it first writes `frozen_eia_views.json`, the rules with their SHA-256. The four rules are in `eia_views.yaml`:

| View | Signal (EIA) | Long vs short (equal-weighted groups) |
|---|---|---|
| `eia_crude_inventory` | Commercial crude stocks, % vs the 5-year same-week mean | oil E&P vs refiners |
| `eia_gas_storage` | Lower-48 gas storage, % vs the 5-year same-week mean | gas E&P vs oil E&P |
| `eia_wti_slope` | log(WTI contract 1 / contract 2); stops 2024-04-05 with the EIA curve | oil E&P vs integrated |
| `eia_crack_spread` | 3-2-1 NYH crack, USD/bbl vs the same week in the prior 5 years | refiners vs integrated |

- Each rule makes at most one view.
- The size of a view is slope × (signal − its training mean). The slope comes from an expanding-window regression of the spread's 21-session return after the next-close fill, fitted only on windows that had closed by the decision.
- `sample_std` is the Newey-West standard error of the fitted mean.
- A rule makes no view until it has 104 weeks of such pairs, or when its signal is missing or stale.

**Stress test:** the stress command freezes the config **before** calculating anything. It then runs all six hedge methods and writes the hedge histories, `hedge_stress_results.csv` and paired 95% intervals from 5,000 stationary-bootstrap resamples.
- GJR-DCC refits monthly on an expanding window, so the full run takes about 20 minutes.
- If an estimation fails, the run raises an error rather than quietly substituting another model.

## Model flow

```mermaid
flowchart TD
    A["INPUT: timestamped daily returns<br/>current positions, approved views, matured outcomes"] --> B["As-of validation<br/>exclude future data; check evidence and model cutoffs"]
    B --> C["Trust model<br/>OUTPUT: bounded reliability per agent"]
    B --> D["Risk model<br/>OUTPUT: daily covariance"]
    C --> E["Black-Litterman<br/>INPUT: reference prior, P, Q, Omega<br/>OUTPUT: daily expected returns"]
    D --> E
    B --> F["Hedge models<br/>OLS / EWMA / GJR-DCC<br/>OUTPUT: hedge map and commodity exposures"]
    F --> G["Preset flag rules<br/>OUTPUT: bounded hedge adjustment"]
    E --> H["Constrained optimizer<br/>OUTPUT: equity weights and hedge notionals"]
    G --> H
    H --> I["Independent IPS checks<br/>OUTPUT: pass/fail reasons, trades and costs"]
    I --> J["OUTPUT: auditable proposal JSON<br/>awaits risk and PM review"]
```

## Modules

| File | Responsibility |
|---|---|
| `config.yaml`, `config.py` | Provisional settings, validation, config freeze with SHA-256 |
| `interfaces.py` | Typed research views, evidence gate, model cutoff, calibration history, proposal |
| `timing.py`, `data.py` | As-of slicing, timezone checks, CSV input with `available_at`, immutable cache, inception and jump checks |
| `risk.py` | Ledoit-Wolf; Student-t GJR-GARCH marginals with a hand-written DCC (monthly refits, daily filtering) |
| `hedges.py` | None, static OLS, rolling 126/252-day OLS, EWMA (λ = 0.94) and GJR-DCC hedge ratios; bounded flag adjustments |
| `meta_allocator.py` | Trust scores from matured forecasts; answer spread turned into Ω |
| `bl.py` | Black-Litterman posterior, tested against PyPortfolioOpt |
| `optimizer.py` | CVXPY allocation with name caps, subsector caps, total turnover and residual commodity-beta limits |
| `ips_checks.py` | Independent checks of the optimizer's result, including hedge bands |
| `engine.py` | The complete proposal function |
| `views_stat.py`, `regime.py` | 12-1 momentum views; causal volatility and correlation flags |
| `views_eia.py`, `eia_views.yaml` | Pre-registered EIA views: release-time signals, matured-target regressions, Newey-West dispersion |
| `flags.py`, `experiments.yaml` | Flag rules: statistical flags at each Friday, the rule h × (1 + Σk) inside the ±25% band, k fitted on 2011–2013 only; the AI flags inherit the matching rule |
| `hedge_experiment.py` | Weekly hedge arms on the equal-weight sleeve: none, static, dynamic, dynamic + statistical flags, dynamic + AI flags, with paired bootstrap intervals |
| `engine_backtest.py`, `experiment_commands.py` | Weekly full-engine backtest on a drifting book (next-close fills, untraded when a check fails), and the commands for all three experiments |
| `views_llm.py` | Formula adapter for the LLM agents: commodity forecast -> one group view (Q = β × forecast); `unified_view_set` applies the critic's verdicts (drop / widen / pass, fails closed); `llm_*` flags; matured outcomes for trust |
| `backtest.py`, `evaluate.py`, `stress.py` | Monthly equal-weight sleeve, next-close hedge simulation, HE/drawdown/costs, paired stationary bootstrap, stress runner |
| `demo.py`, `__main__.py` | Synthetic data and command-line entry points |

The tests in `tests/` cover:
- **No look-ahead:** future data must never change any hedge ratio or weight. That includes EIA reports whose week has ended but that aren't yet public.
- **Exact checks:** OLS equals statsmodels; in-sample HE equals R²; Black-Litterman's limits hold and match PyPortfolioOpt.
- **Integration:** GJR-DCC runs end to end.
- **Failures and inputs:** infeasible constraints, evidence gates, next-close timing, and data validation.
- **EIA views:**
  - release times: Wednesday and Thursday 10:30 ET, the holiday shift, and 17:00 ET daily prices;
  - seasonal norms;
  - fits use only matured targets;
  - Newey-West matches statsmodels;
  - one history pass equals separate as-of calls.

## Input contract

The input formats (returns, portfolio state and the view set) are described in [`docs/hedging_engine_interface.md`](../docs/hedging_engine_interface.md). In short:
- **Returns:** a wide CSV of daily simple returns with a timezone-aware `available_at` column. `data/processed/hedging_engine/returns.csv` is already in this format.
- **Views:** each view needs a pick vector over the 11 equities (one stock at +1, or two equal-weighted groups at +1/m and −1/n), a cumulative excess-return forecast, the spread of repeated answers, one shared horizon, an availability time, evidence IDs with their public times, and a gate result.
- **LLM views** also need a pinned model ID and a training cutoff earlier than the view.

## Conventions and limits

- **Universe:** the 11 equities plus USO and UNG, as in `config.yaml`. Other instruments can be configured, but the evidence and factor rules must then agree.
- **Units:** all forecasts and covariances passed to Black-Litterman are daily. A view forecasts the cumulative excess return over one explicit horizon; the engine divides the mean and its spread by that horizon, and rejects mixed horizons.
- **τ depends on the units.** In daily units, τ = 0.05 gives the prior very little weight. Black-Litterman put about 99% of the weight on each EIA view and about 92% on each momentum view, against 23–53% and about 5% in annual units (log entry 35). Choose τ on validation data with this in mind.
- **Reference prior:** without dated market-cap weights the prior uses equal weights, and is labelled a reference prior rather than a market equilibrium.
- **Trust:** a provisional bounded score built from Brier score and hit rate. New agents start at 1.0, and only outcomes that matured before the decision count.
- **No views on the hedge ETFs.** Commodity views must reach the portfolio through equity views or an agreed hedge flag.
- **Hedge ratios:** `h_USO = 0.4` means a short USO position worth 40% of equity capital; a negative h is a long position. Do not multiply h by beta again. Turnover adds up absolute changes in both sleeves.
- **Flags:**
  - No flag-to-hedge rules are switched on by default. Their direction and size must first be validated on training data.
  - `high_vol` widens the covariance used for Black-Litterman by 1.25.
  - Unknown flags are logged and change nothing.
- **Timing and costs:**
  - Decisions use observed Friday closes, and holiday Fridays are skipped.
  - A new hedge is traded at the next close and earns returns from the session after that. The static stress hedge is estimated through the day before the window.
  - Each change in h costs 5 bp.
- **Research overlay:** this is not a share, financing, borrow or margin ledger.
  - Equity rebalancing costs are left out of the hedge experiments for every method alike.
  - ETF returns already contain the futures roll, so no roll cost is added on top.
- **Data vintage:** adjusted price histories can be revised later. Code that respects timing doesn't by itself guarantee point-in-time data or remove survivorship bias (see `data/DATA_INDEX.md`).

## Still to build

- A curve proxy so the WTI-slope view continues after 2024-04-05 (team decision).
- The Markov regime model (the volatility and correlation flags and their fitted rule exist; log entries 42–44).
- Rebalancing on drift or events.
- The explainer LLM.
- The PM workflow (risk gate, PM approval, simulated orders).
- A full share and financing ledger.

The research side must deliver views in the contract above. `docs/PROJECT_LOG.md`, entry 21, lists what `src/research/views.py` would need to change.
