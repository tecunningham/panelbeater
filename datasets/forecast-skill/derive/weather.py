#!/usr/bin/env python3
"""Offline, deterministic derivation of the `weather` group of datasets/forecast-skill.

derive(src) -> {slug: series_object}, where series_object has the same structure as
an entry of DATA["series"] in sources/forecast_skill.html (descriptive metadata plus
`points`: [{credit, fitted, label, t, url, y}, ...]).

Numbers (y) come only from the archived upstream files in `src`
(= sources/upstream/weather/):
  * NHC Atlantic OFCL verification tables (PDF) -> transcription CSVs
    nhc_atl_track_transcription.csv / nhc_atl_intensity_transcription.csv
    (y = the published annual mean error at the given lead; n mi / kt).
    If pdfplumber is installed, the CSVs are re-checked cell-by-cell against the PDFs.
  * WMO LC-DNV (ECMWF) plot-data JSON, 500 hPa height ACC, N. Hem. extratropics,
    vs analysis: y = 1 - (unweighted mean of the 12 monthly "ECMWF 00" ACC values)/100,
    rounded to 5 dp, for every calendar year with all 12 months present.

Descriptive metadata (titles, caveats, notes, ...) in SERIES_META is copied verbatim
from the existing dataset's DATA object; it is text only, no values are used.

Stdlib only (pdfplumber optional, for the PDF cross-check).
"""
from __future__ import annotations

import copy
import csv
import json
import pathlib
import re
from collections import defaultdict

NHC_TRACK_URL = "https://www.nhc.noaa.gov/verification/pdfs/1970-present_OFCL_ATL_annual_trk_errors_noTDs.pdf"
NHC_INT_URL = "https://www.nhc.noaa.gov/verification/pdfs/1990-present_OFCL_ATL_annual_int_errors.pdf"
ECMWF_PLOT_URL = ("https://wmolcdnv.ecmwf.int/plot?field=z500&score=ccaf&domain=n.hem&reference=an"
                  "&plotType=timeseries&steps={steps}&runningMean=1")

NHC_SERIES = {
    # slug: (transcription csv, source pdf, pdf url, lead h)
    "wx-nhc-track-24h": ("nhc_atl_track_transcription.csv", "nhc_1970-present_OFCL_ATL_annual_trk_errors_noTDs.pdf", NHC_TRACK_URL, 24),
    "wx-nhc-track-48h": ("nhc_atl_track_transcription.csv", "nhc_1970-present_OFCL_ATL_annual_trk_errors_noTDs.pdf", NHC_TRACK_URL, 48),
    "wx-nhc-track-72h": ("nhc_atl_track_transcription.csv", "nhc_1970-present_OFCL_ATL_annual_trk_errors_noTDs.pdf", NHC_TRACK_URL, 72),
    "wx-nhc-track-120h": ("nhc_atl_track_transcription.csv", "nhc_1970-present_OFCL_ATL_annual_trk_errors_noTDs.pdf", NHC_TRACK_URL, 120),
    "wx-nhc-intensity-24h": ("nhc_atl_intensity_transcription.csv", "nhc_1990-present_OFCL_ATL_annual_int_errors.pdf", NHC_INT_URL, 24),
    "wx-nhc-intensity-48h": ("nhc_atl_intensity_transcription.csv", "nhc_1990-present_OFCL_ATL_annual_int_errors.pdf", NHC_INT_URL, 48),
    "wx-nhc-intensity-72h": ("nhc_atl_intensity_transcription.csv", "nhc_1990-present_OFCL_ATL_annual_int_errors.pdf", NHC_INT_URL, 72),
    "wx-nhc-intensity-120h": ("nhc_atl_intensity_transcription.csv", "nhc_1990-present_OFCL_ATL_annual_int_errors.pdf", NHC_INT_URL, 120),
}
ECMWF_SERIES = {
    "wx-ecmwf-acc-d3": 72,
    "wx-ecmwf-acc-d5": 120,
    "wx-ecmwf-acc-d7": 168,
    "wx-ecmwf-acc-d10": 240,
}
ECMWF_TRACE = "ECMWF 00"
# First Atlantic season in which NHC used AI-based guidance operationally (NHC 2025
# verification report); the official forecast is human-issued, so credit is ambiguous.
NHC_AI_GUIDANCE_FROM = 2025


def _num(s: str) -> float | int:
    f = float(s)
    return int(f) if f.is_integer() else f  # whole numbers print as integers, matching NHC usage


def _check_pdf_transcription(src: pathlib.Path, csv_name: str, pdf_name: str) -> None:
    """Cross-check that each transcribed cell appears on its PDF page, in a row for that year."""
    try:
        import pdfplumber  # type: ignore
    except ImportError:
        return
    with pdfplumber.open(src / pdf_name) as pdf:
        page_rows = {}
        for pno, page in enumerate(pdf.pages, start=1):
            for line in (page.extract_text() or "").splitlines():
                toks = line.split()
                if toks and re.fullmatch(r"(19|20)\d\d", toks[0]):
                    page_rows[(pno, int(toks[0]))] = toks[1:]
    with (src / csv_name).open(newline="") as f:
        for r in csv.DictReader(f):
            toks = page_rows.get((int(r["page"]), int(r["year"])))
            if toks is None:
                raise AssertionError(f"{pdf_name}: no row {r['year']} on page {r['page']}")
            pairs = list(zip(toks[0::2], toks[1::2]))
            if (r["error"], r["n"]) not in pairs:
                raise AssertionError(f"{pdf_name}: ({r['error']}, {r['n']}) not in {r['year']} row {toks}")


def _nhc_points(src: pathlib.Path, csv_name: str, url: str, lead: int) -> list[dict]:
    pts = []
    with (src / csv_name).open(newline="") as f:
        for r in csv.DictReader(f):
            if int(r["lead_h"]) != lead:
                continue
            year = int(r["year"])
            pts.append({
                "credit": "unknown" if year >= NHC_AI_GUIDANCE_FROM else "human",
                "fitted": True,
                "label": f"{year} Atlantic hurricane season",
                "t": year,
                "url": url,
                "y": _num(r["error"]),
            })
    return sorted(pts, key=lambda p: p["t"])


def _ecmwf_points(src: pathlib.Path, steps: int) -> list[dict]:
    doc = json.loads((src / f"ecmwf_wmolcdnv_z500_ccaf_nhem_an_T{steps}.json").read_text())
    trace = [t for t in doc["data"] if t.get("name") == ECMWF_TRACE]
    if len(trace) != 1:
        raise ValueError(f"T{steps}: expected one '{ECMWF_TRACE}' trace, found {len(trace)}")
    by_year: dict[int, dict[int, float]] = defaultdict(dict)
    for x, y in zip(trace[0]["x"], trace[0]["y"]):
        if y is None:
            continue
        by_year[int(x[:4])][int(x[5:7])] = float(y)
    url = ECMWF_PLOT_URL.format(steps=steps)
    pts = []
    for year in sorted(by_year):
        months = by_year[year]
        if len(months) != 12:  # partial years (2011 from Aug; current year) are not comparable
            continue
        acc = sum(months.values()) / 12.0
        pts.append({
            "credit": "human",
            "fitted": True,
            "label": f"{year}, ECMWF operational deterministic forecast",
            "t": year,
            "url": url,
            "y": round(1.0 - acc / 100.0, 5),
        })
    return pts


def derive(src: pathlib.Path) -> dict[str, object]:
    src = pathlib.Path(src)
    checked = set()
    out: dict[str, object] = {}
    for slug, (csv_name, pdf_name, url, lead) in NHC_SERIES.items():
        if csv_name not in checked:
            _check_pdf_transcription(src, csv_name, pdf_name)
            checked.add(csv_name)
        s = copy.deepcopy(SERIES_META[slug])
        s["points"] = _nhc_points(src, csv_name, url, lead)
        out[slug] = s
    for slug, steps in ECMWF_SERIES.items():
        s = copy.deepcopy(SERIES_META[slug])
        s["points"] = _ecmwf_points(src, steps)
        out[slug] = s
    return dict(sorted(out.items()))


def _vendored() -> dict[str, dict]:
    html = (pathlib.Path(__file__).resolve().parents[1] / "sources" / "forecast_skill.html").read_text(encoding="utf-8")
    marker = "const DATA = "
    data, _ = json.JSONDecoder().raw_decode(html, html.index(marker) + len(marker))
    return {s["slug"]: s for s in data["series"]}


def _compare() -> None:
    src = pathlib.Path(__file__).resolve().parents[1] / "sources" / "upstream" / "weather"
    new = derive(src)
    old = _vendored()
    print(f"{'slug':24s} {'n_old':>5s} {'n_new':>5s} {'common':>6s} {'max_abs':>10s} {'max_rel':>9s}  added / removed / other-field diffs")
    for slug, s in new.items():
        o = old.get(slug)
        if o is None:
            print(f"{slug:24s} NEW (not in vendored)")
            continue
        op = {p["t"]: p for p in o["points"]}
        np_ = {p["t"]: p for p in s["points"]}
        common = sorted(set(op) & set(np_))
        ma = max((abs(np_[t]["y"] - op[t]["y"]) for t in common), default=0.0)
        mr = max((abs(np_[t]["y"] - op[t]["y"]) / abs(op[t]["y"]) for t in common if op[t]["y"]), default=0.0)
        other = sorted({k for t in common for k in set(op[t]) | set(np_[t]) if k != "y" and op[t].get(k) != np_[t].get(k)})
        added = sorted(set(np_) - set(op))
        removed = sorted(set(op) - set(np_))
        print(f"{slug:24s} {len(op):5d} {len(np_):5d} {len(common):6d} {ma:10.6g} {mr:9.3g}  {added} / {removed} / {other}")



# --- descriptive metadata, copied verbatim from the vendored DATA object (text only) ---
SERIES_META = {'wx-ecmwf-acc-d10': {'aiExposure': 'high - ECMWF says its own AI model "outperforms state-of-the-art '
                                    'physics-based models for many measures" and is 12-24 h ahead of the IFS '
                                    'in the medium range, and AIFS Single became operational in February '
                                    '2025; but the AI models are not in this series and no published dated '
                                    'AI-vs-IFS series exists.',
                      'bend': 'Yes, and it is a SLOWDOWN, not an acceleration: the fitted rate is -1.2% a '
                              'year 2012-2019 and only -0.5% a year 2019-2025. The last six years '
                              "(2020-2025) are close to flat. Nothing in ECMWF's own operational "
                              'verification shows the 2023-2025 arrival of machine-learning models bending '
                              'this curve upward - but note the window is only 14 points and some of the '
                              'flattening may be saturation of the score at the short leads.',
                      'caveats': ["SPAN. This series starts in 2012, not 1980. ECMWF's famous "
                                  "1981-to-present 'evolution of forecast skill' chart (the day-3/5/7/10 "
                                  'anomaly-correlation curves) is published ONLY as a picture. I checked the '
                                  'full charts.ecmwf.int product catalogue via the opencharts API, the 2024 '
                                  "and 2026 'Evaluation of ECMWF forecasts' Technical Memoranda (neither "
                                  'contains a single numbered table), the ECMWF Annual Report 2025, '
                                  'github.com/ecmwf, Zenodo and Our World in Data: no public source gives '
                                  'the pre-2012 values as numbers. The numbers here are from the WMO Lead '
                                  'Centre for Deterministic NWP Verification, whose ECMWF record begins '
                                  '2011-08.',
                                  'I deliberately did NOT digitise the chart. The best available image (Our '
                                  "World in Data's redraw, https://ourworldindata.org/weather-forecasts , "
                                  'itself a redraw of Alley, Emanuel & Zhang 2019 Science 363, covering '
                                  '1981-2018) has gridlines whose pixel spacing is irregular by up to ~0.4 '
                                  'percentage points of ACC. At day 3, where 1-ACC is only ~0.02, that is a '
                                  '~20% error per point, so a digitised pre-2012 series would not have '
                                  'supported the (1 - ACC) log metric used here.',
                                  "ECMWF's own long headline series is a DIFFERENT metric: the forecast lead "
                                  'time at which NH-extratropics 500 hPa ACC falls to 80%, plotted monthly '
                                  'since 1981 at '
                                  'https://charts.ecmwf.int/products/plwww_m_hr_ccafreach_ts_hs . It rises '
                                  'from about 4.2 days in the late 1980s to about 7.0 days now. It is the '
                                  'inverse of this series, and it too is picture-only.',
                                  "Verification is against ECMWF's own operational analysis, not an "
                                  'independent truth. The analysis has improved over the period as well, so '
                                  'part of the measured gain is a better verifying field.',
                                  "The 'ECMWF' entry is whichever single forecast ECMWF submits to the WMO "
                                  'deterministic exchange, and the underlying model is upgraded one to two '
                                  'times a year (resolution, data assimilation, and in recent cycles a '
                                  'changed relationship between the standalone high-resolution forecast and '
                                  'the ensemble control). This is a series for an evolving operational '
                                  'system, not a fixed model.',
                                  '2026 is omitted: the WMO Lead Centre had only January-October 2026 at the '
                                  'time of collection, and ACC is strongly seasonal, so a 10-month mean is '
                                  'not comparable with the 12-month means. The 10-month 2026 figures are '
                                  '98.66 / 92.99 / 79.08 / 50.39 % at days 3/5/7/10, i.e. no break from '
                                  '2025.',
                                  'AI MODELS - no series exists, and this is a deliberate omission. '
                                  'Machine-learning models have matched or beaten the physics model on '
                                  'headline scores since 2023, but every published like-for-like comparison '
                                  'I could find is a ONE-OFF fixed test period, never a dated annual series: '
                                  'GraphCast (Lam et al., Science 2023, '
                                  'https://www.science.org/doi/10.1126/science.adi2336 ) is scored on the '
                                  'single year 2018 - "GraphCast significantly outperforms the most accurate '
                                  'operational deterministic systems on 90% of 1380 verification targets"; '
                                  'Pangu-Weather (Bi et al., Nature 2023, '
                                  'https://www.nature.com/articles/s41586-023-06185-3 , preprint '
                                  'https://arxiv.org/abs/2211.02556 ) is also 2018 only - "for the first '
                                  'time, an AI-based method outperforms state-of-the-art numerical weather '
                                  'prediction (NWP) methods"; GenCast (Price et al., Nature 2024, '
                                  'https://www.nature.com/articles/s41586-024-08252-9 ) is 2019 only; '
                                  'WeatherBench 2 ( https://sites.research.google/weatherbench/ ) publishes '
                                  'fixed-period scorecards for 2020 and 2022 only.',
                                  'ECMWF\'s own AIFS: "The AIFS outperforms state-of-the-art physics-based '
                                  'models for many measures, including tropical cyclone tracks, with gains '
                                  'of up to 20%" (ECMWF, 25 February 2025, '
                                  'https://www.ecmwf.int/en/about/media-centre/news/2025/ecmwfs-ai-forecasts-become-operational '
                                  '). The AIFS paper (Lang et al. 2024, https://arxiv.org/abs/2406.01465 ) '
                                  'reports "a forecast advantage of more than 12 h for longer lead-times" on '
                                  'this very score, and the AIFS Single 1.1.0 paper ( '
                                  'https://gmd.copernicus.org/articles/19/4703/2026/ , 1 June 2026) says "In '
                                  'the medium range (3-10 d), AIFS outperforms the IFS by 12 to 24 h in '
                                  'skill" - but on the single year 2023. ECMWF\'s live AI-vs-IFS chart ( '
                                  'https://charts.ecmwf.int/products/plwww_3m_fc_aimodels_wp_mean ) plots '
                                  'score against FORECAST DAY for one rolling season with no archive, so no '
                                  'series can be built from it either.',
                                  'Crucially, the AI models are NOT in this series: the WMO Lead Centre '
                                  'exchange carries only physics-based centres (ECMWF, UKMO, NCEP, DWD, JMA, '
                                  "Meteo-France, CMC, KMA, BOM, CMA, NCMRWF, RUMS), and ECMWF's own "
                                  '1981-present headline chart is its physics/ENS-control forecast only. So '
                                  "this series measures the physics model's own trajectory, and through 2025 "
                                  'it shows no acceleration after the AI models arrived.'],
                      'change2026': '',
                      'domain': 'weather',
                      'forecaster': 'evolving',
                      'forecasterNote': '',
                      'frequency': 'annual',
                      'group': 'ecmwf-acc',
                      'lastPeriod': '',
                      'lead': '10 days',
                      'preTrend': 'Day-10 ACC error falls about 1.0% a year over 2012-2025 (1 - ACC from '
                                  '0.5688 to 0.5011), a log-linear fit with R2 = 0.71.',
                      'scale': 'log',
                      'seasonal': False,
                      'short': 'ECMWF 500 hPa · day 10',
                      'slug': 'wx-ecmwf-acc-d10',
                      'subtitle': 'Annual mean anomaly correlation of ECMWF 500 hPa geopotential height '
                                  'forecasts at day 10 (T+240 h), Northern Hemisphere extratropics, verified '
                                  "against ECMWF's own analysis, CONVERTED TO AN ERROR as (1 - ACC) with ACC "
                                  'expressed as a fraction: an annual mean ACC of 98.63% is recorded as '
                                  '0.01370. Zero is a perfect forecast; 1 is no skill. The annual value is '
                                  'the unweighted mean of the twelve published monthly ACC values for the 00 '
                                  'UTC run.',
                      'title': 'ECMWF 500 hPa height forecast error, day 10',
                      'trendQuality': 'regular',
                      'unit': '1 - anomaly correlation (dimensionless; 0 = perfect)',
                      'upstream': ['https://wmolcdnv.ecmwf.int/',
                                   'https://wmolcdnv.ecmwf.int/api/plot-data/?field=z500&score=ccaf&domain=n.hem&reference=an&plotType=timeseries&steps=72&runningMean=1',
                                   'https://www.ecmwf.int/en/forecasts/quality-our-forecasts',
                                   'https://charts.ecmwf.int/products/plwww_m_hr_ccafreach_ts_hs',
                                   'https://www.ecmwf.int/en/about/media-centre/news/2025/ecmwfs-ai-forecasts-become-operational']},
 'wx-ecmwf-acc-d3': {'aiExposure': 'high - ECMWF says its own AI model "outperforms state-of-the-art '
                                   'physics-based models for many measures" and is 12-24 h ahead of the IFS '
                                   'in the medium range, and AIFS Single became operational in February '
                                   '2025; but the AI models are not in this series and no published dated '
                                   'AI-vs-IFS series exists.',
                     'bend': 'Yes, and it is a SLOWDOWN, not an acceleration: the fitted rate is -4.6% a '
                             'year 2012-2019 and only -1.5% a year 2019-2025. The last six years (2020-2025) '
                             "are close to flat. Nothing in ECMWF's own operational verification shows the "
                             '2023-2025 arrival of machine-learning models bending this curve upward - but '
                             'note the window is only 14 points and some of the flattening may be saturation '
                             'of the score at the short leads.',
                     'caveats': ["SPAN. This series starts in 2012, not 1980. ECMWF's famous 1981-to-present "
                                 "'evolution of forecast skill' chart (the day-3/5/7/10 anomaly-correlation "
                                 'curves) is published ONLY as a picture. I checked the full '
                                 'charts.ecmwf.int product catalogue via the opencharts API, the 2024 and '
                                 "2026 'Evaluation of ECMWF forecasts' Technical Memoranda (neither contains "
                                 'a single numbered table), the ECMWF Annual Report 2025, github.com/ecmwf, '
                                 'Zenodo and Our World in Data: no public source gives the pre-2012 values '
                                 'as numbers. The numbers here are from the WMO Lead Centre for '
                                 'Deterministic NWP Verification, whose ECMWF record begins 2011-08.',
                                 'I deliberately did NOT digitise the chart. The best available image (Our '
                                 "World in Data's redraw, https://ourworldindata.org/weather-forecasts , "
                                 'itself a redraw of Alley, Emanuel & Zhang 2019 Science 363, covering '
                                 '1981-2018) has gridlines whose pixel spacing is irregular by up to ~0.4 '
                                 'percentage points of ACC. At day 3, where 1-ACC is only ~0.02, that is a '
                                 '~20% error per point, so a digitised pre-2012 series would not have '
                                 'supported the (1 - ACC) log metric used here.',
                                 "ECMWF's own long headline series is a DIFFERENT metric: the forecast lead "
                                 'time at which NH-extratropics 500 hPa ACC falls to 80%, plotted monthly '
                                 'since 1981 at https://charts.ecmwf.int/products/plwww_m_hr_ccafreach_ts_hs '
                                 '. It rises from about 4.2 days in the late 1980s to about 7.0 days now. It '
                                 'is the inverse of this series, and it too is picture-only.',
                                 "Verification is against ECMWF's own operational analysis, not an "
                                 'independent truth. The analysis has improved over the period as well, so '
                                 'part of the measured gain is a better verifying field.',
                                 "The 'ECMWF' entry is whichever single forecast ECMWF submits to the WMO "
                                 'deterministic exchange, and the underlying model is upgraded one to two '
                                 'times a year (resolution, data assimilation, and in recent cycles a '
                                 'changed relationship between the standalone high-resolution forecast and '
                                 'the ensemble control). This is a series for an evolving operational '
                                 'system, not a fixed model.',
                                 '2026 is omitted: the WMO Lead Centre had only January-October 2026 at the '
                                 'time of collection, and ACC is strongly seasonal, so a 10-month mean is '
                                 'not comparable with the 12-month means. The 10-month 2026 figures are '
                                 '98.66 / 92.99 / 79.08 / 50.39 % at days 3/5/7/10, i.e. no break from 2025.',
                                 'AI MODELS - no series exists, and this is a deliberate omission. '
                                 'Machine-learning models have matched or beaten the physics model on '
                                 'headline scores since 2023, but every published like-for-like comparison I '
                                 'could find is a ONE-OFF fixed test period, never a dated annual series: '
                                 'GraphCast (Lam et al., Science 2023, '
                                 'https://www.science.org/doi/10.1126/science.adi2336 ) is scored on the '
                                 'single year 2018 - "GraphCast significantly outperforms the most accurate '
                                 'operational deterministic systems on 90% of 1380 verification targets"; '
                                 'Pangu-Weather (Bi et al., Nature 2023, '
                                 'https://www.nature.com/articles/s41586-023-06185-3 , preprint '
                                 'https://arxiv.org/abs/2211.02556 ) is also 2018 only - "for the first '
                                 'time, an AI-based method outperforms state-of-the-art numerical weather '
                                 'prediction (NWP) methods"; GenCast (Price et al., Nature 2024, '
                                 'https://www.nature.com/articles/s41586-024-08252-9 ) is 2019 only; '
                                 'WeatherBench 2 ( https://sites.research.google/weatherbench/ ) publishes '
                                 'fixed-period scorecards for 2020 and 2022 only.',
                                 'ECMWF\'s own AIFS: "The AIFS outperforms state-of-the-art physics-based '
                                 'models for many measures, including tropical cyclone tracks, with gains of '
                                 'up to 20%" (ECMWF, 25 February 2025, '
                                 'https://www.ecmwf.int/en/about/media-centre/news/2025/ecmwfs-ai-forecasts-become-operational '
                                 '). The AIFS paper (Lang et al. 2024, https://arxiv.org/abs/2406.01465 ) '
                                 'reports "a forecast advantage of more than 12 h for longer lead-times" on '
                                 'this very score, and the AIFS Single 1.1.0 paper ( '
                                 'https://gmd.copernicus.org/articles/19/4703/2026/ , 1 June 2026) says "In '
                                 'the medium range (3-10 d), AIFS outperforms the IFS by 12 to 24 h in '
                                 'skill" - but on the single year 2023. ECMWF\'s live AI-vs-IFS chart ( '
                                 'https://charts.ecmwf.int/products/plwww_3m_fc_aimodels_wp_mean ) plots '
                                 'score against FORECAST DAY for one rolling season with no archive, so no '
                                 'series can be built from it either.',
                                 'Crucially, the AI models are NOT in this series: the WMO Lead Centre '
                                 'exchange carries only physics-based centres (ECMWF, UKMO, NCEP, DWD, JMA, '
                                 "Meteo-France, CMC, KMA, BOM, CMA, NCMRWF, RUMS), and ECMWF's own "
                                 '1981-present headline chart is its physics/ENS-control forecast only. So '
                                 "this series measures the physics model's own trajectory, and through 2025 "
                                 'it shows no acceleration after the AI models arrived.'],
                     'change2026': '',
                     'domain': 'weather',
                     'forecaster': 'evolving',
                     'forecasterNote': '',
                     'frequency': 'annual',
                     'group': 'ecmwf-acc',
                     'lastPeriod': '',
                     'lead': '3 days',
                     'preTrend': 'Day-3 ACC error falls about 3.4% a year over 2012-2025 (1 - ACC from '
                                 '0.0211 to 0.0137), a log-linear fit with R2 = 0.91.',
                     'scale': 'log',
                     'seasonal': False,
                     'short': 'ECMWF 500 hPa · day 3',
                     'slug': 'wx-ecmwf-acc-d3',
                     'subtitle': 'Annual mean anomaly correlation of ECMWF 500 hPa geopotential height '
                                 'forecasts at day 3 (T+72 h), Northern Hemisphere extratropics, verified '
                                 "against ECMWF's own analysis, CONVERTED TO AN ERROR as (1 - ACC) with ACC "
                                 'expressed as a fraction: an annual mean ACC of 98.63% is recorded as '
                                 '0.01370. Zero is a perfect forecast; 1 is no skill. The annual value is '
                                 'the unweighted mean of the twelve published monthly ACC values for the 00 '
                                 'UTC run.',
                     'title': 'ECMWF 500 hPa height forecast error, day 3',
                     'trendQuality': 'regular',
                     'unit': '1 - anomaly correlation (dimensionless; 0 = perfect)',
                     'upstream': ['https://wmolcdnv.ecmwf.int/',
                                  'https://wmolcdnv.ecmwf.int/api/plot-data/?field=z500&score=ccaf&domain=n.hem&reference=an&plotType=timeseries&steps=72&runningMean=1',
                                  'https://www.ecmwf.int/en/forecasts/quality-our-forecasts',
                                  'https://charts.ecmwf.int/products/plwww_m_hr_ccafreach_ts_hs',
                                  'https://www.ecmwf.int/en/about/media-centre/news/2025/ecmwfs-ai-forecasts-become-operational']},
 'wx-ecmwf-acc-d5': {'aiExposure': 'high - ECMWF says its own AI model "outperforms state-of-the-art '
                                   'physics-based models for many measures" and is 12-24 h ahead of the IFS '
                                   'in the medium range, and AIFS Single became operational in February '
                                   '2025; but the AI models are not in this series and no published dated '
                                   'AI-vs-IFS series exists.',
                     'bend': 'Yes, and it is a SLOWDOWN, not an acceleration: the fitted rate is -3.6% a '
                             'year 2012-2019 and only -0.9% a year 2019-2025. The last six years (2020-2025) '
                             "are close to flat. Nothing in ECMWF's own operational verification shows the "
                             '2023-2025 arrival of machine-learning models bending this curve upward - but '
                             'note the window is only 14 points and some of the flattening may be saturation '
                             'of the score at the short leads.',
                     'caveats': ["SPAN. This series starts in 2012, not 1980. ECMWF's famous 1981-to-present "
                                 "'evolution of forecast skill' chart (the day-3/5/7/10 anomaly-correlation "
                                 'curves) is published ONLY as a picture. I checked the full '
                                 'charts.ecmwf.int product catalogue via the opencharts API, the 2024 and '
                                 "2026 'Evaluation of ECMWF forecasts' Technical Memoranda (neither contains "
                                 'a single numbered table), the ECMWF Annual Report 2025, github.com/ecmwf, '
                                 'Zenodo and Our World in Data: no public source gives the pre-2012 values '
                                 'as numbers. The numbers here are from the WMO Lead Centre for '
                                 'Deterministic NWP Verification, whose ECMWF record begins 2011-08.',
                                 'I deliberately did NOT digitise the chart. The best available image (Our '
                                 "World in Data's redraw, https://ourworldindata.org/weather-forecasts , "
                                 'itself a redraw of Alley, Emanuel & Zhang 2019 Science 363, covering '
                                 '1981-2018) has gridlines whose pixel spacing is irregular by up to ~0.4 '
                                 'percentage points of ACC. At day 3, where 1-ACC is only ~0.02, that is a '
                                 '~20% error per point, so a digitised pre-2012 series would not have '
                                 'supported the (1 - ACC) log metric used here.',
                                 "ECMWF's own long headline series is a DIFFERENT metric: the forecast lead "
                                 'time at which NH-extratropics 500 hPa ACC falls to 80%, plotted monthly '
                                 'since 1981 at https://charts.ecmwf.int/products/plwww_m_hr_ccafreach_ts_hs '
                                 '. It rises from about 4.2 days in the late 1980s to about 7.0 days now. It '
                                 'is the inverse of this series, and it too is picture-only.',
                                 "Verification is against ECMWF's own operational analysis, not an "
                                 'independent truth. The analysis has improved over the period as well, so '
                                 'part of the measured gain is a better verifying field.',
                                 "The 'ECMWF' entry is whichever single forecast ECMWF submits to the WMO "
                                 'deterministic exchange, and the underlying model is upgraded one to two '
                                 'times a year (resolution, data assimilation, and in recent cycles a '
                                 'changed relationship between the standalone high-resolution forecast and '
                                 'the ensemble control). This is a series for an evolving operational '
                                 'system, not a fixed model.',
                                 '2026 is omitted: the WMO Lead Centre had only January-October 2026 at the '
                                 'time of collection, and ACC is strongly seasonal, so a 10-month mean is '
                                 'not comparable with the 12-month means. The 10-month 2026 figures are '
                                 '98.66 / 92.99 / 79.08 / 50.39 % at days 3/5/7/10, i.e. no break from 2025.',
                                 'AI MODELS - no series exists, and this is a deliberate omission. '
                                 'Machine-learning models have matched or beaten the physics model on '
                                 'headline scores since 2023, but every published like-for-like comparison I '
                                 'could find is a ONE-OFF fixed test period, never a dated annual series: '
                                 'GraphCast (Lam et al., Science 2023, '
                                 'https://www.science.org/doi/10.1126/science.adi2336 ) is scored on the '
                                 'single year 2018 - "GraphCast significantly outperforms the most accurate '
                                 'operational deterministic systems on 90% of 1380 verification targets"; '
                                 'Pangu-Weather (Bi et al., Nature 2023, '
                                 'https://www.nature.com/articles/s41586-023-06185-3 , preprint '
                                 'https://arxiv.org/abs/2211.02556 ) is also 2018 only - "for the first '
                                 'time, an AI-based method outperforms state-of-the-art numerical weather '
                                 'prediction (NWP) methods"; GenCast (Price et al., Nature 2024, '
                                 'https://www.nature.com/articles/s41586-024-08252-9 ) is 2019 only; '
                                 'WeatherBench 2 ( https://sites.research.google/weatherbench/ ) publishes '
                                 'fixed-period scorecards for 2020 and 2022 only.',
                                 'ECMWF\'s own AIFS: "The AIFS outperforms state-of-the-art physics-based '
                                 'models for many measures, including tropical cyclone tracks, with gains of '
                                 'up to 20%" (ECMWF, 25 February 2025, '
                                 'https://www.ecmwf.int/en/about/media-centre/news/2025/ecmwfs-ai-forecasts-become-operational '
                                 '). The AIFS paper (Lang et al. 2024, https://arxiv.org/abs/2406.01465 ) '
                                 'reports "a forecast advantage of more than 12 h for longer lead-times" on '
                                 'this very score, and the AIFS Single 1.1.0 paper ( '
                                 'https://gmd.copernicus.org/articles/19/4703/2026/ , 1 June 2026) says "In '
                                 'the medium range (3-10 d), AIFS outperforms the IFS by 12 to 24 h in '
                                 'skill" - but on the single year 2023. ECMWF\'s live AI-vs-IFS chart ( '
                                 'https://charts.ecmwf.int/products/plwww_3m_fc_aimodels_wp_mean ) plots '
                                 'score against FORECAST DAY for one rolling season with no archive, so no '
                                 'series can be built from it either.',
                                 'Crucially, the AI models are NOT in this series: the WMO Lead Centre '
                                 'exchange carries only physics-based centres (ECMWF, UKMO, NCEP, DWD, JMA, '
                                 "Meteo-France, CMC, KMA, BOM, CMA, NCMRWF, RUMS), and ECMWF's own "
                                 '1981-present headline chart is its physics/ENS-control forecast only. So '
                                 "this series measures the physics model's own trajectory, and through 2025 "
                                 'it shows no acceleration after the AI models arrived.'],
                     'change2026': '',
                     'domain': 'weather',
                     'forecaster': 'evolving',
                     'forecasterNote': '',
                     'frequency': 'annual',
                     'group': 'ecmwf-acc',
                     'lastPeriod': '',
                     'lead': '5 days',
                     'preTrend': 'Day-5 ACC error falls about 2.5% a year over 2012-2025 (1 - ACC from '
                                 '0.0968 to 0.0716), a log-linear fit with R2 = 0.89.',
                     'scale': 'log',
                     'seasonal': False,
                     'short': 'ECMWF 500 hPa · day 5',
                     'slug': 'wx-ecmwf-acc-d5',
                     'subtitle': 'Annual mean anomaly correlation of ECMWF 500 hPa geopotential height '
                                 'forecasts at day 5 (T+120 h), Northern Hemisphere extratropics, verified '
                                 "against ECMWF's own analysis, CONVERTED TO AN ERROR as (1 - ACC) with ACC "
                                 'expressed as a fraction: an annual mean ACC of 98.63% is recorded as '
                                 '0.01370. Zero is a perfect forecast; 1 is no skill. The annual value is '
                                 'the unweighted mean of the twelve published monthly ACC values for the 00 '
                                 'UTC run.',
                     'title': 'ECMWF 500 hPa height forecast error, day 5',
                     'trendQuality': 'regular',
                     'unit': '1 - anomaly correlation (dimensionless; 0 = perfect)',
                     'upstream': ['https://wmolcdnv.ecmwf.int/',
                                  'https://wmolcdnv.ecmwf.int/api/plot-data/?field=z500&score=ccaf&domain=n.hem&reference=an&plotType=timeseries&steps=72&runningMean=1',
                                  'https://www.ecmwf.int/en/forecasts/quality-our-forecasts',
                                  'https://charts.ecmwf.int/products/plwww_m_hr_ccafreach_ts_hs',
                                  'https://www.ecmwf.int/en/about/media-centre/news/2025/ecmwfs-ai-forecasts-become-operational']},
 'wx-ecmwf-acc-d7': {'aiExposure': 'high - ECMWF says its own AI model "outperforms state-of-the-art '
                                   'physics-based models for many measures" and is 12-24 h ahead of the IFS '
                                   'in the medium range, and AIFS Single became operational in February '
                                   '2025; but the AI models are not in this series and no published dated '
                                   'AI-vs-IFS series exists.',
                     'bend': 'Yes, and it is a SLOWDOWN, not an acceleration: the fitted rate is -2.7% a '
                             'year 2012-2019 and only -0.9% a year 2019-2025. The last six years (2020-2025) '
                             "are close to flat. Nothing in ECMWF's own operational verification shows the "
                             '2023-2025 arrival of machine-learning models bending this curve upward - but '
                             'note the window is only 14 points and some of the flattening may be saturation '
                             'of the score at the short leads.',
                     'caveats': ["SPAN. This series starts in 2012, not 1980. ECMWF's famous 1981-to-present "
                                 "'evolution of forecast skill' chart (the day-3/5/7/10 anomaly-correlation "
                                 'curves) is published ONLY as a picture. I checked the full '
                                 'charts.ecmwf.int product catalogue via the opencharts API, the 2024 and '
                                 "2026 'Evaluation of ECMWF forecasts' Technical Memoranda (neither contains "
                                 'a single numbered table), the ECMWF Annual Report 2025, github.com/ecmwf, '
                                 'Zenodo and Our World in Data: no public source gives the pre-2012 values '
                                 'as numbers. The numbers here are from the WMO Lead Centre for '
                                 'Deterministic NWP Verification, whose ECMWF record begins 2011-08.',
                                 'I deliberately did NOT digitise the chart. The best available image (Our '
                                 "World in Data's redraw, https://ourworldindata.org/weather-forecasts , "
                                 'itself a redraw of Alley, Emanuel & Zhang 2019 Science 363, covering '
                                 '1981-2018) has gridlines whose pixel spacing is irregular by up to ~0.4 '
                                 'percentage points of ACC. At day 3, where 1-ACC is only ~0.02, that is a '
                                 '~20% error per point, so a digitised pre-2012 series would not have '
                                 'supported the (1 - ACC) log metric used here.',
                                 "ECMWF's own long headline series is a DIFFERENT metric: the forecast lead "
                                 'time at which NH-extratropics 500 hPa ACC falls to 80%, plotted monthly '
                                 'since 1981 at https://charts.ecmwf.int/products/plwww_m_hr_ccafreach_ts_hs '
                                 '. It rises from about 4.2 days in the late 1980s to about 7.0 days now. It '
                                 'is the inverse of this series, and it too is picture-only.',
                                 "Verification is against ECMWF's own operational analysis, not an "
                                 'independent truth. The analysis has improved over the period as well, so '
                                 'part of the measured gain is a better verifying field.',
                                 "The 'ECMWF' entry is whichever single forecast ECMWF submits to the WMO "
                                 'deterministic exchange, and the underlying model is upgraded one to two '
                                 'times a year (resolution, data assimilation, and in recent cycles a '
                                 'changed relationship between the standalone high-resolution forecast and '
                                 'the ensemble control). This is a series for an evolving operational '
                                 'system, not a fixed model.',
                                 '2026 is omitted: the WMO Lead Centre had only January-October 2026 at the '
                                 'time of collection, and ACC is strongly seasonal, so a 10-month mean is '
                                 'not comparable with the 12-month means. The 10-month 2026 figures are '
                                 '98.66 / 92.99 / 79.08 / 50.39 % at days 3/5/7/10, i.e. no break from 2025.',
                                 'AI MODELS - no series exists, and this is a deliberate omission. '
                                 'Machine-learning models have matched or beaten the physics model on '
                                 'headline scores since 2023, but every published like-for-like comparison I '
                                 'could find is a ONE-OFF fixed test period, never a dated annual series: '
                                 'GraphCast (Lam et al., Science 2023, '
                                 'https://www.science.org/doi/10.1126/science.adi2336 ) is scored on the '
                                 'single year 2018 - "GraphCast significantly outperforms the most accurate '
                                 'operational deterministic systems on 90% of 1380 verification targets"; '
                                 'Pangu-Weather (Bi et al., Nature 2023, '
                                 'https://www.nature.com/articles/s41586-023-06185-3 , preprint '
                                 'https://arxiv.org/abs/2211.02556 ) is also 2018 only - "for the first '
                                 'time, an AI-based method outperforms state-of-the-art numerical weather '
                                 'prediction (NWP) methods"; GenCast (Price et al., Nature 2024, '
                                 'https://www.nature.com/articles/s41586-024-08252-9 ) is 2019 only; '
                                 'WeatherBench 2 ( https://sites.research.google/weatherbench/ ) publishes '
                                 'fixed-period scorecards for 2020 and 2022 only.',
                                 'ECMWF\'s own AIFS: "The AIFS outperforms state-of-the-art physics-based '
                                 'models for many measures, including tropical cyclone tracks, with gains of '
                                 'up to 20%" (ECMWF, 25 February 2025, '
                                 'https://www.ecmwf.int/en/about/media-centre/news/2025/ecmwfs-ai-forecasts-become-operational '
                                 '). The AIFS paper (Lang et al. 2024, https://arxiv.org/abs/2406.01465 ) '
                                 'reports "a forecast advantage of more than 12 h for longer lead-times" on '
                                 'this very score, and the AIFS Single 1.1.0 paper ( '
                                 'https://gmd.copernicus.org/articles/19/4703/2026/ , 1 June 2026) says "In '
                                 'the medium range (3-10 d), AIFS outperforms the IFS by 12 to 24 h in '
                                 'skill" - but on the single year 2023. ECMWF\'s live AI-vs-IFS chart ( '
                                 'https://charts.ecmwf.int/products/plwww_3m_fc_aimodels_wp_mean ) plots '
                                 'score against FORECAST DAY for one rolling season with no archive, so no '
                                 'series can be built from it either.',
                                 'Crucially, the AI models are NOT in this series: the WMO Lead Centre '
                                 'exchange carries only physics-based centres (ECMWF, UKMO, NCEP, DWD, JMA, '
                                 "Meteo-France, CMC, KMA, BOM, CMA, NCMRWF, RUMS), and ECMWF's own "
                                 '1981-present headline chart is its physics/ENS-control forecast only. So '
                                 "this series measures the physics model's own trajectory, and through 2025 "
                                 'it shows no acceleration after the AI models arrived.'],
                     'change2026': '',
                     'domain': 'weather',
                     'forecaster': 'evolving',
                     'forecasterNote': '',
                     'frequency': 'annual',
                     'group': 'ecmwf-acc',
                     'lastPeriod': '',
                     'lead': '7 days',
                     'preTrend': 'Day-7 ACC error falls about 1.8% a year over 2012-2025 (1 - ACC from '
                                 '0.2633 to 0.2099), a log-linear fit with R2 = 0.84.',
                     'scale': 'log',
                     'seasonal': False,
                     'short': 'ECMWF 500 hPa · day 7',
                     'slug': 'wx-ecmwf-acc-d7',
                     'subtitle': 'Annual mean anomaly correlation of ECMWF 500 hPa geopotential height '
                                 'forecasts at day 7 (T+168 h), Northern Hemisphere extratropics, verified '
                                 "against ECMWF's own analysis, CONVERTED TO AN ERROR as (1 - ACC) with ACC "
                                 'expressed as a fraction: an annual mean ACC of 98.63% is recorded as '
                                 '0.01370. Zero is a perfect forecast; 1 is no skill. The annual value is '
                                 'the unweighted mean of the twelve published monthly ACC values for the 00 '
                                 'UTC run.',
                     'title': 'ECMWF 500 hPa height forecast error, day 7',
                     'trendQuality': 'regular',
                     'unit': '1 - anomaly correlation (dimensionless; 0 = perfect)',
                     'upstream': ['https://wmolcdnv.ecmwf.int/',
                                  'https://wmolcdnv.ecmwf.int/api/plot-data/?field=z500&score=ccaf&domain=n.hem&reference=an&plotType=timeseries&steps=72&runningMean=1',
                                  'https://www.ecmwf.int/en/forecasts/quality-our-forecasts',
                                  'https://charts.ecmwf.int/products/plwww_m_hr_ccafreach_ts_hs',
                                  'https://www.ecmwf.int/en/about/media-centre/news/2025/ecmwfs-ai-forecasts-become-operational']},
 'wx-nhc-intensity-120h': {'aiExposure': 'low - the series measures the human-issued official forecast. '
                                         'ECMWF notes its AI model has LARGER tropical-cyclone intensity '
                                         'errors than the physics model, so AI is less of a near-term threat '
                                         'to this series than to track.',
                           'bend': 'No reliable bend: the 120-h intensity series is dominated by sampling '
                                   'noise (6.6 kt in 2014, 25.6 kt in 2019, 12.8 kt in 2024, 20.4 kt in 2025 '
                                   'on N=32-79 forecasts) and shows no convincing improvement at all since '
                                   '2010 (+0.9% a year fitted).',
                           'caveats': ['Verification population is all Atlantic basin tropical cyclones '
                                       'including tropical depressions, so it is NOT the same population as '
                                       'the 1970-2025 track table (which excludes depressions). Track and '
                                       'intensity series in this dashboard are therefore comparable in shape '
                                       'but not case-for-case.',
                                       'The sample is homogeneous with the best-track 5-day Decay-SHIFOR '
                                       'model and includes subtropical cyclones.',
                                       'Errors are recomputed each year against the current best-track '
                                       'database (as of 18 May 2026 for this edition), so historical values '
                                       'shift slightly between editions.',
                                       'Best-track intensity itself is an estimate, largely from satellite '
                                       '(Dvorak) and aircraft reconnaissance; improvements in the verifying '
                                       'analysis over 35 years are not separable from improvements in the '
                                       'forecast.',
                                       '96- and 120-h forecasts began in 2001; the 120-h sample is small '
                                       '(N=64 in 2025) and very noisy.',
                                       '2025 is the first season in which NHC used AI-based model guidance '
                                       'operationally; the official intensity forecast remains a human '
                                       'product.'],
                           'change2026': '',
                           'domain': 'weather',
                           'forecaster': 'evolving',
                           'forecasterNote': '',
                           'frequency': 'annual',
                           'group': 'nhc-intensity',
                           'lastPeriod': '',
                           'lead': '120 h',
                           'preTrend': 'About -1.7% a year over 2001-2025 (19.0 kt in 2001 to 20.4 kt in '
                                       '2025 - the fitted decline comes entirely from the middle of the '
                                       'record, not the endpoints).',
                           'scale': 'log',
                           'seasonal': False,
                           'short': 'NHC intensity · 120 h',
                           'slug': 'wx-nhc-intensity-120h',
                           'subtitle': 'Annual mean absolute error of the National Hurricane Center official '
                                       '(OFCL) maximum-sustained-wind forecast at 120 h lead, all Atlantic '
                                       'basin tropical cyclones including depressions, verified against the '
                                       'NHC best track.',
                           'title': 'NHC Atlantic intensity forecast error, 120 h',
                           'trendQuality': 'regular',
                           'unit': 'knots',
                           'upstream': ['https://www.nhc.noaa.gov/verification/verify5.shtml',
                                        'https://www.nhc.noaa.gov/verification/pdfs/1990-present_OFCL_ATL_annual_int_errors.pdf',
                                        'https://www.nhc.noaa.gov/verification/',
                                        'https://www.nhc.noaa.gov/verification/pdfs/Verification_2025.pdf']},
 'wx-nhc-intensity-24h': {'aiExposure': 'low - the series measures the human-issued official forecast. ECMWF '
                                        'notes its AI model has LARGER tropical-cyclone intensity errors '
                                        'than the physics model, so AI is less of a near-term threat to this '
                                        'series than to track.',
                          'bend': 'Yes, and it is the opposite of the track story: 24-h intensity error was '
                                  'flat or slightly rising from 1990 to about 2010 (decade means 9.8 kt in '
                                  'the 1990s, 10.1 kt in the 2000s), and only then began to fall (8.6 kt in '
                                  'the 2010s, 7.5 kt in 2020-25), plausibly reflecting HFIP, '
                                  'higher-resolution coupled hurricane models and better '
                                  'rapid-intensification guidance.',
                          'caveats': ['Verification population is all Atlantic basin tropical cyclones '
                                      'including tropical depressions, so it is NOT the same population as '
                                      'the 1970-2025 track table (which excludes depressions). Track and '
                                      'intensity series in this dashboard are therefore comparable in shape '
                                      'but not case-for-case.',
                                      'The sample is homogeneous with the best-track 5-day Decay-SHIFOR '
                                      'model and includes subtropical cyclones.',
                                      'Errors are recomputed each year against the current best-track '
                                      'database (as of 18 May 2026 for this edition), so historical values '
                                      'shift slightly between editions.',
                                      'Best-track intensity itself is an estimate, largely from satellite '
                                      '(Dvorak) and aircraft reconnaissance; improvements in the verifying '
                                      'analysis over 35 years are not separable from improvements in the '
                                      'forecast.',
                                      '96- and 120-h forecasts began in 2001; the 120-h sample is small '
                                      '(N=64 in 2025) and very noisy.',
                                      '2025 is the first season in which NHC used AI-based model guidance '
                                      'operationally; the official intensity forecast remains a human '
                                      'product.'],
                          'change2026': '',
                          'domain': 'weather',
                          'forecaster': 'evolving',
                          'forecasterNote': '',
                          'frequency': 'annual',
                          'group': 'nhc-intensity',
                          'lastPeriod': '',
                          'lead': '24 h',
                          'preTrend': 'Essentially no improvement for twenty years and then a slow decline: '
                                      'the fitted rate is +0.7% a year (i.e. getting WORSE) over 1990-2010, '
                                      'and -1.7% a year over 2010-2025; across the whole 1990-2025 span it '
                                      'averages only -1.0% a year.',
                          'scale': 'log',
                          'seasonal': False,
                          'short': 'NHC intensity · 24 h',
                          'slug': 'wx-nhc-intensity-24h',
                          'subtitle': 'Annual mean absolute error of the National Hurricane Center official '
                                      '(OFCL) maximum-sustained-wind forecast at 24 h lead, all Atlantic '
                                      'basin tropical cyclones including depressions, verified against the '
                                      'NHC best track.',
                          'title': 'NHC Atlantic intensity forecast error, 24 h',
                          'trendQuality': 'regular',
                          'unit': 'knots',
                          'upstream': ['https://www.nhc.noaa.gov/verification/verify5.shtml',
                                       'https://www.nhc.noaa.gov/verification/pdfs/1990-present_OFCL_ATL_annual_int_errors.pdf',
                                       'https://www.nhc.noaa.gov/verification/',
                                       'https://www.nhc.noaa.gov/verification/pdfs/Verification_2025.pdf']},
 'wx-nhc-intensity-48h': {'aiExposure': 'low - the series measures the human-issued official forecast. ECMWF '
                                        'notes its AI model has LARGER tropical-cyclone intensity errors '
                                        'than the physics model, so AI is less of a near-term threat to this '
                                        'series than to track.',
                          'bend': 'Yes: a long plateau from 1990 to about 2010 (decade means 15.3 kt in the '
                                  '1990s, 14.7 kt in the 2000s) followed by a genuine decline (12.1 kt in '
                                  'the 2010s, 10.3 kt in 2020-25). Over the same years 48-h TRACK error fell '
                                  'by roughly 4-5% a year throughout, so the two skills decoupled '
                                  'completely.',
                          'caveats': ['Verification population is all Atlantic basin tropical cyclones '
                                      'including tropical depressions, so it is NOT the same population as '
                                      'the 1970-2025 track table (which excludes depressions). Track and '
                                      'intensity series in this dashboard are therefore comparable in shape '
                                      'but not case-for-case.',
                                      'The sample is homogeneous with the best-track 5-day Decay-SHIFOR '
                                      'model and includes subtropical cyclones.',
                                      'Errors are recomputed each year against the current best-track '
                                      'database (as of 18 May 2026 for this edition), so historical values '
                                      'shift slightly between editions.',
                                      'Best-track intensity itself is an estimate, largely from satellite '
                                      '(Dvorak) and aircraft reconnaissance; improvements in the verifying '
                                      'analysis over 35 years are not separable from improvements in the '
                                      'forecast.',
                                      '96- and 120-h forecasts began in 2001; the 120-h sample is small '
                                      '(N=64 in 2025) and very noisy.',
                                      '2025 is the first season in which NHC used AI-based model guidance '
                                      'operationally; the official intensity forecast remains a human '
                                      'product.'],
                          'change2026': '',
                          'domain': 'weather',
                          'forecaster': 'evolving',
                          'forecasterNote': '',
                          'frequency': 'annual',
                          'group': 'nhc-intensity',
                          'lastPeriod': '',
                          'lead': '48 h',
                          'preTrend': 'About -0.3% a year 1990-2010 - statistically indistinguishable from '
                                      'flat - then about -1.8% a year 2010-2025; -1.5% a year over the full '
                                      '1990-2025 span.',
                          'scale': 'log',
                          'seasonal': False,
                          'short': 'NHC intensity · 48 h',
                          'slug': 'wx-nhc-intensity-48h',
                          'subtitle': 'Annual mean absolute error of the National Hurricane Center official '
                                      '(OFCL) maximum-sustained-wind forecast at 48 h lead, all Atlantic '
                                      'basin tropical cyclones including depressions, verified against the '
                                      'NHC best track.',
                          'title': 'NHC Atlantic intensity forecast error, 48 h',
                          'trendQuality': 'regular',
                          'unit': 'knots',
                          'upstream': ['https://www.nhc.noaa.gov/verification/verify5.shtml',
                                       'https://www.nhc.noaa.gov/verification/pdfs/1990-present_OFCL_ATL_annual_int_errors.pdf',
                                       'https://www.nhc.noaa.gov/verification/',
                                       'https://www.nhc.noaa.gov/verification/pdfs/Verification_2025.pdf']},
 'wx-nhc-intensity-72h': {'aiExposure': 'low - the series measures the human-issued official forecast. ECMWF '
                                        'notes its AI model has LARGER tropical-cyclone intensity errors '
                                        'than the physics model, so AI is less of a near-term threat to this '
                                        'series than to track.',
                          'bend': 'Yes, same pattern as the shorter leads - flat 1990-2010 (18.8 kt in the '
                                  '1990s, 18.3 kt in the 2000s), falling after (13.8 kt in the 2010s, 11.4 '
                                  'kt in 2020-25) - but the last three seasons (2023-2025) rose again from '
                                  '10.4 to 15.8 kt.',
                          'caveats': ['Verification population is all Atlantic basin tropical cyclones '
                                      'including tropical depressions, so it is NOT the same population as '
                                      'the 1970-2025 track table (which excludes depressions). Track and '
                                      'intensity series in this dashboard are therefore comparable in shape '
                                      'but not case-for-case.',
                                      'The sample is homogeneous with the best-track 5-day Decay-SHIFOR '
                                      'model and includes subtropical cyclones.',
                                      'Errors are recomputed each year against the current best-track '
                                      'database (as of 18 May 2026 for this edition), so historical values '
                                      'shift slightly between editions.',
                                      'Best-track intensity itself is an estimate, largely from satellite '
                                      '(Dvorak) and aircraft reconnaissance; improvements in the verifying '
                                      'analysis over 35 years are not separable from improvements in the '
                                      'forecast.',
                                      '96- and 120-h forecasts began in 2001; the 120-h sample is small '
                                      '(N=64 in 2025) and very noisy.',
                                      '2025 is the first season in which NHC used AI-based model guidance '
                                      'operationally; the official intensity forecast remains a human '
                                      'product.'],
                          'change2026': '',
                          'domain': 'weather',
                          'forecaster': 'evolving',
                          'forecasterNote': '',
                          'frequency': 'annual',
                          'group': 'nhc-intensity',
                          'lastPeriod': '',
                          'lead': '72 h',
                          'preTrend': 'About -0.4% a year 1990-2010 (flat), then about -1.1% a year '
                                      '2010-2025; -1.8% a year over the full span, which overstates the '
                                      'recent rate because the early 1990s were unusually bad.',
                          'scale': 'log',
                          'seasonal': False,
                          'short': 'NHC intensity · 72 h',
                          'slug': 'wx-nhc-intensity-72h',
                          'subtitle': 'Annual mean absolute error of the National Hurricane Center official '
                                      '(OFCL) maximum-sustained-wind forecast at 72 h lead, all Atlantic '
                                      'basin tropical cyclones including depressions, verified against the '
                                      'NHC best track.',
                          'title': 'NHC Atlantic intensity forecast error, 72 h',
                          'trendQuality': 'regular',
                          'unit': 'knots',
                          'upstream': ['https://www.nhc.noaa.gov/verification/verify5.shtml',
                                       'https://www.nhc.noaa.gov/verification/pdfs/1990-present_OFCL_ATL_annual_int_errors.pdf',
                                       'https://www.nhc.noaa.gov/verification/',
                                       'https://www.nhc.noaa.gov/verification/pdfs/Verification_2025.pdf']},
 'wx-nhc-track-120h': {'aiExposure': 'low - the series measures the human-issued official forecast; AI model '
                                     'guidance (Google DeepMind) entered NHC operations only in 2025 and '
                                     'beat NHC at 12-72 h that season, so future rows are exposed but no row '
                                     'yet is AI-credited.',
                       'bend': 'No clean bend within the short 2001-2025 window; the rate eases from about '
                               '3.5%/yr in the 2000s to about 2.4%/yr since 2010, and single-season swings '
                               '(332 n mi in 2015, 249 in 2023, 111 in 2024) are as large as a decade of '
                               'trend.',
                       'caveats': ['Verification population is Atlantic basin tropical storms and hurricanes '
                                   'only; forecasts for tropical depressions are excluded throughout, '
                                   'because pre-1989 depression forecasts are not available in digital form. '
                                   "NHC's parallel 1989-2025 table that includes depressions gives slightly "
                                   'different levels but the same trend.',
                                   'The sample is homogeneous with the best-track 5-day CLIPER5 model and '
                                   'includes subtropical systems, so the set of verified cases is not '
                                   'identical from year to year.',
                                   'Errors are recomputed each year against the current best-track database '
                                   '(as of 12 May 2026 for this edition), so historical values shift '
                                   'slightly between editions of the table.',
                                   'Sample sizes vary enormously by season (N=3 at 72 h in 1970 vs N=203 at '
                                   '12 h in 2025); quiet seasons are noisy and early-1970s long-lead values '
                                   'rest on a handful of forecasts.',
                                   '36-h forecasts began in 1988; 96- and 120-h forecasts began in 2001.',
                                   '2025 is the first season in which NHC used AI-based model guidance '
                                   'operationally. The official forecast remains a human product, so no row '
                                   'is credited to AI.'],
                       'change2026': '',
                       'domain': 'weather',
                       'forecaster': 'evolving',
                       'forecasterNote': '',
                       'frequency': 'annual',
                       'group': 'nhc-track',
                       'lastPeriod': '',
                       'lead': '120 h',
                       'preTrend': 'Falls about 2.9% a year over 2001-2025 (315 n mi in 2001 to 162 n mi in '
                                   '2025).',
                       'scale': 'log',
                       'seasonal': False,
                       'short': 'NHC track · 120 h',
                       'slug': 'wx-nhc-track-120h',
                       'subtitle': 'Annual mean great-circle error of the National Hurricane Center official '
                                   '(OFCL) track forecast at 120 h lead, Atlantic basin tropical storms and '
                                   'hurricanes (tropical depressions excluded), verified against the NHC '
                                   'best track.',
                       'title': 'NHC Atlantic track forecast error, 120 h',
                       'trendQuality': 'regular',
                       'unit': 'nautical miles',
                       'upstream': ['https://www.nhc.noaa.gov/verification/verify5.shtml',
                                    'https://www.nhc.noaa.gov/verification/pdfs/1970-present_OFCL_ATL_annual_trk_errors_noTDs.pdf',
                                    'https://www.nhc.noaa.gov/verification/',
                                    'https://www.nhc.noaa.gov/verification/pdfs/Verification_2025.pdf']},
 'wx-nhc-track-24h': {'aiExposure': 'low - the series measures the human-issued official forecast; AI model '
                                    'guidance (Google DeepMind) entered NHC operations only in 2025 and beat '
                                    'NHC at 12-72 h that season, so future rows are exposed but no row yet '
                                    'is AI-credited.',
                      'bend': 'Yes - the series is nearly flat through the 1970s and 1980s and then steepens '
                              'sharply around 1990, when global models, satellite data assimilation and '
                              'consensus aids started to drive the official forecast; the rate eases to '
                              'about 2.7% a year after 2010.',
                      'caveats': ['Verification population is Atlantic basin tropical storms and hurricanes '
                                  'only; forecasts for tropical depressions are excluded throughout, because '
                                  "pre-1989 depression forecasts are not available in digital form. NHC's "
                                  'parallel 1989-2025 table that includes depressions gives slightly '
                                  'different levels but the same trend.',
                                  'The sample is homogeneous with the best-track 5-day CLIPER5 model and '
                                  'includes subtropical systems, so the set of verified cases is not '
                                  'identical from year to year.',
                                  'Errors are recomputed each year against the current best-track database '
                                  '(as of 12 May 2026 for this edition), so historical values shift slightly '
                                  'between editions of the table.',
                                  'Sample sizes vary enormously by season (N=3 at 72 h in 1970 vs N=203 at '
                                  '12 h in 2025); quiet seasons are noisy and early-1970s long-lead values '
                                  'rest on a handful of forecasts.',
                                  '36-h forecasts began in 1988; 96- and 120-h forecasts began in 2001.',
                                  '2025 is the first season in which NHC used AI-based model guidance '
                                  'operationally. The official forecast remains a human product, so no row '
                                  'is credited to AI.'],
                      'change2026': '',
                      'domain': 'weather',
                      'forecaster': 'evolving',
                      'forecasterNote': '',
                      'frequency': 'annual',
                      'group': 'nhc-track',
                      'lastPeriod': '',
                      'lead': '24 h',
                      'preTrend': 'Falls about 2.8% a year over 1970-2025 (84 n mi in 1970 to 32 n mi in '
                                  '2025), but the decline is far from uniform: only about 0.8% a year '
                                  '1970-1990, then about 4.3% a year 1990-2010.',
                      'scale': 'log',
                      'seasonal': False,
                      'short': 'NHC track · 24 h',
                      'slug': 'wx-nhc-track-24h',
                      'subtitle': 'Annual mean great-circle error of the National Hurricane Center official '
                                  '(OFCL) track forecast at 24 h lead, Atlantic basin tropical storms and '
                                  'hurricanes (tropical depressions excluded), verified against the NHC best '
                                  'track.',
                      'title': 'NHC Atlantic track forecast error, 24 h',
                      'trendQuality': 'regular',
                      'unit': 'nautical miles',
                      'upstream': ['https://www.nhc.noaa.gov/verification/verify5.shtml',
                                   'https://www.nhc.noaa.gov/verification/pdfs/1970-present_OFCL_ATL_annual_trk_errors_noTDs.pdf',
                                   'https://www.nhc.noaa.gov/verification/',
                                   'https://www.nhc.noaa.gov/verification/pdfs/Verification_2025.pdf']},
 'wx-nhc-track-48h': {'aiExposure': 'low - the series measures the human-issued official forecast; AI model '
                                    'guidance (Google DeepMind) entered NHC operations only in 2025 and beat '
                                    'NHC at 12-72 h that season, so future rows are exposed but no row yet '
                                    'is AI-credited.',
                      'bend': 'Yes - a clear steepening around 1990 (1.6%/yr before, 4.8%/yr after), then a '
                              'slower but still steady 3.1% a year from 2010; 2023 is a visible one-season '
                              'reversal.',
                      'caveats': ['Verification population is Atlantic basin tropical storms and hurricanes '
                                  'only; forecasts for tropical depressions are excluded throughout, because '
                                  "pre-1989 depression forecasts are not available in digital form. NHC's "
                                  'parallel 1989-2025 table that includes depressions gives slightly '
                                  'different levels but the same trend.',
                                  'The sample is homogeneous with the best-track 5-day CLIPER5 model and '
                                  'includes subtropical systems, so the set of verified cases is not '
                                  'identical from year to year.',
                                  'Errors are recomputed each year against the current best-track database '
                                  '(as of 12 May 2026 for this edition), so historical values shift slightly '
                                  'between editions of the table.',
                                  'Sample sizes vary enormously by season (N=3 at 72 h in 1970 vs N=203 at '
                                  '12 h in 2025); quiet seasons are noisy and early-1970s long-lead values '
                                  'rest on a handful of forecasts.',
                                  '36-h forecasts began in 1988; 96- and 120-h forecasts began in 2001.',
                                  '2025 is the first season in which NHC used AI-based model guidance '
                                  'operationally. The official forecast remains a human product, so no row '
                                  'is credited to AI.'],
                      'change2026': '',
                      'domain': 'weather',
                      'forecaster': 'evolving',
                      'forecasterNote': '',
                      'frequency': 'annual',
                      'group': 'nhc-track',
                      'lastPeriod': '',
                      'lead': '48 h',
                      'preTrend': 'Falls about 3.4% a year over 1970-2025 (186 n mi in 1970 to 53 n mi in '
                                  '2025); about 1.6% a year 1970-1990 and about 4.8% a year 1990-2010.',
                      'scale': 'log',
                      'seasonal': False,
                      'short': 'NHC track · 48 h',
                      'slug': 'wx-nhc-track-48h',
                      'subtitle': 'Annual mean great-circle error of the National Hurricane Center official '
                                  '(OFCL) track forecast at 48 h lead, Atlantic basin tropical storms and '
                                  'hurricanes (tropical depressions excluded), verified against the NHC best '
                                  'track.',
                      'title': 'NHC Atlantic track forecast error, 48 h',
                      'trendQuality': 'regular',
                      'unit': 'nautical miles',
                      'upstream': ['https://www.nhc.noaa.gov/verification/verify5.shtml',
                                   'https://www.nhc.noaa.gov/verification/pdfs/1970-present_OFCL_ATL_annual_trk_errors_noTDs.pdf',
                                   'https://www.nhc.noaa.gov/verification/',
                                   'https://www.nhc.noaa.gov/verification/pdfs/Verification_2025.pdf']},
 'wx-nhc-track-72h': {'aiExposure': 'low - the series measures the human-issued official forecast; AI model '
                                    'guidance (Google DeepMind) entered NHC operations only in 2025 and beat '
                                    'NHC at 12-72 h that season, so future rows are exposed but no row yet '
                                    'is AI-credited.',
                      'bend': 'Yes - same shape as the shorter leads: flat-ish to 1990, steepest 1990-2010 '
                              'at about 4.9% a year, then about 2.7% a year since 2010.',
                      'caveats': ['Verification population is Atlantic basin tropical storms and hurricanes '
                                  'only; forecasts for tropical depressions are excluded throughout, because '
                                  "pre-1989 depression forecasts are not available in digital form. NHC's "
                                  'parallel 1989-2025 table that includes depressions gives slightly '
                                  'different levels but the same trend.',
                                  'The sample is homogeneous with the best-track 5-day CLIPER5 model and '
                                  'includes subtropical systems, so the set of verified cases is not '
                                  'identical from year to year.',
                                  'Errors are recomputed each year against the current best-track database '
                                  '(as of 12 May 2026 for this edition), so historical values shift slightly '
                                  'between editions of the table.',
                                  'Sample sizes vary enormously by season (N=3 at 72 h in 1970 vs N=203 at '
                                  '12 h in 2025); quiet seasons are noisy and early-1970s long-lead values '
                                  'rest on a handful of forecasts.',
                                  '36-h forecasts began in 1988; 96- and 120-h forecasts began in 2001.',
                                  '2025 is the first season in which NHC used AI-based model guidance '
                                  'operationally. The official forecast remains a human product, so no row '
                                  'is credited to AI.'],
                      'change2026': '',
                      'domain': 'weather',
                      'forecaster': 'evolving',
                      'forecasterNote': '',
                      'frequency': 'annual',
                      'group': 'nhc-track',
                      'lastPeriod': '',
                      'lead': '72 h',
                      'preTrend': 'Falls about 3.4% a year over 1970-2025 (254 n mi in 1970 to 84 n mi in '
                                  '2025); about 1.5% a year 1970-1990 and about 4.9% a year 1990-2010.',
                      'scale': 'log',
                      'seasonal': False,
                      'short': 'NHC track · 72 h',
                      'slug': 'wx-nhc-track-72h',
                      'subtitle': 'Annual mean great-circle error of the National Hurricane Center official '
                                  '(OFCL) track forecast at 72 h lead, Atlantic basin tropical storms and '
                                  'hurricanes (tropical depressions excluded), verified against the NHC best '
                                  'track.',
                      'title': 'NHC Atlantic track forecast error, 72 h',
                      'trendQuality': 'regular',
                      'unit': 'nautical miles',
                      'upstream': ['https://www.nhc.noaa.gov/verification/verify5.shtml',
                                   'https://www.nhc.noaa.gov/verification/pdfs/1970-present_OFCL_ATL_annual_trk_errors_noTDs.pdf',
                                   'https://www.nhc.noaa.gov/verification/',
                                   'https://www.nhc.noaa.gov/verification/pdfs/Verification_2025.pdf']}}


if __name__ == "__main__":
    _compare()
