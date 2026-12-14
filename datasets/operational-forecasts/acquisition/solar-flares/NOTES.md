# SWPC solar-flare probability forecasts: 2025–2026 extension

Retrieved 2026-12-14. Extends `sources/event_probabilities_with_classes_final.csv`
(1996-07-31 to 2024-12-31, from github.com/ML-Space-Weather/solar_flare_verification,
commit dabab960; Camporeale & Berger, "Verification of the NOAA Space Weather
Prediction Center solar flare forecast (1998–2024)", arXiv:2508.01114, Space Weather;
data and code: Zenodo 10.5281/zenodo.16620803, CC-BY-4.0) to **2026-12-13** (issue dates).

## Layout
- `scripts/` holds the code: `download.py` (fetches daily files from NCEI), `parse.py`, `validate.py`, `build_outputs.py`, and `run_all.sh` (runs the whole pipeline).
- `raw/` holds the downloads, kept apart from the scripts: tarballs of the daily RSGA and events files for 2023-01-01..2026-12-13, plus `download_log.json` (sha256 and HTTP status per file, including 404s).
- `data/` holds the outputs:
  - `parsed_ncei_2023-2026.csv`: our parse, in the replication schema plus diagnostic columns.
  - `daily_combined.csv`: replication rows up to 2024-12-31, then new-parse rows from 2025-01-01. Has `forecast_source` and `outcome_source` columns.
  - `solar_flare_forecasts_long.csv`: one row per issue date × horizon (24/48/72 h) × class (M/X). Columns: probability, outcome, `outcome_M_or_greater`, sources, the satellites in the event list, and a flag for preliminary event lists.
  - `monthly_scores.csv`: Brier score vs trailing-365-day climatology for every month 1997–2026, for classes M, X and M_or_greater (sensitivity) at horizons 24/48/72 h. Includes a `meets_90pct_coverage` flag.
  - `validation_report.txt`.

## Conventions (taken from `preprocess_data.ipynb`, and reproduced exactly)
- **Forecast product.** The SWPC/USAF daily *Report of Solar-Geophysical Activity* (RSGA), file
  `YYYYMMDDRSGA.txt`, section `III. Event probabilities`, lines `Class M aa/bb/cc` and `Class X aa/bb/cc` (percent).
  The paper says "annual text files". In fact these are the annual warehouse tarballs `YYYY_RSGA.tar.gz`, which contain the daily files.
- **Date** is the date in the filename. The RSGA is issued at **22:00 UTC on Date**. Its analysis covers Date−1 21:00Z to Date 21:00Z.
  Days 1/2/3 are the UTC calendar days **Date+1, Date+2, Date+3**. The RSGA text spells these out, e.g. "Event probabilities 11 Oct-13 Oct" in the file for 10 Oct.
- **Outcome on a day.** `M_true(D)` is 1 if SWPC's edited event list `YYYYMMDDevents.txt` for UTC day D has any line containing `XRA` whose remaining text contains "M". `X_true` works the same way with "X".
  The value is 0 when the file says `NO EVENT REPORTS.` or has no such line, and missing when the file is missing. Events are assigned to a day by their **Begin** time.
  **M means M-class only (M1.0–M9.9)**: on a day with only an X flare, `M_true` is 0. The replication data has 53 such days.
  We add `outcome_M_or_greater` (M or X) as a sensitivity check, because SWPC's wording ("M-class flare") is ambiguous and the paper does not settle it.
- **ASR override (replication only).** For 2002–2024, on any day with at least one event in the ASR catalogue (Berretti et al. 2025, ApJS 278, 9), the replication replaced the SWPC flag with ASR's peak-flux class (`abs_class_simple`), grouped by **peak** date.
  ASR stops at 2024-12-31. GitHub tags v1, v1.0.0 and v1.1 exist; the release assets page returned 403 through the proxy, and the paper's data file ends in 2024.
  **So from 2025 on, outcomes come from the SWPC event lists only.** This is the replication's own fallback rule.
- **Scoring alignment (build.py).** `build.py solar()` scores the 24 h probability for Date against the outcome on Date+1, using real calendar offsets. **This is correct**: issue at 22:00Z on D, target is UTC day D+1, and the windows do not overlap.
  In `monthly_scores.csv`, 48 h is scored against day D+2 only and 72 h against D+3 only, because each RSGA number is a probability for that single day, not a cumulative one. This matches the paper's notebook (`shift(-h/24)`).
  Caveat: the notebook shifts by **rows**, not dates, so near the 43 missing days it compares against the wrong day. build.py and our code shift by date.
- **Climatology baseline (as in build.py).** Mean outcome over issue date −1 to −365 days. At least 350 days are required. A month is kept only if n ≥ 90% of its days, and months are grouped by **target** month.
  `build_outputs.py` reproduces build.py's 24 h M/X monthly n, Brier and baseline **exactly on all 652 months** in `data.csv`.

## Validation (data/validation_report.txt)
- **NCEI raw 2023–2024, re-parsed and compared with the replication CSV.** Probabilities: all six values match on **730/730 days (100%)** with zero shift. A shift of ±1 day matches only 31%, which rules out an off-by-one.
  One day, 2024-06-01, is missing from NCEI and so is not compared. Its RSGA does exist in the Zenodo zip.
  Outcomes from SWPC event lists alone: **X 731/731 (100%)** and **M 726/731 (99.3%)** match. Applying the ASR override fixes all 5 M mismatches, so the match becomes 100%.
  Four of the mismatches are days where ASR has an M flare but SWPC's maximum was C6.9–C9.0. On 2024-02-21 the SWPC list has an M flare but ASR, which groups by peak date, does not.
  Shifting outcomes by ±1 day matches only 69%.
- **Zenodo raw 1996–2024 (the replication's own files).** Probabilities match on 10337/10338 days. The one exception is 2017-09-04, where the file says 71/71/71 and the CSV has 70; the notebook comment records this hand edit but gives the date as "2007". The SWPC rule plus the ASR override reproduces **100%** of M_true and X_true.
- **Look-ahead.** The probabilities come from the RSGA text as issued. The archive keeps the original file and we saw no revisions; RSGA files on NCEI and Zenodo are byte-identical for 2023–2024.
  Outcomes come from *edited* event lists. These are finalised about 3 days after the day, at about 03:57 UT on D+3.
  The NCEI copies of 2023-12-29/30, 2024-07-28/29, 2025-12-29 and 2026-12-12/13 are earlier snapshots (`events_preliminary=1`). For 20231230 the Zenodo copy has one extra C1.8 XRA line. For 20240729 the difference is a radio-sweep line, which does not affect the flags.
  The climatology uses only outcomes before the issue day, so it has no look-ahead.

## Outcome definition break (important for "improved recently" tests)
The replication's outcome series is **not homogeneous**. Using SWPC lists only vs the final (ASR) labels, the number of M days per year is:
2002 136 vs 191, 2003 79/100, 2004 65/92, 2011 63/81, 2012 75/93, 2013 62/90, 2014 109/146, 2015 68/94, 2016 11/18.
From 2017 on the two agree within 1%: 2023 168/170, 2024 250/251.
The likely cause, which we infer and have not verified, is this: the ASR labels before 2017 are built from reprocessed GOES-13/14/15 science data with SWPC's 0.7 scaling removed. That makes flares about 1.43× brighter than the operational classes forecasters were predicting. This fits the extra ASR M days being SWPC C7–C9.9 flares. That inflates 2002–2016 event rates and makes the forecasts look less skilful.
Before 2002, and from 2025, labels are SWPC operational only. **2017–2024 (ASR) and 2025–2026 (SWPC) are consistent with each other**, since both are GOES-R series and agree to within about 1% of days.
Comparisons that span 2002–2016 vs later periods mix two definitions.

## Satellites (Obs column of XRA events in the SWPC lists)
- GOES-16 was primary through 2025-04-06, with GOES-18 events appearing occasionally.
- GOES-19 took over 2025-04-07 to 2025-05-19.
- GOES-18 was primary from 2025-05-19/20 to the present, with occasional GOES-19 events.
- 2023–2024 were GOES-16 with occasional GOES-18.

All of these are GOES-R XRS, so the flux scale is the same throughout. Small detection differences around the switch dates are still possible.
These dates come from the event lists, not from an official SWPC notice. The long CSV records the satellites per target day.

## Gaps (2025-01-01 .. 2026-12-13)
- RSGA missing on NCEI (HTTP 404): 2025-11-13, 2025-12-30, 2025-12-31, 2026-04-25.
- Events missing: 2025-12-30 and 2025-12-31.
- Every month 2025-01..2026-11 meets the 90% coverage rule. 2026-12 is partial (13 days) and flagged.
- `ftp.swpc.noaa.gov` (the warehouse) timed out or reset on every try. Retry it to fill the gaps: `/pub/warehouse/2025/2025_RSGA.tar.gz` and `2025_events.tar.gz`.
- The replication CSV itself has 43 missing days, including 2019-01-09..21. 16 of them have no events file in Zenodo; the cause for the other 27 is unknown.

## Not done
The independent cross-check against NCEI GOES-R XRS flare summaries (`xrsf-l2-flsum_science`, reachable for goes16/18/19 up to 2026-12) was not done. Reading it needs a netCDF/HDF5 reader, which is not installed.
