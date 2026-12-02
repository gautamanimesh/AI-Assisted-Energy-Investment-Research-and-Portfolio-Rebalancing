# WRDS pull: what we need, and exactly how to pull it

Three sources, in priority order. Pull with the script (step 1 below). The WRDS web forms (step 2) are the fallback for anything the script can't reach. Everything lands in `data/licensed/wrds/`, which git ignores.

| # | Source | Priority | Why the project needs it | Replaces or backs up |
|---|---|---|---|---|
| 1 | **RavenPack News Analytics** | **Not available**: Georgia Tech doesn't subscribe (2026-12-02) | Dated news history for the AI agents. Our only archive covers around 7 Nov 2026, so earlier decisions get no news. RavenPack gives per-story records timestamped to the second, so they're look-ahead safe, with numeric sentiment and relevance | Bloomberg workbook 03 (news readership, a daily score only) |
| 2 | **CRSP daily stock file** | Should | A second price source to check Yahoo against (log entry 16: we have none), plus shares outstanding for market caps | Bloomberg workbook 04 (market caps) |
| 3 | **OptionMetrics volatility surface** | Optional | 30-day implied vol for USO, UNG, XLE, a volatility regime signal (`high_vol` never fired in training, entry 43) | Bloomberg workbook 05, if it won't load |

Compustat, I/B/E/S and TAQ are **not** needed.

## Step 1: the script (recommended)

From `team_repo/`, in the project's virtual environment (`wrds` is already installed):

```powershell
python -m src.data.wrds_pull explore --user YOUR_WRDS_USERNAME
python -m src.data.wrds_pull pull --user YOUR_WRDS_USERNAME
```

- You type your WRDS password and approve Duo when asked. The script never stores it; the `wrds` package offers to create a `.pgpass` file for later runs.
- **`explore`** lists what your account can see (RavenPack, CRSP and OptionMetrics libraries and their columns), and saves it to `data/licensed/wrds/wrds_catalog.txt`. **If any pull fails, send me that file**; table names vary by subscription.
- **`pull`** runs all three; a failure in one doesn't stop the others. To run one source only: `--only ravenpack`, `--only crsp` or `--only optionmetrics`.

## The exact specifications

### 1. RavenPack News Analytics
| Item | Value |
|---|---|
| Library | `ravenpack_dj` / `rpna` (the script finds whichever exists; prefers the Dow Jones edition) |
| Tables | Yearly event tables for **equities** and **global macro** (commodities live in global macro), years **2024, 2025, 2026** |
| Entities | The 11 stocks: XOM, CVX, COP, EOG, OXY, DVN, EQT, SLB, HAL, VLO, MPC. Matched by `rp_entity_id` through the ticker mapping table, or by company name if there's no mapping. Plus the commodities **Crude Oil** and **Natural Gas** |
| Period | `timestamp_utc` from **2024-09-01** to **2026-12-01**: a year of lead-in before the clean AI window, which starts about October 2025 |
| Filter | `relevance >= 50`. The pipeline later keeps relevance ≥ 75 and novel stories (`event_similarity_days`) |
| Fields | `timestamp_utc`, `rp_story_id`, `rp_entity_id`, `entity_type`, `entity_name`, `relevance`, `event_relevance`, `event_sentiment_score`, `event_similarity_days`, `event_similarity_key`, `topic`, `group`, `type`, `sub_type`, `category`, `news_type`, `source_name`, `headline`, and the RavenPack indicators when present (`css`, `nip`, `peq`, `bee`, `bmq`, `bam`, `bca`, `ber`, `anl_chg`, `mcq`) |
| Output | `ravenpack_events.csv`, `ravenpack_entity_counts.csv` |
| Use | Numeric fields feed the agents' evidence packets. **Headlines are licensed text: never paste them into an LLM prompt.** |

### 2. CRSP daily stock file
| Item | Value |
|---|---|
| Tables | `crsp.stocknames` (identifiers) and `crsp.dsf` (daily). If your account has the newer CIZ format, the script uses `crsp.dsf_v2` instead |
| Securities | XOM, CVX, COP, EOG, OXY, DVN, EQT, SLB, HAL, VLO, MPC, USO, UNG, XLE, SPY. Matched by ticker in `stocknames`, then by PERMNO |
| Period | **2011-06-01** to the latest CRSP update. CRSP lags, probably to end of 2025 |
| Fields | `permno`, `date`, `prc`, `ret`, `retx`, `shrout`, `vol`, `cfacpr`, `cfacshr` (legacy) or all columns (CIZ) |
| Output | `crsp_daily.csv`, `crsp_ids.csv` (the PERMNO, ticker, name and CUSIP history, to check ticker reuse) |
| Use | Cross-check Yahoo returns. Market cap = abs(`prc`) × `shrout` × 1000, for the Black-Litterman reference weights |

### 3. OptionMetrics volatility surface
| Item | Value |
|---|---|
| Tables | `optionm.secnmd` (identifiers), `optionm.vsurfdYYYY` (one table per year, **2011 onward**) |
| Securities | USO, UNG, XLE, by ticker to `secid` |
| Filter | `days = 30`, `delta = 50`, `cp_flag = 'C'`: the 30-day at-the-money implied vol |
| Fields | `secid`, `date`, `days`, `delta`, `cp_flag`, `impl_volatility` |
| Period | **2011-06-01** to the latest update. OptionMetrics lags several months |
| Output | `optionmetrics_iv30.csv`, `optionmetrics_ids.csv` |

## Step 2: WRDS web forms (fallback)

wrds-www.wharton.upenn.edu, after logging in:

- **RavenPack:** Get Data > RavenPack > RavenPack News Analytics (Dow Jones edition) > the equities and global-macro event files.
  1. Dates: 2024-09-01 to 2026-12-01.
  2. Entities: upload the 11 tickers, or search them, plus "Crude Oil" and "Natural Gas".
  3. Relevance at least 50.
  4. Tick the fields listed above. Output CSV.
- **CRSP:** Get Data > CRSP > Stock / Security Files > Daily Stock File.
  1. Dates: 2011-06-01 to latest.
  2. Company codes: ticker, then enter the 15 tickers.
  3. Variables: PRC, RET, RETX, SHROUT, VOL, CFACPR, CFACSHR, TICKER, COMNAM, NCUSIP. Output CSV.
- **OptionMetrics:** Get Data > OptionMetrics > Ivy DB US > Options > Volatility Surface.
  1. Dates: 2011-06-01 to latest.
  2. Tickers: USO, UNG, XLE.
  3. Days 30, Delta 50, Call. Output CSV.

Save web downloads into `team_repo/data/licensed/wrds/` with the file names in the Output rows above.

## Rules

- **Licensed:**
  - Keep everything in `data/licensed/` (git-ignored). Never commit, upload or email it to anyone outside the team.
  - The course rules say not to put proprietary data into public AI systems.
- **Point-in-time:**
  - RavenPack's `timestamp_utc` is when the story was published. The agents may use a story only if it was published before the Friday-close decision.
  - CRSP and OptionMetrics values are end of day, so treat them as public at the close.
- **If something is missing:**
  - Georgia Tech may not subscribe to RavenPack or OptionMetrics, and `explore` will show that. Fall back to Bloomberg workbooks 03 and 05.
