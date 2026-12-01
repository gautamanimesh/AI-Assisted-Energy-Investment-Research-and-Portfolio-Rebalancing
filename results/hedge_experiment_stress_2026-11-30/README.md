# Weekly hedge experiment on the stress windows, 30 Nov 2026

This folder holds the out-of-sample run of the weekly hedge experiment with the **statistical** flag rule, on the three stress windows. The AI arm is not here: it needs the agent replay, which needs pinned models and an API key. The reasoning is in `docs/PROJECT_LOG.md`, entries 42–44. The flag rule it applies is frozen in `results/flag_rules_2026-11-30/`.

## What was run

- **Data:** `data/processed/hedging_engine/returns.csv`, SHA-256 `76eea7862b4985f479cbf7f8dc84842805b06207534be7bf41ea32f9a5419600` (the same file as the stress test).
- **Engine config:** `stat_core/config.yaml`, SHA-256 `1b65d95cda502245db53ddb4abea9ede31d3ac61fb16bd0ea66d954d83c1b086`, unchanged since the stress test.
- **Experiment rules:** `stat_core/experiments.yaml`, SHA-256 `9a51aafcd4a59ca004bf1bdee77571aa77fc8636b3ca6a0206f5632a3be57150`, hashed on 2026-12-01 03:31:29 UTC, before this run.
- **Flag rule** (fitted on 2011-06-27 to 2013-12-31 only): `high_vol` k = 0, `oil_correlation_drop` k = −0.125, inside a ±25% band around the dynamic hedge.
- **Sleeve and trading:** the 11 equities in equal weights, rebalanced monthly, hedged with USO and UNG. Decisions on Fridays, filled at the next close, 5 bp per unit change in h. The dynamic hedge is GJR-DCC.
- **Intervals:** paired stationary bootstrap, mean block 20, 5,000 resamples, seed 8803.
- **Command,** once per window:
  `python -m stat_core hedge-experiment --returns data/processed/hedging_engine/returns.csv --rules results/flag_rules_2026-11-30/flag_rules.json --window <start> <end> --output <folder>`

## Files (one folder per window)

| File | What it holds |
|---|---|
| `frozen_config.json` | The engine config and its hash |
| `experiment.json` | The window, the experiment rules and their hash, the fitted rules, and the rules the AI flags would inherit |
| `hedge_experiment_results.csv` | One row per arm: HE with its 95% interval, the difference from static and from plain dynamic with intervals, drawdowns, volatility, turnover, cost |
| `flags_by_decision.csv` | The statistical flags raised at each Friday decision in the window |
| `<arm>_target_hedges.csv` | The weekly target hedge ratios for each arm |

## Results

| Window | Static HE | Dynamic HE | Dynamic + flags HE | Flags − dynamic [95%] | Flags − static [95%] | Correlation flag raised |
|---|---|---|---|---|---|---|
| Oil crash 2014–16 | 0.468 | 0.471 | 0.472 | +0.001 [−0.000, +0.003] | +0.003 [−0.020, +0.038] | 16% of 81 weeks |
| COVID 2020 | 0.293 | 0.298 | 0.311 | +0.013 [−0.012, +0.052] | +0.018 [−0.081, +0.081] | 61% of 18 weeks |
| Ukraine 2022 | 0.472 | 0.458 | 0.459 | +0.001 [−0.013, +0.020] | −0.013 [−0.051, +0.018] | 44% of 43 weeks |

1. **The flag rule helped a little in every window, and never significantly.** All three intervals against plain dynamic contain zero.
2. **The largest gain came where the oil link broke most,** in COVID. That's the regime the rule is meant for.
3. **Drawdowns barely moved:** −16.8% for both in the oil crash, −25.9% for both in COVID, and −16.3% against −16.5% in Ukraine. Turnover and cost fell slightly, because the rule shrinks the hedge.
4. **The engine reproduces itself.** Static and dynamic HE match the frozen stress test (`results/stress_test_2026-11-14/`) exactly.

## Limits

- **The volatility flag carries no rule.** `high_vol` fired in 51%, 100% and 21% of the weeks in these windows, but it never fired in 2012–2013, so its k is 0. These results can't say whether a volatility rule would help.
- **The windows are short.** COVID has 18 weekly decisions.
- **One rule was tested,** fitted on one 2½-year window. The k grid is coarse.
