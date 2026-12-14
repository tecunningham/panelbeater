# Corporate earnings consensus: what we acquired (Part B)

Retrieved 2026-12-14. Every candidate we looked at, including the failures, is listed in `manifest_entry.json`. File hashes are in `sources.json`.

## Bottom line

**We found no source that is legally redistributable, historically timestamped, and fixed-horizon (30/60/90 days) for revenue or EPS.** The only real sources are proprietary. Every academic replication package we found ships WRDS extraction code, not data. The licensed sources are:

- I/B/E/S, through WRDS.
- FactSet, LSEG and Bloomberg.
- Zacks, sold through Nasdaq Data Link as a premium product.
- Estimize, which offers an academic licence.

We acquired two things, both partial:

1. **sovai/earnings_surprise (Hugging Face)**
   - 111,989 US ticker-announcements across 5,739 tickers, mainly Feb 2017 to Apr 2024.
   - It gives the **EPS consensus at announcement only**, so horizon 0. The value is constant across the dataset's weekly rows. There are no revenue figures and no horizon snapshots.
   - No licence is declared, and the vendor behind the estimates is not disclosed. Treat it as research-only.
   - Derived files:
     - `derived/sovai_eps_consensus_at_announcement.csv`
     - `derived/sovai_eps_surprise_{annual,monthly}_summary.csv`
   - Each announcement gets a firm-standardized \|surprise\|: the surprise divided by that firm's SD of surprise before 2023, for firms with at least 8 earlier announcements.
   - Median standardized \|surprise\| by year:

     | 2017 | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 |
     |---|---|---|---|---|---|---|---|
     | 0.36 | 0.40 | 0.40 | 0.64 | 0.64 | 0.56 | 0.51 | 0.47 |

   - Median absolute % surprise moves from 11% (2017–19) to 20% (2020) to 14% (2023–24).
   - The 2023 mean is distorted by firms with a near-zero SD, so use medians.
2. **Alpha Vantage demo key (IBM only)**
   - `EARNINGS_ESTIMATES` returns past quarters back to 2017Q2. For each it gives the EPS consensus, the EPS consensus **7/30/60/90 days ago**, and the revenue consensus. The revenue consensus is the final value only, with no "days ago" fields.
   - `EARNINGS` gives the consensus at report time and the actuals back to 1996. `INCOME_STATEMENT` gives reported revenue.
   - Derived file: `derived/alphavantage_IBM_sample_fixed_horizon.csv`, with 38 quarters.
   - **This is the only fixed-horizon structure we could get without a subscription.** Its limits:
     - Alpha Vantage does not document what date "days ago" counts back from for past quarters. The values look frozen near the report date.
     - The provenance of the estimates is undisclosed.
     - The free key allows 25 requests per day.
     - The ToS forbid redistribution.

## Access path for real fixed-horizon data (recommended)

**I/B/E/S on WRDS** (institutional subscription). Check the table names in the WRDS `ibes` library.

- **Actuals:** `act_epsus`, or `actu_epsus` for unadjusted values. For revenue, use `act_xepsus` with `measure='SAL'`. Use `anndats` as the announcement date.
- **Consensus snapshots:** `statsum_epsus`/`statsumu_epsus`, plus `statsum_xepsus` (`measure='SAL'`) for revenue. Filter to `fpi='6'` (current quarter). The snapshot date `statpers` is monthly, so take the snapshot closest to `anndats` minus 30, 60 and 90 days. Use `medest`, `meanest`, `numest` and `stdev`.
- **Exact horizons:** rebuild the consensus from `det_epsus`/`det_xepsus`. Take each analyst's latest estimate dated before the cutoff, using `anndats`, `actdats` and `revdats`.
- **Publishing:** export only aggregated monthly or annual standardized-error series. The licence forbids committing firm-level rows.
- **Alternatives:**
  - Estimize's academic programme. Its FAQ says: "Our full historical data set is available to academics to download and conduct research. If and when you choose to make your research public ... we require you to purchase an academic license." Its consensus time series are point-in-time and include revenue. Estimize also publishes consensus for 85 economic indicators, which could feed Part A.
  - FactSet Estimates, which some institutions get through WRDS.

## Blocked or failed

- **Financial Modeling Prep:** the `demo` key gets HTTP 401 ("Invalid API KEY") on `/stable/analyst-estimates`, `/stable/earnings` and `/api/v3/earnings-surprises`. A free key is needed. Even with one, the data are at-announcement or current consensus, not historical snapshots.
- **Finnhub:** returns 401 without a key.
- **Zacks:** the Nasdaq Data Link `ZACKS/EE` datatable is premium (403 without a key). zacks.com shows a bot-check page.
- **Nasdaq.com earnings-surprise API:** only the last 4 quarters.
- **Open Source Asset Pricing (CC BY 4.0):** it has IBES-derived firm-month signals (ForecastDispersion, AnalystRevision, FEPS, sfe, REV6, …) but no forecast-vs-actual errors. We downloaded only SignalDoc.csv; the full Predictors.parquet is 1.9 GB.
- **Dataverse/Zenodo/Figshare searches for analyst forecast-error data:** nothing redistributable. For example, DVN/IODRCA ("Noise in Expectations") contains SAS code only.

## Licensing and commit guidance

- Do not commit `downloads/` (excluded via `downloads/.gitignore`), or the row-level derived sovai and Alpha Vantage CSVs, until their rights have been reviewed.
- The aggregated summary CSVs are lower risk, but the source terms are still unclear.
- The OSAP SignalDoc is CC BY 4.0.
- Nothing has been committed.

Scripts: `python -I scripts/build_earnings_derived.py <this dir>`.
