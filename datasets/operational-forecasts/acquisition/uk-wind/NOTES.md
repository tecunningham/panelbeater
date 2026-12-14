# UK wind generation forecasts: NESO WINDFOR vs metered outturn, March 2016 to November 2026

Retrieved 2026-12-14. Every number here comes from published operational forecasts and metered outturn. Nothing is modelled, hindcast or filled in.

## What is here

| Path | Content |
| --- | --- |
| `raw/ukenergydata/skill.json` (+ `skill.headers`) | Original ukenergydata.co.uk skill file, sha256 `1b60ecfd…681d69e`. Covers 2016-03 to 2026-12: monthly `n`, MAE, bias and SD of WINDFOR minus FUELHH WIND for 7 lead bands (0–6, 6–12, 12–24, 24–36, 36–48, 48–72, 72–168 h). |
| `raw/desnz/ET_6.1_SEP_26.xlsx` | DESNZ Energy Trends 6.1, September 2026 edition. Quarterly installed capacity for the UK and Northern Ireland, to 2026 Q2. |
| `data/windfor_runs_all.csv.gz` | Every WINDFOR value with lead > 0, from all 25,981 published runs (1,314,254 rows). Columns: issue time, target hour (UTC), lead (h), forecast (MW). This file holds the whole prospective archive. |
| `data/hourly_outturn.csv.gz` | Hourly series: FUELHH WIND (mean of two half hours; left empty unless both exist), AGWS/B1630 onshore+offshore, NESO wind BOA curtailment (MW, negative values) and the capacity used. |
| `data/forecast_pairs.csv.gz` | Pairs at fixed horizons (definitions below). Columns: issue time, target time (UTC), horizon hours, horizon definition, forecaster, target id, forecast MW, realized MW, units, persistence MW, persistence observation hour, wind BOA curtailment MW. |
| `data/monthly_errors.csv` | Rows by month × horizon. Columns: n, mean lead, MAE, MAE as % of capacity, bias, SD, RMSE, mean realized, persistence MAE (on the same rows), the ratio MAE/persistence, and MAE/bias against outturn + curtailment. Also capacity and its source, plus an alternative MAE % based on NESO's transmission capacity. |
| `data/capacity_monthly.csv`, `data/desnz_et61_quarterly_wind_capacity.csv` | Capacity series and how they were built. |
| `data/crosscheck_skill.csv` | Our lead-band metrics side by side with skill.json. |
| `scripts/download.py` | Elexon downloader: monthly chunks, 1 s pause between requests, retries. `python3 -I download.py OUTDIR --start 2016-03 --end 2026-12` |
| `scripts/fetch_other.py` | Fetches the NESO portal files (through the CKAN API), DESNZ ET 6.1 and skill.json. |
| `scripts/build.py` | Builds everything in `data/` from the raw inputs. Run with `python3 -I`. |
| `sources.json` | Every input: URL, retrieval time, sha256 and bytes. Includes the 390 raw Elexon monthly responses and the NESO CSVs. Those raw files are **not committed** because of size; they sit in scratch and can be regenerated with the scripts. |

## What forecast is being scored

- **Forecaster:** NESO (formerly National Grid ESO). It publishes the national wind generation forecast WINDFOR on Elexon BMRS. Scope: *"wind farms which are visible to the ESO and have operational metering"*, meaning transmission-connected, BM-metered wind. Embedded wind is excluded.
- **API:** Elexon Insights. `GET https://data.elexon.co.uk/bmrs/api/v1/datasets/WINDFOR/stream?publishDateTimeFrom=…&publishDateTimeTo=…`. Needs no key.
  - The history keeps **every vintage**, with the true `publishTime`. The first run is at 2016-03-01 03:30Z; there is nothing earlier (2010–Feb 2016 queries return `[]`).
  - Each run is hourly and runs about 48–60 h ahead.
- **Outturn:** FUELHH `fuelType=WIND`, the half-hourly transmission-metered wind. It is available from 2016-01-01 and has 100 missing hours in total.
  - It is metered **after** balancing actions, so curtailed wind is missing from it.
  - This matches how ukenergydata scores WINDFOR. Their note: "Outturn is metered after constraint actions; the bias tracks NE-CON thermal volume, so it appears to include curtailed wind (our reading, not stated by Elexon)".
- **ukenergydata methodology** (site JS catalogue entry `EL-WINDFOR`, quoted):
  - "Lead = hour start minus publish time; past hours in a run are not forecasts and are dropped".
  - "skill.json: error by lead band per month (forecast minus outturn): n, MAE, bias, sd".
  - Outturn is "FUELHH WIND, mean of the two half hours".
  - The general methodology page adds nothing specific to WINDFOR.
- **Cross-check against skill.json:** we rebuilt their band metrics from the Elexon raw data.
  - 774 month×band cells match. The median |ΔMAE| is 0.4 MW and the largest is 9.6 MW.
  - `n` agrees exactly in 85% of cells; the small differences come from missing-hour handling.
  - So skill.json is a faithful summary of the same Elexon data, not an independent source.

## Horizon definitions in `forecast_pairs` / `monthly_errors`

- `latest_lead_ge_{1,6,12,24,48}h`: for each target hour, the latest run published at least H hours before it. The actual lead is recorded and is always H or more.
- `day_ahead_noon_gate_london` (**recommended headline**): for each hour of London day D+1, the latest run published before 12:00 London time on day D. The lead is about 12–36 h, with a mean of 24.0–24.9 h every year. This definition depends little on the run schedule.
- `band_a-bh`: all prospective forecasts whose lead falls in the band. This mirrors skill.json. Under this definition a month with more runs contributes more rows.
- `neso_da_incentive_forecast`: a second NESO product from the NESO portal, the "Historic Day Ahead Wind Forecasts" (half hours averaged to hours).
  - It has one vintage per target, from 2018-04.
  - 7,613 hourly rows have a `Forecast_Timestamp` at or after the target (concentrated in 2023, 2025 and 2026, and the first days of April 2018). They were **dropped**, so the timestamps in this file are not fully trustworthy.
- **Persistence baseline:** mean FUELHH outturn over the last whole clock hour ending at or before the issue hour, i.e. the hour [floor(issue) − 1 h, floor(issue)).
  - FUELHH is published at the end of each half hour and runs are issued at :30, so this value was observable when the forecast was issued.
  - It uses the final, not real-time, FUELHH values.
  - The ratio is computed only on rows where persistence exists.

## Day-ahead headline (noon gate; MW; capacity = DESNZ GB wind minus NESO embedded wind)

| Year | n | MAE | MAE % cap | Bias | Persistence MAE | MAE/persistence | MAE vs outturn+curtailment | Bias vs outturn+curtailment | MAE adj % cap |
|---|---|---|---|---|---|---|---|---|---|
| 2016 (Mar–) | 7236 | 630 | 6.5 | +522 | 1239 | 0.51 | – | – | – |
| 2017 | 8656 | 677 | 5.8 | +511 | 1825 | 0.37 | – | – | – |
| 2018 | 8672 | 654 | 4.8 | +287 | 2169 | 0.30 | 625 (Apr–) | +14 | 4.6 |
| 2019 | 8667 | 730 | 4.7 | +191 | 2457 | 0.30 | 715 | −27 | 4.7 |
| 2020 | 8316 | 965 | 5.9 | +483 | 2647 | 0.36 | 775 | +86 | 4.7 |
| 2021 | 8506 | 792 | 4.6 | +177 | 2474 | 0.32 | 736 | −56 | 4.3 |
| 2022 | 8744 | 1028 | 5.3 | +356 | 3008 | 0.34 | 851 | −83 | 4.4 |
| 2023 | 8758 | 1322 | 6.0 | +684 | 3190 | 0.41 | 1043 | +193 | 4.7 |
| 2024 | 8784 | 1542 | 6.7 | +1165 | 3306 | 0.47 | 1012 | +216 | 4.4 |
| 2025 | 8760 | 1618 | 6.5 | +1243 | 3321 | 0.49 | 1062 | +76 | 4.3 |
| 2026 (–Nov) | 8016 | 1700 | 6.7 | +1459 | 3783 | 0.45 | 938 | +5 | 3.7 |

**How to read it:** measured against metered outturn, error as a share of capacity *rises* after 2021. That rise is dominated by **curtailment**: NESO wind BOA volumes grew from about 0.2 GW to 1.4 GW on average.

WINDFOR is evidently a forecast of *unconstrained* output. Against outturn + BOA curtailment, the bias is close to zero, and MAE % capacity is flat at about 4.3–4.7% from 2018 to 2025, falling to 3.7% in 2026 (Jan–Nov). Which target you choose matters more than anything else in this dataset.

## Methodology changes, gaps and caveats

1. **Run schedule.** 4 runs a day until late September 2019; 8 a day from about 2019-09-30, at times fixed in London local time. Under `latest_lead_ge_H` and band metrics, extra runs shorten the effective lead mechanically. Use the noon gate, or check `mean_lead_h`.
2. **Run content change, about 2024-10-17.** Runs now start with past hours and include 0.5–3 h leads. Before that, the first lead was usually 3.5–10 h. Short-lead series (`latest_lead_ge_1h`, band 0–6 h) are therefore not comparable across this break. Leads of 12 h and more are covered consistently.
3. **WINDFOR model changes.** No documented NESO model-change log was found through Elexon or the NESO portal. The 2023+ Elexon BMRS migration (old BMRS shut down in 2024) gave historical data through the Insights API; we saw no discontinuity at the migration. Not verified: whether the history was reloaded with original publish times. The publish times look consistent (on :30, on the schedule), and the 41 missing days are plausible outages.
4. **Missing WINDFOR days (no run published), 41 in total:** 2016-06-17, 2017-04-19, 04-23, 06-01, 06-02, 2018-10-02, 11-09, 11-10, 2019-01-14, 08-09, 08-10, 2020-07-07, 07-20, much of November 2020 (01–03, 08, 09, 11, 12, 14, 16–19, 21, 24, 26, 28–30), and 2021-02-16 to 02-27 (8 days), 03-10, 03-11. A missing day lengthens the lead for `latest_lead_ge_H` targets nearby. Under the noon gate, a target is dropped if no run falls in the 12 h before the gate.
5. **Curtailment.**
   - Source: NESO "Wind BOA Volumes", the BOAs on wind BMUs that NESO uses for its wind-forecast incentive. Unit: MW (field metadata), negative values. Coverage: April 2018 onward (financial-year files to 2026/27).
   - **Before April 2018 there is no curtailment series.** The +500 MW bias in 2016–17 therefore cannot be split into curtailment versus forecast error.
   - Possible next step: rebuild it from Elexon BOALF/BOAV for wind BMUs, which needs a BMU→fuel mapping.
   - NESO's "Constraint Breakdown" (2017-18 onward, costs and volumes by constraint type, not wind-specific) was found but not downloaded.
6. **Capacity.** No single official historical series covers exactly the WINDFOR fleet.
   - Primary: DESNZ ET 6.1 GB wind (UK minus NI, onshore plus all offshore), interpolated linearly from quarter-ends to mid-month, minus NESO's `EMBEDDED_WIND_CAPACITY` estimate (monthly mean from Historic Demand Data).
   - DESNZ ends at 2026 Q2. Later months are interpolated or carried forward and flagged in `capacity_source`.
   - The NESO embedded estimate is flat at 6,527 MW for long stretches, so it is updated infrequently.
   - Alternative: NESO's own "operational transmission wind capacity" (DA forecast file, April 2018 onward), in `mae_pct_neso_tx_capacity`. It sits at about 15.6 GW from 2020 to mid-2023 while DESNZ grew 23→29 GW, so it looks stale. It has one glitch value (1,136 MW in 2022, removed by taking the monthly median).
   - The median ratio of NESO transmission capacity to (DESNZ − embedded) is 0.90. Use % capacity for trends with care, and consider % mean outturn (`mae_pct_mean_realized`) as well.
7. **Coverage mismatch.** FUELHH WIND covers BM-metered wind only. Non-BM transmission wind, or new farms before they register as BM units, could differ from WINDFOR's fleet. This may explain part of the pre-2018 positive bias. Not verified.
8. **AGWS/B1630** (onshore+offshore) is downloaded as an alternative outturn and included in `hourly_outturn.csv.gz`. It departs from FUELHH: 18% lower in 2023–24 and 15–22% higher in 2025–26. It is not used for scoring, and B1630 coverage changes need investigating before anyone uses it.
9. **Look-ahead checks.**
   - All pairs satisfy issue time < target hour; `build.py` asserts this.
   - Non-prospective values (lead ≤ 0, 110,487 values, mostly the past hours included in runs since late 2024) are dropped.
   - Persistence uses only outturn hours that ended by the issue time.
   - Outturn and BOA are final, revised values, which is fine for scoring.
   - The capacity normaliser uses statistics published after the fact. It is a denominator, not a predictor.
10. **Month boundary.** Months are assigned by target hour (UTC). November 2026 is the last complete month scored; December 2026 is partial and only in skill.json.

## Access notes

- `https://ukenergydata.co.uk/` returns 308 to `https://www.ukenergydata.co.uk/`. Data lives under `/data/series/<slug>/…`. Also available: `el-windfor/monthly.json`, `runs/YYYY-MM.json` and `periods/YYYY-MM.json`. `latest.json` returns 404.
- The earlier 403 errors came from the previous environment's proxy.
- The full Elexon OpenAPI spec was fetched from `https://data.elexon.co.uk/swagger/v1/swagger.json`.
- No source required an API key.
- Licences:
  - BMRS data licence (Elexon): attribution "Contains BMRS data © Elexon Limited copyright and database right 2026".
  - NESO Open Data Licence.
  - DESNZ: OGL v3.
  - ukenergydata: derived from BMRS. The site shows no separate licence for the file; it credits Elexon under the BMRS licence.
