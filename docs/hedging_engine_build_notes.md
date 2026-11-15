# Hedging-engine build notes — 2026-11-07

Implemented the first offline statistical portfolio framework in `stat_core/`.
It accepts timestamped return histories, current holdings and approved views,
then produces formula-generated equity weights, hedge ratios, proposed trades,
estimated costs and independent rule-check results for later risk/PM review.

The build includes Ledoit-Wolf, GJR-GARCH/DCC, OLS/EWMA hedges, Black-Litterman,
constrained optimization, matured-outcome trust, bounded regime adjustments,
synthetic integration data, a stress experiment runner and a worked notebook.
No real data was downloaded, no historical performance claim was made and no
GitHub changes were pushed.

All 46 pytest checks passed. The tests cover all hedge methods' future-data invariance, weight invariance,
OLS equivalence to statsmodels, HE/R-squared identity, Black-Litterman limits and
PyPortfolioOpt parity, GJR/DCC integration, infeasible constraints, evidence gates,
next-close timing, paired bootstrap, data validation and immutable config/cache.

The notebook's code cells were executed sequentially in a fresh Python process;
its synthetic result files and chart are under `outputs/notebook_synthetic_*`.
The chart was inspected and its evaluation-period axis corrected. The local
pytest environment uses existing system modelling packages; versions are stored
in proposal run manifests. An unrelated anyio plugin emits a pytest deprecation
warning; it does not affect the numerical tests.

Next: agree input fields/units, supply approved point-in-time data, validate
provisional trust and flag rules on training data, then run the historical
statistical tests. Additional economic views, Markov regimes, event/drift policies,
LLM explanation, PM integration and a full share/financing ledger remain separate
integration work. The original build README (kept outside this repo) has the exact scope and assumptions.

Existing report, workflow and handoff files were preserved. This session record
is inside the project; the external study log was not changed.
