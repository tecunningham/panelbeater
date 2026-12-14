# Economic announcement surprises: what we acquired (Part A)

Retrieved 2026-12-14. Every candidate we looked at, including the failures, is listed in `manifest_entry.json`. File hashes are in `sources.json`.

## Bottom line

- **We did not find the target MDPI 2026 paper** (29,904 US forecast/outcome pairs, 231 announcement types, Oct 1996 to Jun 2026). We searched OpenAlex (keywords, full text, and scans of six MDPI economics and finance journals), Crossref (prefix 10.3390) and the web. None of them turned it up. Semantic Scholar returned 429 and www.mdpi.com returned 403. If you can supply its DOI or title, we can try again.
- **What we built instead** is a table of US consensus forecasts against first-release actuals, from 1980 to Jan 2026, made from two public sources:
  1. **1980 to 2006: MMS/Bloomberg survey medians**, from the Kilian & Vega (2011, REStat) replication package on Harvard Dataverse (doi:10.7910/DVN/7VO7SR, posted as **CC0**). It covers 29 US indicators and 6,788 pairs. Rows have dates but no release times.
  2. **2007 to 2025-04-07: the Forex Factory calendar** "Forecast" and "Actual" fields, from a community scrape on Hugging Face. From 2025-04-09 to 2026-01-08 the same scraper's GitHub repo adds high-impact events only. There are 54,612 pairs across all currencies, of which 15,666 are USD.
- **The actuals are first releases, and we checked this**:
  - Forex Factory actuals match the official first releases in ZipLime/us-economic-events (Apache-2.0, built from BLS/BEA/Census documents) **100%** of the time. That covers 8 indicators from 2010 to 2026: nonfarm payrolls, CPI, core CPI, unemployment rate, retail sales, initial claims, durable goods and personal income (`derived/validation_actuals_vs_ziplime_official_first_release.csv`).
  - Where MMS and Forex Factory overlap (2007–08, 495 releases), their actuals also match 100%.
- **The consensus is not one consistent source.** In the 2007–08 overlap, the Forex Factory forecast exactly equals the MMS/Bloomberg median in only 59% of cases:
  - 100% for core CPI, core PPI, unemployment and housing starts.
  - About 24–45% for nonfarm payrolls, initial claims, durable goods and factory orders.
  - Forex Factory does not document how its forecast is built (its site returns 403 here), so treat 2007 as a structural break. We kept a `source` column so you can split on it.

## Files (`derived/`)

| file | content |
|---|---|
| `econ_surprises_clean.csv` | One row per release. Columns: `indicator_id` (canonical `US:*` for the 29 matched US series, otherwise `FF:<ccy>:<event>`), `indicator_name`, `currency`, `release_date`, `release_datetime_utc` (blank when the time is unknown), `time_known`, `forecast_consensus`, `actual_first_release`, `units`, `ff_previous_field`, `forecast_type`, `source`, `source_event`, `naive_prev_actual` (the indicator's previous first-release actual), `surprise`, `naive_error`, `sd_pre2023`, `n_pre2023`, `std_abs_surprise`, `std_abs_naive_error`. |
| `econ_surprises_monthly_summary.csv`, `econ_surprises_annual_summary.csv` | Per period and scope (`US_all`, `US_fixed_panel_2008_2024`, `all_currencies`): count of releases and indicators; mean and median of \|actual−consensus\|/SD_pre2023; mean of the naive error on the same scale; the consensus/naive ratio; `share_from_mms`. |
| `indicator_sd_pre2023.csv` | The indicator-specific SD of (actual−consensus) over releases before 2023-01-01. An indicator needs at least 30 pre-2023 releases to get a standardized value. |
| `us_fixed_panel_indicators.csv` | Indicators that appear in every year from 2008 to 2024. Despite the name, the file holds every currency. The `US_fixed_panel` scope uses its USD rows. The panel's annual rows still cover all years, including the MMS era for the 29 canonical series. |
| `validation_*.csv` | The two cross-checks described above. |

Scripts are in `scripts/`. Run them with `python -I scripts/build_econ_surprises.py <this dir>` and then `python -I scripts/validate_vs_ziplime.py <this dir>`.

## First look at the trend (US fixed panel, mean standardized \|surprise\|; read with the caveats below)

| | 1990s (MMS) | 2007–09 | 2016–19 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 (partial) |
|---|---|---|---|---|---|---|---|---|---|
| Mean | ~0.39–0.71 | 0.60–0.75 | 0.48–0.59 | 1.18 | 0.81 | 0.75 | 0.66 | 0.56 | 0.54 |

- **2020–2025** is dominated by the drop back after COVID.
- **2024–25** is close to the 2016–19 levels.
- **Consensus/naive ratio:** consensus error is roughly 0.39–0.52 of naive-baseline error in most years (0.29 in 2020). There is no obvious recent step change.
- **Caveats:**
  - Mixed consensus sources, with a break in 2007.
  - The 2025-04 to 2026-01 segment covers high-impact events only.
  - Using the pre-2023 SD as the scale means 2020 inflates the denominators.

## Data issues handled

- **Kilian–Vega code mix-ups:**
  - The readme lists PCE = 17 and new home sales = 18, but the data have them the other way round: code 17 holds values of 408–1431 (new home sales, thousands SAAR) and code 18 holds % m/m (PCE). We used the data's mapping.
  - Code 70 duplicates UMich sentiment, so we dropped it. Code 32 is a target-rate surprise, not a consensus/actual pair, so we dropped it.
  - The units for each code are inferred from the indicator's definition and the size of its values.
- **Forex Factory 2007–2025 snapshot:**
  - The timestamps are in Asia/Tehran time. We converted them to UTC.
  - About 51% of USD rows have a local time of 00:00:00 or 23:59:59. This is a collection artefact; for example, CPI, which is released at 08:30 ET, shows up as 00:00. For these rows we keep only the date.
  - Values carry K/M/B/% suffixes. We rescaled each event to its most common suffix. Unparseable values such as "<0.1%" and "Pass" were dropped.
- **Naive baseline:** the indicator's previous first-release actual, which is a random walk on the reported figure. For % change series, this predicts that the change repeats.

## Licensing and commit guidance

- `downloads/dataverse_kilian_vega_7VO7SR`: posted as CC0, but the values come from MMS/Bloomberg surveys. It is low risk, but cite Kilian & Vega (2011).
- `downloads/hf_forexfactory_ehsanrs2` and `downloads/github_ehsanrs2_forexfactory_scraper`: scraped from Forex Factory.
  - The Hugging Face card says "MIT" but disclaims any rights over the source content. The repo's GPL-3.0 licence covers code only.
  - We could not read Forex Factory's terms (403).
  - **Do not commit the raw files, or the row-level Forex Factory values in `econ_surprises_clean.csv`, until the rights have been reviewed.**
  - Aggregated standardized summaries (the monthly/annual CSVs) are far less sensitive.
- `downloads/hf_ziplime_us_economic_events`: Apache-2.0, and the underlying data are US government works. Fine to commit with attribution.
- `downloads/.gitignore` excludes the raw downloads by default.
- Nothing has been committed.

## Not obtained (details in the manifest)

- **Licensed consensus feeds:** Bloomberg ECO, LSEG/Reuters polls and the Econoday archive need subscriptions.
- **Trading Economics:** the API guest key now returns HTTP 410 (discontinued), so it is paid only.
- **Investing.com:** returns 403, and its ToS forbid scraping.
- **openICPSR packages:** Gürkaynak–Kisacikoglu–Wright "Missing Events" (E119697), the Bauer–Swanson AER package, and the Kliesen–Schmid ICPSR files need a login, and the sites return 403 through the proxy.
- **Not release-level consensus/actual data:** the Scotti index (aggregate only); Kuttner and GSS (monetary-policy surprises); SPF and Livingston (surveys); FRBSF MPS (FOMC only).
