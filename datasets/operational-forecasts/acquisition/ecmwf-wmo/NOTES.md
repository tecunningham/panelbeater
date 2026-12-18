# Monthly 500 hPa anomaly correlation, ECMWF and ten other centres (WMO Lead Centre for Deterministic NWP Verification)

Retrieved 2026-12-16.

- **Forecaster:** ECMWF operational deterministic (high-resolution) forecast, 00 and 12 UTC runs.
- **Score:** anomaly correlation of 500 hPa geopotential height, northern extra-tropics, verified against the centre's own analysis. Monthly means, no running mean.
- **Leads:** 72, 120, 168 and 240 hours.
- **Coverage:** 2011-08 to 2026-11, 184 months at every lead, no gaps, both runs present in every month.
- **Upstream:** the Lead Centre's plot API, `https://wmolcdnv.ecmwf.int/api/plot-data/?field=z500&score=ccaf&domain=n.hem&reference=an&plotType=timeseries&steps=<hours>&runningMean=1`. The human-readable page is the same address with `/plot` in place of `/api/plot-data/`. The response is Plotly JSON with one trace per centre and run.

## What is in `data/ecmwf_z500_acc_monthly_summary.csv`

One row per month and lead. `acc_pct` is the mean of the "ECMWF 00" and "ECMWF 12" traces, rounded to 0.001. `one_minus_acc` is `(100 - acc_pct) / 100`, the error measure used on the dashboard.

## How it was retrieved, and what is not archived

The host is not reachable from the build environment, so the values were read from the API in a browser on 2026-12-16 and written out as integers (ACC x 1000) with a sum and a position-weighted sum per lead, both of which were re-checked after writing the CSV. **The raw JSON responses are not archived here**, so `sources.json` records the URLs but no hashes of upstream originals. Re-fetch the four URLs to replace this with a hashed archive.

Cross-check: calendar-year means of the 240 h column agree with the annual series in `../../../forecast-skill` (wx-ecmwf-acc-d10) to within 0.013 in every year from 2012 to 2025.

## Other centres (`data/wmo_centres_z500_acc_d5_monthly_summary.csv`)

Same API response as the ECMWF 120 h series (one trace per centre and run), read the same way on 2026-12-16 with the same per-series checksums. One row per centre and month at 120 h. `runs` says which runs were averaged.

| Centre | Coverage | Runs | Remarks |
| --- | --- | --- | --- |
| UKMO | 2012-05 to 2026-11 | 00+12 | November 2026 was not yet posted on 2026-12-16; added 2026-12-18 from the same API (00 UTC 91.813, 12 UTC 91.778) |
| NCEP | 2016-01 to 2026-11 | 00+12 | |
| DWD | 2015-02 to 2026-11 | 00+12 | |
| JMA | 2012-01 to 2026-11 | 12 | 00 UTC exists for 91 of 179 months, so only 12 UTC is used |
| CMC | 2012-03 to 2026-11 | 00+12 | 1 month missing |
| KMA | 2013-08 to 2026-11 | 00+12 | 1 month missing |
| BOM | 2013-01 to 2026-11 | 00+12 | 2 months missing |
| CMA | 2018-07 to 2026-11 | 00+12 | values in steps of 0.05 |
| NCMRWF | 2019-07 to 2026-07 | 00 | 6 months missing; values from 2021 reappear almost unchanged in 2024-25; 2026-04 and 2026-05 read 68.1 and 76.2. Flagged as a break on the dashboard |
| RUMS | 2012-01 to 2026-11 | 00+12 | 1 month missing; values in steps of 0.5 |

A month is kept only when every listed run has a value.

## Also available from the same API, not collected

Other leads for these centres, and other fields, domains and scores.
