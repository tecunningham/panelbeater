# Operational forecasting source tracker

Updated 2026-12-14. Candidates came from the supplied shortlist before inspecting trends. Keep entries even if errors rise or stay flat.

**Acquisition status (2026-12-14):** see [acquisition/MANIFEST.md](acquisition/MANIFEST.md), which lists all 54 candidates, including failures. Each source folder under `acquisition/` has a downloader, clean CSVs, error summaries and `NOTES.md`.
On the dashboard: EIA-930 (seven grids, 2015–2026), GB wind (2016–2026) and NOAA flares (1996–2026).
Acquired but not yet on the dashboard: all 58 EIA-930 balancing authorities, CDC FluSight, EIA STEO, USDA WASDE, CNRFC river forecasts, AirNow, ENTSO-E/OPSD load (2015–2020), economic surprises (two consensus sources, with a break at 2007) and EPS surprise aggregates.
Blocked: PJM vintages (free API key), I/B/E/S, FactSet and Estimize (licence), Bloomberg and Econoday (subscription), ENTSO-E API (free token), WPC (GIF charts only).

The table below is the original shortlist and is kept for history.

## Priority retrievals

| Source | Access and coverage | Next retrieval and checks |
| --- | --- | --- |
| [US electricity demand](https://www.eia.gov/electricity/gridmonitor/) | Direct www.eia.gov bulk request blocked by cloud proxy (403). GitHub extracts cover ISNE from July 2015 through early December 2026 and six additional major grids for 2024–25. | Fetch both EIA930_BALANCE half-year CSVs per year from 2015 onward. Compare overlapping UTC hours, forecast vintages and revisions before extending the balanced panel. Check [PJM](https://dataminer2.pjm.com/) vintages separately. |
| [UK wind](https://ukenergydata.co.uk/) | Proxy denied ukenergydata.co.uk (403). The suggested el-windfor/skill.json path is unverified. A [GitHub Elexon extract](https://github.com/SwatiThorat21/wind-forecast-intelligence/tree/3fd1c50f1dc6cf69d9d92952a6b5d16e879d6249/backend/data/raw) has only a month of actuals. | Locate monthly MAE, bias, SD and counts by lead since March 2016. Get historical installed capacity, curtailment flags and matched WINDFor and FUELHH records from [Elexon](https://bmrs.elexon.co.uk/) for a persistence baseline. |
| [I/B/E/S](https://www.lseg.com/en/data-analytics) | Licensed data needed. No point-in-time extract supplied. | Request authorized consensus revenue and EPS snapshots 30, 60 and 90 days before announcements, original reported values, currency, identifiers and split adjustments. Confirm redistribution terms. |
| [Bloomberg](https://www.bloomberg.com/professional/) or [Econoday](https://www.econoday.com/) | Historical consensus access and reuse rights unconfirmed. The paper mentioned in the shortlist is not a data export. | Obtain timestamped pre-release medians and first prints by indicator since 1996. Retain release calendars, units and prior vintages for a fixed benchmark. |
| [NOAA SWPC](https://www.swpc.noaa.gov/) | Zenodo search blocked by proxy (403). [Replication CSV](https://github.com/ML-Space-Weather/solar_flare_verification) available through 2024. | Fetch 2025 onward daily probability bulletins and verified flare classes, check issue-day conventions against overlapping records. Consider 48 and 72 hours separately. |

## Other leads awaiting verification

| Source | Needed before scoring |
| --- | --- |
| [ENTSO-E](https://transparency.entsoe.eu/) | Day-ahead and actual load by stable bidding zone, timezone and API access |
| [CNRFC](https://www.cnrfc.noaa.gov/), CAMELSH and [National Water Model](https://water.noaa.gov/) | Archived issued river forecasts at fixed leads, station observations and stable identifiers |
| [USDA WASDE](https://www.usda.gov/oce/commodity/wasde) | Vintage production forecasts matched by crop, season and months to harvest |
| [OceanPredict](https://oceanpredict.org/) | Operational vintages, collocated observations and model changes |
| [Betfair](https://historicdata.betfair.com/) | Licensed pre-race odds snapshots, results and market margin |
| [CDC FluSight](https://github.com/cdcepi/FluSight-forecast-hub) | Weekly ensemble versions, admissions vintages and scoring targets across seasons |
| [NOAA WPC](https://www.wpc.ncep.noaa.gov/) | Precipitation verification including recent years and fixed thresholds |
| [AirNow](https://www.airnow.gov/) | Historical city forecasts, publication times and monitoring station continuity |
| [EIA STEO](https://www.eia.gov/outlooks/steo/) | Monthly oil and gas forecast vintages paired with first releases |
| [Polymarket](https://polymarket.com/) | Timestamped probabilities and resolutions, fixed horizons and question composition controls |

For each new source, record the retrieval date, immutable URL where possible, access terms, hash, matched coverage and known gaps. Keep restricted records outside this public repository. Extend the offline build and rerun validation and the dataset audit.

### Overlap check

For 2024–25, 17,533 of 17,544 ISO New England UTC timestamps in the compact archive have identical demand and forecast pairs in the longer extract. Neither adjacent hour matches any pair. Use the longer extract consistently for ISNE, including in the seven-grid panel. The remaining 11 differences have no verified cause.
