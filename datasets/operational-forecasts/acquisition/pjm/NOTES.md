# PJM historical load-forecast vintages — NOT ACQUIRED (free API key required)

* Feed: PJM Data Miner 2 `load_frcstd_hist` ("Historical Load Forecasts"), which keeps every
  forecast vintage (`evaluated_at`) for each forecast hour and forecast area, reportedly from 2011.
  Outcomes: `hrl_load_metered` (metered hourly load by zone).
* Attempted 2026-12-14: `https://api.pjm.com/api/v1/load_frcstd_hist?rowCount=1` → **HTTP 401**
  (subscription key required). `https://dataminer2.pjm.com/` (web UI) loads; manual CSV export
  through the UI is possible for non-members but limited per query.
* The Data Miner web app ships a subscription key in its public `config/settings.json`; we did
  not use it, because PJM's documented route for programmatic access is a registered key.
* To obtain: register a free pjm.com account at https://apiportal.pjm.com/, subscribe to Data
  Miner 2, then run `PJM_API_KEY=... python3 download.py --start 2011-01-01 --end 2026-12-01 --dest raw/`.
  Non-member rate limit is ~6 requests/minute; ~16 years × 2 feeds × monthly chunks with
  paging is a few hours.
* Scoring plan once acquired: for each target hour pick the latest vintage evaluated at or before
  10:00 EPT on the previous day (day-ahead, ~14–38 h lead) and score against `hrl_load_metered`
  RTO total; keep the vintage timestamp so lead-time is fixed. Compare overlapping hours with the
  EIA-930 `PJM` DF series (EIA-930 DF is the BA's day-ahead forecast as submitted to EIA).
* The EIA-930 files (../eia930) already provide PJM day-ahead forecasts from July 2015.
