# Other operational forecast sources: acquisition notes

Retrieved 2026-12-14 (session date). Each source has its own folder: `scripts/` (downloader and processing code),
`data/` (clean forecast-vs-outcome tables and error summaries), and `raw/` (checksum manifests of every upstream file
used, plus original files where they are small enough). Large raw downloads are **not** committed. Re-create them with
`scripts/download.sh`, which pins upstream commits or versions where it can. All processing ran with `python3 -I` on
downloads kept in a separate scratch directory.

Sources were chosen by the stated criteria: prospective operational forecasts, horizon of 6 months or less, many
realizations per year, an evolving enterprise, consistent measurement, and history before 2023. **Whether errors
improved was not used to choose sources.** Summary numbers quoted below are descriptive sanity checks, not findings.

Conventions used in every clean CSV: one row per (issue, target, horizon, target id) with the forecast value, the
realized value, units, and at least one **fixed naive baseline** computed from information available at issue time.

---

## 1. CDC FluSight: weekly influenza hospital admissions (`flusight/`), SUCCESS

* **Upstream:** `cdcepi/FluSight-forecast-hub` (seasons 2023/24 to now, commit `6b60e979…`, 2026-12-14) and the
  archived `cdcepi/Flusight-forecast-data` (2021/22 and 2022/23, commit `c42804d2…`). Both were fetched by sparse
  git clone. Raw data is about 300 MB and not committed. `raw/raw_manifest_*.csv.gz` gives the sha256 of every file.
* **Forecasts:** `FluSight-ensemble` (the CDC median ensemble of all submitted team models) and `FluSight-baseline`
  (a flat-median, persistence-style naive model published by CDC). These are quantile forecasts with 23 levels, for 50
  states, DC, PR and the US, with weekly reference dates.
* **Clean table:** `data/flusight_clean.csv.gz` has 64,256 rows. Columns: issue date, target end date,
  horizon (weeks), forecaster, location, median, 95% PI, realized, WIS (Bracher et al. 2021, K=11 intervals plus the
  median), absolute error of the median, and 95% coverage.
* **Summaries:** weekly, monthly and per-season files. They pair ensemble and baseline on identical
  (issue, target, horizon, location) and report `rel_wis = WIS_ensemble / WIS_baseline`.
* **State-averaged season summary:** `data/flusight_state_season_summary.csv`, written by `scripts/state_relative.py`
  from the clean table. For each season, horizon and state it takes summed ensemble WIS over summed baseline WIS, then
  the geometric mean across the 52 states and territories (the US row is left out). Raw WIS tracks the size of the
  epidemic: 71% of the within-state variation in log WIS at 1 week is common to all states, and that common part
  correlates 0.94 with log national admissions. The state-level ratio removes it and weights states equally. The
  forecast-error panel uses this file at horizon 1.
* **Coverage:** issues from 2022-01-10 to 2026-12-12, in-season only (roughly Oct/Nov to May/Jun). There are about
  6,400 ensemble forecast-outcome pairs per season (53 locations × 4 horizons × about 30 weeks).
* **Horizon alignment:** in the old repo, "k wk ahead" (forecast made on a Monday) is mapped to hub horizon k-1. In
  both cases horizon 0 is the week after the last observed week. Hub horizon -1 (a nowcast of an already-reported
  week) is excluded.
* **Methodology changes and caveats:**
  - **Target data source changed.** HHS Protect data was mandatory through 2024-04-30, then voluntary May to Oct 2024
    (no forecasting then). NHSN reporting became mandatory again from 2024-11-01. Hospital-reporting definitions and
    coverage differ slightly across these eras.
  - **Ensemble membership changes every season,** so the "forecaster" is an evolving collaborative enterprise. Some
    member teams use ML/AI models, which is the point for this dashboard, but membership is not fixed.
  - **Off-season gaps** occur every summer. The 2025/26 season started in Nov 2025 (no Oct 2025 issues).
  - **Truth revisions.** Realized values come from the *latest* hub target file. Before 2022-02-05 the fallback is the
    archived truth file from the old repo (`truth_source` column). Vintaged truth is available
    (`target-data/time-series.csv`, as_of from 2023-09) but was not used. The latest weeks (Nov to Dec 2026) are
    preliminary and may still be revised.
  - **History before 2023 is short:** only 1.5 seasons with this target. The older FluSight challenges (2015 to 2020)
    forecast ILINet %ILI, a different target and different repos, and are not comparable.
* **Look-ahead risk:** low. Submissions are frozen in git by deadline. The baseline is produced by CDC on the same
  schedule.

## 2. EIA Short-Term Energy Outlook: monthly vintages (`eia-steo/`), SUCCESS

* **Upstream:** `https://www.eia.gov/outlooks/steo/archives/<mon><yy>_base.xls[x]`, 269 vintages from Aug 2004 to
  Dec 2026, all linked from `outlook.php`. The files total 273 MB and are not committed. `raw/raw_manifest.csv.gz`
  has their sha256. The `/archives/` directory index returns 403, but the individual files download fine.
  `api.eia.gov` is blocked by the proxy (403) and was not needed.
* **Series:** WTI spot (WTIPUUS), Brent (BREPUUS, from Jul 2012 only), Henry Hub spot $/Mcf (NGHHMCF, from Apr 2007),
  US crude production (COPRPUS), petroleum consumption (PATCPUSX), dry gas production (NGPRPUS), gas consumption
  (NGTCPUS), and end-of-month working gas storage (NGWGPUS). All are monthly.
* **Clean table:** `data/steo_clean.csv.gz` has 14,077 rows for horizons 0 to 6 months, where horizon = target month
  minus issue month. STEO's own convention marks months before the issue month as "historical".
* **Realized value:** the value published as history in the vintage issued 3 months after the target month. If that
  vintage does not exist, the latest vintage is used. `realized_latest` is also given.
* **Naive baselines:**
  - `naive_persistence`: last historical month in the same vintage.
  - `naive_seasonal`: the same month one year earlier in the same vintage. Use this for storage and consumption.
* **Summaries:** monthly and annual, by series and horizon, with `rel_mae` against both baselines. There are about
  670 forecast-outcome pairs per year (8 series × 7 horizons × 12 issues).
* **Caveats:**
  - **Old file formats.** 2004 to 2007 files are "analysis page" workbooks: DATEX rows, with no Henry Hub or Brent
    rows in the 2004 to 2006 files. 2008 onward use the published tables with a `Dates` sheet.
  - **Two vintages dropped.** Nov and Dec 2007 failed the alignment check: their WTI history disagreed with the next
    vintage, so the table start year is probably mis-stated. See `data/steo_vintage_alignment_check.csv`.
  - **h=0 has an information advantage over the naive baseline.** STEO is released in about the second week of the
    month, so the h=0 forecast already includes part of that month's prices.
  - **"Historical" values for the latest month** (production in particular) are themselves EIA estimates. The
    persistence baseline inherits this.
  - **Methodology and tables change over time.** Table layout, regional detail and series coverage all shift; for
    example, Henry Hub is also shown in $/MMBtu (NGHHUUS) in later tables. $/Mcf (NGHHMCF) is kept because it is
    present from 2007. Model changes are not documented inside the workbooks.

## 3. USDA WASDE: US corn, soybean and wheat production (`usda-wasde/`), SUCCESS (low count)

* **Upstream:** `usda.library.cornell.edu` (Mann Library) now **redirects** to USDA ESMIS
  `https://esmis.nal.usda.gov/publication/world-agricultural-supply-and-demand-estimates`. All 71 listing pages were
  scraped (`raw/esmis_wasde_file_index.txt.gz`).
  - Text releases cover Jan 1995 to Sep 2010 and Oct 2016 to Dec 2026. Those all-text releases are committed in
    `raw/wasde_txt_releases_1995-2026.tgz` (9 MB).
  - Oct 2010 to Sep 2016 has no .txt files, so the .xls releases (36 MB, not committed) were flattened by
    `scripts/xls2txt.py`.
  - www.usda.gov is blocked (403), so the OCE "historical WASDE" CSVs could not be used.
* **Parsed:** `data/wasde_parsed_releases.csv` has 381 releases from 1995-01 to 2026-12. Three months are missing
  because those releases were not issued: 2013-10 and 2025-10 (government shutdowns) and 2019-01 (shutdown).
* **Clean table:** `data/wasde_clean.csv` has 730 rows. Each row is a forecast of current marketing-year US
  production (million bushels) from a release dated on or before the resolution month. Resolution is January Y+1 for
  corn and soybeans (NASS annual summary) and September Y for wheat (Small Grains Summary). Horizons are 0 to 8 months.
* **Realized value:** the final value in the first column of the latest release that lists that marketing year, which
  includes later NASS revisions. The 2025 marketing year is `provisional`.
* **Naive baseline:** prior-year production as printed in the same release.
* **Caveats:**
  - **Only about 24 realizations per year.** This fails the "hundreds+" criterion, so treat it as a slow,
    long-history series (back to 1995).
  - **The forecaster mix changes during the year.** May to July uses WAOB trend yields. From August, NASS survey and
    objective-yield forecasts are used (and from May for winter wheat).
  - The December-to-January step is NASS's final estimate, so h=0 is close to an outcome rather than a forecast.
  - The yield line was not parsed reliably in older formats and was dropped.

## 4. NOAA river and QPF verification

### 4a. CNRFC deterministic river forecasts (`cnrfc/`), SUCCESS

* **Upstream:** `https://www.cnrfc.noaa.gov/csv/<YYYYMMDDHH>_<group>_csv_export.zip`, the archive behind
  "Short-Range Hourly Deterministic CSV". The archive starts in **Jan 2013**: 2008 and 2012 requests return 404, and a
  few days in early 2013 are missing.
* **Coverage downloaded:** the American River group, 12Z issuance, every day from 2013 to 2026-12-13, about 30 KB per
  file. The files are not committed. `raw/raw_manifest.csv.gz` gives their sha256.
  - 5,079 issue days were downloaded.
  - 19 days returned 404: 8 in Jan/Feb 2013, 6 in Jun 2025, and a few single days.
  - The clean table has 152,370 rows (6 points × 5 horizons × 5,079 issues), of which 151,650 have a realized value.
    That is about 11,000 pairs per year.
* **What a file contains:** each file holds hourly flow (kcfs) from issue-5 days to issue+10 days. The past segment
  is observed or estimated inflow (QINE) and the future segment is the forecast. A forecast's later realization is
  taken from the past segment of files issued 1 to 4 days after the target window.
* **Clean table:** `data/cnrfc_american_clean.csv.gz` covers 6 points with QINE in all years: FOLC1 (Folsom inflow),
  NFDC1, HLLC1, UNVC1, ICHC1 and FMDC1. Each row is a 24 h mean flow for days 1 to 5.
* **Naive baseline:** the mean of the 24 h before issue.
* **Caveats:**
  - **Reservoir inflows are computed** from mass balance and are noisy, including occasional negative values.
  - **The "observed" segment can be revised** between files. The script prefers the file issued 2 days after the
    window end.
  - **Forecasts are forced by WPC/CNRFC QPF and adjusted by forecasters,** so this is an evolving human-plus-model
    enterprise.
  - **Errors are strongly seasonal** (wet-season storms). Compare by water year or use `rel_mae`.
  - **Observation processing changed around WY2017.** Negative computed inflows appear in 5 to 9% of FOLC1 days in
    2013 to 2016 and are essentially absent afterwards.
  - **About 4 to 6% of pairs have forecast exactly equal to realized.** These are mostly constant or regulated flows.
  - **Scope:** this is one forecast group only. The same downloader works for other groups via the `GROUP` env var.

### 4b. WPC QPF threat scores, FAILED (no tabular data)

* `https://www.wpc.ncep.noaa.gov/html/hpcverif.shtml` and `/images/hpcvrf/` are reachable, but the annual and monthly
  Day-1/2/3 threat-score series are published **only as GIF/PNG charts**, for example `1inQPFImpann.gif`,
  `d110.gif` and `wpc10yr.gif`.
* `QPFrecords.htm` has only record monthly scores, not a time series.
* No CSV or text was found. Digitising the charts was not attempted. WPC would need to be asked for the underlying
  tables.

## 5. ENTSO-E day-ahead total load forecast vs actual, via OPSD (`opsd-entsoe-load/`), PARTIAL

* **ENTSO-E Transparency API:** `web-api.tp.entsoe.eu` returns **401 without a security token**. A token is free, but
  you must register and then ask by email for Restful API access. No token was available, so the API was not used.
* **Mirror used:** Open Power System Data "Time series" package version **2020-10-06**, the final release.
  `time_series_60min_singleindex.csv` (130 MB, not committed; sha256 is in `raw/raw_manifest.csv.gz`).
* **Coverage:** 35 national and bidding zones, 2015-01-01 to 2020-09-30, hourly.
* **Clean tables:**
  - `data/entsoe_load_clean_hourly_8zones.csv.gz` covers DE, FR, GB_GBN, ES, IT, NL, PL and SE.
  - Daily, monthly and annual MAPE are available for all zones.
* **Naive baseline:** the same hour 7 days earlier.
* **Caveats:**
  - **No data after 2020-09,** so this fails the "through 2026" criterion. Use it only as pre-period context unless a
    token is obtained, in which case the same processing applies to API pulls for 2015 to 2026.
  - **The issue time is not in the data.** By ENTSO-E rule the forecast is published day-ahead, before market gate
    closure.
  - **Known definitional problems:** NL (2015 and 2019 MAPE of 0.15 to 0.20) and GB (rising to 0.12 in 2019) show
    mismatches between forecast and actual definitions and coverage, not genuine forecast skill.
  - **Wind and solar day-ahead forecasts are not in OPSD.**

## 6. Other candidates (brief)

* **AirNow:** SUCCESS. See section 7.
* **NOAA National Water Model:** `noaa-nwm-pds.s3.amazonaws.com` is reachable, but its listing starts at
  `nwm.20250101`, so the AWS bucket holds only a rolling recent window. Older operational output is on the Google
  Cloud "national-water-model" bucket (not tested; it was not on the allowed host list). The output is model-only,
  very large netCDF, and the model version changes (v2.0 to v3.0) are a major break. Not acquired.
* **CAMELSH:** a catchment hydrometeorology dataset of observations and attributes, with no operational forecasts.
  Not relevant, not acquired.
* **OceanPredict (GODAE) Class-4 intercomparison:** needs project registration and access through the partner
  centres. Not attempted.
* **Betfair historical exchange data:** needs a Betfair account. The BASIC tier is free but limited, and PRO tiers
  are paid. Market prices are implied probabilities rather than an "operational forecast enterprise". Not attempted.

Hosts blocked by the proxy (403): `www.usda.gov`, `api.eia.gov`, and `www.eia.gov/outlooks/steo/archives/` (the
directory index only; the individual files work).

## 7. AirNow next-day AQI forecasts (`airnow/`), SUCCESS

* **Upstream:** the public AirNowTech file archive,
  `https://files.airnowtech.org/airnow/<YYYY>/<YYYYMMDD>/reportingarea.dat`.
  - No key is needed. The AirNow API does need a key, but it was not used.
  - The archive starts in 2012: 2008 to 2011 requests return 404.
  - Each daily file is the end-of-day snapshot of every reporting area. It contains the latest **forecast** (F) for
    today and later days, each with its own issue date, and **yesterday's observed daily AQI** (Y).
* **What was downloaded:** daily files from 2012-01-01 to 2026-12-13, **filtered at download time** to F and Y
  records and gzipped (532 MB in scratch, not committed).
  - 9 days are missing upstream (404 on retry).
  - `raw/raw_manifest.csv.gz` hashes the *filtered* files.
* **Forecasters:** about 350 to 490 reporting areas, forecast by state, local and tribal agency forecasters (named in
  the `forecaster` column). Pollutants are ozone, PM2.5 and PM10.
  - CO and NO2 forecasts exist but have no observed daily AQI records, so they are unscored.
* **Pairing:**
  - **Forecast:** for valid day V, the next-day forecast present in the snapshot of day V-1. Lead (V minus issue
    date) is 1 day for 88% of rows and 2 days for the rest.
  - **Realized:** the observed daily AQI for V, preferring the snapshot of V+1.
  - **Naive baseline:** persistence of the observed AQI and category for issue date - 1, which is known at issue time.
* **Volume:** about 150,000 to 260,000 scored forecast-outcome pairs per year (OZONE, PM2.5 and PM10).
  - The full clean table (4.85 M rows) is reproducible with `scripts/process.py RAW OUT FULL.csv.gz`. It is not
    committed because of its size.
  - Committed: `data/airnow_monthly_summary.csv` (by month and pollutant: category accuracy, AQI MAE, both naive
    equivalents, and USG+ exceedance hit counts) and `data/airnow_nextday_clean_subset.csv.gz` (19 large metro
    areas, all years).
* **Caveats:**
  - **About 37% of forecasts give only a category** (no numeric AQI). Category accuracy is therefore the consistent
    metric.
  - **Observations are preliminary** (unvalidated AirNow data, not AQS). They are not revised in the archive.
  - **The AQI definition changed.** The PM2.5 AQI breakpoints were revised in **May 2024** (EPA PM NAAQS update).
    Ozone breakpoints are unchanged since 2015.
  - **Reporting areas change.** Areas are added and renamed (for example `Denver-Boulder` / `Denver/Boulder` /
    `Denver`), so the panel is unbalanced.
  - **Snapshot timing.** The snapshot's time of day is not documented. The forecast used is the latest one issued on or
    before V-1 (lead of 1 day or more by its own issue-date field), so no forecast issued on the target day is used.
    Same-day (lead 0) updates are ignored.
  - **Wildfire smoke years** (2020, 2021, 2023, 2025) dominate PM2.5 error. Compare with the naive baseline.
