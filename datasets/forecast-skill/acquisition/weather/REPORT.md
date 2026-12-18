# forecast-skill / weather group: re-sourcing report

## Slugs in scope (all 12 `domain == "weather"` series in DATA; no other series cite NHC or ECMWF)
NHC: wx-nhc-track-24h, wx-nhc-track-48h, wx-nhc-track-72h, wx-nhc-track-120h,
wx-nhc-intensity-24h, wx-nhc-intensity-48h, wx-nhc-intensity-72h, wx-nhc-intensity-120h
ECMWF: wx-ecmwf-acc-d3, wx-ecmwf-acc-d5, wx-ecmwf-acc-d7, wx-ecmwf-acc-d10

All the NHC series are Atlantic basin only. DATA has no East Pacific series. There are no climate-domain series in DATA.

## Files
- `acquisition/weather/fetch.py`: downloads the files, transcribes the NHC PDFs and writes `sources.json`. It needs network access and pdfplumber.
- `sources/upstream/weather/`: the archived files, `sources.json`, and two transcription CSVs.
- `derive/weather.py`: `derive(src)` returns slug -> DATA-style series object. It uses only the standard library. If pdfplumber is installed, it also checks the transcription CSVs against the PDFs. Run `python3 derive/weather.py` to print a comparison against the vendored values.

## Per slug

### wx-nhc-track-{24,48,72,120}h: status **transcribed** (exact match)
- Upstream: https://www.nhc.noaa.gov/verification/pdfs/1970-present_OFCL_ATL_annual_trk_errors_noTDs.pdf
  (linked from https://www.nhc.noaa.gov/verification/verify5.shtml).
- License: US Government work (NOAA/NWS), public domain.
- NHC publishes these annual tables only as PDFs. I checked the verification pages and found no machine-readable version. The PDF has a text layer, so the cells are extracted from that text (not OCR) into `nhc_atl_track_transcription.csv`. That file has every per-year Error/N cell at every lead, with its page number: 368 cells, 1970-2025.
- I checked the transcription two ways, with zero mismatches:
  (1) `derive` checks each cell against pdfplumber's `extract_text` row for that year and page;
  (2) I compared every year row against an independent `pdftotext -layout` extraction.
- Comparison vs vendored: 56/56/56/25 points. Every y is identical (max abs diff 0). No points added or removed. All other point fields (label, credit, url, fitted) are identical too.
- Judgment: I kept the vendored credit rule, so the 2025 season is `unknown`. 2025 is the first season with operational AI guidance, but the official forecast is still human-issued. This rule is coded as `NHC_AI_GUIDANCE_FROM = 2025`.

### wx-nhc-intensity-{24,48,72,120}h: status **transcribed** (exact match)
- Upstream: https://www.nhc.noaa.gov/verification/pdfs/1990-present_OFCL_ATL_annual_int_errors.pdf. Same license.
- The transcription is in `nhc_atl_intensity_transcription.csv`: 266 cells, 1990-2025. It was verified the same two ways, with zero mismatches.
- Comparison vs vendored: 36/36/36/25 points, all identical (max abs diff 0). The 120 h series starts in 2001, when 96/120 h forecasts began.
- No newer data: NHC has not yet published verification for the 2026 season. The tables end at 2025.

### wx-ecmwf-acc-d{3,5,7,10}: status **rebuilt** (exact match)
- Upstream: the WMO Lead Centre for Deterministic NWP Verification (hosted by ECMWF) has a JSON endpoint:
  `https://wmolcdnv.ecmwf.int/api/plot-data/?field=z500&score=ccaf&domain=n.hem&reference=an&plotType=timeseries&steps={72,120,168,240}&runningMean=1`.
  It returns Plotly JSON with monthly ACC (%) for each centre and each run. I archived it as-is (`ecmwf_wmolcdnv_z500_ccaf_nhem_an_T*.json`).
- License: ECMWF terms of use (https://www.ecmwf.int/en/terms-use); ECMWF web content is CC BY 4.0. robots.txt allows all.
- Computation, following the `note` column of the reference CSVs: for the `ECMWF 00` trace, take the unweighted mean of the 12 monthly ACC values in each calendar year. Then y = 1 - mean/100, rounded to 5 decimal places.
- Only complete calendar years are kept. 2011 starts in August, so it is dropped. 2026 so far covers January-November (11 months), so it is also dropped, as in the vendored data, because ACC is seasonal.
- Comparison vs vendored: 14 points for each lead (2012-2025), all identical (max abs diff 0).
- Note: the vendored point `url` is the human-facing `/plot?...` page. That URL is kept for the points; the archived file comes from the `/api/plot-data/` URL recorded in `sources.json`.

## Notes
- Descriptive metadata (title, subtitle, caveats, preTrend, etc.) is copied verbatim from the vendored DATA object into `SERIES_META` in `derive/weather.py`. This makes the file about 80 KB. None of the y values come from it.
- Calling `derive()` returns objects deep-equal to the vendored DATA series for all 12 slugs, metadata included.
