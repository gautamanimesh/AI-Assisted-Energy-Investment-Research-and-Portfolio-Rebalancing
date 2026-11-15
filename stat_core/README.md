# Hedging engine (`stat_core`)

The portfolio-construction and hedging engine. It takes market-return histories, current positions and approved research views, and produces a **proposal for risk and PM review**: equity weights, USO/UNG hedge ratios, trades, estimated costs, residual commodity exposure and a pass/fail result for every rule. It does not call an LLM, approve a trade or connect to a broker.

**LLMs give views and flags; formulas set the weights.** An input that tries to supply a portfolio weight is rejected.

Status on 2026-11-14:
- 46 tests pass.
- The historical hedge stress test has been run on a frozen config. Its results are in [`results/stress_test_2026-11-14/`](../results/stress_test_2026-11-14/), and the reasoning is in `docs/PROJECT_LOG.md`, entries 24–28.

## Run it

From the repo root:

```bash
pip install -r requirements.txt
python -m pytest -q                                   # 46 tests in tests/
python -m stat_core demo --output outputs/demo_example
python -m stat_core stress --returns data/processed/hedging_engine/returns.csv --output outputs/stress_<date>
```

**Outputs:** every output directory must be new, and runs never overwrite. `outputs/` is git-ignored. A result worth keeping gets copied into `results/<name>/` with its own README.

**Demo:** the demo uses clearly labelled synthetic returns and momentum views, and starts from cash with an explicit initial-funding exemption from the turnover cap. Its saved inputs can be fed back through the proposal command:

```bash
python -m stat_core propose --returns outputs/demo_example/input_returns.csv --state outputs/demo_example/input_state.json --views outputs/demo_example/input_views.json --output outputs/propose_example
```

**Views:** leave out `--views` to use the reference prior with no views. Pass `--config path/to/config.yaml` to use another agreed configuration.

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
    I --> J["OUTPUT: auditable proposal JSON<br/>awaits Step 4 and PM review"]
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
| `backtest.py`, `evaluate.py`, `stress.py` | Monthly equal-weight sleeve, next-close hedge simulation, HE/drawdown/costs, paired stationary bootstrap, stress runner |
| `demo.py`, `__main__.py` | Synthetic data and command-line entry points |

The tests in `tests/` cover:
- **No look-ahead:** future data must never change any hedge ratio or weight.
- **Exact checks:** OLS equals statsmodels; in-sample HE equals R²; Black-Litterman's limits hold and match PyPortfolioOpt.
- **Integration:** GJR-DCC runs end to end.
- **Failures and inputs:** infeasible constraints, evidence gates, next-close timing, and data validation.

## Input contract

The input formats (returns, portfolio state and the view set) are described in [`docs/hedging_engine_interface.md`](../docs/hedging_engine_interface.md). In short:
- **Returns:** a wide CSV of daily simple returns with a timezone-aware `available_at` column. `data/processed/hedging_engine/returns.csv` is already in this format.
- **Views:** each view needs a pick vector over the 11 equities, a cumulative excess-return forecast, the spread of repeated answers, one shared horizon, an availability time, evidence IDs with their public times, and a gate result.
- **LLM views** also need a pinned model ID and a training cutoff earlier than the view.

## Conventions and limits

- **Universe:** the 11 equities plus USO and UNG, as in `config.yaml`. Other instruments can be configured, but the evidence and factor rules must then agree.
- **Units:** all forecasts and covariances passed to Black-Litterman are daily. A view forecasts the cumulative excess return over one explicit horizon; the engine divides the mean and its spread by that horizon, and rejects mixed horizons.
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

- Statistical views from the EIA data (inventories, storage, curve slope, crack spread).
- A weekly backtest of the whole engine.
- Calibrated flag rules and the Markov regime model.
- Rebalancing on drift or events.
- The explainer LLM.
- The PM workflow (Steps 4–5).
- A full share and financing ledger.

The research side must deliver views in the contract above. `docs/PROJECT_LOG.md`, entry 21, lists what `src/research/views.py` would need to change.
