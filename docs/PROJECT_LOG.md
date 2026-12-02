# Project log

A dated record of the decisions we make, the things we find, and the tests we run, with the reasoning behind each. It exists so the final report can be written from it, and so anyone can explain *why* the project looks the way it does.

## How to add an entry

Add new entries at the bottom, and add one line to the index. Use one entry per idea. Each entry has:

- **Type:**
  - `DECISION`: a choice and why we made it;
  - `FINDING`: something we learned from data or literature;
  - `TEST`: a check and its result;
  - `BUILD`: a component finished;
  - `ISSUE`: open problem.
- **What:** the fact or choice, with numbers.
- **Why / thinking:** the reasoning, and the alternatives we rejected.
- **Evidence:** file, command, commit or source. Every number should be traceable.
- **Report:** the report section it feeds: Intro, Data, Method, Evaluation, Results, Limitations or Governance.

Entries are not edited after the fact. If something changes, add a new entry that refers to the old one by its number.

## Index

| # | Date | Type | Title | Report |
|---|---|---|---|---|
| 1 | 2026-10-15 | DECISION | Scope: two sleeves, research through portfolio construction, simulated only | Intro |
| 2 | 2026-11-06 | DECISION | LLMs give views and flags; formulas set weights | Method, Governance |
| 3 | 2026-11-06 | DECISION | Research question centred on hedge ratios, not LLM views alone | Intro |
| 4 | 2026-11-06 | DECISION | LLM tests only after every model's training cutoff | Method, Limitations |
| 5 | 2026-11-06 | BUILD | Instrument directory (23 instruments) | Data |
| 6 | 2026-11-07 | BUILD | Hedging engine statistical core on synthetic data, 46 tests | Method |
| 7 | 2026-11-07 | FINDING | Simple energy hedge is unstable out of sample | Intro, Results |
| 8 | 2026-11-07 | FINDING | Live news run: 65 records → 15 leads; syndication counted once | Method, Results |
| 9 | 2026-11-07 | DECISION | Hedge-ratio convention: h is notional per unit of equity capital | Method |
| 10 | 2026-11-07 | DECISION | Add a statistical regime-flag arm to isolate the AI's effect | Evaluation |
| 11 | 2026-11-14 | DECISION | Data from keyless public sources only | Data |
| 12 | 2026-11-14 | DECISION | One shared universe, dated raw snapshots, `available_at` on every row | Data, Method |
| 13 | 2026-11-14 | DECISION | Conservative release-time rule for EIA weekly reports | Data, Method |
| 14 | 2026-11-14 | FINDING | EIA stopped publishing the NYMEX futures curve on 2024-04-05 | Data, Limitations |
| 15 | 2026-11-14 | FINDING | Hedging-engine sample starts 2011-06-27, not 2010-01-04 | Data, Method |
| 16 | 2026-11-14 | FINDING | Data quality: bad prints, real crash moves, spin-offs | Data, Limitations |
| 17 | 2026-11-14 | TEST | `stat_core` accepts the real hedging-engine return file | Method |
| 18 | 2026-11-14 | TEST | Fresh clone of the pushed data matches every recorded hash | Data |
| 19 | 2026-11-14 | DECISION | Historical stress test held until the config is frozen | Evaluation |
| 20 | 2026-11-14 | ISSUE | Open items after the data snapshot | — |
| 21 | 2026-11-14 | FINDING | The research layer's views can't enter the hedging engine yet: three view formats | Method, Limitations |
| 22 | 2026-11-14 | FINDING | Where the hedging-engine build differs from the workflow report | Method, Limitations |
| 23 | 2026-11-14 | ISSUE | Status review against the architecture | Intro, Limitations |
| 24 | 2026-11-14 | DECISION | Froze the hedge stress-test settings before running it | Method, Evaluation |
| 25 | 2026-11-14 | TEST | Historical hedge stress test run on the frozen config | Method, Results |
| 26 | 2026-11-14 | FINDING | Hedging works, but no dynamic method beat the static hedge | Results, Evaluation |
| 27 | 2026-11-14 | FINDING | COVID broke the hedge; rolling regressions did significantly worse | Results, Limitations |
| 28 | 2026-11-14 | FINDING | Lead to test: EWMA had the shallowest drawdowns | Results, Limitations |
| 29 | 2026-11-14 | BUILD | Hedging engine and stress-test results moved into this repo | Method |
| 30 | 2026-11-14 | ISSUE | Exposed API keys removed from `.env.example`; the owner must revoke them | Governance |
| 31 | 2026-11-15 | DECISION | Renamed the engine "the hedging engine" across the repo | Method |
| 32 | 2026-11-15 | DECISION | Four EIA view rules, pre-registered before any real-data run | Method |
| 33 | 2026-11-15 | DECISION | Revised before evaluation: EIA views carry only what the signal adds | Method, Limitations |
| 34 | 2026-11-15 | BUILD | EIA views built, tested and run on real data | Method, Data, Limitations |
| 35 | 2026-11-15 | FINDING | In daily units, tau = 0.05 leaves the Black-Litterman prior almost no weight | Method, Limitations |
| 36 | 2026-11-15 | DECISION | Agents: specialists plus a synthesizer; debate only as the critic | Method |
| 37 | 2026-11-15 | BUILD | Crude-oil specialist agent built; no real model run yet | Method |
| 38 | 2026-11-15 | DECISION | Agents can use any provider; the model is chosen by training cutoff first | Method, Limitations |
| 39 | 2026-11-15 | BUILD | Synthesis agent built; it needs a second specialist to matter | Method |
| 40 | 2026-11-15 | BUILD | Critic agent, final view set and pipeline command; no verdict means no views | Method, Evaluation, Limitations |
| 41 | 2026-11-16 | BUILD | Natural-gas specialist built; the synthesizer now has two commodities | Method, Data |
| 42 | 2026-11-30 | BUILD | Experiments built and pre-registered: flag rules, hedge experiment, full-engine backtest, agent replay | Method |
| 43 | 2026-11-30 | DECISION | Flag rule fitted on 2011–2013; the AI gets the question the hedge depends on | Method, Limitations |
| 44 | 2026-11-30 | TEST | Statistical flag rule on the stress windows: small gains everywhere, none significant | Results, Limitations |
| 45 | 2026-12-01 | BUILD | First full draft of the report, written from this log | All |
| 46 | 2026-12-01 | DECISION | One main pipeline: the project's agents and experiments, with the teammate branch's demo layer on top | Prototype, Governance, Method |
| 47 | 2026-12-01 | DECISION | Revised before any clean AI evaluation: news in packets, an uncertainty floor, a cutoff margin | Method, Limitations |
| 48 | 2026-12-02 | BUILD | Repository logbook for anyone opening the repo | — |
| 49 | 2026-12-02 | FINDING | WRDS data in: CRSP confirms the Yahoo returns; OptionMetrics agrees with OVX | Data, Limitations |
| 50 | 2026-12-02 | DECISION | The AI replay runs without news | Method, Limitations |
| 51 | 2026-12-02 | DECISION | The agents use Gemini 2.5 Flash-Lite, the only Gemini model with a documented training cutoff | Method, Limitations |
| 52 | 2026-12-02 | FINDING | The pinned Gemini model is closed to new users, and no other Gemini model documents a cutoff | Method, Limitations |
| 53 | 2026-12-02 | DECISION | The agents use Gemini 3.1 Flash-Lite, with its release month as the cutoff bound | Method, Limitations |
| 54 | 2026-12-02 | TEST | First real-model run: the whole pipeline works on Gemini, and the critic's link field is fixed | Prototype, Evaluation, Governance |
| 55 | 2026-12-02 | TEST | Clean-window run on Gemini: the system works; no flags, no forecasting skill, no AI effect | Evaluation, Limitations, Implementation |
| 56 | 2026-12-02 | TEST | The 3 rate-limited Fridays rerun: 14 of 14 decisions, same conclusion | Evaluation, Implementation |

---

## Entries

### 1 · 2026-10-15 · DECISION · Scope: two sleeves, research through portfolio construction, simulated only
- **What:** Asset Management track, "AI-Assisted Energy Investment Research and Portfolio Rebalancing". There are two sleeves:
  - energy equities (integrated majors, exploration and production, services);
  - commodity-linked ETFs (USO for oil, UNG for gas).
  - The first three workflow stages are in scope: research and data, ideas and signals, portfolio construction and hedging. Risk checks and PM approval are safeguards.
  - Every trade is simulated.
- **Why / thinking:** the equity sleeve and the commodity sleeve share oil and gas exposure. That lets us ask whether one can hedge the other, rather than assuming a stable relationship.
- **Evidence:** `ai_for_finance_proposal.pdf` (team proposal); midpoint report §1.
- **Report:** Intro.

### 2 · 2026-11-06 · DECISION · LLMs give views and flags; formulas set weights
- **What:** no LLM ever outputs a portfolio weight. LLM agents produce dated views (expected return, uncertainty, horizon) and regime flags. A formula pipeline turns them into weights and hedge ratios: trust scores, then Black-Litterman, then a constrained optimizer, with a bounded hedge adjustment.
- **Why / thinking:**
  - Weights from a formula can be audited, reproduced and limited.
  - LLM outputs are not calibrated probabilities, and a weight produced inside a model can't be traced.
  - It keeps the risk checks and the PM gate meaningful.
- **Evidence:** workflow report (`Project_Workflow`); midpoint §6.
- **Report:** Method, Governance.

### 3 · 2026-11-06 · DECISION · Research question centred on hedge ratios, not LLM views alone
- **What:** the research question is whether AI-adjusted hedge ratios cut variance and drawdown in stress periods more than two benchmarks: a static hedge, and a dynamic GJR-GARCH/DCC hedge.
- **Why / thinking:**
  - Feeding LLM views into Black-Litterman for energy stocks alone would repeat existing work ("LLM-Enhanced Black-Litterman").
  - Our own contribution is threefold: the hedge sleeve and its stress-period test, cross-commodity synthesis, and a test that controls for leakage.
  - Optimization and hedging differ. Optimization trades risk for return using forecasts. Hedging cancels a named exposure without a forecast: $100 of XOM with an oil beta of 0.6 is offset by shorting about $60 of the oil ETF.
- **Evidence:** literature review (`Literature_Review`); design discussion.
- **Report:** Intro.

### 4 · 2026-11-06 · DECISION · LLM tests only after every model's training cutoff
- **What:**
  - The clean test window for any LLM result starts after the *latest* training cutoff of all models used.
  - The stress windows (2014–16, 2020, 2022) are tested with statistical hedges only.
  - Any LLM run on those windows is labelled an upper bound.
- **Why / thinking:**
  - A model trained on later text may "remember" what happened, and look-ahead bias is the most common flaw in LLM trading papers.
  - Masking company names doesn't fix this.
  - A recall-propensity audit (adapted from Gao–Jiang–Yan) is planned as a diagnostic, not a cure.
- **Evidence:** literature review; midpoint §9.5.
- **Report:** Method, Limitations.

### 5 · 2026-11-06 · BUILD · Instrument directory (23 instruments)
- **What:** a reviewed directory of the 23 configured instruments (equities and commodity ETFs). For each it records exposure type, exchange and source URL.
- **Evidence:** `data/raw/commodity_instrument_directory.csv` and `.json`, commit 6de8727.
- **Report:** Data.

### 6 · 2026-11-07 · BUILD · Hedging engine statistical core on synthetic data, 46 tests
- **What:** the `stat_core` package (kept locally in `FInal Project/stat_core`, not yet in this repo). It contains:
  - Ledoit-Wolf covariance;
  - Student-t GJR-GARCH with a hand-written DCC;
  - six hedge methods: none, static OLS, rolling OLS over 126 and 252 days, EWMA (λ = 0.94), GJR-DCC;
  - Black-Litterman, checked against PyPortfolioOpt;
  - a cvxpy optimizer with the IPS limits: 15% per name, 40% per subsector, 20% turnover, net oil and gas beta within ±0.2;
  - independent rule checks;
  - a stress runner with paired stationary-bootstrap intervals.
  - All 46 tests passed, including that future data never changes a hedge ratio or weight.
- **Why / thinking:** the statistical baseline is what the AI has to beat, so it was built first, and on synthetic data so no historical result could be seen before the parameters were frozen.
- **Evidence:** the original build notes and build README in the owner's local project folder (the notes are copied here as `docs/hedging_engine_build_notes.md`); midpoint §8.
- **Report:** Method.

### 7 · 2026-11-07 · FINDING · Simple energy hedge is unstable out of sample
- **What:** in the team's first hedge test (2018-01 to 2026-11), the equal-weight energy equities were hedged with the energy ETFs.
  - Hedge effectiveness was 0.225 in sample but 0.082 out of sample, using a beta estimated on the first half.
  - The equity–ETF correlation was higher in stress than in calm periods: 0.521 against 0.402, with p = 0.004. Stress means VIX above its 80th percentile.
- **Why / thinking:** a fixed hedge ratio loses most of its value out of sample, and correlations jump in stress. This is the motivation for dynamic hedges and for testing stress periods separately.
  - Hedge effectiveness (HE) is the share of variance the hedge removes: HE = 0.22 means 22% of the variance is gone.
- **Evidence:** repo `README.md`, "Hedge test"; `src/portfolio/hedge.py`.
- **Report:** Intro (motivation), Results.

### 8 · 2026-11-07 · FINDING · Live news run: 65 records → 15 leads; syndication counted once
- **What:** the GDELT + Gemini pipeline turned 65 records into 30 story clusters. Gemini assessed 24 of them, and 15 specific oil-event leads remained: 5 geopolitical, 4 production, 3 shipping, 2 refinery, 1 demand.
  - One story appeared at 34 near-identical URLs and was treated as one piece of evidence.
- **Why / thinking:** the number of times a story is reposted isn't independent confirmation. Grouping duplicates stops one widely copied story from looking important.
  - The scores rank leads for research; they are not probabilities or return forecasts.
- **Evidence:** midpoint §§5, 7; `src/research/`.
- **Report:** Method, Results.

### 9 · 2026-11-07 · DECISION · Hedge-ratio convention: h is notional per unit of equity capital
- **What:** r_hedged = r_equity − h_oil × r_USO − h_gas × r_UNG − cost.
  - h_oil = 0.4 means shorting USO worth 40% of equity capital, and beta is never multiplied in again.
  - Cost is 5 bps on each change in target notional.
  - A new hedge earns returns only after its next-close fill.
  - Financing and margin are excluded.
- **Why / thinking:** sizing the hedge directly avoids applying beta twice. Excluding financing applies equally to every method compared, so the comparison of variances stays fair.
- **Evidence:** midpoint §8; `stat_core/backtest.py`.
- **Report:** Method.

### 10 · 2026-11-07 · DECISION · Add a statistical regime-flag arm to isolate the AI's effect
- **What:** compare three arms: plain DCC, DCC with statistical regime flags, and DCC with agent flags.
  - The statistical flags are high realized volatility, a correlation break, and a two-state Markov regime.
  - Any flag can move h by at most ±25%.
- **Why / thinking:** suppose "dynamic h + AI flags" beats "dynamic h". That alone can't separate "the AI helped" from "any regime adjustment helps". The statistical-flag arm separates them.
- **Evidence:** midpoint §9.4.
- **Note:** this arm is not yet in the workflow report's evaluation section. Changing that report needs Narender's approval.
- **Report:** Evaluation.

### 11 · 2026-11-14 · DECISION · Data from keyless public sources only
- **What:** prices come from Yahoo (`yfinance`), energy data from EIA's public history spreadsheets, and macro series from FRED's public CSV downloads.
- **Why / thinking:**
  - Anyone can reproduce these without an account.
  - It avoids using any one person's API keys.
  - The rejected alternative was the EIA API v2 and the FRED API, both of which need keys. The original `pull_data.py` uses them.
- **Evidence:** `config/data_sources.yaml`; `src/data/snapshot_pull.py`; `data/DATA_INDEX.md` (Sources).
- **Report:** Data.

### 12 · 2026-11-14 · DECISION · One shared universe, dated raw snapshots, `available_at` on every row
- **What:**
  - **Universe:** one pull covers the union of the hedging-engine universe and the team's metals, agriculture and ETF tickers, plus SPY, XLE, the USL and UNL curve proxies and five front-month futures. That is 36 Yahoo tickers from 2006.
  - **Raw files** are saved unchanged in `data/raw/<source>/<date>/` and never overwritten.
  - **Processed files** are rebuilt from raw by a script.
  - **Timing:** every time series carries `available_at`, the UTC moment it became public.
- **Why / thinking:**
  - One shared dataset stops duplicate pulls.
  - Dated snapshots matter because Yahoo restates adjusted history.
  - `available_at` turns "no look-ahead" into a filter anyone can apply: use a row only if `available_at <= decision time`.
- **Evidence:** `data/DATA_INDEX.md`; `data/catalog.csv`; commit 7d63946.
- **Report:** Data, Method.

### 13 · 2026-11-14 · DECISION · Conservative release-time rule for EIA weekly reports
- **What:**
  - In a normal week, petroleum data for the week ending Friday is stamped the following Wednesday at 10:30 ET, and gas storage the following Thursday at 10:30 ET.
  - In any week with a federal holiday Monday to Thursday, both are stamped Friday at 12:00 ET.
- **Why / thinking:**
  - EIA moves releases in holiday weeks.
  - The rule never makes data available earlier than it really was in a normal or one-holiday week.
  - Friday 12:00 is still before a Friday-close decision, so the safety margin costs nothing for weekly rebalancing.
  - The rule doesn't capture unusual delays such as system outages.
- **Evidence:** `src/data/build_processed.py` (`release_times`); `data/DATA_INDEX.md` (Timing rules).
- **Report:** Data, Method.

### 14 · 2026-11-14 · FINDING · EIA stopped publishing the NYMEX futures curve on 2024-04-05
- **What:** EIA's daily NYMEX futures series have no data after 2024-04-05: contracts 1–4 for WTI and natural gas, plus RBOB and heating-oil contract 1. EIA spot prices continue to 2026-11-11.
- **Why / thinking:**
  - The term-structure view (contract 1 vs contract 2) has full history for all three stress windows.
  - After April 2024 it needs a proxy. One option is the return gap between a 12-month fund and a front-month fund (USL vs USO, UNL vs UNG). The other is a licensed curve source.
  - The 3-2-1 crack spread is built from EIA spot prices, so it runs to the present.
- **Evidence:** `data/processed/_build_manifest.json` (`stale_series_over_30d`); `data/processed/eia/prices_daily.csv`.
- **Report:** Data, Limitations.

### 15 · 2026-11-14 · FINDING · Hedging-engine sample starts 2011-06-27, not 2010-01-04
- **What:**
  - MPC's history starts 2011-06-24, a week before its spin-off from Marathon Oil.
  - `stat_core` requires a common, gap-free history, so the hedging-engine return file starts at the first common return, 2011-06-27.
  - The file has 3,870 rows to 2026-11-13.
- **Why / thinking:** the config's `sample_start` of 2010-01-04 can't be met with MPC in the universe. It still doesn't hurt the stress test. The oil-crash window (from 2014-06-20) has 750 earlier rows; the static hedge needs 504, and the runner needs 514.
- **Evidence:** `data/processed/hedging_engine/returns.csv`; `data/processed/market/instrument_coverage.csv`.
- **Report:** Data, Method.

### 16 · 2026-11-14 · FINDING · Data quality: bad prints, real crash moves, spin-offs
- **What:**
  - **CPER bad prints.** CPER has two (2014-12-04: 13.05 between 19.52 and 19.56; 2015-02-02: 11.90 between 16.68 and 17.34). Both are set to missing in the processed files.
  - **OXY.** OXY's −52% on 2020-03-09 is real. On the day the oil price war began, 16 tickers moved more than 10%, including DVN −37%, HAL −38% and USO −25%.
  - **Spin-offs.** Yahoo records them as split factors: EQT 2018 (Equitrans) and CTVA 2026-10-01 (6.665, unconfirmed). For AA it joins the predecessor company's history to today's.
  - **Holiday repeats.** 136 EIA daily rows fall on federal holidays and can repeat the previous day's value.
  - **No second vendor.** The free Stooq CSV now needs JavaScript.
- **Why / thinking:**
  - `stat_core` refuses any daily move above 40% without a written explanation, so every large move is either explained, masked as a bad print, or listed for review.
  - Same-day market context (SPY's return, and how many tickers moved more than 10%) separates news from bad data.
  - Masking leaves gaps instead of inventing prices.
- **Evidence:**
  - `data/processed/market/jump_log.csv` (20 moves still `unreviewed`, none in the hedging-engine universe);
  - `config/data_sources.yaml` (`known_jumps`, `bad_prints`, `actions_to_check`).
- **Report:** Data, Limitations.

### 17 · 2026-11-14 · TEST · `stat_core` accepts the real hedging-engine return file
- **What:** with real data:
  - `read_returns` loaded `data/processed/hedging_engine/returns.csv` with 13 columns in config order;
  - `history_asof` worked before the oil-crash window;
  - `adjusted_prices_to_returns`, run on the processed adjusted prices, reproduced the file to within 1e-9 (CSV rounding), and its only flagged jump was the explained OXY move.
  - Rows before / inside each window: oil crash 750 / 415; COVID 2,175 / 93; Ukraine 2022 2,684 / 215.
- **Why / thinking:** this shows the data and the model agree on format, timing and jump rules before any results are computed. No hedge results were calculated.
- **Evidence:** check run 2026-11-14 from `FInal Project/` using `stat_core.data` and `stat_core.timing`.
- **Report:** Method (validation).

### 18 · 2026-11-14 · TEST · Fresh clone of the pushed data matches every recorded hash
- **What:**
  - The first push let git turn LF into CRLF in Windows checkouts, which changes file bytes.
  - A `.gitattributes` file now marks the data files as no-conversion.
  - A fresh clone of branch `data/versioned-snapshot-2026-11-14` matched all 47 SHA-256 values in `data/catalog.csv` and every raw `_meta.json` entry.
- **Why / thinking:** the hashes are how anyone proves a result was built from this exact data, so they have to survive a clone on any OS.
- **Evidence:** commit ec53985.
- **Report:** Data (reproducibility).

### 19 · 2026-11-14 · DECISION · Historical stress test held until the config is frozen
- **What:** the stress runner can now run on real data, but it hasn't been run.
- **Why / thinking:**
  - The parameters are still marked provisional: windows, estimation lengths, the ±25% band, cost and IPS limits.
  - Our rule is to agree them, freeze them and hash the config before looking at any test-window result. Seeing results first and then tuning would make the comparison unfair.
  - Next step: the team agrees the parameters, the config is frozen to `outputs/frozen_config.json`, then the runner is executed once.
- **Evidence:** `stat_core/config.yaml` (marked PROVISIONAL); handoff §5.2; midpoint §9.3.
- **Report:** Evaluation.

### 20 · 2026-11-14 · ISSUE · Open items after the data snapshot
- Merge branch `data/versioned-snapshot-2026-11-14` into `master`.
- Choose the term-structure proxy for after 2024-04-05 (entry 14).
- Review the 20 `unreviewed` moves and confirm CTVA's 2026-10-01 factor (entry 16).
- `.env.example` in this repo appears to hold real FRED and EIA keys. The owner should revoke them, issue new ones, and keep keys only in `.env`, which git ignores.
- Agree and freeze the hedging-engine parameters, then run the stress test (entry 19).
- The project deadline isn't recorded anywhere yet.

### 21 · 2026-11-14 · FINDING · The research layer's views can't enter the hedging engine yet: three view formats
- **What:** three different view formats exist:
  - the workflow report's Table 1;
  - the output of `src/research/views.py`;
  - the `View` / `ViewSet` contract in `stat_core/interfaces.py`.
- **Why `stat_core` would reject today's `views.py` output:**
  1. It includes views on USO. The engine accepts views only on the 11 configured equities, and a test checks that a USO view is rejected. Oil exposure is meant to reach the portfolio through the hedge sleeve.
  2. It has no `sample_std`. Its confidence is a heuristic between 0.2 and 0.6, not the spread of 5–10 repeated answers, because the agent calls the model once per batch.
  3. Its horizon is 5 days, but the engine needs every view to match the decision horizon, which defaults to 21.
  4. It has no `available_at` and no public time for each piece of evidence, only the time the file was written.
  5. It has no pinned `model_id` or `model_training_cutoff`, which the engine requires for any LLM view.
  6. It always sets `verified=False`, because the critic and evidence gate (`verify.py`) don't exist yet. That part is by design.
- **One event counted eight times.** `views.py` turns one oil event into one absolute view per energy asset, up to 8, each equal to direction × severity × beta. Black-Litterman treats views with a diagonal Ω as independent, so the same forecast would be counted 8 times and pull the posterior too far.
  - The fix is one view per event (for example a relative view, or a view on an oil-sensitive basket), or an Ω that records the correlation between the views.
- **Why / thinking:** agreeing these formats is step 1 of the workflow report's build order, and it is still open. This list shows exactly what has to change on each side.
- **Evidence:** `src/research/views.py`, `config/view_mapping.yaml`; `FInal Project/stat_core/interfaces.py`, `engine.py` line 50, `tests/test_interfaces.py`; workflow report Table 1.
- **Report:** Method (interfaces), Limitations.

### 22 · 2026-11-14 · FINDING · Where the hedging-engine build differs from the workflow report
- **Hedge design.**
  - Report §5 (3d) regresses each stock on the market and the commodity, then adds up the weighted commodity betas.
  - The build follows the handoff instead: one portfolio-level minimum-variance ratio per ETF.
  - The version that controls for the market (SPY) isn't built. The report text and the code must agree before the write-up.
- **Fills.** The report's Step 5 fills orders at the next open, but the build fills hedges at the next close. Adjusted open prices now exist (`data/processed/market/prices_adj_open.csv`), so next-open fills are possible.
- **Rebalancing.** The report trades only when a weight drifts past a threshold or h leaves its band, plus event triggers. The engine instead proposes a portfolio at every decision date; drift thresholds and event triggers aren't implemented.
- **Roll cost.** The report says to include roll cost in every hedge return. Using ETF returns already does that, so adding it again would count it twice. The wording should say so.
- **Regime-flag calibration.** The handoff picks the flag direction and size on 2010–2013 data only. The hedging-engine return file starts 2011-06-27 because of MPC, so that window shrinks to about 2.5 years unless the calibration uses a basket without MPC.
- **Evidence:** workflow report §§5–6; `stat_core/hedges.py`, `backtest.py`, `engine.py`; handoff §5.5.
- **Report:** Method, Limitations.

### 23 · 2026-11-14 · ISSUE · Status review against the architecture
- **Built and tested:**
  - **Data:** the point-in-time data store (entries 11–18).
  - **Research:** the GDELT news pipeline and a single crude-oil Gemini agent with self-audit (entry 8); the audit log.
  - **Hedging engine statistical core**, all on synthetic data: trust scores, Ledoit-Wolf and GJR-DCC risk, Black-Litterman, the six hedge methods, the constrained optimizer, the IPS checks and the stress runner. The tests were re-run today: 46 passed.
- **Partly built:**
  - **Specialists:** the crude specialist reads GDELT metadata only, makes one call per batch rather than N samples, and isn't triggered by events.
  - **Statistical views:** only momentum. The inventory, storage, curve and crack-spread data now exist, but the views aren't built.
  - **Regime flags:** volatility and correlation diagnostics exist. The Markov model isn't built, and the flag rules aren't calibrated.
  - **Evaluation:** a hedge-only stress runner, not yet run.
  - **EDGAR:** the index puller keeps the 8 latest filings per ticker, by filing date, not acceptance time.
- **Not started:**
  - **Step 1–2 agents:** the gas and equity specialists; the synthesis agent (the large model); an independent critic; the analyst evidence gate (`verify.py`).
  - **Hedging-engine extras:** the explainer LLM.
  - **Steps 4–5:** the PM gate and the simulated order handoff.
  - **Backtesting:** a multi-period backtest that runs the full engine every week.
  - **Evaluation extras:** process metrics, the recall test, seeds and ablations.
  - **Data:** a historical GDELT pull covering the post-cutoff window.
- **Biggest risks:**
  - The interface formats aren't agreed (entry 21).
  - The clean LLM test window is unknown, because no model ID or training cutoff is pinned. The config names `gemini-3.5-flash-lite`.
  - `stat_core` isn't in this repo, while the README plans its own `optimizer.py`, `checks.py` and `backtest.py`, which risks duplicate work.
  - Without historical news, LLM views can't be tested against returns.
  - The deadline isn't recorded.
- **Done since entry 20:** the data branch was merged in PR #1 (merge commit eaa7900), and the branch was deleted.
- **Evidence:** this repo's README status table; the original build README in the owner's local folder; the code reviewed on 2026-11-14.
- **Report:** Intro (progress), Limitations.

### 24 · 2026-11-14 · DECISION · Froze the hedge stress-test settings before running it
- **What:** the hedging-engine config was frozen at 2026-11-14 18:48:37 UTC, before any historical hedge result was computed.
  - **Config SHA-256:** `1b65d95cda502245db53ddb4abea9ede31d3ac61fb16bd0ea66d954d83c1b086`.
  - **Data SHA-256:** `76eea7862b4985f479cbf7f8dc84842805b06207534be7bf41ea32f9a5419600`. This is `data/processed/hedging_engine/returns.csv`, built from the 2026-11-14 raw snapshots.
  - **Settings the test uses:** the three stress windows; a 504-day static window; 126- and 252-day rolling windows; EWMA λ = 0.94; GJR-DCC with a 126-day minimum history; 5 bp cost on each change in hedge ratio; and a stationary bootstrap with mean block 20, 5,000 resamples and seed 8803.
  - **Universe:** the 11 equities plus USO and UNG.
- **Why / thinking:**
  - Fixing the settings before looking at results stops us from quietly picking whichever settings flatter a method.
  - The hedge test uses none of the decisions the team still has open (IPS limits, the ±25% flag band, τ, δ, flag adjustments), so it could be frozen now without waiting for them. Those values appear in the frozen file but have no effect on this test.
  - `sample_start` (2010-01-04) isn't used either; the data start on 2011-06-27 (entry 15).
- **Evidence:** `FInal Project/outputs/frozen_config.json` (with the data hash); the run's own `frozen_config.json` in `FInal Project/outputs/stress_historical_2026-11-14/`.
- **Report:** Method (pre-registration), Evaluation.

### 25 · 2026-11-14 · TEST · Historical hedge stress test run on the frozen config
- **What was run:**
  - **Data:** `data/processed/hedging_engine/returns.csv`, 3,870 days from 2011-06-27 to 2026-11-13.
  - **Sleeve:** the 11 equities in equal weights, rebalanced monthly.
  - **Methods and windows:** six hedge methods across the three stress windows.
  - **Trading:** decisions every Friday, filled at the next close, with a 5 bp cost on each change.
  - **Intervals:** a paired stationary bootstrap with 5,000 resamples.
- **Checks:**
  - The run took 1,137 seconds.
  - Its own `frozen_config.json` has the same hash as the freeze record, `1b65d95c…` (entry 24).
  - No LLM was used.
- **Evidence:**
  - Command, run from `FInal Project/`: `.venv/Scripts/python.exe -m stat_core stress --returns team_repo/data/processed/hedging_engine/returns.csv --output outputs/stress_historical_2026-11-14`.
  - Outputs: 57 files in that folder (hedge paths, daily returns, results, assumptions); `outputs/tables/hedge_stress_results.csv`; and the figures `outputs/figures/stress_hedge_ratios.png` and `stress_cumulative.png`, made by `_work/make_stress_figures.py`.
- **Report:** Method, Results.

### 26 · 2026-11-14 · FINDING · Hedging works, but no dynamic method beat the static hedge
- **What the static hedge achieved:**

  | Window | Static HE [95%] | Max drawdown, unhedged → static |
  |---|---|---|
  | Oil crash 2014–16 | 0.468 [0.359, 0.546] | −39.8% → −15.8% |
  | COVID 2020 | 0.293 [−0.142, 0.531] | −58.6% → −36.1% |
  | Ukraine 2022 | 0.472 [0.383, 0.557] | −29.2% → −18.7% |

- **Gain in HE over static, with 95% intervals:**

  | Method | Oil crash | COVID | Ukraine 2022 |
  |---|---|---|---|
  | Rolling OLS 126 | −0.023 [−0.056, +0.007] | **−0.088 [−0.221, −0.013]** | −0.027 [−0.060, +0.003] |
  | Rolling OLS 252 | −0.011 [−0.024, +0.006] | **−0.056 [−0.138, −0.011]** | −0.018 [−0.061, +0.006] |
  | EWMA 0.94 | −0.017 [−0.055, +0.018] | −0.008 [−0.116, +0.082] | −0.022 [−0.073, +0.024] |
  | GJR-DCC | +0.002 [−0.021, +0.037] | +0.005 [−0.086, +0.058] | −0.014 [−0.054, +0.016] |

  No interval lies above zero, and two lie below it.
- **Why static was so hard to beat:** it was already near the best possible constant hedge. A constant OLS hedge fitted on each window's own days, which needs hindsight, reaches HE 0.470, 0.307 and 0.474. Static reached 0.468, 0.293 and 0.472.
  - The sleeve's correlation with USO went from the two years before to the window: 0.54 → 0.69, 0.65 → 0.54 and 0.56 → 0.67.
  - In the oil crash and in 2022 the size fitted beforehand stayed right.
- **Why it matters:**
  - In windows like these, resizing the hedge, by statistics or by AI flags, has almost nothing to gain on average. A flag can help only by changing the hedge at the right moments inside a break (entry 27).
  - These windows sit before every model's training cutoff. The test after the cutoff will show little unless it contains a stress episode, and the write-up should say so in advance.
  - The evaluation plan builds the AI arm on top of the dynamic hedge, which treats dynamic h as the stronger benchmark. In these windows it is not, so the AI arm should also be compared with the static hedge.
- **Evidence:** `FInal Project/outputs/tables/hedge_stress_results.csv`; the ceiling and correlations were computed from `data/processed/hedging_engine/returns.csv` on 2026-11-14; section 9 of the concepts packet.
- **Report:** Results, Evaluation.

### 27 · 2026-11-14 · FINDING · COVID broke the hedge; rolling regressions did significantly worse
- **What changed in COVID:**
  - The sleeve's correlation with USO fell from 0.65 to 0.54, and its volatility rose from 24% to 94% a year.
  - Static HE fell to 0.293, with an interval crossing zero.
  - The hindsight-best gas hedge was 0.21, compared with static's 0.05.
- **How the rolling regressions lost ground:**
  - They were significantly worse than static: −0.088 for the 126-day window and −0.056 for the 252-day window.
  - By 24 March they had raised the oil hedge to 0.75 and 0.68, learning the crash's betas. On 21 April 2020 they still held 0.59 and 0.56.
  - That day USO fell 25.1% while the sleeve fell 2.0%: the front-month collapse and USO's restructuring.
  - Hedged returns that day were +11.0% for static and +13.5% for the 126-day regression. HE counts a surprise gain as risk.
  - Without that one day, the 126-day regression's HE would be 0.257 against static's 0.327. So the day explains about a fifth of the gap; the rest comes from holding larger USO shorts through April and May.
- **Why / thinking:**
  - A hedge built on a futures ETF carries risk from the ETF itself (basis risk), which no regression on past prices can foresee.
  - Methods that adapt fast pick up crash-era betas just before the ETF has its own shock.
  - This is the one kind of event where an informed flag, for example knowledge of USO's restructuring, could plausibly add value.
- **Evidence:** `FInal Project/outputs/stress_historical_2026-11-14/covid_*_active_hedges.csv` and `covid_*_returns.csv`.
- **Report:** Results, Limitations.

### 28 · 2026-11-14 · FINDING · Lead to test: EWMA had the shallowest drawdowns
- **What:** EWMA had the shallowest max drawdown and the highest ending value in all three windows, with no gain in HE and the most trading.
  - **Max drawdown:** −15.3%, −23.2% and −14.6%, against static's −15.8%, −36.1% and −18.7%.
  - **Ending value of $1:** 1.31, 1.94 and 1.50, against static's 1.16, 1.34 and 1.38 (and 0.61, 0.78 and 1.45 unhedged).
  - **HE gain over static:** −0.017, −0.008 and −0.022.
  - **Trading:** weekly turnover of 0.10–0.17; costs of 0.44%, 0.17% and 0.23% of the sleeve.
- **Why / thinking:** both numbers come from one path per window and have no intervals. Return-based results also depend on which way oil moved: USO fell 80% and 68% in the first two windows and rose 6% in the third. A fast hedge that happened to be large when oil fell would look good on these numbers for the wrong reason.
- **To test:** bootstrap intervals for the drawdown and return differences, or more stress windows. Until then it isn't a finding about skill.
- **Evidence:** `FInal Project/outputs/tables/hedge_stress_results.csv`; the `*_returns.csv` files in the run folder.
- **Report:** Results (as a lead), Limitations.

### 29 · 2026-11-14 · BUILD · Hedging engine and stress-test results moved into this repo
- **What was added:**
  - `stat_core/`: 20 files, byte-identical to the local copy, plus a new README with repo paths.
  - `tests/`: the 46 tests. One line in `conftest.py` now creates `outputs/` before using it for scratch files, because that folder is git-ignored and missing from a fresh clone.
  - `pytest.ini`, plus `docs/hedging_engine_interface.md` and `docs/hedging_engine_build_notes.md`.
  - `results/stress_test_2026-11-14/`: the freeze record, the results table, the 57-file run folder, both figures, `make_figures.py` and a README.
- **Supporting changes:**
  - `requirements.txt` gains `arch` and `PyPortfolioOpt`.
  - `outputs/` is now git-ignored.
  - `results/` is kept byte-exact.
  - The repo README notes that the hedging engine's optimizer, IPS checks and backtest already exist.
- **Why / thinking:**
  - The README planned a separate optimizer, risk checks and backtest, so keeping the engine outside the repo risked duplicate work (entry 23).
  - The evidence for entries 24–28 was only on one laptop, so nobody else could check it.
  - The engine's input file already lives in this repo, so the stress test now runs from one place: `python -m stat_core stress --returns data/processed/hedging_engine/returns.csv`.
- **Checks:**
  - All 46 tests pass from the repo root (`python -m pytest -q`).
  - `make_figures.py` rebuilds both figures from `run/`.
- **Where the files cited in entries 24–28 are now:** the files those entries cite under `FInal Project/outputs/` are in `results/stress_test_2026-11-14/`:
  - `frozen_config.json`
  - `hedge_stress_results.csv`
  - `run/`
  - `figures/`
- **Still open:** the original local copy of `stat_core` still exists. Its owner decides whether to delete it so there is only one version.
- **Report:** Method (reproducibility).

### 30 · 2026-11-14 · ISSUE · Exposed API keys removed from `.env.example`; the owner must revoke them
- **What:**
  - `.env.example` held what looked like real FRED and EIA API keys, added in commits dc1538f (2026-11-06) and 30d4fec (2026-11-07).
  - Both values are now placeholders (commit 08d799e).
  - A scan of the other tracked code and config files found no further key patterns.
  - None of the data in this repo was pulled with those keys (entry 11).
- **Why / thinking:**
  - An example file should never hold working keys.
  - Replacing them in the current file doesn't remove them from git history, so anyone with access to the repo can still read them.
  - Rewriting history would need a force-push that disrupts every clone, so revoking the keys is the real fix.
- **Still to do:**
  - The person who owns the keys should revoke both (at fred.stlouisfed.org and eia.gov/opendata) and issue new ones.
  - New keys go only in `.env`, which is git-ignored.
- **Report:** Governance.

### 31 · 2026-11-15 · DECISION · Renamed the engine "the hedging engine" across the repo
- **What:** at the owner's request, the repo no longer names the engine after the workflow report's step number. The prose, the three paths and the config key now say "hedging engine":

  | Before | Now |
  |---|---|
  | `data/processed/step3/returns_step3.csv` | `data/processed/hedging_engine/returns.csv` |
  | `docs/step3_interface.md` | `docs/hedging_engine_interface.md` |
  | `docs/step3_build_notes.md` | `docs/hedging_engine_build_notes.md` |
  | `step3_universe` in `config/data_sources.yaml` | `hedging_engine_universe` |

  - Earlier entries in this log were updated to the new names and paths.
  - The Python package keeps its name, `stat_core`, so imports and commands are unchanged.
- **Checks:**
  - `src/data/build_processed.py` was rerun from the same raw snapshots, and every processed data file came out byte-identical.
  - All 47 catalog rows keep their row counts and SHA-256 hashes. The return file's hash is still `76eea786…`.
  - Only paths, the catalog's area label and build times changed.
- **Not changed:**
  - `results/stress_test_2026-11-14/frozen_config.json` still records the old path, because frozen records are never edited. Its README explains the rename.
  - Merge-commit messages and branch names already in git history (for example PR #3's branch `step3/stat-core-into-repo`) can't change without rewriting history.
- **Report:** Method (naming only; no numbers change).

### 32 · 2026-11-15 · DECISION · Four EIA view rules, pre-registered before any real-data run
- **What:** four statistical views from the EIA data, written down in `stat_core/eia_views.yaml` and hashed (SHA-256 `29ee44d9551e5365913da41a44aae755f6963e3ba3741580414ecf4cf6fcc019`, 2026-11-15 19:09:41 UTC) before the code ran on real data. Entry 33 records the one change made afterwards.

  | View | Signal | Long vs short (equal-weighted groups) | Expected sign |
  |---|---|---|---|
  | `eia_crude_inventory` | Commercial crude stocks (WCESTUS1), % vs the 5-year same-week mean | oil E&P vs refiners | − |
  | `eia_gas_storage` | Lower-48 storage, % vs the 5-year same-week mean | gas E&P (EQT) vs oil E&P | − |
  | `eia_wti_slope` | log(WTI contract 1 / contract 2), 7-day mean; positive = backwardation | oil E&P vs integrated | + |
  | `eia_crack_spread` | 3-2-1 NYH crack, 7-day mean minus the same window in the prior 5 years | refiners vs integrated | + |

  - **Size:** each Friday, an expanding-window regression of the group spread's 21-session return on the signal. The return window is sessions t+2 to t+22, after the next-close fill.
    - Only pairs whose whole window had closed by the decision are used, and a rule needs 104 of them.
  - **Dispersion:** `sample_std` is the Newey-West standard error (5 lags, scaled by n/(n−k)) of the fitted mean. That's the uncertainty of the mean forecast, as for momentum.
  - **Release times:**
    - weekly reports count from their `available_at`, and must be at most 14 days old;
    - daily prices count only once published, at 17:00 ET.
  - **Seasonal norms:** all five prior years are required.
  - **Sign:** the regression picks it. The expected sign is recorded for comparison only.
- **Why / thinking:**
  - This is the fair "non-LLM views" arm (handoff §5.5). It mechanically uses the same EIA reports the LLM agents would read.
  - One view per signal, on a group spread, avoids the problem in entry 21, where one piece of evidence became eight views that Black-Litterman counts as independent.
  - Group spreads within energy keep the views about relative winners. Oil exposure itself stays with the hedge sleeve.
- **Contract change:** the engine's views could only be one stock or one pair. They can now also be two equal-weighted groups (+1/m vs −1/n). Weights-like vectors are still rejected: long-only, unequal coefficients, zeros, or sides that don't total ±1. This is a **proposal the team has to accept**; see `docs/hedging_engine_interface.md`.
- **Deliberately not done:**
  - no significance filter, because Black-Litterman's Ω already discounts weak views;
  - no natural-gas curve slope, because its contract 1 vs 2 spread is strongly seasonal;
  - no slope proxy after 2024-04-05, because that choice is still open (entries 14, 20).
- **Known limits:**
  - The signals are persistent, so the slopes carry Stambaugh bias and the HAC standard errors may be too small.
  - Ω is diagonal, but the crude, slope and crack spreads span only two directions: refiners − integrated equals (oil E&P − integrated) − (oil E&P − refiners).
  - Weekly EIA values are the current vintage, not the first release.
- **Evidence:** `stat_core/eia_views.yaml`, `stat_core/views_eia.py`; `HANDOFF_CODEX.md` §5.5.
- **Report:** Method.

### 33 · 2026-11-15 · DECISION · Revised before evaluation: EIA views carry only what the signal adds
- **What was seen:** the first real-data run described the views, and they were mostly the regression's intercept, i.e. the spread's average return since 2011.
  - The crack view was positive on every date (mean +1.41% per 21 days), because refiners beat the majors on average. The crude view averaged −1.76%.
  - The latest slope t-stats were −0.13, 1.08 and 0.62.
- **Change:**
  - `include_intercept: false`. A view's size is now slope × (signal − its training mean), and `sample_std` is unchanged, so a neutral signal gives a neutral view, not a certain one.
  - New hash: `e40ddc56ea3054e886c69b0f5b5027ae7e83d2053b95f3255df76bbaadae49cf` (19:20:05 UTC).
  - The average view is now between −0.07% and +0.07%.
- **Why / thinking:**
  - The intercept isn't EIA information. Keeping it would make the EIA arm mostly a bet that past subsector winners keep winning, which overlaps with momentum.
  - The change came after looking at in-sample fits and view sizes, but **before any view was compared with returns that came after it**. No out-of-sample number has been computed.
  - This version is the one to evaluate. Any later change needs a new entry.
- **Report:** Method, Limitations.

### 34 · 2026-11-15 · BUILD · EIA views built, tested and run on real data
- **Built:**
  - `stat_core/views_eia.py` and the rules in `eia_views.yaml`;
  - the command `python -m stat_core eia-views`. It writes `views.json` for `propose --views`, plus a detail record per rule, or a history for every Friday;
  - `synthetic_eia` in `demo.py`;
  - group views in `interfaces.py`.
- **Tests:** 20 new, and all 66 pass. They cover:
  - release times: Wednesday and Thursday 10:30 ET, and 17:00 ET daily prices;
  - seasonal norms;
  - fits that use only matured targets;
  - Newey-West against statsmodels;
  - one history pass equal to separate as-of calls;
  - the contract, and a real `propose` run;
  - a look-ahead test: changing returns, and EIA rows not yet public at the cutoff (including the report for the week that has just ended), changes no view and no weight.
- **Real-data run** (2026-11-14 snapshot; 777 Friday closes, 2011-07-01 to 2026-11-13; 2,293 views; about 70 s):

  | View | First view | Last view | Views |
  |---|---|---|---|
  | crude inventory | 2013-08-09 | 2026-11-13 | 669 |
  | WTI slope | 2013-08-09 | 2024-04-05 | 537 |
  | crack spread | 2014-03-07 | 2026-11-13 | 598 |
  | gas storage | 2017-03-10 | 2026-11-13 | 489 |

  - **Stress windows:**
    - The oil crash has crude and slope views every Friday (81) and crack views on 62. It has no gas views: storage data start in 2010, so the 5-year norm plus 104 weeks of fits reach 2017.
    - COVID and Ukraine have all four views every Friday.
  - **Crack gaps:** the crack view is missing on 71 Fridays, 50 of them in May–July of 2012–2016. EIA's WTI spot series lacks 40 days in 2011, and the rule needs all five prior years.
  - **Holiday check:**
    - At Friday 2026-11-13, 16:00 ET, the views use the week ending 2026-11-06. Veterans Day moved that week's release to Friday 12:00 ET.
    - At 11:59 ET the same day, they use the week ending 2026-10-30.
  - **End to end:** the 2026-11-13 views go through `propose` on real data from cash. The status is `ready_for_risk_and_pm_review`, and all 8 checks pass.
  - **How strong the fits are** (an in-sample description, not an evaluation):

    | View | Median \|slope t\| | Dates with \|t\| > 1.96 | Slope has the expected sign |
    |---|---|---|---|
    | crack spread | 0.18 | 0% | 45% of dates |
    | crude inventory | 0.51 | 6% | 65% |
    | gas storage | 1.04 | 0% | 7% |
    | WTI slope | 1.37 | 27% | 62% |

    The gas fit mostly says a storage surplus helps EQT against the oil producers, the opposite of the expected sign.
- **Report:** Method, Data, Limitations.

### 35 · 2026-11-15 · FINDING · In daily units, tau = 0.05 leaves the Black-Litterman prior almost no weight
- **What:** the engine runs Black-Litterman on daily returns. The weight a view gets is roughly PτΣPᵀ / (PτΣPᵀ + Ω). These figures are at 2026-11-13, with Ledoit-Wolf Σ on 252 days:

  | Views | Weight, daily units (as the engine runs) | Weight, annual units, same τ |
  |---|---|---|
  | EIA | 0.987–0.997 | 0.23–0.53 |
  | momentum | 0.919–0.926 | 0.04–0.05 |

- **Why:**
  - τΣ grows with the return period (×252 from daily to annual). Ω, the variance of a mean forecast, grows with its square (×252²).
  - So τ = 0.05 in daily units acts like τ ≈ 12.6 in annual units. Equivalently, τ = 0.05 in annual units is about 0.0002 in daily units.
  - The handoff's grid {0.01, 0.025, 0.05, 0.1} assumes annual-style units. In this engine every value on it gives the prior little weight, so expected returns follow the views almost one-for-one.
- **Not changed:** `config.yaml`. τ plays no part in the frozen hedge test.
- **Team decision:** choose τ on validation data with a grid that allows for daily units, or move Black-Litterman to annual units. Either must happen before the weekly full-engine backtest is frozen.
- **Evidence:** computed 2026-11-15 from `eia-views` output for 2026-11-13 and `momentum_views` at the same date; `stat_core/meta_allocator.py` (`view_matrices`), `bl.py`.
- **Report:** Method, Limitations.

### 36 · 2026-11-15 · DECISION · Agents: specialists plus a synthesizer; debate only as the critic
- **What:** the owner asked which of two designs to build:
  - (a) specialist agents, then a synthesizer once two exist;
  - (b) two agents per commodity who debate, with their views then aggregated.

  We chose (a). Each specialist answers **N times independently**, and every answer writes a bull case and a bear case before it forecasts. Debate is kept for the **critic**: a devil's advocate that checks each view's evidence and can pass, flag or drop it. It never averages. The first agent is the crude-oil specialist; gas comes next, then the synthesizer.
- **Why / thinking:**
  - **Ω is measured from disagreement.** Black-Litterman's Ω comes from the spread of independent answers. Agents that see each other's answers drift toward agreement, so the spread would shrink for social rather than evidential reasons, and the views would look too certain.
  - **Assigned sides distort the average.** Averaging a bull and a bear assigned their sides gives a midpoint set by the prompt wording. Their spread measures the role, not uncertainty.
  - **Testability.** Separate specialists allow ablations (drop the gas agent; drop the synthesizer). A debate loop doesn't.
  - **The literature is thin.** The debate systems we reviewed (TradingAgents, RAPTOR) report one short bull window with no significance test, and FinCon dropped debate for cost. Comparing independent sampling with debate could become an extra test arm later.
- **Crude specialist design:**
  - **Inputs:** a dated evidence packet built by code, holding only items public at the Friday decision, each with an ID.
  - **Question:** WTI's percentage change over the next 21 trading days, the probability it rises, and the probabilities of a supply shock, a demand shock and a volatility spike.
  - **Sampling:** 8 samples. Their mean is the forecast and their spread feeds Ω.
  - **Into the portfolio:** a formula, not the model, turns the oil forecast into the same "oil E&P vs refiners" group view the EIA crude rule uses: Q = β × forecast, with β the spread's trailing 252-day beta to USO. This compares the LLM and the statistical rule on the same target.
  - **Trust:** the probability that WTI rises is scored against USO once the window closes, and feeds the trust score.
  - **Pinning:** model ID, training cutoff and prompt version are pinned and hashed.
- **Report:** Method.

### 37 · 2026-11-15 · BUILD · Crude-oil specialist agent built; no real model run yet
- **Built** (the design is in entry 36):
  - `src/research/crude_specialist.py`: evidence packet, prompt `crude_specialist_v1`, answer schema, N independent calls, answer checks, aggregation, a Gemini client (the same `google-genai` route as `event_agent.py`), and a command with `--dry-run` and `--smoke`.
  - `config/crude_specialist.yaml`: 8 samples at temperature 0.7. `model_id` and `model_training_cutoff` are deliberately left empty, so a real run refuses until they're pinned.
  - `stat_core/views_llm.py`: the formula adapter. It holds Q = β × forecast and sample_std = |β| × answer spread, with β the trailing 252-day OLS beta of "oil E&P vs refiners" to USO. Event probabilities above 0.5 become `llm_*` flags. `matured_outcomes` scores the probability that WTI rises once each window closes.
  - `stat_core/views_eia.py` gained a public `asof_frame`, so the packet uses the same as-of cut as the statistical views. Behaviour is unchanged.
- **Evidence in packet v1:**
  - the latest 8 EIA weekly reports: stocks, Cushing, products, production and refinery use, with weekly changes, plus % vs the 5-year same-week mean for the latest report (the same code as the EIA views);
  - EIA daily WTI and Brent prices, the 3-2-1 crack and the WTI curve slope while it exists;
  - USO's 21-session volatility.

  It doesn't have EIA's weekly commentary text or news headlines, because neither is collected yet. The packet says so, and the prompt tells the model not to guess them.
- **Tests:** 9 new, and all 75 pass. They use a deterministic stand-in model, so no network calls are made. They cover:
  - the 10:30 ET release cut, and that Friday's 17:00 price is not yet public;
  - no look-ahead: future returns and unreleased EIA rows change neither the packet, nor the answers, nor the view, nor the weights;
  - rejected answers: citations that aren't in the packet, out-of-range numbers, broken JSON and provider errors;
  - the abstain and too-few-answers rules;
  - β against statsmodels;
  - views refused without a pinned model, on or before its cutoff, or from a smoke run;
  - outcomes only from closed windows;
  - settings refused at temperature 0.
- **Real-data checks** (no model called):
  - **Dry run:** the 2026-11-13 packet has 12 items, each public by Friday 16:00 ET. Crude stocks are −4.47% vs the 5-year mean, matching the EIA view. The Columbus Day week's report is stamped Friday 12:00 ET.
  - **Plumbing:** with the stand-in model, the full chain (packet → 8 answers → formula view → `propose`) returns `ready_for_risk_and_pm_review` with all checks passing, and the `llm_vol_spike` flag is logged without changing anything.
  - **Schema:** `google-genai` 3.3.0 converts the answer schema with its field order intact (both cases before any number).
- **Still needed before a real run:**
  - a `GEMINI_API_KEY` in `.env`;
  - the pinned model and its documented cutoff;
  - EIA commentary text and historical headlines.

  Until then the agent can only run with `--smoke`, which never makes views.
- **Report:** Method.

### 38 · 2026-11-15 · DECISION · Agents can use any provider; the model is chosen by training cutoff first
- **What:**
  - **Not tied to Gemini.** The crude agent no longer depends on Gemini. `src/research/llm_clients.py` has one client per provider (Gemini and Claude), each with a single method that returns the reply as JSON text. The answer schema is our own pydantic model, and our checks validate every reply the same way whichever provider sent it.
  - **Settings:** `provider`, `model_id` and `model_training_cutoff` are all required and left empty for the team to fill in. `temperature: null` means each provider's default sampling, which varies from call to call.
  - **Claude specifics** (from the Claude API reference and SDK 2.8.0):
    - structured output goes through `output_config.format`, using the SDK's `transform_schema` on our model;
    - **no temperature**: it was removed in API version 2026-10-21, and the client refuses one rather than drop it silently;
    - the stop reason is checked first, so refusals, cut-off replies and replies from any model other than the pinned one become rejected samples;
    - **no server-side fallbacks**, because a fallback model would have a different training cutoff.
- **Training cutoffs of the Claude models** (from the model pages on platform.claude.com, read 2026-11-15):
  - **Counting rule:** a Friday counts once it is after the cutoff (the end of the stated month, plus any margin) and its 21-session window has closed by the last data date, 2026-11-13. The last such Friday is 2026-10-09.
  - **Which cutoff:** the training-data cutoff is the one that matters for look-ahead. The "reliable knowledge" cutoff is earlier (for Opus 4.6 it's May 2025).

  | Model (pinned API ID) | Training-data cutoff | Clean scoreable Fridays (no margin / 1-month margin) | Availability |
  |---|---|---|---|
  | Sonnet 4.5 (`claude-sonnet-4-5-20250929`) | Jul 2025 | 60 / 55 | deprecated; retires 2026-11-30 |
  | Haiku 4.5 (`claude-haiku-4-5-20251001`) | Jul 2025 | 60 / 55 | active (legacy); retirement no sooner than 2026-10-15 |
  | Opus 4.5 (`claude-opus-4-5-20251101`) | Aug 2025 | 55 / 51 | active (legacy); no sooner than 2026-11-24 |
  | Opus 4.6 (`claude-opus-4-6`) | Aug 2025 | 55 / 51 | active (legacy); no sooner than 2027-02-05 |
  | Sonnet 4.6 (`claude-sonnet-4-6`), Opus 4.8 (`claude-opus-4-8`) | Jan 2026 | 33 / 29 | to 2027 |
  | Fable 5.2, Opus 5.5, Sonnet 5.5, Haiku 5.5 | Jun 2026 | 14 / 11 | to 2027 |

- **Why / thinking:**
  - The clean test window is the binding constraint. The newest models leave 11–14 scoreable Fridays, too few for a test of forecasting skill.
  - Among the early-cutoff models, Opus 4.6 is the strongest one guaranteed to stay available beyond the project (no retirement before February 2027). Opus 4.5 and Haiku 4.5 can be retired at 60 days' notice, and Sonnet 4.5 retires on 2026-11-30.
  - **Proposal for the team to decide:** Opus 4.6 as the specialists' model, with Haiku 4.5 as a cheaper small-model comparison. With both, the clean window starts after August 2025, which leaves 51 scoreable Fridays with a one-month margin.
  - Gemini models' cutoffs weren't checked. If the team picks Gemini, the documented training cutoff must be recorded the same way.
- **Tests:** 9 new, and all 84 pass. They run against stand-in SDK objects, with nothing sent over the network. They cover:
  - the shape of the Claude request: our schema with its field order kept, structured output, and no temperature;
  - effort sent only when set;
  - refused, cut-off, wrong-model and empty replies rejected;
  - temperature refused for Claude;
  - the Gemini schema with an optional temperature;
  - both providers feeding the same checks.
- **Also:** `google-genai` 3.3.0 and `anthropic` 2.8.0 are now installed in the local venv. Both were already listed in `requirements.txt`.
- **Report:** Method (model choice and the clean window), Limitations.

### 39 · 2026-11-15 · BUILD · Synthesis agent built; it needs a second specialist to matter
- **Built:**
  - `src/research/synthesizer.py`, with its settings in `config/synthesizer.yaml` and the mechanism map in `config/mechanism_map.yaml`.
  - The shared agent machinery moved into `src/research/agent_common.py`: settings checks, pinning, independent sampling, the answer-status rule and the evidence summaries. The crude specialist now uses it, and its prompt hash is unchanged (`17f22a83…`).
- **How it works:**
  - **Input.** Each usable specialist forecast (mean, spread, probability up, event probabilities) plus a summary of the evidence it cited: the IDs with their public times, how many answers cited each one and in which direction, and example claims. The mechanism map is included too.
    - A commodity is in scope only if its specialist gave a usable forecast.
    - With nothing in scope, the model isn't called.
  - **Answers.** 8 independent answers. Each writes its reconciliation and links before any number, then gives:
    - a forecast and a probability up for each in-scope commodity;
    - a conflict score from 0 to 1;
    - the probabilities of four regimes: supply shock, demand shock, volatility spike and regional gas decoupling.
  - **Code checks.**
    - Exactly the in-scope commodities, each once, with sane numbers.
    - Every link must:
      - name a mechanism in the map that acts within 21 days;
      - point at an in-scope commodity;
      - have the direction the map implies (effect = the map's sign × the move in the source);
      - cite evidence the synthesizer was given.
  - **Aggregation.**
    - The mean of the valid answers is the reconciled forecast.
    - Its uncertainty is sqrt(sd_specialist² + sd_synthesizer²).
    - The mean conflict score becomes the view set's disagreement.
    - A link is reported if at least half the answers propose it.
- **Mechanism map v1:**

  | Mechanism | From → to | Sign | Within 21 days? |
  |---|---|---|---|
  | `heating_demand` | Henry Hub → WTI | + | yes |
  | `crack_spread_runs` | refined products → WTI | + | yes |
  | `lng_arbitrage` | global gas → Henry Hub | + | yes |
  | `associated_gas` | WTI → Henry Hub | − | no (6–9 months), so excluded |
  | `refinery_fuel` | Henry Hub → refiner margins | − | not a commodity in scope, so it can't change a forecast |

- **Why / thinking:**
  - **Combined uncertainty.** The synthesizer sees only the specialists' summaries. If it simply copied a specialist's mean, its own spread would be near zero, and the view would look far more certain than the evidence behind it. Adding the variances keeps both sources of uncertainty.
  - **One horizon.** The workflow's "split horizons" job doesn't fit the engine's single-horizon rule (entry 22). So the synthesizer restates everything at 21 days, and the map says which effects are too slow.
  - **No views from thin air.** Only commodities with a specialist forecast can be forecast. The synthesizer can't invent a gas view from crude evidence alone.
  - **Direction check.** Code, not the model, decides whether a link contradicts the map's sign.
  - **Limited for now.** Until the gas specialist exists, only WTI is in scope, and the link job has nothing to link.
- **Tests:** 15 new. They cover:
  - which specialists are in scope;
  - 11 kinds of rule-breaking answer;
  - the combined-uncertainty arithmetic;
  - the link-reporting share;
  - no model call when nothing is in scope;
  - the pinning requirement;
  - field order.
- **Report:** Method.

### 40 · 2026-11-15 · BUILD · Critic agent, final view set and pipeline command; no verdict means no views
- **Built:**
  - `src/research/critic.py`, with its settings in `config/critic.yaml`;
  - `unified_view_set` in `stat_core/views_llm.py`;
  - the command `python -m src.research.pipeline`.
- **How the critic works:**
  - **Input for each view:**
    - the reconciled forecast and its uncertainty;
    - the specialist's forecast;
    - the claims, with the evidence IDs they cite;
    - **the evidence items themselves**, taken from the specialists' packets, with their public times;
    - the links the view relies on.
  - **Code checks first.** If any cited evidence is missing from the packets, or became public after the decision, the view is dropped whatever the model says.
  - **Five independent critiques.** For each view, a critique gives:
    - the strongest objection;
    - evidence that doesn't support its claim;
    - numbers that don't match their evidence item;
    - unsupported links;
    - a verdict of pass, flag or drop.

    The objection comes before the verdict. A critique that names evidence or links the view doesn't use is rejected.
  - **Decision rule.** Drop if more than half the valid critiques say drop. Otherwise flag if more than half say flag or drop. Otherwise pass. With fewer than 3 valid critiques there is no verdict.
- **The final view set (a formula, not a model):**
  - **What each verdict does:**
    - a dropped view is removed;
    - a flagged view keeps its forecast, with its uncertainty × 1.5;
    - a passed view is unchanged;
    - with no verdict, there are no views and no flags.
  - **How a view is sized:** Q = β × the reconciled forecast. WTI maps to "oil E&P vs refiners" via USO; Henry Hub maps to "gas E&P vs oil E&P" via UNG.
  - **Disagreement:** the synthesizer's conflict score becomes the disagreement, which scales the uncertainty by (1 + d).
  - **Model record:** the views carry all three model IDs and **the latest of the three training cutoffs**.
- **The pipeline command:**
  - It runs crude specialist → synthesizer → critic → views, and writes every intermediate record to a new folder.
  - Real runs refuse until all three agents are pinned.
  - Views are written only if the decision is after the latest cutoff. `--smoke` never writes views.
- **Why / thinking:**
  - **The critic can't move a forecast.** It never averages or changes a forecast (entry 36). Its only levers are dropping a view or widening its uncertainty, so it can never make a view more confident or shift its size.
  - **It fails closed.** The workflow says a view the critic can't trace never reaches the portfolio. If the critic itself fails, nothing passes.
  - **The latest cutoff.** The clean-test rule must cover every model that touched a view.
  - **Preset values.** The 1.5 multiplier and the majority rule are set in advance, not tuned. They must be frozen with the prompts before evaluation.
- **Checks:**
  - **Tests:** 15 new, and all 114 pass. They cover:
    - the critic's input carrying the evidence items;
    - code dropping views with missing or late evidence;
    - four cases of the majority rule;
    - five kinds of bad critique rejected;
    - too few critiques giving no verdict;
    - the final view arithmetic for pass, flag and drop across both groups;
    - failing closed;
    - the latest cutoff and the combined model ID;
    - end to end with stand-in models, future data changing no view and no weight;
    - no views unless the decision is a clean test;
    - smoke runs never producing views;
    - a critic drop leaving no view.
  - **Real data** (stand-in models, 2026-11-13):
    - the crude forecast was usable;
    - synthesis succeeded, on WTI only, and noted that gas is missing;
    - the critic passed the view;
    - the result was one view, `synthesis_wti`, plus the flag `llm_vol_spike`;
    - the engine returned `ready_for_risk_and_pm_review`.
- **Still to do:**
  - the gas specialist, which is what makes synthesis meaningful;
  - pinning the models;
  - collecting text evidence;
  - the human-in-the-loop arm, where an analyst reviews the critic's output;
  - the specialists-only vs full-pipeline comparison, as an ablation.
- **Report:** Method, Evaluation (arms), Limitations.

### 41 · 2026-11-16 · BUILD · Natural-gas specialist built; the synthesizer now has two commodities
- **Built:**
  - `src/research/gas_specialist.py` and its settings, `config/gas_specialist.yaml`.
  - `src/research/specialist.py`: what every commodity specialist shares (the answer schema, the checks, aggregation, the run, the command and the packet helpers).
    - The crude specialist now uses it.
    - Its prompt hash (`17f22a83…`), its schema and its 2026-11-13 packet are unchanged; the packet was compared with the one built before either refactor.
  - **Pipeline:** both specialists now run, independently, before the synthesizer. All four agents must be pinned, and the views carry all four model IDs and the latest cutoff.
- **Gas packet v1** (each item with an ID and its public time):
  - **Storage:** the latest 8 EIA Weekly Natural Gas Storage Reports, each with Lower-48 working gas and the week's net injection (+) or withdrawal (−). The latest report also gets two seasonal comparisons:
    - its level against the 5-year same-week mean (the same calculation as the `eia_gas_storage` view);
    - its net change against the 5-year mean change for that week, which is how traders read the report.
  - **Prices:** EIA's Henry Hub spot (RNGWHHD) with its 5- and 21-observation changes, plus the gas curve slope while EIA published it (to 2024-04-05).
  - **Volatility:** UNG over the last 21 sessions.
  - **Not in the packet:** weather and degree days, LNG export and feedgas flows, production data and news. The packet lists them as missing.
- **The same rules as crude:**
  - 8 independent answers, each with a bull and a bear case first;
  - every citation must be in the packet;
  - forecasts must stay within ±60% (gas moves more than oil).
  - The formula view is "gas E&P (EQT) vs oil E&P", via the spread's 252-day beta to UNG. That's the same group view as the `eia_gas_storage` rule, so the LLM and the statistical rule can be compared like for like.
- **Pre-registration:** the prompt is `gas_specialist_v1`, hash `afb08f0f…`. Both specialists' prompt hashes are now pinned in a test, so editing a prompt fails until it gets a new version and a log entry.
- **Real data** (no model called):
  - **The 2026-11-13 gas packet** has 10 items, all public by Friday 16:00 ET.
    - The latest report is for the week ending 2026-11-06, released Friday at 12:00 ET because of Veterans Day. It shows 3,862 Bcf, an injection of +61 Bcf.
    - That level is 2.2% above the 5-year same-week mean; the EIA view computes 2.207, the same.
    - The injection is 27.8 Bcf above the 5-year average for that week.
    - Henry Hub was $3.00 on 2026-11-11. UNG volatility was 45.4%. There is no gas curve slope after 2024.
  - **The full pipeline with stand-in models:**
    - both specialists gave usable forecasts;
    - synthesis had WTI and Henry Hub in scope, and reported the link `heating_demand`;
    - the critic passed both views;
    - the result was two views, "oil producers vs refiners" and "EQT vs oil producers";
    - the engine returned `ready_for_risk_and_pm_review`.
- **Tests:** 6 new, and all 120 pass. They cover:
  - the Thursday 10:30 ET release cut;
  - both seasonal comparisons, on constructed data;
  - the net-change comparison needing all 5 prior years;
  - the packet listing what it lacks and holding no unpublished price;
  - the formula view via UNG;
  - no look-ahead through the view;
  - the pinned prompt hashes;
  - refusal without a pinned model.

  The pipeline tests now cover both specialists: the link is reported, and when the critic drops WTI, the Henry Hub view remains.
- **Report:** Method, Data.

### 42 · 2026-11-30 · BUILD · Experiments built and pre-registered: flag rules, hedge experiment, full-engine backtest, agent replay
- **What:** everything the evaluation needs that doesn't wait for a model or new data. The rules are in `stat_core/experiments.yaml`, hashed before any real-data run (`f8f41002…`, 2026-12-01 03:23:58 UTC; revised once, see entry 43).
  - **Flag rules** (`stat_core/flags.py`). At each Friday close, the statistical flags (`high_vol`, `oil_correlation_drop`, from `regime.py`) are computed for the equal-weight sleeve against USO. The rule is h_adj = clip(h_dyn × (1 + Σk), 0.75 h_dyn, 1.25 h_dyn), with the same k for both ETFs.
    - k is chosen from {−0.25, −0.125, 0, 0.125, 0.25} on the training window only (2011-06-27 to 2013-12-31), by the highest after-cost hedge effectiveness of the GJR-DCC hedge.
    - Ties go to the smaller |k|.
    - An AI flag inherits the rule of the statistical flag it maps to, so the AI and statistical arms differ only in who raises the flag.
  - **Weekly hedge experiment** (`stat_core/hedge_experiment.py`).
    - **Arms:** none, static OLS, dynamic (GJR-DCC), dynamic + statistical flags, and dynamic + AI flags. All use the equal-weight sleeve, Friday decisions, next-close fills and 5 bp per unit change in h.
    - **Inference:** each arm gets a paired stationary-bootstrap interval, plus differences against static and against plain dynamic.
    - **Missing AI flags:** a missing AI date raises an error, so an unfinished replay can't pass as "the AI raised no flags".
  - **Weekly full-engine backtest** (`stat_core/engine_backtest.py`).
    - **Each week:** the real `propose()` runs every Friday on a book that drifts with the market. Trades fill at the next close, with costs on both sleeves. A proposal that fails a check, or that the optimizer can't solve, is not traded, and the reason is logged.
    - **Arms:** views can be none, momentum, EIA or AI; flags can be none, statistical or AI.
    - **Output:** the sleeve's and the hedged book's daily returns, a decision log, and a summary (return, volatility, drawdown, hedge effectiveness, turnover, cost).
  - **Agent replay and scoring** (`src/research/replay.py`).
    - **Replay:** runs the full pipeline for each Friday into `<root>/<date>`. Each date is written as `.partial` and renamed only when complete, so a crash never leaves a half-written date, and finished dates are skipped, so a long replay can resume.
    - **Collect:** writes `ai_flags.json`, the input for the hedge experiment.
    - **Score:** each forecast's probability of a rise against the proxy ETF (USO or UNG) over the same 21 sessions, as a Brier score and hit rate. The same outcomes feed the engine's trust scores.
  - **Commands:** `python -m stat_core calibrate-flags | hedge-experiment | engine-backtest`, and `python -m src.research.replay`.
- **Tests:** 8 new, and all 128 pass. They cover:
  - a zero rule changing nothing, and the band clipping 1.5× to 1.25×;
  - calibration reading only the training window (changing later data changes nothing);
  - the AI-flag coverage check;
  - no AI flags raised giving exactly the dynamic result;
  - the hedge experiment ignoring data after its window;
  - the engine backtest investing only after the first next-close fill, and ignoring future data;
  - flag rules reaching the engine through the view set;
  - replay resuming, refusing a half-written date, collecting flags, and Brier scores checked by hand.
- **Not run yet:**
  - the full-engine backtest on real data, which needs τ chosen first (entry 35);
  - the AI arms, which need pinned models and an API key.
- **Report:** Method (evaluation design).

### 43 · 2026-11-30 · DECISION · Flag rule fitted on 2011–2013; the AI gets the question the hedge depends on
- **What the fit found** (training window only, 104 weekly decisions from 2011-12-27):
  - `high_vol` **never fired**. In 2012–2013, volatility never rose above its earlier 80th percentile, so its k stays at 0 by the tie rule.
  - `oil_correlation_drop` fired at 66% of decisions. Its k = **−0.125**: hedge 12.5% less when the sleeve's 63-day correlation with USO is below its 1-year mean. Hedge effectiveness rose from 0.326 to 0.331 in-sample.
  - That direction makes economic sense: a weaker link to oil calls for a smaller minimum-variance hedge.
- **The problem it exposed:** the only AI flag mapped to a statistical rule was `llm_vol_spike` → `high_vol`, which inherits k = 0. As designed, the AI flags would change nothing, and the AI arm would be identical to plain dynamic hedging.
- **Change, made before any AI output existed:**
  - The synthesizer now also gives the probability of `oil_equity_decoupling`: US energy stocks moving apart from oil over the next 21 trading days.
  - The prompt is now `synthesizer_v2` (hash `1743e0e3…`).
  - The new flag `llm_oil_equity_decoupling` maps to the `oil_correlation_drop` rule.
  - The revised experiment rules are hashed as `9a51aafc…`, and the rule was refitted under them; the statistical result doesn't depend on the mapping.
- **Why / thinking:**
  - The research question is whether the AI's regime judgement improves the hedge. It must be asked about the regime the hedge ratio depends on.
  - The change was made after seeing only training-window fits, never a test result. As with entry 33, it is logged as a revision before evaluation.
- **Limits:**
  - 104 decisions is a small training sample, and the in-sample gain is small (+0.005 HE).
  - A volatility rule can't be fitted from 2012–2013. If the team wants one, it needs a different, pre-stated training window.
- **Report:** Method, Limitations.

### 44 · 2026-11-30 · TEST · Statistical flag rule on the stress windows: small gains everywhere, none significant
- **What was run:** the weekly hedge experiment, out of sample, on the three stress windows, with the rule frozen in entry 43 (`oil_correlation_drop` k = −0.125; `high_vol` k = 0). It used the same returns file and the same engine config as the stress test (config hash `1b65d95c…`, unchanged), under experiment rules `9a51aafc…`. The AI arm wasn't run: it needs the agent replay. The results are frozen in `results/hedge_experiment_stress_2026-11-30/`, and the rule in `results/flag_rules_2026-11-30/`.
- **Result** (hedge effectiveness; 95% paired stationary-bootstrap intervals):

  | Window | Static | Dynamic (GJR-DCC) | Dynamic + flags | Flags − dynamic | Flags − static |
  |---|---|---|---|---|---|
  | Oil crash 2014–16 | 0.468 | 0.471 | 0.472 | +0.001 [−0.000, +0.003] | +0.003 [−0.020, +0.038] |
  | COVID 2020 | 0.293 | 0.298 | 0.311 | +0.013 [−0.012, +0.052] | +0.018 [−0.081, +0.081] |
  | Ukraine 2022 | 0.472 | 0.458 | 0.459 | +0.001 [−0.013, +0.020] | −0.013 [−0.051, +0.018] |

  - The rule improved the dynamic hedge in all three windows, but every interval contains zero.
  - The largest gain was in COVID, where the correlation flag was raised in 61% of weeks and the sleeve's link to oil broke most (entry 27). That is the regime the rule targets.
  - Drawdowns barely moved: −16.8% for both in the oil crash, −25.9% for both in COVID, and −16.3% against −16.5% in Ukraine. Turnover and cost fell slightly, because the rule shrinks the hedge.
  - Static and dynamic HE match the frozen stress test exactly (for example 0.468435 and 0.470827 in the oil crash), so the new experiment code reproduces the engine.
- **Why it matters:** this is the statistical benchmark the AI arm has to beat. The AI's flag inherits the same k, so the test is whether the AI raises `llm_oil_equity_decoupling` in better weeks than the 63-day correlation rule does. With gains this small, the AI arm can't show a significant edge in these windows unless its timing is much better.
- **Limits:**
  - `high_vol` fired in 51%, 100% and 21% of the weeks in these windows, but it never fired in 2012–2013, so it carries no rule (entry 43). These results say nothing about a volatility rule.
  - The windows are short; COVID has 18 weekly decisions.
  - One rule was tested, fitted on 104 weeks, on a coarse k grid.
- **Report:** Results (hedging), Limitations.

### 45 · 2026-12-01 · BUILD · First full draft of the report, written from this log
- **What:** a first draft of the final report, so teammates can catch up. It's a shared Claude Doc ("Final Report Draft: AI-Assisted Energy Research and Hedging"). Narender has the link.
  - **Sections:** introduction, data, the hedging engine, views and the AI agents, evaluation design, results so far, limitations, governance, and still to do. Each names the log entries behind it.
  - **Two exhibits:**
    - a chart of each dynamic method's HE gain over static, with 95% intervals, across the three windows (entries 26 and 44);
    - a diagram of the weekly flow from the AI agents through the formulas to the proposal.
- **Not in it yet:** the AI results (Section 6.6), the submission length, and anything that depends on the four open team decisions (τ, models, view format, departures from the workflow report).
- **Why / thinking:** the log is the record of decisions. The draft turns it into report order, so the team can review the argument before the AI results arrive. `Report.docx` was left untouched.
- **Report:** all sections.

### 46 · 2026-12-01 · DECISION · One main pipeline: the project's agents and experiments, with the teammate branch's demo layer on top
- **What was found:** the teammate branch `final_pipeline_generation` (3 commits, 1 Dec 2026) was built from `master` before PRs #7 and #8.
  - It re-implemented the gas specialist, synthesizer, critic, flag fit and experiments in `src/research/integrated_agents.py` and `src/evaluation/integrated_pipeline.py`.
  - It added things the project lacked: a notebook (`FINAL_PIPELINE.ipynb`), a local dashboard, a PM approval gate, archived GDELT news in the evidence packets, a Gemini client fix and portability fallbacks.
  - **One real Gemini run** (`gemini-3.1-flash-lite`, Fridays 2 and 9 Oct 2026, 2/2/2/1 samples) completed end to end.
    - The model raised only `high_vol`, which has k = 0, so the AI arm equalled plain dynamic (HE 0.146 for all three dynamic arms). This is the problem entry 43 predicted.
    - Identical gas answers gave a forecast uncertainty of 0, which the engine would have treated as near certainty.
- **Decision:** keep the project's pipeline as the core, and run the teammate's notebook and dashboard on it.

  | Kept from the project | Kept from the teammate branch |
  |---|---|
  | Mechanism map with direction rules; per-claim evidence checks | Notebook and dashboard as the demo front end |
  | A critic that sees claims and evidence, under code checks it can't overrule | PM gate with simulated orders (`src/governance/pm_gate.py`) |
  | Pinned prompt hashes | News packets (`src/research/news_evidence.py`) |
  | Pre-registered joint flag fit on GJR-DCC | Gemini `response_json_schema` fix, model-version check |
  | Resumable replay; AI-coverage check | Lazy `arch` import; SciPy optimizer fallback; 30-day cutoff margin |

- **Removed:** `src/research/integrated_agents.py`. Its news functions were ported, and the old scripted example was regenerated with the main pipeline. The old fixture labelled scripted momentum views as "statistical" and let them into the engine. Scripted runs now never make views.
- **Fixed:**
  - The dashboard's Run button passed an `event` argument `run_pipeline` didn't accept, so every live or scripted run failed. It now runs the pipeline, then plays the saved records.
  - The Gemini client test was failing.
  - **GJR-DCC speed.** The scripted run first took about 10 hours.
    - **Engine:** it was refitting GJR-DCC over all 13 assets at every proposal. The full engine now keeps its configured hedge model (`rolling_ols_126`), and GJR-DCC drives only the sleeve-level hedge experiment, as pre-registered.
    - **Hedge experiment:** the GJR-DCC path refits from scratch at each month's first session. So the experiment now starts its path in the month before the window, instead of refitting every month since 2011. The result is identical: rerunning the frozen COVID window matches to 1e-16.
    - A full scripted run now takes about 2½ minutes.
- **Why:** the project's version is the one pre-registered and tested against look-ahead at every stage, so the evaluation has to run on it. The teammate branch contributed what the demo and the "Gate / Authorize" step need. Two pipelines would mean two sets of results.
- **Tests:** 6 new in `tests/test_integrated_pipeline.py`; all 135 pass. They cover:
  - news published after a decision never entering its packet;
  - the PM gate needing a named human, with no orders for scripted runs;
  - a scripted run writing every dashboard file without AI views;
  - a clean pinned run adding both AI arms;
  - a cutoff inside the 30-day margin giving no AI arm;
  - a GJR-DCC schedule started near a window equalling the full schedule.
- **Report:** Prototype, Authority and Governance, Method.

### 47 · 2026-12-01 · DECISION · Revised before any clean AI evaluation: news in packets, an uncertainty floor, a cutoff margin
- **What:** four changes, all made before any clean AI result existed. The teammate's real run used the old pipeline, and no AI output under these rules exists yet.
  1. **News in packets.** Both specialists' packets now carry archived GDELT items public in the 7 days before the decision, up to 12 per commodity, one per story cluster.
     - Each item's public time is the later of GDELT's first-seen time and our retrieval time.
     - The prompts say news items are unverified leads: `crude_specialist_v2` (hash `9bf3ebb9…`) and `gas_specialist_v2` (`e8ce6555…`).
  2. **Uncertainty floor.** Each forecast's uncertainty is floored at 1 percentage point over 21 days (`min_forecast_std_pct`) before β scales it and before a critic flag widens it.
     - Answers that agree exactly say nothing about how uncertain the outcome is.
     - Without the floor, Ω falls to the engine's minimum, and the view takes nearly all the weight.
  3. **Cutoff margin.** A decision is clean only 30 days after every model's documented cutoff (`clean_margin_days` in each agent's settings), because cutoffs are often documented only to the month.
  4. **Gemini replies** must come from the pinned model version, as Claude's already did.
- **Provisional, not decided:** the integrated runs use τ = 0.05/252 (daily units), the teammate's choice, recorded in every manifest. The team still has to choose τ (entry 35).
- **Limits:**
  - The news archive covers only around 7 Nov 2026, so earlier decisions have no news.
  - The 1-point floor is a judgement, not a fitted value.
- **Report:** Method, Limitations.

### 48 · 2026-12-02 · BUILD · Repository logbook for anyone opening the repo
- **What:** `LOGBOOK.md` at the repository root (PR #10, to `master`). It has two parts:
  - **Where things stand:** the deadlines, what `master` holds, the open PR stack (#7 → #8 → #9) and its merge order, that `final_pipeline_generation` is superseded, and the open team decisions;
  - **A log:** every PR and branch, newest first, with its status, author, what changed and the entries of this log behind it.
- **Rule:** every PR adds a dated entry at the top of the logbook. This log stays the record of why.
- **Why:** with three stacked PRs and a superseded branch, teammates couldn't tell from the repo what was current or what to build on.
- **Report:** none (repository practice).

### 49 · 2026-12-02 · FINDING · WRDS data in: CRSP confirms the Yahoo returns; OptionMetrics agrees with OVX
- **What arrived** (`FInal Project/data/wrds_data.zip`, extracted to the git-ignored `team_repo/data/licensed/wrds/`):

  | Source | Coverage |
  |---|---|
  | CRSP daily, CIZ format (`dsf_v2`) | All 15 securities, 2011-06-01 to **2025-12-31**. MPC from 2011-07-01 |
  | OptionMetrics 30-day, delta-50 call implied vol | XLE, USO, UNG, 2011-06-01 to **2025-08-29** |

  **No RavenPack:** Georgia Tech's WRDS doesn't subscribe (confirmed 2026-12-02). The returned Bloomberg zip was the empty request (byte-identical), so no Bloomberg data is in yet.
- **Second-vendor check** (the gap noted in entry 16). Over 3,646–3,651 overlapping days, CRSP's daily return matches our Yahoo-built return for all 13 engine securities:
  - correlation ≥ 0.9998, median absolute difference 0.003 bp;
  - only 8 days in all differ by more than 10 bp, mostly spin-offs Yahoo records as splits: COP 2012-05-01 (Phillips 66, 1.73%), VLO 2013-05-02 (CST Brands), EQT 2018-11-13 (Equitrans, 3.40%);
  - OXY on 2020-03-09 differs by 1.53%; that day is real (entry 16).
- **Implied vol.** USO's 30-day implied vol from OptionMetrics correlates **0.957** with the CBOE oil VIX (OVX) over 3,566 days, and OVX is already in our FRED data through 2026-11-12. So OVX can stand in for USO implied vol in the clean AI window, which OptionMetrics doesn't reach. UNG has no such stand-in.
- **Why it matters:** the return file behind every result is confirmed against CRSP, apart from known spin-off days. CRSP stops at 2025-12-31, so 2026 market caps need Compustat's daily file or Bloomberg workbook 04.
- **Report:** Data, Limitations.

### 50 · 2026-12-02 · DECISION · The AI replay runs without news
- **What:** the agents' evidence packets carry no news in evaluation runs. They hold EIA data (weekly reports, daily prices, crack spread, curve slope where it exists) and market statistics only.
  - News is now an explicit setting, off by default: `news=False` in `run_pipeline` and `latest_proposal`, and `NEWS = False` in the notebook.
  - Each run's manifest records whether news was used. Every packet then lists "news headlines (not used in this run)" under what it does not contain.
- **Why / thinking:**
  - There is no dated news history before 7 Nov 2026. Georgia Tech's WRDS doesn't subscribe to RavenPack (entry 49), Bloomberg's news fields haven't come back from the terminal, and a GDELT backfill is too large before the deadline.
  - The clean window's decisions end on 9 Oct 2026, before the archive starts. Leaving news on would therefore change nothing in the evaluation, but would give a later demo proposal evidence the evaluated decisions never had. Turning it off keeps every decision on the same evidence.
  - Owner's choice, between EIA's weekly commentary, Bloomberg news scores, and no news.
- **What it means for the result:** the AI arm tests whether the agents, reading EIA data and market statistics, raise better regime flags than the statistical rule. It does not test reading news.
- **Limits:** a main limitation for the report. EIA's free weekly commentary (*This Week in Petroleum*, the *Natural Gas Weekly Update*) is the cheapest way to add text evidence later.
- **Report:** Method, Limitations.

### 51 · 2026-12-02 · DECISION · The agents use Gemini 2.5 Flash-Lite, the only Gemini model with a documented training cutoff
- **What:** all four agents are pinned to `gemini-2.5-flash-lite`, with training cutoff **2025-01-31T23:59:59Z** (`config/*.yaml`, `.env.example`).
  - Source: its Google model page states "Knowledge cutoff: January 2025" (aistudio.google.com/docs/models/gemini-2.5-flash-lite, read 2026-12-02).
  - The page also lists it as stable, "not deprecated", and served "until further notice".
- **The clean window**, with the 30-day margin (entry 47): **84 clean Fridays** from 7 Mar 2025, of which **79** are scoreable, through 9 Oct 2026. The full 8/8/5 protocol makes about 2,300 calls.
- **Why / thinking:**
  - The owner chose Gemini. Of the Gemini text models listed as available on 2026-12-02, only 2.5 Flash-Lite documents a training cutoff. The pages for the 4.x, 3.8, 3.6, 3.5 and 3.1 Flash-Lite models and the previews state none.
  - Without a documented cutoff, no decision can be shown to fall after the model's training, so no result could count (entries 4, 38).
  - This also means Inderjeet's earlier `gemini-3.1-flash-lite` run (entry 46) cannot count as clean.
  - The early cutoff leaves more clean Fridays than Claude Opus 4.6 would (79 against 51).
- **Limits:**
  - Flash-Lite is Google's smallest text model, so a weak result may reflect model size as well as the method.
  - Google says access is limited to accounts that have used the 2.5 models before. The first real call will show whether the team's key can use it.
  - The model check rejects any reply whose reported version differs from `gemini-2.5-flash-lite`.
- **Report:** Method, Limitations.

### 52 · 2026-12-02 · FINDING · The pinned Gemini model is closed to new users, and no other Gemini model documents a cutoff
- **What happened:** the first live dashboard run (2 and 9 Oct 2026, quick sampling) got `404 NOT_FOUND` on every call: "This model models/gemini-2.5-flash-lite is no longer available to new users". No view passed, so only the statistical arms ran.
- **No other documented cutoff:** none of the Gemini text models available on 2026-12-02 states a knowledge cutoff, on either AI Studio or Vertex AI. That covers 4-carbon, 4-neon, 4-hydrogen, 3.8-flash, 3.6-flash, 3.5-flash-lite, 3.1-flash-lite, 3.1-pro-preview and 3-flash-preview.
- **Options** (scoreable Fridays to 9 Oct 2026, with the 30-day margin):

  | Option | Cutoff basis | Scoreable Fridays |
  |---|---|---|
  | Claude Opus 4.6 | Documented: August 2025 | 51 |
  | `gemini-3-flash-preview` | Release (December 2025) as an upper bound | 33 |
  | `gemini-3.1-pro-preview` | Release (February 2026) as an upper bound | 25 |
  | `gemini-3.1-flash-lite` | Release (May 2026) as an upper bound | 14 |
  | `gemini-2.5-flash-lite` | Documented: January 2025, but only for keys that used 2.5 before | 79 |

  A release date is a valid upper bound: no model can be trained on events after it was released. It is looser than a documented cutoff, and the report would have to say so.
- **Checked against the team key the same day:**
  - `gemini-3-flash-preview` is not offered to this key (404).
  - `gemini-2.5-flash` and `gemini-2.5-pro` are, like 2.5 Flash-Lite, "no longer available to new users".
  - The earliest models the key can call are dated May 2026: `gemini-3.5-flash` (version `3.5-flash-05-2026`) and `gemini-3.1-flash-lite` (`3.1-flash-lite-05-2026`). With the release month as the cutoff bound, that leaves **14** scoreable Fridays (10 Jul to 9 Oct 2026).
  - Claude Opus 4.6 (51 Fridays) remains the only option with both a documented cutoff and a usable window.
- **Also fixed:** `flag_rules()` compared the run's method with itself, so a rolling-OLS run used the frozen GJR-DCC rule. Other methods now get their labelled 2011–2013 refit.
- **Report:** Method, Limitations.

### 53 · 2026-12-02 · DECISION · The agents use Gemini 3.1 Flash-Lite, with its release month as the cutoff bound
- **What:** all four agents are pinned to `gemini-3.1-flash-lite`, version `3.1-flash-lite-05-2026` (`config/*.yaml`, `.env.example`). The training cutoff is set to **2026-05-31T23:59:59Z**: the end of the model's release month, used as an upper bound. This replaces entry 51.
- **Why this model:**
  - The owner chose Gemini 3.5 Flash. But on 2026-12-02, 3 of 3 successful calls to `gemini-3.5-flash` were answered by `gemini-3.6-flash`, a July 2026 model. Google routes it, so the model check would reject every reply.
  - `gemini-3.1-flash-lite` answered as itself on 4 of 4 calls. It is the other May 2026 model the team key can use, with the same window.
  - No available Gemini model documents a cutoff (entry 52). A model can't be trained on events after its release, so the release month is a safe bound.
- **Window:** 14 scoreable Fridays, 10 Jul to 9 Oct 2026, with the 30-day margin (entry 47).
- **What this allows:**
  - A real-model run of the whole pipeline, for the demo and to check that the system works.
  - It does **not** allow a test of forecasting skill or of the AI flags. 14 decisions give intervals too wide to separate the AI arm from the statistical one, so the report should present it as a demonstration.
  - A 51-Friday test needs Claude Opus 4.6 (documented cutoff, August 2025) or a key with 2.5 access.
- **Limits:**
  - The cutoff is a bound, not documented. The model may have been trained on data up to its release.
  - Flash-Lite is a small model.
  - Google returned "high demand" 503 errors on 2026-12-02. These are recorded as rejected samples, so busy periods can leave a decision with too few answers.
- **Report:** Method, Limitations.

### 54 · 2026-12-02 · TEST · First real-model run: the whole pipeline works on Gemini, and the critic's link field is fixed
- **What was run:** the dashboard's live run (`outputs/integrated_20261202_212638_509191`).
  - Model: `gemini-3.1-flash-lite`, cutoff bound 2026-05-31 (entry 53).
  - Fridays 2 and 9 Oct 2026, both clean. Quick sampling: 2 answers per specialist and synthesizer, 2 critic votes. No news; the hedge was rolling OLS 252 with its refit flag rule.
  - The agents took 191 s.
- **Result:**
  - **9 Oct:** every stage valid, and two views reached the engine.
    - WTI forecast +0.45%, P(up) 0.52. The critic **flagged** it, so its uncertainty was widened by 1.5.
    - Henry Hub forecast −1.20%, P(up) 0.45. The critic **passed** it. Its answers agreed exactly (std 0), so the 1-point floor (entry 47) set its uncertainty, which is the case the floor was built for.
    - No regime flag was raised, so the AI-flag arm equalled plain dynamic.
  - **2 Oct:** the specialists and synthesizer were valid, but 1 of the 2 critiques was rejected. It wrote a sentence into `unsupported_links`, which must hold mechanism names. With too few critiques the decision failed closed: no views.
- **Fix:** the critic is now `critic_v2`. Its instructions say which fields take IDs or names only and that all reasoning goes in `strongest_objection`. `unsupported_links` is typed to the five mechanism names in `config/mechanism_map.yaml`, so structured output can't hold free text there.
- **Meaning:** this is the first evidence that the system runs end to end on a real model, with every control working (evidence checks, critic majority, failing closed, uncertainty floor). It is not a performance result: 2 decisions, reduced sampling, a 10-day window.
- **Report:** Prototype, Evaluation (failure cases), Governance.

### 55 · 2026-12-02 · TEST · Clean-window run on Gemini: the system works; no flags, no forecasting skill, no AI effect
- **What was run:** the main pipeline on every clean Friday for `gemini-3.1-flash-lite` (entry 53).
  - 14 decisions, 10 Jul to 9 Oct 2026, with the registered 8/8/5 sampling, about 400 calls.
  - No news (entry 50). GJR-DCC with the frozen flag rule; τ provisional at 0.05/252.
  - The agents took 30 minutes and the whole run 31. Frozen in `results/gemini_clean_window_2026-12-02/`.
- **Result:**
  - **11 of 14 decisions produced views.** On the other 3, Google's rate limit (429, quota exceeded) left too few valid answers, and they failed closed.
  - **Critic:** it flagged most views. WTI: 3 pass, 8 flag. Henry Hub: 2 pass, 6 flag, 1 drop.
  - **No AI regime flag was raised.** The synthesizer's decoupling probability ranged 0.11–0.20 and its volatility-spike probability 0.18–0.24, against a threshold of 0.5. Statistically, `high_vol` fired 5 times (k = 0) and the correlation drop never did. So both flag arms equal plain dynamic.
  - **Hedge experiment:** dynamic HE 0.407 against static 0.369. Dynamic − static is +0.038, with an interval crossing zero.
  - **Full engine** (68 days): the AI views' book and the EIA views' book differ trivially. Annualised return 50.4% against 48.4%, max drawdown −7.7% against −7.9%, HE 0.312 against 0.327.
  - **Forecasts:** Brier 0.244–0.260, where a coin flip scores 0.25, and hit rates 0.50–0.67, on 6–9 matured forecasts per agent. Oil rose in 67–86% of the outcomes.
- **Why / thinking:**
  - This is the result to report. The governed system runs on a real model, and every control was exercised on real failures: rate limits, rejected answers, critic flags and drops, the uncertainty floor.
  - It gives no evidence that the AI forecasts or flags add value. With 14 decisions, it could not show such value if it existed.
  - Rate limits are an operational risk the report should name: throttle the calls, or use a paid tier.
- **Next if time allows:**
  - Rerun the 3 rate-limited Fridays more slowly. The replay resumes, so the finished dates stay.
  - Run a 51-Friday test on a model with a documented early cutoff.
- **Report:** Evaluation and Results, Limitations, Implementation (rate limits).

### 56 · 2026-12-02 · TEST · The 3 rate-limited Fridays rerun: 14 of 14 decisions, same conclusion
- **What:** the 3 Fridays that hit Google's rate limit in entry 55 (31 Jul, 7 Aug, 11 Sep) were rerun.
  - The run reused the other 11 decisions unchanged, and spaced calls at least 6 seconds apart (new `reuse_agents`, `rerun` and `pace_seconds` options; a test checks that a reused run reproduces the evaluation).
  - The 3 reruns took 10.5 minutes and all passed. `results/gemini_clean_window_2026-12-02/` now holds the complete run.
- **Result over all 14 decisions:**
  - Every decision produced views.
  - **Critic:** WTI 3 pass and 11 flag; Henry Hub 3 pass, 8 flag and 1 drop.
  - **Still no AI regime flag:** the decoupling probability ranged 0.11–0.20.
  - **Hedge experiment:** unchanged, because no flag fired. Dynamic HE 0.407 against static 0.369, not significant.
  - **Full engine:** AI views against EIA views, annualised return 50.7% against 48.4%, max drawdown −7.6% against −7.9%, HE 0.311 against 0.327.
  - **Forecasts:** Brier 0.250–0.257 and hit rates 0.40–0.56, on 9–10 matured forecasts per agent. Coin-flip level.
- **Why it matters:** the rate-limit failures were operational, not the model's, and pacing removes them. The conclusion of entry 55 stands: the system works, and there is no evidence of AI value in 14 decisions.
- **Report:** Evaluation and Results, Implementation.
