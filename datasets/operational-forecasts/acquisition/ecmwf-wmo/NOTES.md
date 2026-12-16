# ECMWF monthly 500 hPa anomaly correlation (WMO Lead Centre for Deterministic NWP Verification)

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

## Also available from the same API, not collected

UKMO, NCEP, DWD, JMA, CMC, KMA, BOM, CMA, NCMRWF and RUMS traces (independent forecasters on the same target), other fields, domains and scores.
