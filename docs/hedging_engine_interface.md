# Provisional hedging-engine input and output contract, version 0.1

This is an integration proposal for the team, not a revision of the approved
workflow document. All examples are illustrative and all trading is simulated.

## Input A: market returns

Wide CSV with one `available_at` field followed by the configured instrument
columns. Each value is a decimal daily adjusted-close simple return: 0.01 means
1%. Each timestamp must include a timezone and represent when the completed
return was observable. Do not label an end-of-day return with midnight.

```text
available_at,XOM,CVX,...,USO,UNG
2026-11-05T21:00:00Z,0.01,-0.002,...,0.005,-0.008
```

That line illustrates the layout; literal `...` is not valid input. Use all 13
configured symbols. Times must be sorted and unique, and the available history
must contain no missing/nonfinite observations. At least 252 observations are
required by the default risk model. Preserve the price cache and retrieval
manifest upstream. Use `adjusted_prices_to_returns` to check common inception,
gaps and >40% price jumps, with explanations for verified jumps.

## Input B: portfolio state

JSON fields accepted by `propose`:

| Field | Meaning |
|---|---|
| `decision_at` | Timezone-aware decision timestamp |
| `current_positions` | Every equity and hedge, expressed as signed fractions of equity-sleeve capital; actual drifted holdings at decision time |
| `initial_allocation` | Default false; true permitted only for an all-zero book and explicitly exempts first funding from turnover cap |
| `reference_weights` | Optional complete nonnegative equity reference, summing to one |
| `reference_available_at` | Required when a reference is supplied; cannot be in the future |
| `horizon_days` | Integer trading-day forecast horizon; default 21 |
| `static_training_end` | Required for `static_ols`; explicit past timestamp |
| `outcomes` | Optional matured calibration outcomes (below) |

A positive USO position is long. The output field `hedge_ratios.USO` uses the
opposite convention: positive means short. All-cash input is only for initial
setup; normal calls require the actual held positions, not the previous target
weights copied without allowing for market drift.

Calibration outcome fields: `agent_id`, `predicted_at`, `matured_at`,
`probability_up` in [0,1], `realized_up` boolean. The prediction time must precede
maturity, and only outcomes strictly older than the decision are scored. Upstream
must deduplicate predictions and retain one record per resolved forecast.

## Input C: approved unified views

```json
{
  "available_at": "2026-11-06T21:05:00Z",
  "views": [{
    "view_id": "xom-outlook-001",
    "agent_id": "energy-equities",
    "assets": {"XOM": 1.0},
    "expected_return": 0.03,
    "sample_std": 0.02,
    "horizon_days": 21,
    "available_at": "2026-11-06T21:00:00Z",
    "evidence_ids": ["filing-001"],
    "evidence_available_at": ["2026-11-05T15:00:00Z"],
    "gate_passed": true,
    "origin": "human"
  }],
  "regime_flags": [],
  "disagreement": 0.2,
  "gate_passed": true,
  "origin": "human"
}
```

Absolute views have one +1 exposure. Relative views have +1 and -1, e.g.
`{"XOM": 1.0, "CVX": -1.0}`. These coefficients define a research comparison,
not allocation weights. The engine only supports views on configured equities.

**Proposed addition (2026-11-15; the team still has to agree it):** a relative
view may also compare two equal-weighted groups. Each long name gets +1/m and
each short name -1/n, e.g. oil producers against refiners:
`{"COP": 0.25, "EOG": 0.25, "OXY": 0.25, "DVN": 0.25, "VLO": -0.5, "MPC": -0.5}`.
A pair is the case m = n = 1. Equal coefficients within each side carry group
membership only, never sizes. Long-only groups, unequal coefficients, zeros and
sides that don't total +1 and -1 are rejected. This lets one piece of evidence
become ONE view on a group, rather than one view per stock that Black-Litterman
would count as independent evidence (PROJECT_LOG entry 21). The EIA statistical
views use it (entry 32).

Both view and synthesis `origin` must be `statistical`, `human` or `llm`.
Every LLM-origin object also requires a pinned `model_id` and timezone-aware
`model_training_cutoff`; its timestamp must be later than that cutoff. This
includes flags-only LLM synthesis. Every specialist and the synthesis model
must pass this rule. No historical upper-bound exception is currently provided.

Evidence timestamp <= view timestamp <= synthesis timestamp <= decision time.
The engine checks metadata and passed gates. It cannot independently prove that
the quoted source supports the forecast; that belongs to the critic/evidence gate.
Upstream is responsible for expiry/retraction of outdated views and correct
provenance labels. Unknown extra fields (including weight suggestions) fail.

The interface enforces one horizon per proposal. Split conflicting horizons into
separate agreed forecast runs upstream. `sample_std` is the standard deviation
of repeated estimates of the same cumulative mean forecast, not volatility of
daily market returns and not the standard error divided by sqrt(number of calls).

## Output: proposal JSON

`equity_weights`, `hedge_ratios`, `base_hedge_ratios`, signed `target_positions`,
`trade_deltas`, `expected_returns_daily`, `net_commodity_betas`, `trust_scores`,
`turnover`, `estimated_cost_fraction`, `checks`, `diagnostics`, data/decision times
and config hash. A passing result has status `ready_for_risk_and_pm_review`.
`blocked_by_checks` must never be executed. Infeasible optimization and invalid
inputs raise exceptions, rather than silently weakening constraints.

Outputs are research proposals only. Even a passing result needs the external
risk/PM gate. The explainer can read the proposal but must not alter its numbers.
