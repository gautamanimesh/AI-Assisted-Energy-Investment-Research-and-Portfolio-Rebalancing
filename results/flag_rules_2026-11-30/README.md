# Flag rule fitted on 2011–2013, 30 Nov 2026

This is the frozen flag rule used by the weekly hedge experiment and the full-engine backtest. The reasoning is in `docs/PROJECT_LOG.md`, entry 43.

## What was run

- **Data:** `data/processed/hedging_engine/returns.csv`, SHA-256 `76eea7862b4985f479cbf7f8dc84842805b06207534be7bf41ea32f9a5419600`. Only 2011-06-27 to 2013-12-31 is read.
- **Experiment rules:** `stat_core/experiments.yaml`, SHA-256 `9a51aafcd4a59ca004bf1bdee77571aa77fc8636b3ca6a0206f5632a3be57150`.
- **Engine config:** `stat_core/config.yaml`, SHA-256 `1b65d95cda502245db53ddb4abea9ede31d3ac61fb16bd0ea66d954d83c1b086`.
- **Command:** `python -m stat_core calibrate-flags --returns data/processed/hedging_engine/returns.csv --output <folder>`

## Rule

h_adj = clip(h_dyn × (1 + Σk), 0.75 h_dyn, 1.25 h_dyn), with the same k for USO and UNG. Each k comes from {−0.25, −0.125, 0, 0.125, 0.25}, by the highest after-cost hedge effectiveness of the GJR-DCC hedge on the training window. Ties go to the smaller |k|.

| Flag | Raised in training | k | AI flag that inherits it |
|---|---|---|---|
| `high_vol` | 0% of 104 weeks | 0 | `llm_vol_spike` |
| `oil_correlation_drop` | 66% of 104 weeks | −0.125 | `llm_oil_equity_decoupling` |

Training-window HE: 0.331 with the rule, 0.326 without.

## Files

| File | What it holds |
|---|---|
| `flag_rules.json` | The fitted rules, the AI rules, decision counts, flag frequencies, training HE, and the experiment-rules hash |
| `calibration_table.csv` | Training HE for all 25 pairs of k |
| `frozen_config.json` | The engine config and its hash |
