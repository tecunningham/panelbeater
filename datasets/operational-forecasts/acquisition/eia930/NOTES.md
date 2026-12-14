# EIA-930 day-ahead demand forecasts, all balancing authorities (July 2015 – December 2026)

**Status: acquired and verified (2026-12-14).**

## What was downloaded

* All 23 six-month BALANCE files, `EIA930_BALANCE_2015_Jul_Dec.csv` … `EIA930_BALANCE_2026_Jul_Dec.csv`,
  from `https://www.eia.gov/electricity/gridmonitor/sixMonthFiles/` (HTTP 200 from this environment;
  the earlier 403 was environment-specific). 935 MB in total, so the originals are **not committed**.
  `raw_manifest.json` records URL, retrieval time, HTTP `Last-Modified`, `ETag`, bytes and SHA-256 for
  each file. All 23 files carried `Last-Modified: Mon, 14 Dec 2026 15:42–15:44 GMT`: EIA regenerates
  every file, including old years, so the hash pins this vintage only.
* `docs/EIA930_instructions.pdf`: the form instructions, which define DF and when it is reported.

## Files

| File | Content |
| --- | --- |
| `download.py` | Reproducible downloader. Writes `raw_manifest.json` |
| `extract.py` | Raw → `hourly/eia930_demand_<year>.csv.gz`: `ba, utc_end, df_mw, d_mw, d_imputed_mw, d_adjusted_mw`. Values are verbatim with commas stripped and no infilling. Also writes `hourly/ba_regions.csv` |
| `score.py` | Hourly → `eia930_monthly_errors.csv` (columns documented in the docstring) |
| `hourly/` | 6,375,893 BA-hours, 58 BAs (57 with any scored month), 47 MB gzipped |
| `eia930_monthly_errors.csv` | 7,439 BA-months covering 5.29 M scored hours: n, coverage, MAE, bias, MAPE, % MAE, a fixed 168-hour seasonal-persistence baseline, ratio, MAE vs EIA-adjusted demand, RMSE, error SD, and an extreme-error count |

Rebuild: `python3 download.py --dest RAW && python3 -I extract.py --raw RAW --out hourly && python3 -I score.py --hourly hourly --out eia930_monthly_errors.csv`.

## Clean-schema mapping

forecast issue time = the day before the target day (local). The daily file holds "Yesterday's hourly
day-ahead demand forecast for today" (instructions, p. 2), but the exact issue hour is **not reported**
and differs by BA. target time = `utc_end` (hour ending, UTC). horizon ≈ 1 day (roughly 12–48 h).
forecaster = `ba`. target = hourly demand of that BA. forecast = `df_mw`. realized = `d_mw`
(`d_adjusted_mw` as an alternative). Units are MW (hourly average).

## Verification

* Prospective forecasts: DF is the BA's own day-ahead forecast "generated in the normal course of
  business" (instructions), reported the day before the target day. It is not a hindcast.
* Cross-check against the existing dashboard: the ISNE and PJM monthly MAEs reproduce `data.csv`
  exactly (for example ISNE 2019-05: n=744, MAE 258.168; PJM 2024-07: n=744, MAE 4645.472). CISO
  2025-03 differs (n 673 here vs 721 in the GitHub extract) because the third-party extract was a
  different vintage.
* Revisions: the Dec-5 ISNE vintage in `../../sources/` was compared with this Dec-14 vintage.
  Across 100,225 common hours, 17 DF and 24 D values changed, all within 2026-12-05T06 to
  2026-12-06T05 UTC (the most recent day). Older history was stable over those nine days. Files
  also contain DF for future hours (to 2026-12-15) with blank D.

## Coverage and quality caveats (document, do not drop silently)

* 50 BAs have ≥60 months with ≥90% coverage before 2023 and ≥12 such months in 2025–26. Use these
  for a pre-2023 trend.
* **Definitional breaks, not forecast-skill changes:**
  * **SWPP**: in **May 2025** the bias jumps from about −250 MW (Apr 2025) to +2,450 MW, then stays
    at +1,400 to +5,700 MW. % MAE goes from about 2% to 7–16%, while error SD rises less (about
    3% → 4–8%). A persistent level shift of this size suggests a reporting or footprint change
    (forecast and demand covering different areas or definitions) rather than lost skill, but **the
    cause is unverified**. A separate `SWPW` (SPP RTO West) BA appears in April 2026. Treat SWPP from
    May 2025 as a structural break.
  * **CISO**: increasingly negative bias since 2022 (forecast below reported demand, about −2.4 GW by
    2026), and % MAE rises 2% → 8%. The instructions require storage charging to be excluded from D
    (or reported as DS). With fast growth in battery charging, CAISO's business-as-usual forecast
    may no longer match the EIA demand definition. Compare with CAISO OASIS day-ahead forecasts
    before reading this as lost skill.
  * The instructions say BAs may report a forecast "generated in the normal course of business" even
    when it is not directly comparable to EIA's demand definition, so level biases per BA are
    expected. `sd_error` / `pct_sd_error` remove a constant monthly bias and are a useful robustness
    metric.
* Gross data errors: in some early months forecasts are about 2× demand (e.g. AEC 2015-07: every
  hour >50% off). `n_extreme` flags them. These are kept in the averages; screen downstream.
* UTC months split local days at month edges. Daylight-saving shifts move local hours.
* The 2018-07 file format added fuel-type columns. Demand fields are unchanged.
* Hours are serially dependent: about 8,760 hourly realizations a year per BA, but the effective
  number of independent errors is far smaller (daily weather shocks).
* License: US federal government data (public domain). Attribution: U.S. Energy Information
  Administration, Form EIA-930 Hourly Electric Grid Monitor.
