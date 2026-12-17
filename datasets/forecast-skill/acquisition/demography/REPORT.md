# forecast-skill / group `demography`: re-sourcing report

## Slugs owned (51 = every `domain: actuarial` series in DATA)

| family | slugs | n |
|---|---|---|
| UN WPP life expectancy | act-wpp-e0-{5,10,20}y, -naive-, -skill-, -chgskill-, -rank-, -rel- ({5,10,20}y) | 18 |
| UN WPP infant mortality | act-wpp-imr-{5,10}y, -naive-, -skill-, -rank-, -rel- ({5,10}y) | 10 |
| ONS qx projections | act-onsuk-qx-{5,10}y, -naive-, -skill-, -rank-, -rel- ({5,10}y) | 10 |
| Eurostat EUROPOP qx | act-europop-qx-5y, -naive-, -skill-, -rank-, -rel-5y | 5 |
| ONS population comparison | act-population-onsuk-{10,20}y | 2 |
| ONS life-expectancy comparison | act-le-onsuk-{male,female}-{10,20}y | 4 |
| SSA Trustees | act-ssa-cost-4y, act-ssa-benefits-4y | 2 |

## Summary

- **49 rebuilt**, all identical to the vendored values: max abs diff 0, same t set, and the same
  label/url on every point. The series metadata also matches the vendored DATA exactly.
- **2 failed**: act-ssa-cost-4y and act-ssa-benefits-4y (see below).
- No newer realised data exists yet for any rebuilt family. The next realisable rows are the
  WPP 2019 revision at 5 years (needs the WPP 2024 estimate for 2024, which is a projection in
  WPP 2024), the ONS 2020-based interim at 5 years (target 2025), and the ONS comparison
  workbooks (estimates run to 2022).

Files:
- `acquisition/demography/fetch.py`: the network step (stdlib).
- `derive/demography.py`: offline. It uses stdlib plus **xlrd** (legacy .xls: WPP 1992-96
  zips and the ONS 2008-2018 qx workbooks) and **openpyxl** (ONS .xlsx). Both are needed
  because the publishers only issue these files as Excel.
- `acquisition/demography/series_text.json`: the series metadata text (title, subtitle,
  caveats, preTrend, bend, ...), copied verbatim from the vendored DATA with `points` removed.
  derive reads it to fill the non-point keys. Every `y` is computed from the upstream files.
  Note that preTrend/bend contain prose that quotes numbers. That text is copied, not recomputed.

## Per family

### UN WPP: act-wpp-e0-*, act-wpp-imr-* (rebuilt, exact)
- Upstream: `https://population.un.org/wpp/assets/Excel%20Files/5_Archive/WPP{1992,1994,1996}-Excel-files.zip`,
  `WPP{1998..2017}-CSV-data.zip`, and the outturn file
  `.../1_Indicator%20(Standard)/CSV_FILES/WPP2024_Demographic_Indicators_Medium.csv.gz`.
  Licence: CC BY 3.0 IGO.
- Archived form (repo-size policy, all reductions documented in sources.json with original url/sha256/bytes):
  every revision zip is reduced to the single member used (`WPP{1992,1994,1996}_LIFE_EXPECTANCY_0.xls`,
  `WPP{1998..2017}_Period_Indicators_Medium.csv`), extracted byte-exact and gzipped (mtime 0); the
  inner member's sha256 is recorded. WPP2024 is reduced to Country/Area rows, Time <= 2023, columns
  LocID, Location, Time, LEx, IMR (field text unchanged), gzipped.
- Method reconstructed from the CSV notes and caveats, and matched exactly:
  - Period values sit at their midpoints (start+2.5) and are interpolated linearly to
    calendar year T as `va*(1-w)+vb*w`. This exact float form matters for ties in the
    1-decimal 1992-96 data when computing Spearman. IMR is interpolated in logs.
  - Outturn is the WPP 2024 Country/Area value for year T (T ≤ 2023).
  - Naive rule: jump-off J is the last period ending at or before the revision year,
    slope = (v_J − v_{J−10})/10, extrapolated from J+2.5.
  - rel = median |e − mean e|.
  - rank = 1 − Spearman (average ranks) of projected change (proj_T − v_J) against realised
    change (out_T − base outturn).
  - Base outturn = the WPP 2024 mean over the same mid-year-to-mid-year period, using
    trapezoid weights 0.5,1,1,1,1,0.5 on calendar years J..J+5, in logs for IMR. This was the
    only judgment call; the alternatives (simple means, single years) did not match.
  - chgskill = median |change error official| / median |change error naive|.
  - IMR percentages are 100·(exp(median|log err|)−1).

### ONS qx: act-onsuk-qx-* (rebuilt, exact)
- Upstream: the ONS "Mortality rates (qx), principal projection, UK" dataset (2012, 2014,
  2016, 2018 and 2024-based workbooks) plus the ad hoc 2008 and 2010-based calendar-year
  workbooks (ukcalyr08.xls, ukcalyr10.xls). Licence: OGL v3. Archived as served, except the two
  files over 2 MB (ukcalyr08.xls, ukcalyr10.xls), which are stored whole but gzipped.
- Method: 101 ages × 2 sexes. Errors are in logs and reported as 100·(exp(median|.|)−1).
  The naive rule is an OLS fit of log qx over base−10..base, taken from the vintage's own
  workbook. Outturn and realised base come from ukppp24qx.xlsx (targets ≤ 2024).

### EUROPOP: act-europop-qx-* (rebuilt, exact)
- Upstream:
  - EUROPOP2019 from Eurostat SDMX `proj_19naasmr` (whole table 5.1 MB gz; archived reduced to the
    header plus BSL lines, byte-exact, re-gzipped: 2.3 MB).
  - EUROPOP2015/2018 `proj_15naasmr` / `proj_18naasmr`: Eurostat answers
    `ERR_NOT_FOUND_4 ... not available for dissemination`, so they come from the DBnomics API
    mirror (indexed 2022-04-14), BSL only. The 6 + 7 JSON API pages (~30 MB) are flattened to one
    sorted CSV row per observation (geo, sex, age, projection, period, value) and gzipped
    (1.7 MB, 2.2 MB); each page's url/sha256/bytes is recorded. **This is a redistribution, not the original
    publisher.** It is the only remaining source and is cited as a mirror, as in the original
    series.
  - Outturn: Eurostat `demo_mlifetable`, server-side filtered to PROBDEATH, F+M,
    2000 onward (1.1 MB). The unfiltered table is 22.8 MB; the filtered query is the reduction.
  - Licence: Eurostat reuse policy (CC BY 4.0).
- Method:
  - Ages 1-84. The outturn is moved onto the period-cohort age basis as
    sqrt(q_{x−1}·q_x).
  - Groups with any zero or missing value needed are dropped.
  - The naive rule is an OLS fit over B−11..B−1.
  - The realised-change base is the adjusted outturn in base year B.
  - n = 4196, 4372, 4363, as vendored. The life table is newer (updated 2026-12-10) but the
    values are unchanged.

### ONS comparisons: act-population-onsuk-*, act-le-onsuk-* (rebuilt, exact)
- Upstream: populationprojectionsandestimatesuk.xlsx and
  lifeexpectancyprojectionsandestimatesuk.xlsx ("current" editions, published 28 Jan 2025,
  updated 2 Mar 2026). Licence: OGL v3.
- Method: |projection − estimate|, as % of the estimate for population and in years for
  life expectancy, rounded to 2 dp. Principal projections only (the
  "2020-based migration variant" is skipped). UK sheets.

### SSA Trustees: act-ssa-cost-4y, act-ssa-benefits-4y (FAILED)
- Upstream: Table III.A4 pages `https://www.ssa.gov/OACT/TR/TR03..TR08/III_cyoper.html`,
  `/TR/2009-2010/III_cyoper.html` and `/TR/2011-2026/III_A_cyoper.html`. These are US
  government works in the public domain.
- Error: every request to www.ssa.gov, robots.txt included, returns **HTTP 403 "Access
  Denied"** from the site's Akamai edge (errors.edgesuite.net reference). This is not the
  agent proxy, and it happens with both curl and urllib.
- Nothing was archived and nothing was filled from the vendored copy. Using a web-archive
  mirror was not attempted (blocked by session policy). fetch.py retries these pages and logs
  the outcome.
- To finish: fetch from a network that ssa.gov accepts, archive the 24 HTML pages, then
  parse Table III.A4. Take the 4-year-old report's "Total cost"/"Total expenditures" (2011+)
  or "(Net) benefit payments" (2003-2010) % difference and use its absolute value. 2009
  appears only as a footnote ("between −0.05 and 0.05") and is recorded as 0.0.

## Notes for the coordinator
- sources/upstream/demography is **18 MB** (27 files): wpp 4.5 MB, dbnomics 3.8 MB, eurostat 3.4 MB,
  ons 5.8 MB. Every file is either as served (<= 2 MB) or a documented byte-exact gzip / row-column
  reduction with the original sha256.
- Reproducibility: fetch.py was run twice (second time with `--out` to a scratch dir); all 27
  archived files were byte-identical across runs (deterministic gzip, mtime 0; sorted rows).
- `python3 derive/demography.py` prints the comparison against the vendored DATA (~5 s): max diff 0 on
  all 49 rebuilt series.
