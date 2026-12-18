# forecast-skill / GROUP `econ`: re-sourcing report

## Slugs (all 16 series with domain `macroeconomics` in DATA)

| slug | status |
|---|---|
| macro-spf-rgdp-1y | rebuilt |
| macro-spf-rgdp-q1 | rebuilt |
| macro-spf-unemployment-1y | rebuilt |
| macro-spf-cpi-1y | rebuilt |
| macro-imf-world-1y | rebuilt (y exact; 4 point URLs differ, see below) |
| macro-imf-world-spring-1y | rebuilt (y exact; 3 point URLs differ, see below) |
| macro-imf-g7-1y | rebuilt |
| macro-imf-country-1y | rebuilt |
| macro-imf-country-mean-1y | rebuilt |
| macro-imf-country-rank-1y | rebuilt |
| macro-imf-country-rel-1y | rebuilt |
| macro-imf-country-skill-1y | rebuilt |
| macro-imf-country-spring-1y | rebuilt |
| macro-imf-country-rank-spring-1y | rebuilt |
| macro-imf-country-rel-spring-1y | rebuilt |
| macro-imf-country-skill-spring-1y | rebuilt |

DATA has no `finance` series and no OBR, CBO, Fed SEP or ECB series.
Not included: the `act-europop-qx-*` series (5 of them). They cite Eurostat via DBnomics, but
they are mortality projections in the `actuarial` domain, so they belong to the
actuarial/demography group.

## Files
- Fetch: `acquisition/econ/fetch.py` (network). It writes `sources/upstream/econ/` and `sources.json` (74 files, about 12 MB, all raw bytes, no reductions needed).
- Derive: `derive/econ.py`. It runs offline and is deterministic. It uses the stdlib plus **xlrd**, which is needed because the Philadelphia Fed data files are BIFF4 `.xls` worksheets and there is no stdlib reader for them. `python3 derive/econ.py` prints the comparison table.
- Metadata text (titles, caveats, bend/preTrend prose, upstream lists) is copied verbatim from the vendored DATA into `SERIES_META`. All `y` values and point sets are computed from the archived upstream files.

## Upstream and license
- **SPF**: Philadelphia Fed, Forecast Error Statistics for the SPF,
  https://www.philadelphiafed.org/surveys-and-data/real-time-data-research/error-statistics .
  Data files `Data_SPF_Error_Statistics_{RGDP_3,UNEMP_1,CPI_1}_AIC.xls`, release 08/22/2025, plus the
  matching `*_AICt.txt` documentation. These are public data, free to use with attribution.
  The earlier pipeline only cited the `.txt` documentation file. The numbers come from the `Data_*.xls` file.
- **IMF WEO**: the original publisher is the IMF. imf.org refused every automated request on 2026-12-14 with an Akamai
  "Access Denied" (HTTP 403). This covered the WEO database landing page, `WEOOct2024all.ashx`, `WEOOct2010all.xls` and the
  2008 `external/pubs/ft/weo/.../WEOOct2008all.xls`. So **DBnomics** (api.db.nomics.world v22, a mirror of
  the official WEO vintage files) was used. That is all 34 vintages from April 2008 to April 2025, tables `WEO`
  (countries) and `WEOAGG` (aggregates), indicator NGDP_RPCH. License: IMF copyright and usage terms
  (free reuse with attribution), redistributed by DBnomics.

## Computation (reproduces the reference `note` column)
- SPF: for each target year, the mean over its 4 quarters of |Realiz1 (initial release) - SPFfor_StepH|. H=5 is four
  quarters ahead and H=1 is the current quarter. A year is kept only if all 4 quarters have both values, which is why 1975
  and 1995 drop out exactly as in the vendored data.
- IMF: the forecast is the October WEO of T-1 (or the April WEO for the spring variants). The actual is the April WEO of T+1. The panel is every
  country with a value for T in both vintages. The statistics are: median and mean |error|; 1 - Spearman (average ranks for ties);
  median |demeaned error| (rel); median |IMF err| / median |naive err| where naive is the mean growth over T-6..T-2 in the
  forecast vintage, restricted to countries that have all five years (skill); the G7 mean |error|; and |error| of the World aggregate.

## Comparison vs vendored
For every slug, the point count and years are identical, and the y values match exactly after rounding to 4 dp (max abs diff 0 for all 16).
No points were added or removed. No newer data can be added yet:
- The SPF error-statistics files have not been updated since 22 Aug 2025 (last realisation 2025:Q2), so 2024 is the last full target year.
- The 2025 IMF target year needs the April 2026 WEO as its actual. DBnomics ends at April 2025, and imf.org is blocked.

Judgment calls and diffs:
- Point `url` for the world series in the 2008-2010 vintages: in those DBnomics vintages the World series code is
  `1.NGDP_RPCH.annual_pcent_change`, not `001.NGDP_RPCH.pcent_change`. The vendored URLs use the latter, which does not
  exist for those vintages. derive uses the real code: 4 autumn points and 3 spring points differ. The values are identical.
- The copied `upstream` metadata of macro-spf-cpi-1y and macro-spf-unemployment-1y lists the RGDP `.txt` URL. This comes from the
  original text and was left verbatim. The real files used are the CPI_1 and UNEMP_1 files listed in sources.json.
- 2012 is absent from the autumn IMF series because DBnomics has no October 2011 vintage. This matches the vendored data.
