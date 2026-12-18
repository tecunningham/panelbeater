#!/usr/bin/env python3
"""Offline, deterministic derivation of the macroeconomics series of datasets/forecast-skill
(GROUP `econ`) from archived upstream files in sources/upstream/econ/.

derive(src) -> {slug: series object} in the same structure as an entry of DATA["series"]
in sources/forecast_skill.html (descriptive metadata + points [{t, y, label, credit,
fitted, url}]).  Only the numbers y (and the set of points) are computed here; the
descriptive metadata in SERIES_META (titles, caveats, bend/preTrend prose, ...) is text
copied verbatim from the vendored DATA object, no values are taken from it.

Upstream inputs
  spf/Data_SPF_Error_Statistics_{RGDP_3,UNEMP_1,CPI_1}_AIC.xls  Philadelphia Fed SPF Error
      Statistics data files (median SPF forecast by target quarter at horizons 1-5,
      realisation measures 1-5).  Read with xlrd (BIFF4 worksheet; no stdlib reader).
  weo/WEO_<yyyy-mm>_NGDP_RPCH.json, weo/WEOAGG_<yyyy-mm>_NGDP_RPCH.json  IMF WEO vintages of
      real GDP growth, raw DBnomics API responses (imf.org blocks automated download).

Computations (reproducing the `note` column of the reference series)
  SPF: for each target year, mean over its 4 quarters of |Realiz1 - SPFfor_StepH|
      (Realiz1 = initial release; H=5 four quarters ahead, H=1 current quarter); a year is
      kept only if all 4 quarters have both forecast and realisation.
  IMF (autumn: forecast = October WEO of T-1; spring: April WEO of T-1; actual = April WEO
      of T+1).  Panel = every country with a value for T in both vintages.
      country:  median |actual - forecast|;  mean: unweighted mean of the same.
      rank:     1 - Spearman rho(forecast, actual) (average ranks for ties).
      rel:      median |(a - mean a) - (f - mean f)| (unweighted cross-country means).
      skill:    median |IMF error| / median |naive error| on the panel restricted to
                countries with all of T-6..T-2 in the forecast vintage; naive = mean of
                those 5 years' growth as recorded in the forecast vintage.
      g7:       mean |error| over USA, JPN, DEU, FRA, GBR, ITA, CAN.
      world:    |actual - forecast| for the WEOAGG World aggregate (code 001 / 1).
"""
from __future__ import annotations

import json
import math
import pathlib
import statistics

import xlrd  # needed for the Philadelphia Fed BIFF .xls data files

SPF_URL = "https://www.philadelphiafed.org/surveys-and-data/real-time-data-research/error-statistics"
SPF_SERIES = {
    # slug: (file stem, horizon step)
    "macro-spf-rgdp-1y": ("RGDP_3", 5),
    "macro-spf-rgdp-q1": ("RGDP_3", 1),
    "macro-spf-unemployment-1y": ("UNEMP_1", 5),
    "macro-spf-cpi-1y": ("CPI_1", 5),
}
G7 = ["USA", "JPN", "DEU", "FRA", "GBR", "ITA", "CAN"]
MONTH = {"04": "April", "10": "October"}


def _r(x: float, nd: int = 4) -> float:
    return round(x, nd)


def _pt(t: int, y: float, label: str, url: str) -> dict:
    return {"credit": "human", "fitted": True, "label": label, "t": t, "url": url, "y": y}


# ---------------------------------------------------------------- SPF
def _spf_rows(path: pathlib.Path) -> list[dict]:
    sh = xlrd.open_workbook(str(path), logfile=open("/dev/null", "w")).sheet_by_index(0)
    hdr = sh.row_values(0)
    rows = []
    for r in range(1, sh.nrows):
        d = {}
        for c, h in enumerate(hdr):
            cell = sh.cell(r, c)
            d[h] = None if cell.ctype in (xlrd.XL_CELL_ERROR, xlrd.XL_CELL_EMPTY) else cell.value
        rows.append(d)
    return rows


def _spf(src: pathlib.Path) -> dict[str, list[dict]]:
    out = {}
    for slug, (stem, h) in SPF_SERIES.items():
        rows = _spf_rows(src / "spf" / f"Data_SPF_Error_Statistics_{stem}_AIC.xls")
        by: dict[int, list] = {}
        for d in rows:
            y = int(str(d["Date"])[:4])
            f, a = d[f"SPFfor_Step{h}"], d["Realiz1"]
            by.setdefault(y, []).append(None if f is None or a is None else abs(a - f))
        hl = "4 quarters ahead" if h == 5 else "current quarter"
        pts = []
        for y in sorted(by):
            v = by[y]
            if len(v) == 4 and all(x is not None for x in v):
                pts.append(_pt(y, _r(sum(v) / 4), f"target year {y} (4 quarters, H={h})", SPF_URL))
        out[slug] = pts
    return out


# ---------------------------------------------------------------- IMF WEO
def _weo(src: pathlib.Path, table: str, v: str) -> tuple[dict[str, dict[int, float]], dict[str, str]] | None:
    p = src / "weo" / f"{table}_{v}_NGDP_RPCH.json"
    if not p.exists():
        return None
    doc = json.loads(p.read_bytes())
    pages = doc if isinstance(doc, list) else [doc]
    vals, codes = {}, {}
    for pg in pages:
        for s in pg["series"]["docs"]:
            key = s["dimensions"].get("weo-country") or s["series_code"].split(".")[0]
            vals[key] = {int(per): float(x) for per, x in zip(s["period"], s["value"])
                         if isinstance(x, (int, float)) and not isinstance(x, bool)}
            codes[key] = s["series_code"]
    return vals, codes


def _ranks(x: list[float]) -> list[float]:
    idx = sorted(range(len(x)), key=lambda i: x[i])
    r = [0.0] * len(x)
    i = 0
    while i < len(x):
        j = i
        while j + 1 < len(x) and x[idx[j + 1]] == x[idx[i]]:
            j += 1
        for k in range(i, j + 1):
            r[idx[k]] = (i + j) / 2 + 1
        i = j + 1
    return r


def _pearson(a: list[float], b: list[float]) -> float:
    ma, mb = sum(a) / len(a), sum(b) / len(b)
    sab = sum((x - ma) * (y - mb) for x, y in zip(a, b))
    saa = sum((x - ma) ** 2 for x in a)
    sbb = sum((y - mb) ** 2 for y in b)
    return sab / math.sqrt(saa * sbb)


def _imf(src: pathlib.Path) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}

    def add(slug, t, y, label, url):
        out.setdefault(slug, []).append(_pt(t, _r(y), label, url))

    for season, mon in (("", "10"), ("-spring", "04")):
        last = max(int(p.name.split("_")[1][:4]) for p in (src / "weo").glob("WEO_*_NGDP_RPCH.json"))
        for t in range(2009, last):
            fv, av = f"{t - 1}-{mon}", f"{t + 1}-04"
            F, A = _weo(src, "WEO", fv), _weo(src, "WEO", av)
            if F is None or A is None:
                continue  # vintage missing (no October 2011 WEO in the archive) or not yet published
            F, A = F[0], A[0]
            panel = sorted(c for c in F if c in A and t in F[c] and t in A[c])
            f = [F[c][t] for c in panel]
            a = [A[c][t] for c in panel]
            err = [abs(y - x) for x, y in zip(f, a)]
            lab = f"{MONTH[mon]} {t - 1} WEO forecasts for {t}"
            url = f"https://db.nomics.world/IMF/WEO:{fv}"
            add(f"macro-imf-country{season}-1y", t, statistics.median(err), lab, url)
            if not season:
                add("macro-imf-country-mean-1y", t, sum(err) / len(err), lab, url)
            add(f"macro-imf-country-rank{season}-1y", t, 1 - _pearson(_ranks(f), _ranks(a)), lab, url)
            mf, ma = sum(f) / len(f), sum(a) / len(a)
            add(f"macro-imf-country-rel{season}-1y", t,
                statistics.median([abs((y - ma) - (x - mf)) for x, y in zip(f, a)]), lab, url)
            yrs = range(t - 6, t - 1)
            sp = [c for c in panel if all(yy in F[c] for yy in yrs)]
            ie = [abs(A[c][t] - F[c][t]) for c in sp]
            ne = [abs(A[c][t] - sum(F[c][yy] for yy in yrs) / 5) for c in sp]
            add(f"macro-imf-country-skill{season}-1y", t, statistics.median(ie) / statistics.median(ne), lab, url)
            if not season:
                add("macro-imf-g7-1y", t, sum(abs(A[c][t] - F[c][t]) for c in G7) / 7,
                    f"October {t - 1} WEO forecasts for {t}, 7 G7 economies", url)
            (FA, FAc), (AA, _) = _weo(src, "WEOAGG", fv), _weo(src, "WEOAGG", av)
            wk_f = "001" if "001" in FA else "1"
            wk_a = "001" if "001" in AA else "1"
            add(f"macro-imf-world{season}-1y", t, abs(AA[wk_a][t] - FA[wk_f][t]),
                f"{MONTH[mon]} {t - 1} WEO forecast for {t}",
                f"https://db.nomics.world/IMF/WEOAGG:{fv}/{FAc[wk_f]}")
    return out


def derive(src: pathlib.Path) -> dict[str, object]:
    src = pathlib.Path(src)
    pts = {**_spf(src), **_imf(src)}
    out = {}
    for slug, meta in SERIES_META.items():
        obj = json.loads(json.dumps(meta))
        obj["points"] = sorted(pts.get(slug, []), key=lambda p: p["t"])
        out[slug] = obj
    return out


def _vendored() -> dict[str, dict]:
    html = (pathlib.Path(__file__).resolve().parents[1] / "sources" / "forecast_skill.html").read_text(encoding="utf-8")
    marker = "const DATA = "
    data, _ = json.JSONDecoder().raw_decode(html, html.index(marker) + len(marker))
    return {s["slug"]: s for s in data["series"]}


def _compare() -> None:
    src = pathlib.Path(__file__).resolve().parents[1] / "sources" / "upstream" / "econ"
    new = derive(src)
    old = _vendored()
    print(f"{'slug':36s} {'n_new':>5s} {'n_old':>5s} {'max_abs':>9s} {'max_rel':>9s}  added / removed / label-url diffs")
    for slug in sorted(new):
        np_ = {p["t"]: p for p in new[slug]["points"]}
        op = {p["t"]: p for p in old[slug]["points"]}
        common = sorted(set(np_) & set(op))
        mabs = max((abs(np_[t]["y"] - op[t]["y"]) for t in common), default=float("nan"))
        mrel = max((abs(np_[t]["y"] - op[t]["y"]) / abs(op[t]["y"]) for t in common if op[t]["y"]), default=float("nan"))
        other = sum(1 for t in common for k in ("label", "url", "credit", "fitted") if np_[t][k] != op[t][k])
        print(f"{slug:36s} {len(np_):5d} {len(op):5d} {mabs:9.2g} {mrel:9.2g}  "
              f"+{sorted(set(np_) - set(op))} -{sorted(set(op) - set(np_))} {other}")


# --- descriptive metadata, copied verbatim from the vendored DATA object (text only) ---
SERIES_META: dict[str, dict] = {'macro-imf-country-1y': {'aiExposure': 'none - WEO projections are built up from IMF country '
                                        "desks' judgement and country-team models and signed off "
                                        "through the IMF's internal review process. No "
                                        'machine-learning entrant is credited anywhere in the WEO, '
                                        'and the WEO records nothing about method.',
                          'bend': 'Era means: 2.818 over 2009-2010, 0.907 over 2011-2019, 7.229 in '
                                  '2020, 1.328 over 2021-2024. The shock years stand at 4.6x '
                                  '(2009) and 8.0x (2020) the 2011-2019 mean. Pooling across ~190 '
                                  'countries already halves the shock multiples relative to the '
                                  'world aggregate (8.1x and 14.9x on macro-imf-world-1y), because '
                                  'idiosyncratic country noise averages out while the common '
                                  'global shock does not - that is the whole point of the relative '
                                  'and rank series in this family. Post-pandemic (2021-2024) the '
                                  'median error is running above the 2011-2019 level, so on this '
                                  'measure too the world has got harder, not the forecasters '
                                  'worse. The series begins in 2009 and says nothing about the '
                                  "Great Moderation; for that see the 'spf' group, which runs from "
                                  '1969.',
                          'caveats': ['Forecast error measures how predictable the world was at '
                                      'least as much as how skilful the forecaster was. That is '
                                      'exactly why this family of series exists: the level series '
                                      'still carry the common global shock, the RELATIVE and RANK '
                                      'series strip it out, and the SKILL series divides it out '
                                      'against a fixed naive rule. Read across the family - the '
                                      'shock multiples fall monotonically from 14.9x on the world '
                                      'aggregate to 1.8x on the rank statistic - rather than '
                                      "reading any one series as 'the' answer.",
                                      'Conventions, identical to the macro-imf-world-1y series: '
                                      'forecast = the October (or for the spring variants April) '
                                      'WEO of year T-1; actual = the value for T printed in the '
                                      "April WEO of year T+1, the IMF's first full-year estimate "
                                      'after the year ends.',
                                      'Panel: ALL countries carried in both the forecast vintage '
                                      'and the actual vintage with a value for the target year - '
                                      '180 in 2009 rising to 193 by 2020, n recorded in every '
                                      "row's note. The panel is not fixed; 173 countries are "
                                      'present in all 15 autumn years. Recomputing every series on '
                                      'that balanced panel changes the slopes in the third decimal '
                                      'place and no conclusion (balanced-panel slope and t are '
                                      'quoted in pre_trend for each series).',
                                      'Provenance: imf.org refuses programmatic download of the '
                                      'archived WEO database files, so the vintages were read from '
                                      "DBnomics' mirror of them (dataset IMF/WEO:<yyyy-mm>, "
                                      'indicator NGDP_RPCH, 34 vintages April 2008 to April 2025). '
                                      'DBnomics is a redistribution, not the IMF. Spot checks '
                                      'against published WEO headlines match exactly (October 2019 '
                                      'projected 3.4% world growth for 2020; April 2021 reported '
                                      '-3.3%).',
                                      "Attempt to extend before 2009, and its result: the IMF's "
                                      "April 2025 WEO database page does advertise a 'Historical "
                                      "WEO Forecasts Database (XLSX)' at "
                                      'https://www.imf.org/-/media/files/publications/weo/weo-database/2025/april/weohistorical.xlsx, '
                                      'which would carry country-level forecasts by vintage back '
                                      'to about 1990. That URL, and every variant of it tried, '
                                      'returns HTTP 404 with the body {"error":"Blob not found"} - '
                                      "a broken link on the IMF's side rather than an access "
                                      'block. No workaround was attempted. The series therefore '
                                      'stops at what the mirror carries, which begins with the '
                                      'April 2008 vintage and so with target year 2009.',
                                      'Second source checked and rejected: the OECD Economic '
                                      'Outlook archive on the public OECD SDMX endpoint '
                                      '(sdmx.oecd.org, no key required) carries only editions No '
                                      '114 to No 120, i.e. November 2023 onward - at most two '
                                      'usable target years, not the 1990s. The legacy '
                                      'stats.oecd.org SDMX service that held the older EO vintages '
                                      'now returns 301 and is retired. No macro-oecd-* series was '
                                      'built.',
                                      'A handful of countries dominate the unweighted mean. Across '
                                      'the 15 years the three worst-forecast countries account for '
                                      'an average of 19% of the total absolute error over about '
                                      '190 countries, peaking at 31% in 2013 (South Sudan 45.2, '
                                      'Central African Republic 40.2, Libya 26.1 pp). Libya alone '
                                      'is the worst or second-worst country in six of the fifteen '
                                      'years and reaches 101.2 pp in 2021. Winsorising at the '
                                      '5th/95th percentile cuts the mean substantially (2021: mean '
                                      '3.45, winsorised 2.75, median 1.93 pp) but still tracks the '
                                      'mean rather than the median. I CHOSE THE MEDIAN as the '
                                      'headline cross-sectional statistic (macro-imf-country-1y); '
                                      'the raw mean is published alongside as '
                                      "macro-imf-country-mean-1y, and every row's note of both "
                                      'series carries the median, the raw mean and the 5/95 '
                                      'winsorised mean so the three can be compared directly.',
                                      '2012 has no row: there is no October 2011 WEO vintage in '
                                      'the archive. It is present in the spring variant.',
                                      'Countries are weighted equally: Tuvalu counts as much as '
                                      'China. This is deliberate - the question is how well the '
                                      'IMF forecasts a country, not how well it forecasts world '
                                      'output - but it means the series is dominated numerically '
                                      'by small economies, whose growth is intrinsically more '
                                      'volatile.'],
                          'change2026': '',
                          'domain': 'macroeconomics',
                          'forecaster': 'evolving',
                          'forecasterNote': "The forecaster is the IMF's WEO process, which "
                                            'evolves across the span in staff, models and review; '
                                            'the fixed control is the naive five-year-mean rule, '
                                            'which is held constant by construction and appears as '
                                            'the denominator of macro-imf-country-skill-1y.',
                          'frequency': 'annual',
                          'group': 'imf-weo-country',
                          'lastPeriod': '',
                          'lead': 'about 14 months (October of T-1 for calendar year T)',
                          'preTrend': 'Flat. OLS over 2009-2024 gives -0.0098 pp per year (se '
                                      '0.1021, t = -0.10). On the balanced panel of countries '
                                      'present in every year: -0.0112 per year (t = -0.11). '
                                      'Overall median 1.041.',
                          'scale': 'linear',
                          'seasonal': False,
                          'short': 'IMF countries · median error',
                          'slug': 'macro-imf-country-1y',
                          'subtitle': 'Median across all countries of the absolute error, in '
                                      'percentage points, of the autumn (October) WEO projection '
                                      "of each country's real GDP growth for the following "
                                      'calendar year. Forecast from the October WEO of T-1, actual '
                                      'from the April WEO of T+1, all countries carrying both (n = '
                                      '180 to 193, recorded per row). Target years 2009-2024, 2012 '
                                      'missing.',
                          'title': 'IMF WEO error on next-year GDP growth, median across ~190 '
                                   'countries',
                          'trendQuality': 'regular',
                          'unit': 'percentage points',
                          'upstream': ['https://www.imf.org/en/Publications/SPROLLs/world-economic-outlook-databases',
                                       'https://db.nomics.world/IMF']},
 'macro-imf-country-mean-1y': {'aiExposure': 'none - WEO projections are built up from IMF country '
                                             "desks' judgement and country-team models and signed "
                                             "off through the IMF's internal review process. No "
                                             'machine-learning entrant is credited anywhere in the '
                                             'WEO, and the WEO records nothing about method.',
                               'bend': 'Era means: 3.580 over 2009-2010, 1.841 over 2011-2019, '
                                       '8.992 in 2020, 2.457 over 2021-2024. The shock years stand '
                                       'at 2.7x (2009) and 4.9x (2020) the 2011-2019 mean. The '
                                       'mean is both higher and, paradoxically, LESS spiked by the '
                                       'global shocks than the median (2.7x and 4.9x against 4.6x '
                                       'and 8.0x), because in normal years the mean is already '
                                       'inflated by a handful of war and collapse cases that have '
                                       'nothing to do with the global cycle. That is an argument '
                                       'for reading the median series, not this one, as the '
                                       'measure of ordinary forecastability. The series begins in '
                                       '2009 and says nothing about the Great Moderation; for that '
                                       "see the 'spf' group, which runs from 1969.",
                               'caveats': ['Forecast error measures how predictable the world was '
                                           'at least as much as how skilful the forecaster was. '
                                           'That is exactly why this family of series exists: the '
                                           'level series still carry the common global shock, the '
                                           'RELATIVE and RANK series strip it out, and the SKILL '
                                           'series divides it out against a fixed naive rule. Read '
                                           'across the family - the shock multiples fall '
                                           'monotonically from 14.9x on the world aggregate to '
                                           '1.8x on the rank statistic - rather than reading any '
                                           "one series as 'the' answer.",
                                           'A handful of countries dominate the unweighted mean. '
                                           'Across the 15 years the three worst-forecast countries '
                                           'account for an average of 19% of the total absolute '
                                           'error over about 190 countries, peaking at 31% in 2013 '
                                           '(South Sudan 45.2, Central African Republic 40.2, '
                                           'Libya 26.1 pp). Libya alone is the worst or '
                                           'second-worst country in six of the fifteen years and '
                                           'reaches 101.2 pp in 2021. Winsorising at the 5th/95th '
                                           'percentile cuts the mean substantially (2021: mean '
                                           '3.45, winsorised 2.75, median 1.93 pp) but still '
                                           'tracks the mean rather than the median. I CHOSE THE '
                                           'MEDIAN as the headline cross-sectional statistic '
                                           '(macro-imf-country-1y); the raw mean is published '
                                           'alongside as macro-imf-country-mean-1y, and every '
                                           "row's note of both series carries the median, the raw "
                                           'mean and the 5/95 winsorised mean so the three can be '
                                           'compared directly.',
                                           'Conventions, identical to the macro-imf-world-1y '
                                           'series: forecast = the October (or for the spring '
                                           'variants April) WEO of year T-1; actual = the value '
                                           "for T printed in the April WEO of year T+1, the IMF's "
                                           'first full-year estimate after the year ends.',
                                           'Panel: ALL countries carried in both the forecast '
                                           'vintage and the actual vintage with a value for the '
                                           'target year - 180 in 2009 rising to 193 by 2020, n '
                                           "recorded in every row's note. The panel is not fixed; "
                                           '173 countries are present in all 15 autumn years. '
                                           'Recomputing every series on that balanced panel '
                                           'changes the slopes in the third decimal place and no '
                                           'conclusion (balanced-panel slope and t are quoted in '
                                           'pre_trend for each series).',
                                           'Provenance: imf.org refuses programmatic download of '
                                           'the archived WEO database files, so the vintages were '
                                           "read from DBnomics' mirror of them (dataset "
                                           'IMF/WEO:<yyyy-mm>, indicator NGDP_RPCH, 34 vintages '
                                           'April 2008 to April 2025). DBnomics is a '
                                           'redistribution, not the IMF. Spot checks against '
                                           'published WEO headlines match exactly (October 2019 '
                                           'projected 3.4% world growth for 2020; April 2021 '
                                           'reported -3.3%).',
                                           'Attempt to extend before 2009, and its result: the '
                                           "IMF's April 2025 WEO database page does advertise a "
                                           "'Historical WEO Forecasts Database (XLSX)' at "
                                           'https://www.imf.org/-/media/files/publications/weo/weo-database/2025/april/weohistorical.xlsx, '
                                           'which would carry country-level forecasts by vintage '
                                           'back to about 1990. That URL, and every variant of it '
                                           'tried, returns HTTP 404 with the body {"error":"Blob '
                                           'not found"} - a broken link on the IMF\'s side rather '
                                           'than an access block. No workaround was attempted. The '
                                           'series therefore stops at what the mirror carries, '
                                           'which begins with the April 2008 vintage and so with '
                                           'target year 2009.',
                                           'Second source checked and rejected: the OECD Economic '
                                           'Outlook archive on the public OECD SDMX endpoint '
                                           '(sdmx.oecd.org, no key required) carries only editions '
                                           'No 114 to No 120, i.e. November 2023 onward - at most '
                                           'two usable target years, not the 1990s. The legacy '
                                           'stats.oecd.org SDMX service that held the older EO '
                                           'vintages now returns 301 and is retired. No '
                                           'macro-oecd-* series was built.',
                                           '2012 has no row: there is no October 2011 WEO vintage '
                                           'in the archive.',
                                           'Countries are weighted equally, so small volatile '
                                           'economies dominate the tail that drives this '
                                           'statistic.'],
                               'change2026': '',
                               'domain': 'macroeconomics',
                               'forecaster': 'evolving',
                               'forecasterNote': "The forecaster is the IMF's WEO process, which "
                                                 'evolves across the span in staff, models and '
                                                 'review; the fixed control is the naive '
                                                 'five-year-mean rule, which is held constant by '
                                                 'construction and appears as the denominator of '
                                                 'macro-imf-country-skill-1y.',
                               'frequency': 'annual',
                               'group': 'imf-weo-country',
                               'lastPeriod': '',
                               'lead': 'about 14 months (October of T-1 for calendar year T)',
                               'preTrend': 'Flat. OLS over 2009-2024 gives +0.0117 pp per year (se '
                                           '0.1142, t = +0.10). On the balanced panel of countries '
                                           'present in every year: -0.0044 per year (t = -0.04). '
                                           'Overall median 1.973.',
                               'scale': 'linear',
                               'seasonal': False,
                               'short': 'IMF countries · mean error',
                               'slug': 'macro-imf-country-mean-1y',
                               'subtitle': 'Unweighted MEAN across all countries of the absolute '
                                           'error, in percentage points, of the autumn WEO '
                                           "projection of each country's real GDP growth for the "
                                           'following calendar year. Same panel, conventions and '
                                           'lead as macro-imf-country-1y; published alongside it '
                                           'so the effect of the extreme tail can be seen. Target '
                                           'years 2009-2024, 2012 missing.',
                               'title': 'IMF WEO error on next-year GDP growth, unweighted mean '
                                        'across ~190 countries',
                               'trendQuality': 'regular',
                               'unit': 'percentage points',
                               'upstream': ['https://www.imf.org/en/Publications/SPROLLs/world-economic-outlook-databases',
                                            'https://db.nomics.world/IMF']},
 'macro-imf-country-rank-1y': {'aiExposure': 'none - WEO projections are built up from IMF country '
                                             "desks' judgement and country-team models and signed "
                                             "off through the IMF's internal review process. No "
                                             'machine-learning entrant is credited anywhere in the '
                                             'WEO, and the WEO records nothing about method.',
                               'bend': 'Era means: 0.340 over 2009-2010, 0.340 over 2011-2019, '
                                       '0.606 in 2020, 0.422 over 2021-2024. The shock years stand '
                                       'at 1.2x (2009) and 1.8x (2020) the 2011-2019 mean. This is '
                                       'the calmest series in the whole dashboard with respect to '
                                       'the shocks: 2009 is only 1.2x the 2011-2019 mean and 2020 '
                                       'only 1.8x, against 14.9x for the world aggregate. Even in '
                                       '2020 the Spearman correlation was 0.39, i.e. the IMF still '
                                       'ranked countries with real information while missing the '
                                       'level by 7 points. The mild upward drift (t = +1.48, not '
                                       'significant) is the only hint anywhere in this work that '
                                       'forecasting might be getting WORSE, and it is not '
                                       'distinguishable from noise. The series begins in 2009 and '
                                       'says nothing about the Great Moderation; for that see the '
                                       "'spf' group, which runs from 1969.",
                               'caveats': ['Forecast error measures how predictable the world was '
                                           'at least as much as how skilful the forecaster was. '
                                           'That is exactly why this family of series exists: the '
                                           'level series still carry the common global shock, the '
                                           'RELATIVE and RANK series strip it out, and the SKILL '
                                           'series divides it out against a fixed naive rule. Read '
                                           'across the family - the shock multiples fall '
                                           'monotonically from 14.9x on the world aggregate to '
                                           '1.8x on the rank statistic - rather than reading any '
                                           "one series as 'the' answer.",
                                           'Conventions, identical to the macro-imf-world-1y '
                                           'series: forecast = the October (or for the spring '
                                           'variants April) WEO of year T-1; actual = the value '
                                           "for T printed in the April WEO of year T+1, the IMF's "
                                           'first full-year estimate after the year ends.',
                                           'Panel: ALL countries carried in both the forecast '
                                           'vintage and the actual vintage with a value for the '
                                           'target year - 180 in 2009 rising to 193 by 2020, n '
                                           "recorded in every row's note. The panel is not fixed; "
                                           '173 countries are present in all 15 autumn years. '
                                           'Recomputing every series on that balanced panel '
                                           'changes the slopes in the third decimal place and no '
                                           'conclusion (balanced-panel slope and t are quoted in '
                                           'pre_trend for each series).',
                                           'Provenance: imf.org refuses programmatic download of '
                                           'the archived WEO database files, so the vintages were '
                                           "read from DBnomics' mirror of them (dataset "
                                           'IMF/WEO:<yyyy-mm>, indicator NGDP_RPCH, 34 vintages '
                                           'April 2008 to April 2025). DBnomics is a '
                                           'redistribution, not the IMF. Spot checks against '
                                           'published WEO headlines match exactly (October 2019 '
                                           'projected 3.4% world growth for 2020; April 2021 '
                                           'reported -3.3%).',
                                           'Attempt to extend before 2009, and its result: the '
                                           "IMF's April 2025 WEO database page does advertise a "
                                           "'Historical WEO Forecasts Database (XLSX)' at "
                                           'https://www.imf.org/-/media/files/publications/weo/weo-database/2025/april/weohistorical.xlsx, '
                                           'which would carry country-level forecasts by vintage '
                                           'back to about 1990. That URL, and every variant of it '
                                           'tried, returns HTTP 404 with the body {"error":"Blob '
                                           'not found"} - a broken link on the IMF\'s side rather '
                                           'than an access block. No workaround was attempted. The '
                                           'series therefore stops at what the mirror carries, '
                                           'which begins with the April 2008 vintage and so with '
                                           'target year 2009.',
                                           'Second source checked and rejected: the OECD Economic '
                                           'Outlook archive on the public OECD SDMX endpoint '
                                           '(sdmx.oecd.org, no key required) carries only editions '
                                           'No 114 to No 120, i.e. November 2023 onward - at most '
                                           'two usable target years, not the 1990s. The legacy '
                                           'stats.oecd.org SDMX service that held the older EO '
                                           'vintages now returns 301 and is retired. No '
                                           'macro-oecd-* series was built.',
                                           'A rank correlation is immune to the common shock but '
                                           'also throws away all information about magnitude: a '
                                           'forecaster who ranked every country perfectly but was '
                                           '10 points too high on all of them would score 0 here. '
                                           'It should be read alongside the level and relative '
                                           'series, never instead of them.',
                                           'Spearman rho is computed with average ranks for ties. '
                                           'Ties are rare in these data (growth is reported to '
                                           'three decimals).',
                                           'With ~190 countries the sampling standard error on rho '
                                           'is roughly 0.07, so year-to-year wobbles of that size '
                                           'are noise.',
                                           '2012 has no row: there is no October 2011 WEO vintage '
                                           'in the archive.'],
                               'change2026': '',
                               'domain': 'macroeconomics',
                               'forecaster': 'evolving',
                               'forecasterNote': "The forecaster is the IMF's WEO process, which "
                                                 'evolves across the span in staff, models and '
                                                 'review; the fixed control is the naive '
                                                 'five-year-mean rule, which is held constant by '
                                                 'construction and appears as the denominator of '
                                                 'macro-imf-country-skill-1y.',
                               'frequency': 'annual',
                               'group': 'imf-weo-country-rank',
                               'lastPeriod': '',
                               'lead': 'about 14 months (October of T-1 for calendar year T)',
                               'preTrend': 'Weakly up. OLS over 2009-2024 gives +0.0080 units per '
                                           'year (se 0.0054, t = +1.48). On the balanced panel of '
                                           'countries present in every year: +0.0060 per year (t = '
                                           '+0.97). Overall median 0.377.',
                               'scale': 'linear',
                               'seasonal': False,
                               'short': 'IMF countries · ranking',
                               'slug': 'macro-imf-country-rank-1y',
                               'subtitle': 'One minus the Spearman rank correlation, across all '
                                           'countries, between the autumn WEO forecast of real GDP '
                                           'growth for the following calendar year and the '
                                           'realised growth. A pure ordering statistic: 0 means '
                                           'the IMF ranked every country correctly, 1 means its '
                                           'ranking carried no information, 2 would be a perfectly '
                                           'inverted ranking. Immune by construction to any common '
                                           'shock that moves every country together. Autumn '
                                           'vintage; target years 2009-2024, 2012 missing.',
                               'title': 'IMF WEO ordering failure on next-year GDP growth across '
                                        '~190 countries',
                               'trendQuality': 'regular',
                               'unit': '1 - Spearman rank correlation',
                               'upstream': ['https://www.imf.org/en/Publications/SPROLLs/world-economic-outlook-databases',
                                            'https://db.nomics.world/IMF']},
 'macro-imf-country-rank-spring-1y': {'aiExposure': 'none - WEO projections are built up from IMF '
                                                    "country desks' judgement and country-team "
                                                    "models and signed off through the IMF's "
                                                    'internal review process. No machine-learning '
                                                    'entrant is credited anywhere in the WEO, and '
                                                    'the WEO records nothing about method.',
                                      'bend': 'Era means: 0.468 over 2009-2010, 0.417 over '
                                              '2011-2019, 0.654 in 2020, 0.512 over 2021-2024. The '
                                              'shock years stand at 1.2x (2009) and 1.6x (2020) '
                                              'the 2011-2019 mean. As calm in the shock years as '
                                              'the autumn rank series (1.2x and 1.6x). The level '
                                              'of ordering failure is consistently about 0.08 '
                                              'higher than at the autumn horizon, which is a clean '
                                              'measure of what six months of information is worth '
                                              'for ranking: the median Spearman correlation '
                                              'improves from roughly 0.55 at the spring horizon to '
                                              'roughly 0.62 at the autumn one. The series begins '
                                              'in 2009 and says nothing about the Great '
                                              "Moderation; for that see the 'spf' group, which "
                                              'runs from 1969.',
                                      'caveats': ['Forecast error measures how predictable the '
                                                  'world was at least as much as how skilful the '
                                                  'forecaster was. That is exactly why this family '
                                                  'of series exists: the level series still carry '
                                                  'the common global shock, the RELATIVE and RANK '
                                                  'series strip it out, and the SKILL series '
                                                  'divides it out against a fixed naive rule. Read '
                                                  'across the family - the shock multiples fall '
                                                  'monotonically from 14.9x on the world aggregate '
                                                  'to 1.8x on the rank statistic - rather than '
                                                  "reading any one series as 'the' answer.",
                                                  'Conventions, identical to the '
                                                  'macro-imf-world-1y series: forecast = the '
                                                  'October (or for the spring variants April) WEO '
                                                  'of year T-1; actual = the value for T printed '
                                                  "in the April WEO of year T+1, the IMF's first "
                                                  'full-year estimate after the year ends.',
                                                  'Panel: ALL countries carried in both the '
                                                  'forecast vintage and the actual vintage with a '
                                                  'value for the target year - 180 in 2009 rising '
                                                  "to 193 by 2020, n recorded in every row's note. "
                                                  'The panel is not fixed; 173 countries are '
                                                  'present in all 15 autumn years. Recomputing '
                                                  'every series on that balanced panel changes the '
                                                  'slopes in the third decimal place and no '
                                                  'conclusion (balanced-panel slope and t are '
                                                  'quoted in pre_trend for each series).',
                                                  'Provenance: imf.org refuses programmatic '
                                                  'download of the archived WEO database files, so '
                                                  "the vintages were read from DBnomics' mirror of "
                                                  'them (dataset IMF/WEO:<yyyy-mm>, indicator '
                                                  'NGDP_RPCH, 34 vintages April 2008 to April '
                                                  '2025). DBnomics is a redistribution, not the '
                                                  'IMF. Spot checks against published WEO '
                                                  'headlines match exactly (October 2019 projected '
                                                  '3.4% world growth for 2020; April 2021 reported '
                                                  '-3.3%).',
                                                  'Attempt to extend before 2009, and its result: '
                                                  "the IMF's April 2025 WEO database page does "
                                                  "advertise a 'Historical WEO Forecasts Database "
                                                  "(XLSX)' at "
                                                  'https://www.imf.org/-/media/files/publications/weo/weo-database/2025/april/weohistorical.xlsx, '
                                                  'which would carry country-level forecasts by '
                                                  'vintage back to about 1990. That URL, and every '
                                                  'variant of it tried, returns HTTP 404 with the '
                                                  'body {"error":"Blob not found"} - a broken link '
                                                  "on the IMF's side rather than an access block. "
                                                  'No workaround was attempted. The series '
                                                  'therefore stops at what the mirror carries, '
                                                  'which begins with the April 2008 vintage and so '
                                                  'with target year 2009.',
                                                  'Second source checked and rejected: the OECD '
                                                  'Economic Outlook archive on the public OECD '
                                                  'SDMX endpoint (sdmx.oecd.org, no key required) '
                                                  'carries only editions No 114 to No 120, i.e. '
                                                  'November 2023 onward - at most two usable '
                                                  'target years, not the 1990s. The legacy '
                                                  'stats.oecd.org SDMX service that held the older '
                                                  'EO vintages now returns 301 and is retired. No '
                                                  'macro-oecd-* series was built.',
                                                  'A rank correlation discards all magnitude '
                                                  'information; read with the level and relative '
                                                  'series.',
                                                  'Average ranks used for ties; sampling standard '
                                                  'error on rho is roughly 0.07 at n ~ 190.',
                                                  'Different lead time from '
                                                  'macro-imf-country-rank-1y; do not pool.'],
                                      'change2026': '',
                                      'domain': 'macroeconomics',
                                      'forecaster': 'evolving',
                                      'forecasterNote': "The forecaster is the IMF's WEO process, "
                                                        'which evolves across the span in staff, '
                                                        'models and review; the fixed control is '
                                                        'the naive five-year-mean rule, which is '
                                                        'held constant by construction and appears '
                                                        'as the denominator of '
                                                        'macro-imf-country-skill-1y.',
                                      'frequency': 'annual',
                                      'group': 'imf-weo-country-rank',
                                      'lastPeriod': '',
                                      'lead': 'about 20 months (April of T-1 for calendar year T)',
                                      'preTrend': 'Weakly up. OLS over 2009-2024 gives +0.0083 '
                                                  'units per year (se 0.0057, t = +1.46). On the '
                                                  'balanced panel of countries present in every '
                                                  'year: +0.0073 per year (t = +1.11). Overall '
                                                  'median 0.448.',
                                      'scale': 'linear',
                                      'seasonal': False,
                                      'short': 'IMF countries · ranking, spring',
                                      'slug': 'macro-imf-country-rank-spring-1y',
                                      'subtitle': 'As macro-imf-country-rank-1y but from the '
                                                  'SPRING (April) WEO of year T-1. One minus the '
                                                  'Spearman rank correlation across countries '
                                                  'between forecast and realised growth. Target '
                                                  'years 2009-2024, complete.',
                                      'title': 'IMF spring WEO ordering failure on next-year GDP '
                                               'growth across ~190 countries',
                                      'trendQuality': 'regular',
                                      'unit': '1 - Spearman rank correlation',
                                      'upstream': ['https://www.imf.org/en/Publications/SPROLLs/world-economic-outlook-databases',
                                                   'https://db.nomics.world/IMF']},
 'macro-imf-country-rel-1y': {'aiExposure': 'none - WEO projections are built up from IMF country '
                                            "desks' judgement and country-team models and signed "
                                            "off through the IMF's internal review process. No "
                                            'machine-learning entrant is credited anywhere in the '
                                            'WEO, and the WEO records nothing about method.',
                              'bend': 'Era means: 1.953 over 2009-2010, 1.094 over 2011-2019, '
                                      '3.370 in 2020, 1.279 over 2021-2024. The shock years stand '
                                      'at 2.3x (2009) and 3.1x (2020) the 2011-2019 mean. This is '
                                      'the headline result of the exercise. Demeaning cuts the '
                                      '2020 spike from 8.0x the 2011-2019 mean to 3.1x, and 2009 '
                                      'from 4.6x to 2.3x: most of what looks like forecast failure '
                                      'in a crisis year is the common shock nobody called, not a '
                                      'loss of ability to rank countries. What survives is still '
                                      'real - 2020 and 2021 are genuinely the two worst years for '
                                      'relative forecasting too, because the pandemic hit '
                                      'tourism-dependent and commodity economies very unevenly - '
                                      'but it is a quarter the size. The series begins in 2009 and '
                                      'says nothing about the Great Moderation; for that see the '
                                      "'spf' group, which runs from 1969.",
                              'caveats': ['Forecast error measures how predictable the world was '
                                          'at least as much as how skilful the forecaster was. '
                                          'That is exactly why this family of series exists: the '
                                          'level series still carry the common global shock, the '
                                          'RELATIVE and RANK series strip it out, and the SKILL '
                                          'series divides it out against a fixed naive rule. Read '
                                          'across the family - the shock multiples fall '
                                          'monotonically from 14.9x on the world aggregate to 1.8x '
                                          'on the rank statistic - rather than reading any one '
                                          "series as 'the' answer.",
                                          'Conventions, identical to the macro-imf-world-1y '
                                          'series: forecast = the October (or for the spring '
                                          'variants April) WEO of year T-1; actual = the value for '
                                          "T printed in the April WEO of year T+1, the IMF's first "
                                          'full-year estimate after the year ends.',
                                          'Panel: ALL countries carried in both the forecast '
                                          'vintage and the actual vintage with a value for the '
                                          'target year - 180 in 2009 rising to 193 by 2020, n '
                                          "recorded in every row's note. The panel is not fixed; "
                                          '173 countries are present in all 15 autumn years. '
                                          'Recomputing every series on that balanced panel changes '
                                          'the slopes in the third decimal place and no conclusion '
                                          '(balanced-panel slope and t are quoted in pre_trend for '
                                          'each series).',
                                          'Provenance: imf.org refuses programmatic download of '
                                          'the archived WEO database files, so the vintages were '
                                          "read from DBnomics' mirror of them (dataset "
                                          'IMF/WEO:<yyyy-mm>, indicator NGDP_RPCH, 34 vintages '
                                          'April 2008 to April 2025). DBnomics is a '
                                          'redistribution, not the IMF. Spot checks against '
                                          'published WEO headlines match exactly (October 2019 '
                                          'projected 3.4% world growth for 2020; April 2021 '
                                          'reported -3.3%).',
                                          'Attempt to extend before 2009, and its result: the '
                                          "IMF's April 2025 WEO database page does advertise a "
                                          "'Historical WEO Forecasts Database (XLSX)' at "
                                          'https://www.imf.org/-/media/files/publications/weo/weo-database/2025/april/weohistorical.xlsx, '
                                          'which would carry country-level forecasts by vintage '
                                          'back to about 1990. That URL, and every variant of it '
                                          'tried, returns HTTP 404 with the body {"error":"Blob '
                                          'not found"} - a broken link on the IMF\'s side rather '
                                          'than an access block. No workaround was attempted. The '
                                          'series therefore stops at what the mirror carries, '
                                          'which begins with the April 2008 vintage and so with '
                                          'target year 2009.',
                                          'Second source checked and rejected: the OECD Economic '
                                          'Outlook archive on the public OECD SDMX endpoint '
                                          '(sdmx.oecd.org, no key required) carries only editions '
                                          'No 114 to No 120, i.e. November 2023 onward - at most '
                                          'two usable target years, not the 1990s. The legacy '
                                          'stats.oecd.org SDMX service that held the older EO '
                                          'vintages now returns 301 and is retired. No '
                                          'macro-oecd-* series was built.',
                                          'The demeaning is UNWEIGHTED (a simple cross-country '
                                          'average, each country counting once), not GDP-weighted. '
                                          'A GDP-weighted demeaning would subtract something close '
                                          'to world growth instead and would give a different, '
                                          'smaller, correction.',
                                          'The forecast side and the actual side are demeaned over '
                                          'the IDENTICAL panel of countries within each year, so '
                                          'the two means are computed on the same set and the '
                                          'demeaning cannot introduce a composition artefact. '
                                          'Because the panel changes between years, the cross-year '
                                          'comparison still carries a small composition effect.',
                                          'Demeaning removes the common shock but not common '
                                          'MIS-FORECASTING of a subgroup: if the IMF were '
                                          'systematically wrong about, say, all oil exporters at '
                                          'once, that would survive here.',
                                          '2012 has no row: there is no October 2011 WEO vintage '
                                          'in the archive.'],
                              'change2026': '',
                              'domain': 'macroeconomics',
                              'forecaster': 'evolving',
                              'forecasterNote': "The forecaster is the IMF's WEO process, which "
                                                'evolves across the span in staff, models and '
                                                'review; the fixed control is the naive '
                                                'five-year-mean rule, which is held constant by '
                                                'construction and appears as the denominator of '
                                                'macro-imf-country-skill-1y.',
                              'frequency': 'annual',
                              'group': 'imf-weo-country-relative',
                              'lastPeriod': '',
                              'lead': 'about 14 months (October of T-1 for calendar year T)',
                              'preTrend': 'Flat. OLS over 2009-2024 gives -0.0148 pp per year (se '
                                          '0.0399, t = -0.37). On the balanced panel of countries '
                                          'present in every year: -0.0154 per year (t = -0.39). '
                                          'Overall median 1.114.',
                              'scale': 'linear',
                              'seasonal': False,
                              'short': 'IMF countries · relative growth',
                              'slug': 'macro-imf-country-rel-1y',
                              'subtitle': 'Median across countries of |relative actual - relative '
                                          'forecast|, in percentage points, where within each '
                                          'target year the forecasts are demeaned by their own '
                                          'UNWEIGHTED cross-country mean and the actuals are '
                                          'separately demeaned by theirs, over an IDENTICAL panel '
                                          'of countries on both sides. Equivalently, the median '
                                          'absolute deviation of country errors from the '
                                          'cross-country mean error. This removes the common '
                                          'global shock and leaves the part that reflects how well '
                                          'the IMF tells countries apart. Autumn vintage; target '
                                          'years 2009-2024, 2012 missing.',
                              'title': 'IMF WEO error on RELATIVE next-year GDP growth, median '
                                       'across ~190 countries',
                              'trendQuality': 'regular',
                              'unit': 'percentage points',
                              'upstream': ['https://www.imf.org/en/Publications/SPROLLs/world-economic-outlook-databases',
                                           'https://db.nomics.world/IMF']},
 'macro-imf-country-rel-spring-1y': {'aiExposure': 'none - WEO projections are built up from IMF '
                                                   "country desks' judgement and country-team "
                                                   "models and signed off through the IMF's "
                                                   'internal review process. No machine-learning '
                                                   'entrant is credited anywhere in the WEO, and '
                                                   'the WEO records nothing about method.',
                                     'bend': 'Era means: 2.022 over 2009-2010, 1.243 over '
                                             '2011-2019, 3.234 in 2020, 1.487 over 2021-2024. The '
                                             'shock years stand at 2.0x (2009) and 2.6x (2020) the '
                                             '2011-2019 mean. Same dampening as the autumn '
                                             'relative series: 2020 falls from 6.6x the 2011-2019 '
                                             'mean on levels to 2.6x once the common shock is '
                                             'removed. The spring-autumn gap on relative error '
                                             '(1.24 against 1.09 pp in 2011-2019, about 14%) is '
                                             'smaller than the gap on level error (about 23%), '
                                             'which suggests the six extra months mostly improve '
                                             "the forecaster's read on the common global component "
                                             'rather than its ability to tell countries apart. The '
                                             'series begins in 2009 and says nothing about the '
                                             "Great Moderation; for that see the 'spf' group, "
                                             'which runs from 1969.',
                                     'caveats': ['Forecast error measures how predictable the '
                                                 'world was at least as much as how skilful the '
                                                 'forecaster was. That is exactly why this family '
                                                 'of series exists: the level series still carry '
                                                 'the common global shock, the RELATIVE and RANK '
                                                 'series strip it out, and the SKILL series '
                                                 'divides it out against a fixed naive rule. Read '
                                                 'across the family - the shock multiples fall '
                                                 'monotonically from 14.9x on the world aggregate '
                                                 'to 1.8x on the rank statistic - rather than '
                                                 "reading any one series as 'the' answer.",
                                                 'Conventions, identical to the macro-imf-world-1y '
                                                 'series: forecast = the October (or for the '
                                                 'spring variants April) WEO of year T-1; actual = '
                                                 'the value for T printed in the April WEO of year '
                                                 "T+1, the IMF's first full-year estimate after "
                                                 'the year ends.',
                                                 'Panel: ALL countries carried in both the '
                                                 'forecast vintage and the actual vintage with a '
                                                 'value for the target year - 180 in 2009 rising '
                                                 "to 193 by 2020, n recorded in every row's note. "
                                                 'The panel is not fixed; 173 countries are '
                                                 'present in all 15 autumn years. Recomputing '
                                                 'every series on that balanced panel changes the '
                                                 'slopes in the third decimal place and no '
                                                 'conclusion (balanced-panel slope and t are '
                                                 'quoted in pre_trend for each series).',
                                                 'Provenance: imf.org refuses programmatic '
                                                 'download of the archived WEO database files, so '
                                                 "the vintages were read from DBnomics' mirror of "
                                                 'them (dataset IMF/WEO:<yyyy-mm>, indicator '
                                                 'NGDP_RPCH, 34 vintages April 2008 to April '
                                                 '2025). DBnomics is a redistribution, not the '
                                                 'IMF. Spot checks against published WEO headlines '
                                                 'match exactly (October 2019 projected 3.4% world '
                                                 'growth for 2020; April 2021 reported -3.3%).',
                                                 'Attempt to extend before 2009, and its result: '
                                                 "the IMF's April 2025 WEO database page does "
                                                 "advertise a 'Historical WEO Forecasts Database "
                                                 "(XLSX)' at "
                                                 'https://www.imf.org/-/media/files/publications/weo/weo-database/2025/april/weohistorical.xlsx, '
                                                 'which would carry country-level forecasts by '
                                                 'vintage back to about 1990. That URL, and every '
                                                 'variant of it tried, returns HTTP 404 with the '
                                                 'body {"error":"Blob not found"} - a broken link '
                                                 "on the IMF's side rather than an access block. "
                                                 'No workaround was attempted. The series '
                                                 'therefore stops at what the mirror carries, '
                                                 'which begins with the April 2008 vintage and so '
                                                 'with target year 2009.',
                                                 'Second source checked and rejected: the OECD '
                                                 'Economic Outlook archive on the public OECD SDMX '
                                                 'endpoint (sdmx.oecd.org, no key required) '
                                                 'carries only editions No 114 to No 120, i.e. '
                                                 'November 2023 onward - at most two usable target '
                                                 'years, not the 1990s. The legacy stats.oecd.org '
                                                 'SDMX service that held the older EO vintages now '
                                                 'returns 301 and is retired. No macro-oecd-* '
                                                 'series was built.',
                                                 'The demeaning is UNWEIGHTED and is computed over '
                                                 'the identical panel on the forecast and the '
                                                 'actual side within each year.',
                                                 'Different lead time from '
                                                 'macro-imf-country-rel-1y; do not pool.'],
                                     'change2026': '',
                                     'domain': 'macroeconomics',
                                     'forecaster': 'evolving',
                                     'forecasterNote': "The forecaster is the IMF's WEO process, "
                                                       'which evolves across the span in staff, '
                                                       'models and review; the fixed control is '
                                                       'the naive five-year-mean rule, which is '
                                                       'held constant by construction and appears '
                                                       'as the denominator of '
                                                       'macro-imf-country-skill-1y.',
                                     'frequency': 'annual',
                                     'group': 'imf-weo-country-relative',
                                     'lastPeriod': '',
                                     'lead': 'about 20 months (April of T-1 for calendar year T)',
                                     'preTrend': 'Flat. OLS over 2009-2024 gives -0.0067 pp per '
                                                 'year (se 0.0351, t = -0.19). On the balanced '
                                                 'panel of countries present in every year: '
                                                 '-0.0123 per year (t = -0.35). Overall median '
                                                 '1.345.',
                                     'scale': 'linear',
                                     'seasonal': False,
                                     'short': 'IMF countries · relative, spring',
                                     'slug': 'macro-imf-country-rel-spring-1y',
                                     'subtitle': 'As macro-imf-country-rel-1y but from the SPRING '
                                                 '(April) WEO of year T-1. Median across countries '
                                                 'of |relative actual - relative forecast|, each '
                                                 'side demeaned by its own unweighted '
                                                 'cross-country mean over an identical panel. '
                                                 'Target years 2009-2024, complete.',
                                     'title': 'IMF spring WEO error on RELATIVE next-year GDP '
                                              'growth, median across ~190 countries',
                                     'trendQuality': 'regular',
                                     'unit': 'percentage points',
                                     'upstream': ['https://www.imf.org/en/Publications/SPROLLs/world-economic-outlook-databases',
                                                  'https://db.nomics.world/IMF']},
 'macro-imf-country-skill-1y': {'aiExposure': 'none - WEO projections are built up from IMF '
                                              "country desks' judgement and country-team models "
                                              "and signed off through the IMF's internal review "
                                              'process. No machine-learning entrant is credited '
                                              'anywhere in the WEO, and the WEO records nothing '
                                              'about method.',
                                'bend': 'Era means: 0.839 over 2009-2010, 0.644 over 2011-2019, '
                                        '1.002 in 2020, 0.614 over 2021-2024. The shock years '
                                        'stand at 1.3x (2009) and 1.6x (2020) the 2011-2019 mean. '
                                        "The 2020 value is 1.00: in the pandemic year the IMF's "
                                        'one-year-ahead country forecasts were, by this measure, '
                                        'exactly as good as assuming each country would grow at '
                                        'its own five-year average - which is to say the forecast '
                                        'added nothing. 2009 and 2010 are next and are effectively '
                                        'tied at 0.84. In every other year the IMF beats the naive '
                                        'rule, by 16% (2010) to 56% (2016). Holding the benchmark '
                                        'fixed does NOT flatten the crisis years away (they are '
                                        'still 1.3x and 1.6x the 2011-2019 mean), which is '
                                        'informative: crises are not merely hard, they are '
                                        'differentially hard for a judgemental forecaster relative '
                                        'to a dumb rule. The series begins in 2009 and says '
                                        'nothing about the Great Moderation; for that see the '
                                        "'spf' group, which runs from 1969.",
                                'caveats': ['Forecast error measures how predictable the world was '
                                            'at least as much as how skilful the forecaster was. '
                                            'That is exactly why this family of series exists: the '
                                            'level series still carry the common global shock, the '
                                            'RELATIVE and RANK series strip it out, and the SKILL '
                                            'series divides it out against a fixed naive rule. '
                                            'Read across the family - the shock multiples fall '
                                            'monotonically from 14.9x on the world aggregate to '
                                            '1.8x on the rank statistic - rather than reading any '
                                            "one series as 'the' answer.",
                                            'The naive rule deliberately uses the five COMPLETED '
                                            "years T-6 to T-2 rather than including the IMF's own "
                                            'estimate for T-1, which in an October T-1 vintage is '
                                            'itself a forecast. Including it would contaminate the '
                                            '"naive" benchmark with IMF judgement. A reviewer who '
                                            'preferred T-5 to T-1 would get a somewhat stronger '
                                            'benchmark and a ratio closer to 1.',
                                            'Ratio of medians, not median of ratios: the latter '
                                            'blows up for countries whose naive error is near '
                                            'zero.',
                                            'Conventions, identical to the macro-imf-world-1y '
                                            'series: forecast = the October (or for the spring '
                                            'variants April) WEO of year T-1; actual = the value '
                                            "for T printed in the April WEO of year T+1, the IMF's "
                                            'first full-year estimate after the year ends.',
                                            'Panel: ALL countries carried in both the forecast '
                                            'vintage and the actual vintage with a value for the '
                                            'target year - 180 in 2009 rising to 193 by 2020, n '
                                            "recorded in every row's note. The panel is not fixed; "
                                            '173 countries are present in all 15 autumn years. '
                                            'Recomputing every series on that balanced panel '
                                            'changes the slopes in the third decimal place and no '
                                            'conclusion (balanced-panel slope and t are quoted in '
                                            'pre_trend for each series).',
                                            'Provenance: imf.org refuses programmatic download of '
                                            'the archived WEO database files, so the vintages were '
                                            "read from DBnomics' mirror of them (dataset "
                                            'IMF/WEO:<yyyy-mm>, indicator NGDP_RPCH, 34 vintages '
                                            'April 2008 to April 2025). DBnomics is a '
                                            'redistribution, not the IMF. Spot checks against '
                                            'published WEO headlines match exactly (October 2019 '
                                            'projected 3.4% world growth for 2020; April 2021 '
                                            'reported -3.3%).',
                                            'Attempt to extend before 2009, and its result: the '
                                            "IMF's April 2025 WEO database page does advertise a "
                                            "'Historical WEO Forecasts Database (XLSX)' at "
                                            'https://www.imf.org/-/media/files/publications/weo/weo-database/2025/april/weohistorical.xlsx, '
                                            'which would carry country-level forecasts by vintage '
                                            'back to about 1990. That URL, and every variant of it '
                                            'tried, returns HTTP 404 with the body {"error":"Blob '
                                            'not found"} - a broken link on the IMF\'s side rather '
                                            'than an access block. No workaround was attempted. '
                                            'The series therefore stops at what the mirror '
                                            'carries, which begins with the April 2008 vintage and '
                                            'so with target year 2009.',
                                            'Second source checked and rejected: the OECD Economic '
                                            'Outlook archive on the public OECD SDMX endpoint '
                                            '(sdmx.oecd.org, no key required) carries only '
                                            'editions No 114 to No 120, i.e. November 2023 onward '
                                            '- at most two usable target years, not the 1990s. The '
                                            'legacy stats.oecd.org SDMX service that held the '
                                            'older EO vintages now returns 301 and is retired. No '
                                            'macro-oecd-* series was built.',
                                            'The denominator panel is one or two countries smaller '
                                            'than the numerator panel in most years (a country '
                                            'needs five years of history), and the numerator is '
                                            'recomputed on that same restricted panel so the ratio '
                                            'is like-for-like; n for this series is the restricted '
                                            'count and is recorded per row.',
                                            '2012 has no row: there is no October 2011 WEO vintage '
                                            'in the archive.'],
                                'change2026': '',
                                'domain': 'macroeconomics',
                                'forecaster': 'evolving',
                                'forecasterNote': "The numerator is the IMF's WEO process, which "
                                                  'evolves; the denominator is a naive rule fixed '
                                                  "by construction (each country's own mean growth "
                                                  'over the five completed years before the '
                                                  'forecast), so this ratio is the closest thing '
                                                  'here to skill net of how hard the year was.',
                                'frequency': 'annual',
                                'group': 'imf-weo-country-skill',
                                'lastPeriod': '',
                                'lead': 'about 14 months (October of T-1 for calendar year T)',
                                'preTrend': 'Weakly down. OLS over 2009-2024 gives -0.0112 ratio '
                                            'points per year (se 0.0080, t = -1.41). On the '
                                            'balanced panel of countries present in every year: '
                                            '-0.0114 per year (t = -1.44). Overall median 0.682. '
                                            'This is the one series in the whole macroeconomics '
                                            'dashboard whose sign and size look like genuine '
                                            'improvement: the IMF went from beating the naive rule '
                                            'by about 16% in 2009 to beating it by 47% in 2024. '
                                            'But t = -1.41 on 15 points is not significance, and '
                                            'the spring variant of the same statistic reaches t = '
                                            '-2.57, so the finding is suggestive and no more.',
                                'scale': 'linear',
                                'seasonal': False,
                                'short': 'IMF countries · vs naive rule',
                                'slug': 'macro-imf-country-skill-1y',
                                'subtitle': 'Median absolute IMF error divided by median absolute '
                                            'error of a FIXED naive forecast on the identical '
                                            'panel of countries and the same target year. The '
                                            'naive forecast for country c in year T is that '
                                            "country's own mean real GDP growth over the five "
                                            'completed years T-6 to T-2, as recorded in the '
                                            'October T-1 vintage, so it uses only information the '
                                            'IMF itself had. Below 1 means the IMF beats the naive '
                                            'rule. Autumn vintage; target years 2009-2024, 2012 '
                                            'missing.',
                                'title': 'IMF WEO error relative to a naive five-year-mean rule, '
                                         'across ~190 countries',
                                'trendQuality': 'regular',
                                'unit': 'ratio (IMF error / naive error)',
                                'upstream': ['https://www.imf.org/en/Publications/SPROLLs/world-economic-outlook-databases',
                                             'https://db.nomics.world/IMF']},
 'macro-imf-country-skill-spring-1y': {'aiExposure': 'none - WEO projections are built up from IMF '
                                                     "country desks' judgement and country-team "
                                                     "models and signed off through the IMF's "
                                                     'internal review process. No machine-learning '
                                                     'entrant is credited anywhere in the WEO, and '
                                                     'the WEO records nothing about method.',
                                       'bend': 'Era means: 1.020 over 2009-2010, 0.759 over '
                                               '2011-2019, 1.031 in 2020, 0.672 over 2021-2024. '
                                               'The shock years stand at 1.2x (2009) and 1.4x '
                                               '(2020) the 2011-2019 mean. At the longer lead the '
                                               'IMF fails to beat the naive rule in two years: '
                                               '2010 (1.10) and 2020 (1.03). Both are years when '
                                               'the naive five-year average happened to be close '
                                               'to right and the IMF was not - in 2010 because the '
                                               'rule still carried pre-crisis growth and the '
                                               'rebound was strong, in 2020 for obvious reasons. '
                                               'Outside 2020 and 2021 the ratio has sat between '
                                               '0.53 and 0.79 since 2014, and the four most recent '
                                               'years average 0.67, which is the clearest sign in '
                                               'these data of a forecaster adding value. The '
                                               'series begins in 2009 and says nothing about the '
                                               "Great Moderation; for that see the 'spf' group, "
                                               'which runs from 1969.',
                                       'caveats': ['Forecast error measures how predictable the '
                                                   'world was at least as much as how skilful the '
                                                   'forecaster was. That is exactly why this '
                                                   'family of series exists: the level series '
                                                   'still carry the common global shock, the '
                                                   'RELATIVE and RANK series strip it out, and the '
                                                   'SKILL series divides it out against a fixed '
                                                   'naive rule. Read across the family - the shock '
                                                   'multiples fall monotonically from 14.9x on the '
                                                   'world aggregate to 1.8x on the rank statistic '
                                                   "- rather than reading any one series as 'the' "
                                                   'answer.',
                                                   'The naive rule uses the five COMPLETED years '
                                                   "T-6 to T-2, excluding the IMF's own estimate "
                                                   'for T-1.',
                                                   'Ratio of medians, not median of ratios.',
                                                   'Conventions, identical to the '
                                                   'macro-imf-world-1y series: forecast = the '
                                                   'October (or for the spring variants April) WEO '
                                                   'of year T-1; actual = the value for T printed '
                                                   "in the April WEO of year T+1, the IMF's first "
                                                   'full-year estimate after the year ends.',
                                                   'Panel: ALL countries carried in both the '
                                                   'forecast vintage and the actual vintage with a '
                                                   'value for the target year - 180 in 2009 rising '
                                                   "to 193 by 2020, n recorded in every row's "
                                                   'note. The panel is not fixed; 173 countries '
                                                   'are present in all 15 autumn years. '
                                                   'Recomputing every series on that balanced '
                                                   'panel changes the slopes in the third decimal '
                                                   'place and no conclusion (balanced-panel slope '
                                                   'and t are quoted in pre_trend for each '
                                                   'series).',
                                                   'Provenance: imf.org refuses programmatic '
                                                   'download of the archived WEO database files, '
                                                   "so the vintages were read from DBnomics' "
                                                   'mirror of them (dataset IMF/WEO:<yyyy-mm>, '
                                                   'indicator NGDP_RPCH, 34 vintages April 2008 to '
                                                   'April 2025). DBnomics is a redistribution, not '
                                                   'the IMF. Spot checks against published WEO '
                                                   'headlines match exactly (October 2019 '
                                                   'projected 3.4% world growth for 2020; April '
                                                   '2021 reported -3.3%).',
                                                   'Attempt to extend before 2009, and its result: '
                                                   "the IMF's April 2025 WEO database page does "
                                                   "advertise a 'Historical WEO Forecasts Database "
                                                   "(XLSX)' at "
                                                   'https://www.imf.org/-/media/files/publications/weo/weo-database/2025/april/weohistorical.xlsx, '
                                                   'which would carry country-level forecasts by '
                                                   'vintage back to about 1990. That URL, and '
                                                   'every variant of it tried, returns HTTP 404 '
                                                   'with the body {"error":"Blob not found"} - a '
                                                   "broken link on the IMF's side rather than an "
                                                   'access block. No workaround was attempted. The '
                                                   'series therefore stops at what the mirror '
                                                   'carries, which begins with the April 2008 '
                                                   'vintage and so with target year 2009.',
                                                   'Second source checked and rejected: the OECD '
                                                   'Economic Outlook archive on the public OECD '
                                                   'SDMX endpoint (sdmx.oecd.org, no key required) '
                                                   'carries only editions No 114 to No 120, i.e. '
                                                   'November 2023 onward - at most two usable '
                                                   'target years, not the 1990s. The legacy '
                                                   'stats.oecd.org SDMX service that held the '
                                                   'older EO vintages now returns 301 and is '
                                                   'retired. No macro-oecd-* series was built.',
                                                   'Different lead time from '
                                                   'macro-imf-country-skill-1y; do not pool.'],
                                       'change2026': '',
                                       'domain': 'macroeconomics',
                                       'forecaster': 'evolving',
                                       'forecasterNote': "The numerator is the IMF's WEO process, "
                                                         'which evolves; the denominator is a '
                                                         'naive rule fixed by construction (each '
                                                         "country's own mean growth over the five "
                                                         'completed years before the forecast), so '
                                                         'this ratio is the closest thing here to '
                                                         'skill net of how hard the year was.',
                                       'frequency': 'annual',
                                       'group': 'imf-weo-country-skill',
                                       'lastPeriod': '',
                                       'lead': 'about 20 months (April of T-1 for calendar year T)',
                                       'preTrend': 'Weakly down. OLS over 2009-2024 gives -0.0202 '
                                                   'ratio points per year (se 0.0079, t = -2.57). '
                                                   'On the balanced panel of countries present in '
                                                   'every year: -0.0215 per year (t = -2.58). '
                                                   'Overall median 0.778. This is the only '
                                                   'nominally significant improvement anywhere in '
                                                   'the macroeconomics dashboard. It rests on 16 '
                                                   'points, it is a ratio whose denominator also '
                                                   'moves, and the autumn version of the same '
                                                   'statistic reaches only t = -1.41, so it should '
                                                   'be treated as suggestive rather than '
                                                   'established.',
                                       'scale': 'linear',
                                       'seasonal': False,
                                       'short': 'IMF countries · vs naive, spring',
                                       'slug': 'macro-imf-country-skill-spring-1y',
                                       'subtitle': 'As macro-imf-country-skill-1y but from the '
                                                   'SPRING (April) WEO of year T-1. Median '
                                                   'absolute IMF error over median absolute error '
                                                   "of the fixed naive rule (each country's own "
                                                   'mean growth over T-6 to T-2 as recorded in the '
                                                   'April T-1 vintage) on the identical panel. '
                                                   'Below 1 means the IMF beats the rule. Target '
                                                   'years 2009-2024, complete.',
                                       'title': 'IMF spring WEO error relative to a naive '
                                                'five-year-mean rule, across ~190 countries',
                                       'trendQuality': 'regular',
                                       'unit': 'ratio (IMF error / naive error)',
                                       'upstream': ['https://www.imf.org/en/Publications/SPROLLs/world-economic-outlook-databases',
                                                    'https://db.nomics.world/IMF']},
 'macro-imf-country-spring-1y': {'aiExposure': 'none - WEO projections are built up from IMF '
                                               "country desks' judgement and country-team models "
                                               "and signed off through the IMF's internal review "
                                               'process. No machine-learning entrant is credited '
                                               'anywhere in the WEO, and the WEO records nothing '
                                               'about method.',
                                 'bend': 'Era means: 3.346 over 2009-2010, 1.120 over 2011-2019, '
                                         '7.400 in 2020, 1.446 over 2021-2024. The shock years '
                                         'stand at 4.2x (2009) and 6.6x (2020) the 2011-2019 mean. '
                                         'Uniformly worse than the autumn view, as a '
                                         'six-month-longer lead should be: 1.12 against 0.91 pp in '
                                         'the calm 2011-2019 decade, about 23% more error for six '
                                         'fewer months of information. In 2020 the gap is 7.40 '
                                         'against 7.23, essentially nothing - six extra months of '
                                         'watching 2019 bought no warning of the pandemic. The '
                                         'series begins in 2009 and says nothing about the Great '
                                         "Moderation; for that see the 'spf' group, which runs "
                                         'from 1969.',
                                 'caveats': ['Forecast error measures how predictable the world '
                                             'was at least as much as how skilful the forecaster '
                                             'was. That is exactly why this family of series '
                                             'exists: the level series still carry the common '
                                             'global shock, the RELATIVE and RANK series strip it '
                                             'out, and the SKILL series divides it out against a '
                                             'fixed naive rule. Read across the family - the shock '
                                             'multiples fall monotonically from 14.9x on the world '
                                             'aggregate to 1.8x on the rank statistic - rather '
                                             "than reading any one series as 'the' answer.",
                                             'Conventions, identical to the macro-imf-world-1y '
                                             'series: forecast = the October (or for the spring '
                                             'variants April) WEO of year T-1; actual = the value '
                                             'for T printed in the April WEO of year T+1, the '
                                             "IMF's first full-year estimate after the year ends.",
                                             'Panel: ALL countries carried in both the forecast '
                                             'vintage and the actual vintage with a value for the '
                                             'target year - 180 in 2009 rising to 193 by 2020, n '
                                             "recorded in every row's note. The panel is not "
                                             'fixed; 173 countries are present in all 15 autumn '
                                             'years. Recomputing every series on that balanced '
                                             'panel changes the slopes in the third decimal place '
                                             'and no conclusion (balanced-panel slope and t are '
                                             'quoted in pre_trend for each series).',
                                             'Provenance: imf.org refuses programmatic download of '
                                             'the archived WEO database files, so the vintages '
                                             "were read from DBnomics' mirror of them (dataset "
                                             'IMF/WEO:<yyyy-mm>, indicator NGDP_RPCH, 34 vintages '
                                             'April 2008 to April 2025). DBnomics is a '
                                             'redistribution, not the IMF. Spot checks against '
                                             'published WEO headlines match exactly (October 2019 '
                                             'projected 3.4% world growth for 2020; April 2021 '
                                             'reported -3.3%).',
                                             'Attempt to extend before 2009, and its result: the '
                                             "IMF's April 2025 WEO database page does advertise a "
                                             "'Historical WEO Forecasts Database (XLSX)' at "
                                             'https://www.imf.org/-/media/files/publications/weo/weo-database/2025/april/weohistorical.xlsx, '
                                             'which would carry country-level forecasts by vintage '
                                             'back to about 1990. That URL, and every variant of '
                                             'it tried, returns HTTP 404 with the body '
                                             '{"error":"Blob not found"} - a broken link on the '
                                             "IMF's side rather than an access block. No "
                                             'workaround was attempted. The series therefore stops '
                                             'at what the mirror carries, which begins with the '
                                             'April 2008 vintage and so with target year 2009.',
                                             'Second source checked and rejected: the OECD '
                                             'Economic Outlook archive on the public OECD SDMX '
                                             'endpoint (sdmx.oecd.org, no key required) carries '
                                             'only editions No 114 to No 120, i.e. November 2023 '
                                             'onward - at most two usable target years, not the '
                                             '1990s. The legacy stats.oecd.org SDMX service that '
                                             'held the older EO vintages now returns 301 and is '
                                             'retired. No macro-oecd-* series was built.',
                                             'A handful of countries dominate the unweighted mean. '
                                             'Across the 15 years the three worst-forecast '
                                             'countries account for an average of 19% of the total '
                                             'absolute error over about 190 countries, peaking at '
                                             '31% in 2013 (South Sudan 45.2, Central African '
                                             'Republic 40.2, Libya 26.1 pp). Libya alone is the '
                                             'worst or second-worst country in six of the fifteen '
                                             'years and reaches 101.2 pp in 2021. Winsorising at '
                                             'the 5th/95th percentile cuts the mean substantially '
                                             '(2021: mean 3.45, winsorised 2.75, median 1.93 pp) '
                                             'but still tracks the mean rather than the median. I '
                                             'CHOSE THE MEDIAN as the headline cross-sectional '
                                             'statistic (macro-imf-country-1y); the raw mean is '
                                             'published alongside as macro-imf-country-mean-1y, '
                                             "and every row's note of both series carries the "
                                             'median, the raw mean and the 5/95 winsorised mean so '
                                             'the three can be compared directly.',
                                             'This series must not be pooled with '
                                             'macro-imf-country-1y: it is a different lead time '
                                             '(about 20 months against about 14).',
                                             '2012 IS present here, because the April 2011 vintage '
                                             'exists in the mirror while the October 2011 one does '
                                             'not.'],
                                 'change2026': '',
                                 'domain': 'macroeconomics',
                                 'forecaster': 'evolving',
                                 'forecasterNote': "The forecaster is the IMF's WEO process, which "
                                                   'evolves across the span in staff, models and '
                                                   'review; the fixed control is the naive '
                                                   'five-year-mean rule, which is held constant by '
                                                   'construction and appears as the denominator of '
                                                   'macro-imf-country-skill-1y.',
                                 'frequency': 'annual',
                                 'group': 'imf-weo-country',
                                 'lastPeriod': '',
                                 'lead': 'about 20 months (April of T-1 for calendar year T)',
                                 'preTrend': 'Flat. OLS over 2009-2024 gives -0.0260 pp per year '
                                             '(se 0.0980, t = -0.27). On the balanced panel of '
                                             'countries present in every year: -0.0287 per year (t '
                                             '= -0.29). Overall median 1.238.',
                                 'scale': 'linear',
                                 'seasonal': False,
                                 'short': 'IMF countries · median, spring',
                                 'slug': 'macro-imf-country-spring-1y',
                                 'subtitle': 'As macro-imf-country-1y but read from the SPRING '
                                             '(April) WEO of year T-1, about six months earlier. '
                                             'Median across all countries of |April T+1 actual - '
                                             'April T-1 forecast| of real GDP growth for T. Target '
                                             'years 2009-2024, complete.',
                                 'title': 'IMF spring WEO error on next-year GDP growth, median '
                                          'across ~190 countries',
                                 'trendQuality': 'regular',
                                 'unit': 'percentage points',
                                 'upstream': ['https://www.imf.org/en/Publications/SPROLLs/world-economic-outlook-databases',
                                              'https://db.nomics.world/IMF']},
 'macro-imf-g7-1y': {'aiExposure': "none - WEO projections are built up from IMF country desks' "
                                   'judgement and country-team models and signed off through the '
                                   "IMF's internal review process. No machine-learning entrant is "
                                   'credited anywhere in the WEO or its database, and the WEO '
                                   'records nothing about method, so an AI contribution would be '
                                   'invisible here rather than demonstrably absent.',
                     'bend': 'Same two-state structure as the world series, with larger shocks '
                             'because country-level growth is more volatile than a PPP-weighted '
                             'world aggregate and errors across the G7 are strongly correlated '
                             'rather than averaging out: era means 2.75 pp over 2009-2010, 0.53 pp '
                             'over 2011-2019, 7.78 pp in 2020, and 1.06 pp over 2021-2024. The '
                             'last of these is twice the 2011-2019 level and includes 2022 at 1.77 '
                             'pp, so on this measure the post-pandemic world is genuinely harder '
                             'to forecast than the 2010s were. No part of the series reaches back '
                             'to the Great Moderation.',
                     'caveats': ['Forecast error measures how predictable the world was at least '
                                 'as much as how skilful the forecaster was. The two values that '
                                 'dominate this series, 2009 and 2020, are a global financial '
                                 'crisis and a pandemic; the quiet 2011-2019 stretch is a quiet '
                                 'decade for world output. A series that does not improve is '
                                 'therefore NOT evidence that forecasters have learned nothing, '
                                 'and a series that does improve would not be evidence that they '
                                 'had. Nothing here separates the predictability of the world from '
                                 'the skill of the forecaster, and this is the single most '
                                 'important caveat on this dashboard.',
                                 '2009 and 2020 are present and were deliberately NOT trimmed. '
                                 'They are the point: the autumn 2008 WEO projected world growth '
                                 'of 3.0% for 2009 and the autumn 2019 WEO projected 3.4% for '
                                 '2020, against outturns of -0.6% and -3.3%. Each is roughly 8x '
                                 'and 15x the 2011-2019 mean error. Any average over this series '
                                 'is a statement about how often a global shock happened in the '
                                 'window, so compare medians and era means, not the mean of the '
                                 'whole series.',
                                 'Short series. The machine-readable WEO vintage archive begins '
                                 'with the April 2008 edition, so the earliest target year is 2009 '
                                 'and there are only 15-16 points. This series therefore CANNOT '
                                 'speak to the Great Moderation (roughly 1984-2007) at all - for '
                                 "that, see the SPF series in the 'spf' group, which run from "
                                 '1969. A 15-point regression has very wide confidence intervals; '
                                 'treat the slopes below as weak evidence.',
                                 'Vintage convention: the actual for target year T is the value '
                                 "for T printed in the APRIL WEO of year T+1 - the IMF's first "
                                 'full-year estimate after the year has ended. This matters '
                                 'because world real GDP growth is a PPP-weighted aggregate whose '
                                 "weights are rebased at each ICP round, so the 'actual' for an "
                                 'old year keeps moving in later vintages for reasons that have '
                                 'nothing to do with the economy. Scoring against the OCTOBER T+1 '
                                 'vintage instead moves individual years by up to 0.27 pp (2013: '
                                 '0.34 against 0.62) and changes none of the conclusions.',
                                 'Provenance: imf.org refuses programmatic download of the '
                                 'archived WEO database files, so the vintages were read from '
                                 "DBnomics' mirror of them (datasets IMF/WEOAGG:<yyyy-mm> for the "
                                 'World aggregate and IMF/WEO:<yyyy-mm> for countries, indicator '
                                 'NGDP_RPCH). DBnomics is a redistribution, not the IMF itself. '
                                 'Spot checks against widely published WEO headlines agree '
                                 'exactly: October 2008 projected 3.0% world growth for 2009 '
                                 '(file: 3.028), October 2019 projected 3.4% for 2020 (file: '
                                 '3.410), April 2021 reported -3.3% for 2020 (file: -3.267).',
                                 '2012 has no row in the autumn series: there is no October 2011 '
                                 'WEO vintage in the archive, so the autumn-of-2011 forecast for '
                                 '2012 could not be read. It is present in the spring series '
                                 '(error 1.36 pp). No value was imputed.',
                                 'G7 errors do not average out: in a global recession all seven '
                                 'miss in the same direction at once, so averaging across seven '
                                 'countries reduces the error far less than seven independent '
                                 'draws would. In 2020 the seven-country mean is 7.78 pp while the '
                                 'single worst country, the United Kingdom, is 11.37 pp - the '
                                 'average is a large number, not a cancelled-out one.',
                                 'Each country is weighted equally, not by GDP, so Canada and '
                                 'Italy count as much as the United States. A GDP-weighted version '
                                 'would track the world series more closely.',
                                 'Country GDP levels are revised and occasionally rebased between '
                                 'the October T-1 forecast vintage and the April T+1 actual. The '
                                 'near-contemporaneous actual convention limits this but does not '
                                 'remove it.'],
                     'change2026': '',
                     'domain': 'macroeconomics',
                     'forecaster': 'evolving',
                     'forecasterNote': "The forecaster is the IMF's WEO process, which evolves "
                                       'across the span; no fixed-method control is included in '
                                       'this series.',
                     'frequency': 'annual',
                     'group': 'imf-weo',
                     'lastPeriod': '',
                     'lead': 'about 14 months (October of T-1 for calendar year T)',
                     'preTrend': 'Flat. OLS gives -0.007 pp per year (se 0.116, t = -0.06) over '
                                 '2009-2024; excluding 2009 and 2020 the sign even turns slightly '
                                 'positive (+0.007 pp per year, t = +0.22) around a mean of 0.76 '
                                 "pp. No improvement in the IMF's one-year-ahead view of the major "
                                 'advanced economies over the span the archive covers.',
                     'scale': 'linear',
                     'seasonal': False,
                     'short': 'IMF G7 GDP · autumn',
                     'slug': 'macro-imf-g7-1y',
                     'subtitle': 'Mean absolute error, in percentage points, across the seven G7 '
                                 'economies (United States, Japan, Germany, France, United '
                                 'Kingdom, Italy, Canada) of the autumn (October) World Economic '
                                 "Outlook's projection of each country's real GDP growth for the "
                                 'following calendar year. Forecast from the October WEO of year '
                                 'T-1, actual from the April WEO of year T+1. Target years '
                                 '2009-2024, 2012 missing. Unlike the world series this IS a mean '
                                 'over a population, of seven.',
                     'title': 'IMF autumn WEO error on next-year G7 GDP growth',
                     'trendQuality': 'regular',
                     'unit': 'percentage points',
                     'upstream': ['https://www.imf.org/en/Publications/SPROLLs/world-economic-outlook-databases',
                                  'https://db.nomics.world/IMF',
                                  'https://ideas.repec.org/p/imf/imfwpa/2018-039.html']},
 'macro-imf-world-1y': {'aiExposure': "none - WEO projections are built up from IMF country desks' "
                                      'judgement and country-team models and signed off through '
                                      "the IMF's internal review process. No machine-learning "
                                      'entrant is credited anywhere in the WEO or its database, '
                                      'and the WEO records nothing about method, so an AI '
                                      'contribution would be invisible here rather than '
                                      'demonstrably absent.',
                        'bend': 'No trend bend, but a clear two-state structure: quiet years '
                                'around 0.45 pp and shocks an order of magnitude bigger. Era means '
                                'are 2.77 pp over 2009-2010, 0.45 pp over 2011-2019 (max 0.76), '
                                '6.68 pp in 2020, and 0.84 pp over 2021-2024. The post-pandemic '
                                'years are running about twice the 2011-2019 level - 2022 (1.47 '
                                'pp, the inflation-and-war year) and 2021 (0.87 pp, the strength '
                                'of the rebound) are both missed by more than anything in '
                                '2011-2019. The series starts in 2009 and so says nothing about '
                                'the Great Moderation; that question is answered by the SPF group, '
                                'where the 1984-2007 stretch is visibly the quietest in a 55-year '
                                'record.',
                        'caveats': ['Forecast error measures how predictable the world was at '
                                    'least as much as how skilful the forecaster was. The two '
                                    'values that dominate this series, 2009 and 2020, are a global '
                                    'financial crisis and a pandemic; the quiet 2011-2019 stretch '
                                    'is a quiet decade for world output. A series that does not '
                                    'improve is therefore NOT evidence that forecasters have '
                                    'learned nothing, and a series that does improve would not be '
                                    'evidence that they had. Nothing here separates the '
                                    'predictability of the world from the skill of the forecaster, '
                                    'and this is the single most important caveat on this '
                                    'dashboard.',
                                    '2009 and 2020 are present and were deliberately NOT trimmed. '
                                    'They are the point: the autumn 2008 WEO projected world '
                                    'growth of 3.0% for 2009 and the autumn 2019 WEO projected '
                                    '3.4% for 2020, against outturns of -0.6% and -3.3%. Each is '
                                    'roughly 8x and 15x the 2011-2019 mean error. Any average over '
                                    'this series is a statement about how often a global shock '
                                    'happened in the window, so compare medians and era means, not '
                                    'the mean of the whole series.',
                                    'Short series. The machine-readable WEO vintage archive begins '
                                    'with the April 2008 edition, so the earliest target year is '
                                    '2009 and there are only 15-16 points. This series therefore '
                                    'CANNOT speak to the Great Moderation (roughly 1984-2007) at '
                                    "all - for that, see the SPF series in the 'spf' group, which "
                                    'run from 1969. A 15-point regression has very wide confidence '
                                    'intervals; treat the slopes below as weak evidence.',
                                    'Vintage convention: the actual for target year T is the value '
                                    "for T printed in the APRIL WEO of year T+1 - the IMF's first "
                                    'full-year estimate after the year has ended. This matters '
                                    'because world real GDP growth is a PPP-weighted aggregate '
                                    "whose weights are rebased at each ICP round, so the 'actual' "
                                    'for an old year keeps moving in later vintages for reasons '
                                    'that have nothing to do with the economy. Scoring against the '
                                    'OCTOBER T+1 vintage instead moves individual years by up to '
                                    '0.27 pp (2013: 0.34 against 0.62) and changes none of the '
                                    'conclusions.',
                                    'Provenance: imf.org refuses programmatic download of the '
                                    'archived WEO database files, so the vintages were read from '
                                    "DBnomics' mirror of them (datasets IMF/WEOAGG:<yyyy-mm> for "
                                    'the World aggregate and IMF/WEO:<yyyy-mm> for countries, '
                                    'indicator NGDP_RPCH). DBnomics is a redistribution, not the '
                                    'IMF itself. Spot checks against widely published WEO '
                                    'headlines agree exactly: October 2008 projected 3.0% world '
                                    'growth for 2009 (file: 3.028), October 2019 projected 3.4% '
                                    'for 2020 (file: 3.410), April 2021 reported -3.3% for 2020 '
                                    '(file: -3.267).',
                                    '2012 has no row in the autumn series: there is no October '
                                    '2011 WEO vintage in the archive, so the autumn-of-2011 '
                                    'forecast for 2012 could not be read. It is present in the '
                                    'spring series (error 1.36 pp). No value was imputed.',
                                    'The World aggregate is PPP-weighted. The market-exchange-rate '
                                    'aggregate (NGDP_RPCHMK) is a different series with different, '
                                    'generally larger, errors, and is not used here.',
                                    'A single absolute error per year is a noisy statistic: unlike '
                                    'the G7 series in this group it is not averaged over anything, '
                                    'so one year tells you almost nothing.',
                                    'On whether recessions are forecast at all (the natural third '
                                    'series here): no dated, countable year-by-year series of '
                                    'recessions-and-whether-they-were-called could be found in '
                                    'machine-readable form, so none was built. The finding exists '
                                    'in the literature as a summary statistic. Loungani (2001, '
                                    'International Journal of Forecasting 17(3), 419-432), '
                                    'evaluating Consensus Forecasts for 1989-1998, found that "the '
                                    'record of failure to predict recessions is virtually '
                                    'unblemished". An, Jalles and Loungani, IMF Working Paper '
                                    'WP/18/39 (March 2018), extend this to 63 countries for '
                                    '1992-2014 and report in their abstract that forecasters "miss '
                                    'the magnitude of the recession by a wide margin until the '
                                    'year is almost over", that revisions in recession years speed '
                                    'up "but not sufficiently to avoid large forecast errors", and '
                                    'that official-sector and private-sector forecasts are '
                                    '"virtually identical; thus, both are equally good at missing '
                                    'recessions". The widely repeated count of roughly 150 '
                                    'recessions with almost none called a year ahead was NOT '
                                    'verifiable from any source reachable here and is deliberately '
                                    'not stated as a number.'],
                        'change2026': '',
                        'domain': 'macroeconomics',
                        'forecaster': 'evolving',
                        'forecasterNote': "The forecaster is the IMF's WEO process, which evolves: "
                                          'country desks, models, management review and the '
                                          "institution's own incentives all change across the "
                                          'span, so this tracks an institution rather than a fixed '
                                          'method.',
                        'frequency': 'annual',
                        'group': 'imf-weo',
                        'lastPeriod': '',
                        'lead': 'about 14 months (October of T-1 for calendar year T)',
                        'preTrend': 'No trend. OLS of absolute error on year over 2009-2024 gives '
                                    '-0.023 pp per year (se 0.101, t = -0.22). Dropping 2009 and '
                                    '2020 leaves it still flat (-0.014 pp per year, t = -0.40) '
                                    'around a mean of 0.68 pp. Over the 15 years for which the '
                                    'archive exists there is no measurable improvement in the '
                                    "IMF's one-year-ahead view of world growth.",
                        'scale': 'linear',
                        'seasonal': False,
                        'short': 'IMF world GDP · autumn',
                        'slug': 'macro-imf-world-1y',
                        'subtitle': 'Absolute error, in percentage points, of the autumn (October) '
                                    "World Economic Outlook's projection of WORLD real GDP growth "
                                    '(PPP-weighted, NGDP_RPCH) for the following calendar year, by '
                                    'target year. Forecast read from the October WEO of year T-1; '
                                    'actual read from the April WEO of year T+1. One number per '
                                    'year, so this is an absolute error, not a mean over a '
                                    'population. Target years 2009-2024, 2012 missing.',
                        'title': 'IMF autumn WEO error on next-year world GDP growth',
                        'trendQuality': 'regular',
                        'unit': 'percentage points',
                        'upstream': ['https://www.imf.org/en/Publications/SPROLLs/world-economic-outlook-databases',
                                     'https://db.nomics.world/IMF',
                                     'https://ideas.repec.org/p/imf/imfwpa/2018-039.html']},
 'macro-imf-world-spring-1y': {'aiExposure': 'none - WEO projections are built up from IMF country '
                                             "desks' judgement and country-team models and signed "
                                             "off through the IMF's internal review process. No "
                                             'machine-learning entrant is credited anywhere in the '
                                             'WEO or its database, and the WEO records nothing '
                                             'about method, so an AI contribution would be '
                                             'invisible here rather than demonstrably absent.',
                               'bend': 'Same two-state shape as the autumn series and uniformly '
                                       'worse, as a six-month-longer lead should be: era means '
                                       '3.75 pp over 2009-2010, 0.70 pp over 2011-2019, 6.88 pp in '
                                       '2020, 0.48 pp over 2021-2024. The gap between the spring '
                                       'and autumn views (0.70 vs 0.45 pp in 2011-2019) is the '
                                       'value of six more months of data in a calm decade - about '
                                       'a third of the error. In 2020 the gap is only 6.88 against '
                                       '6.68: six extra months of watching the world in 2019 '
                                       'bought essentially nothing, because the thing that '
                                       'mattered had not happened yet. After 2020 the ordering '
                                       'reverses (0.48 spring against 0.84 autumn), which on four '
                                       'points is more likely luck than signal.',
                               'caveats': ['Forecast error measures how predictable the world was '
                                           'at least as much as how skilful the forecaster was. '
                                           'The two values that dominate this series, 2009 and '
                                           '2020, are a global financial crisis and a pandemic; '
                                           'the quiet 2011-2019 stretch is a quiet decade for '
                                           'world output. A series that does not improve is '
                                           'therefore NOT evidence that forecasters have learned '
                                           'nothing, and a series that does improve would not be '
                                           'evidence that they had. Nothing here separates the '
                                           'predictability of the world from the skill of the '
                                           'forecaster, and this is the single most important '
                                           'caveat on this dashboard.',
                                           '2009 and 2020 are present and were deliberately NOT '
                                           'trimmed. They are the point: the autumn 2008 WEO '
                                           'projected world growth of 3.0% for 2009 and the autumn '
                                           '2019 WEO projected 3.4% for 2020, against outturns of '
                                           '-0.6% and -3.3%. Each is roughly 8x and 15x the '
                                           '2011-2019 mean error. Any average over this series is '
                                           'a statement about how often a global shock happened in '
                                           'the window, so compare medians and era means, not the '
                                           'mean of the whole series.',
                                           'Short series. The machine-readable WEO vintage archive '
                                           'begins with the April 2008 edition, so the earliest '
                                           'target year is 2009 and there are only 15-16 points. '
                                           'This series therefore CANNOT speak to the Great '
                                           'Moderation (roughly 1984-2007) at all - for that, see '
                                           "the SPF series in the 'spf' group, which run from "
                                           '1969. A 15-point regression has very wide confidence '
                                           'intervals; treat the slopes below as weak evidence.',
                                           'Vintage convention: the actual for target year T is '
                                           'the value for T printed in the APRIL WEO of year T+1 - '
                                           "the IMF's first full-year estimate after the year has "
                                           'ended. This matters because world real GDP growth is a '
                                           'PPP-weighted aggregate whose weights are rebased at '
                                           "each ICP round, so the 'actual' for an old year keeps "
                                           'moving in later vintages for reasons that have nothing '
                                           'to do with the economy. Scoring against the OCTOBER '
                                           'T+1 vintage instead moves individual years by up to '
                                           '0.27 pp (2013: 0.34 against 0.62) and changes none of '
                                           'the conclusions.',
                                           'Provenance: imf.org refuses programmatic download of '
                                           'the archived WEO database files, so the vintages were '
                                           "read from DBnomics' mirror of them (datasets "
                                           'IMF/WEOAGG:<yyyy-mm> for the World aggregate and '
                                           'IMF/WEO:<yyyy-mm> for countries, indicator NGDP_RPCH). '
                                           'DBnomics is a redistribution, not the IMF itself. Spot '
                                           'checks against widely published WEO headlines agree '
                                           'exactly: October 2008 projected 3.0% world growth for '
                                           '2009 (file: 3.028), October 2019 projected 3.4% for '
                                           '2020 (file: 3.410), April 2021 reported -3.3% for 2020 '
                                           '(file: -3.267).',
                                           'The spring and autumn series are NOT the same lead '
                                           'time and must not be pooled: this one is read from the '
                                           'April WEO of T-1 (about 20 months before the end of '
                                           'the target year), the other from the October WEO of '
                                           'T-1 (about 14 months).',
                                           'The actual is taken from an April vintage in both '
                                           'series, so the spring series uses April-published '
                                           'numbers at both ends; this is a coincidence of the '
                                           'convention, not a methodological link.',
                                           'A single absolute error per year, not a mean over a '
                                           'population.'],
                               'change2026': '',
                               'domain': 'macroeconomics',
                               'forecaster': 'evolving',
                               'forecasterNote': "The forecaster is the IMF's WEO process, which "
                                                 'evolves across the span in staff, models and '
                                                 'review.',
                               'frequency': 'annual',
                               'group': 'imf-weo',
                               'lastPeriod': '',
                               'lead': 'about 20 months (April of T-1 for calendar year T)',
                               'preTrend': 'Negative but not distinguishable from flat over the '
                                           'full span: -0.091 pp per year (se 0.101, t = -0.90) '
                                           'over 2009-2024. Dropping 2009 and 2020 it becomes '
                                           '-0.094 pp per year (t = -2.32) off a 0.81 pp mean, the '
                                           'only nominally significant improvement anywhere in '
                                           'this group - but on 14 points, after discarding the '
                                           'two hardest years, and driven mostly by 2010 and 2012 '
                                           'being early and bad. Treat as suggestive at best.',
                               'scale': 'linear',
                               'seasonal': False,
                               'short': 'IMF world GDP · spring',
                               'slug': 'macro-imf-world-spring-1y',
                               'subtitle': 'Absolute error, in percentage points, of the SPRING '
                                           "(April) World Economic Outlook's projection of WORLD "
                                           'real GDP growth (PPP-weighted, NGDP_RPCH) for the '
                                           'following calendar year, by target year. Forecast read '
                                           'from the April WEO of year T-1, about six months '
                                           'earlier than the autumn series; actual read from the '
                                           'April WEO of year T+1. Target years 2009-2024. '
                                           'Long-horizon contrast to macro-imf-world-1y.',
                               'title': 'IMF spring WEO error on next-year world GDP growth',
                               'trendQuality': 'regular',
                               'unit': 'percentage points',
                               'upstream': ['https://www.imf.org/en/Publications/SPROLLs/world-economic-outlook-databases',
                                            'https://db.nomics.world/IMF',
                                            'https://ideas.repec.org/p/imf/imfwpa/2018-039.html']},
 'macro-spf-cpi-1y': {'aiExposure': 'none - human panel, no credited machine-learning entrant.',
                      'bend': 'The quiet stretch is at the start: mean 1.22 pp over 1995-2007 with '
                              'a maximum of 2.10 pp. Error then rises to 1.55 pp over 2008-2019, '
                              '3.53 pp in 2020-2021 and 2.20 pp over 2022-2024, with four of the '
                              'five worst years in the record being 2008, 2020, 2021 and 2022 - '
                              'the oil shock and the post-pandemic inflation. Medians tell a '
                              'gentler story (1.19 pp before 2008, 1.17 pp 2008-2019, 0.90 pp '
                              '2022-2024), so the deterioration is concentrated in a few years '
                              'rather than spread across the distribution. Excluding 2008, 2009, '
                              '2020 and 2021 the trend is +0.024 pp per year (t = +1.18): still no '
                              'improvement.',
                      'caveats': ['Forecast error measures how predictable the world was, not only '
                                  'how skilful the forecasters were. Every large value in this '
                                  'series sits on an unusual year for the economy itself - 1974, '
                                  '1980-82, 2008-09, 2020-21 - and the quiet 1984-2007 stretch '
                                  'coincides with the Great Moderation, a documented fall in the '
                                  'variance of US output growth. A flat error series is therefore '
                                  'consistent with forecasting methods improving while the thing '
                                  'being forecast got harder, and equally with neither changing. '
                                  'Nothing in these data separates the two.',
                                  'Vintage convention: the actual is the INITIAL (first) release, '
                                  'measure (1) of the five real-time measures the Philadelphia Fed '
                                  'publishes alongside each other (initial release; one, five and '
                                  'nine quarters after initial release; latest vintage). The Fed '
                                  "states it 'takes no strong position' on which is right. The "
                                  "choice matters: for real GDP at H=5 over the Fed's own "
                                  '1985:Q1-2023:Q1 window, MAE is 1.93 against the initial release '
                                  'and 2.15 against the latest vintage, a 11% difference. Initial '
                                  'release was chosen because it is the only measure available on '
                                  'a consistent basis back to 1968 for all four variables, and '
                                  'because it is least contaminated by later benchmark revisions '
                                  'and definitional changes.',
                                  "Shorter span than the rest of the group: the Fed's "
                                  'initial-release CPI realizations begin 1994:Q2, so the annual '
                                  'series starts at target year 1995 and has 30 rows against 51-55 '
                                  'for the other series. SPF CPI projections themselves go back to '
                                  '1981:Q3 and could be scored against later vintages, but that '
                                  'would change the metric mid-series and was not done.',
                                  'CPI is revised only for seasonal factors, so the vintage choice '
                                  'matters much less here than for real GDP - but the available '
                                  'SAMPLE differs sharply by measure (116 quarters on the initial '
                                  "release against 153 on the latest vintage over the Fed's "
                                  'window), so published MAEs across measures are not '
                                  'like-for-like.',
                                  'Each annual point is the mean of only four quarterly absolute '
                                  'errors, so year-to-year movement is noisy even when nothing '
                                  'structural changes. Read eras, not single years.',
                                  'The SPF was run by the American Statistical Association and '
                                  'NBER from 1968:Q4 and taken over by the Federal Reserve Bank of '
                                  'Philadelphia in 1990:Q2. Panel composition and size change '
                                  'throughout (roughly 9 to 50 respondents); the forecast scored '
                                  'here is the cross-sectional MEDIAN, so the series measures '
                                  "consensus accuracy, not any individual's.",
                                  'The Philadelphia Fed paused updates to the SPF Error Statistics '
                                  'files after the 22 August 2025 release, citing the 2025 federal '
                                  'government shutdown, so the underlying file ends with realised '
                                  'data for 2025:Q2 and the annual series stops at target year '
                                  '2024.',
                                  "Verification: recomputing the Fed's own Table 1A from this data "
                                  'file reproduces its published MAE and RMSE to the published two '
                                  'decimal places for every horizon and every one of the five '
                                  'realization measures (e.g. real GDP H=5, initial release, '
                                  '1985:Q1-2023:Q1: MAE 1.93, RMSE 4.31, N=152).'],
                      'change2026': '',
                      'domain': 'macroeconomics',
                      'forecaster': 'evolving',
                      'forecasterNote': 'The forecaster is the SPF consensus, an evolving panel '
                                        'whose membership and methods change across the span.',
                      'frequency': 'annual',
                      'group': 'spf',
                      'lastPeriod': '',
                      'lead': '4 quarters (H=5)',
                      'preTrend': 'Positive, i.e. getting WORSE, though not significantly so: '
                                  '+0.041 pp per year (se 0.026, t = +1.59) over 1995-2024 off a '
                                  '1.61 pp mean. Over the subset that overlaps the Great '
                                  'Moderation, 1995-2007, the upward trend is significant (+0.100 '
                                  'pp per year, t = +3.71), but that is 13 points and is driven by '
                                  'the oil-price years at its end.',
                      'scale': 'linear',
                      'seasonal': False,
                      'short': 'SPF CPI · 1 year',
                      'slug': 'macro-spf-cpi-1y',
                      'subtitle': 'Mean absolute error of the SPF MEDIAN forecast of annualised '
                                  'quarter-over-quarter CPI inflation at a fixed horizon of four '
                                  'quarters ahead (H=5), averaged over the four quarters of each '
                                  'target year. Scored against the initial release. Target years '
                                  '1995-2024 - the span is shorter than the other series in this '
                                  'group because the Philadelphia Fed real-time file carries '
                                  'initial-release CPI actuals only from 1994:Q2.',
                      'title': 'SPF forecast error for US CPI inflation, four quarters ahead',
                      'trendQuality': 'regular',
                      'unit': 'percentage points',
                      'upstream': ['https://www.philadelphiafed.org/surveys-and-data/real-time-data-research/error-statistics',
                                   'https://www.philadelphiafed.org/surveys-and-data/real-time-data-research/survey-of-professional-forecasters',
                                   'https://www.philadelphiafed.org/-/media/FRBP/Assets/Surveys-And-Data/survey-of-professional-forecasters/data-files/RGDP/SPF_Error_Statistics_RGDP_3_AICt.txt']},
 'macro-spf-rgdp-1y': {'aiExposure': 'none - the SPF panel is professional human forecasters at '
                                     'banks, consultancies and research houses; the Philadelphia '
                                     'Fed credits no machine-learning entrant anywhere in these '
                                     'files and its only benchmarks are no-change and '
                                     'autoregressive models. Panelists may use statistical or ML '
                                     'tools privately, but the survey records nothing about '
                                     'method, so an AI contribution would be invisible here rather '
                                     'than absent.',
                       'bend': 'Yes, and it is a level shift rather than a change of slope. Era '
                               'means: 3.52 pp over 1972-1983, 1.43 pp over the Great Moderation '
                               '1984-2007, 1.43 pp over 2008-2019, 10.81 pp in 2020-2021 (2020 '
                               'alone is 18.69 pp), 1.53 pp over 2022-2024. So the Great '
                               'Moderation does show as a quiet stretch - error falls by about 60% '
                               'from the 1970s and its standard deviation falls from 2.14 to 0.57 '
                               '- but it did not end in 2008 as expected: the 2008-2019 mean is '
                               'identical to the Great Moderation mean and its median (0.99) is '
                               'lower, with 2009 (4.31 pp) the only spike. The real break is 2020. '
                               'Dropping the four crisis years 2008, 2009, 2020 and 2021 turns the '
                               'trend significantly negative (-0.048 pp per year, t = -3.79), i.e. '
                               'about 2.6% a year off the 1.82 pp non-crisis mean: outside crises '
                               'the consensus has been slowly getting better, and the flat '
                               'headline is entirely the work of a handful of years nobody saw '
                               'coming.',
                       'caveats': ['Forecast error measures how predictable the world was, not '
                                   'only how skilful the forecasters were. Every large value in '
                                   'this series sits on an unusual year for the economy itself - '
                                   '1974, 1980-82, 2008-09, 2020-21 - and the quiet 1984-2007 '
                                   'stretch coincides with the Great Moderation, a documented fall '
                                   'in the variance of US output growth. A flat error series is '
                                   'therefore consistent with forecasting methods improving while '
                                   'the thing being forecast got harder, and equally with neither '
                                   'changing. Nothing in these data separates the two.',
                                   'Vintage convention: the actual is the INITIAL (first) release, '
                                   'measure (1) of the five real-time measures the Philadelphia '
                                   'Fed publishes alongside each other (initial release; one, five '
                                   'and nine quarters after initial release; latest vintage). The '
                                   "Fed states it 'takes no strong position' on which is right. "
                                   "The choice matters: for real GDP at H=5 over the Fed's own "
                                   '1985:Q1-2023:Q1 window, MAE is 1.93 against the initial '
                                   'release and 2.15 against the latest vintage, a 11% difference. '
                                   'Initial release was chosen because it is the only measure '
                                   'available on a consistent basis back to 1968 for all four '
                                   'variables, and because it is least contaminated by later '
                                   'benchmark revisions and definitional changes.',
                                   'The series is the error at a FIXED four-quarter horizon on '
                                   'quarterly growth rates, not the error on the annual-average '
                                   'growth rate, which is the number usually quoted in press '
                                   'coverage of forecasts. Annual-average errors are smaller '
                                   'because quarterly noise partly cancels.',
                                   'Each annual point is the mean of only four quarterly absolute '
                                   'errors, so year-to-year movement is noisy even when nothing '
                                   'structural changes. Read eras, not single years.',
                                   'The SPF was run by the American Statistical Association and '
                                   'NBER from 1968:Q4 and taken over by the Federal Reserve Bank '
                                   'of Philadelphia in 1990:Q2. Panel composition and size change '
                                   'throughout (roughly 9 to 50 respondents); the forecast scored '
                                   'here is the cross-sectional MEDIAN, so the series measures '
                                   "consensus accuracy, not any individual's.",
                                   'The SPF variable is "Real GNP/GDP": panelists forecast real '
                                   'GNP before 1992 and real GDP after the Bureau of Economic '
                                   "Analysis's 1991-92 switch of headline aggregate. The Fed "
                                   'splices them in one series and so does this one.',
                                   '1975 is missing because the survey of 1974:Q3 produced no '
                                   'usable four-quarter-ahead projection for 1975:Q3; 1995 is '
                                   'missing because no initial-release actual exists for 1995:Q4, '
                                   'the quarter the federal statistical agencies were closed. No '
                                   'value was imputed for either.',
                                   'The Philadelphia Fed paused updates to the SPF Error '
                                   'Statistics files after the 22 August 2025 release, citing the '
                                   '2025 federal government shutdown, so the underlying file ends '
                                   'with realised data for 2025:Q2 and the annual series stops at '
                                   'target year 2024.',
                                   "Verification: recomputing the Fed's own Table 1A from this "
                                   'data file reproduces its published MAE and RMSE to the '
                                   'published two decimal places for every horizon and every one '
                                   'of the five realization measures (e.g. real GDP H=5, initial '
                                   'release, 1985:Q1-2023:Q1: MAE 1.93, RMSE 4.31, N=152).'],
                       'change2026': '',
                       'domain': 'macroeconomics',
                       'forecaster': 'evolving',
                       'forecasterNote': 'The forecaster is the SPF consensus, an evolving panel: '
                                         'membership, panel size (roughly 9 to 50) and forecasting '
                                         'technology all change across the 55 years, so this is '
                                         'not a fixed agent being tracked over time.',
                       'frequency': 'annual',
                       'group': 'spf',
                       'lastPeriod': '',
                       'lead': '4 quarters (H=5)',
                       'preTrend': 'No trend. OLS of annual MAE on year over 1972-2024 gives '
                                   '-0.007 pp per year (se 0.026, t = -0.25): indistinguishable '
                                   'from flat, and the 95% interval (-0.058 to +0.045) excludes '
                                   'any improvement faster than about 2.6% a year off the 2.25 pp '
                                   'mean. Fifty-three years of professional macro forecasting show '
                                   'no measurable gain in one-year-ahead GDP accuracy.',
                       'scale': 'linear',
                       'seasonal': False,
                       'short': 'SPF real GDP · 1 year',
                       'slug': 'macro-spf-rgdp-1y',
                       'subtitle': 'Mean absolute error of the SPF MEDIAN forecast of the '
                                   'annualised quarter-over-quarter growth rate of US real GNP/GDP '
                                   'at a fixed horizon of four quarters ahead (Philadelphia Fed '
                                   'H=5: the forecast for quarter T made in the survey of quarter '
                                   'T-4), averaged over the four quarters of each target year. '
                                   'Scored against the initial (first) release of the actual. '
                                   'Target years 1972-2024.',
                       'title': 'SPF forecast error for US real GDP growth, four quarters ahead',
                       'trendQuality': 'regular',
                       'unit': 'percentage points',
                       'upstream': ['https://www.philadelphiafed.org/surveys-and-data/real-time-data-research/error-statistics',
                                    'https://www.philadelphiafed.org/surveys-and-data/real-time-data-research/survey-of-professional-forecasters',
                                    'https://www.philadelphiafed.org/-/media/FRBP/Assets/Surveys-And-Data/survey-of-professional-forecasters/data-files/RGDP/SPF_Error_Statistics_RGDP_3_AICt.txt']},
 'macro-spf-rgdp-q1': {'aiExposure': 'none - same human panel and same absence of any credited '
                                     'machine-learning entrant as the four-quarter series. If '
                                     'anything in macro forecasting is now machine-assisted it is '
                                     'nowcasting, but the SPF records no method information, so '
                                     'that cannot be read off here.',
                       'bend': 'Same shape as the one-year-ahead series, more muted. Era means: '
                               '1.95 pp 1969-1983, 1.20 pp during the Great Moderation 1984-2007, '
                               '0.86 pp 2008-2019 - the best stretch in the record, and clearly '
                               'better than the Great Moderation - then 4.10 pp in 2020-2021 and '
                               '1.55 pp 2022-2024. Excluding 2008, 2009, 2020 and 2021 the trend '
                               'is -0.019 pp per year (t = -3.21), about 1.4% a year. The nowcast '
                               'improving faster than the one-year forecast is what you would '
                               'expect if better high-frequency data, not better models of the '
                               'economy, is what has actually improved.',
                       'caveats': ['Forecast error measures how predictable the world was, not '
                                   'only how skilful the forecasters were. Every large value in '
                                   'this series sits on an unusual year for the economy itself - '
                                   '1974, 1980-82, 2008-09, 2020-21 - and the quiet 1984-2007 '
                                   'stretch coincides with the Great Moderation, a documented fall '
                                   'in the variance of US output growth. A flat error series is '
                                   'therefore consistent with forecasting methods improving while '
                                   'the thing being forecast got harder, and equally with neither '
                                   'changing. Nothing in these data separates the two.',
                                   'Vintage convention: the actual is the INITIAL (first) release, '
                                   'measure (1) of the five real-time measures the Philadelphia '
                                   'Fed publishes alongside each other (initial release; one, five '
                                   'and nine quarters after initial release; latest vintage). The '
                                   "Fed states it 'takes no strong position' on which is right. "
                                   "The choice matters: for real GDP at H=5 over the Fed's own "
                                   '1985:Q1-2023:Q1 window, MAE is 1.93 against the initial '
                                   'release and 2.15 against the latest vintage, a 11% difference. '
                                   'Initial release was chosen because it is the only measure '
                                   'available on a consistent basis back to 1968 for all four '
                                   'variables, and because it is least contaminated by later '
                                   'benchmark revisions and definitional changes.',
                                   'H=1 is a nowcast, not a pure forecast: surveys close in the '
                                   'middle of the quarter, so panelists already have roughly a '
                                   'month of monthly indicators for the quarter they are '
                                   '"forecasting". Its improvement therefore partly measures the '
                                   'growth of timely monthly data rather than forecasting skill.',
                                   'Each annual point is the mean of only four quarterly absolute '
                                   'errors, so year-to-year movement is noisy even when nothing '
                                   'structural changes. Read eras, not single years.',
                                   'The SPF was run by the American Statistical Association and '
                                   'NBER from 1968:Q4 and taken over by the Federal Reserve Bank '
                                   'of Philadelphia in 1990:Q2. Panel composition and size change '
                                   'throughout (roughly 9 to 50 respondents); the forecast scored '
                                   'here is the cross-sectional MEDIAN, so the series measures '
                                   "consensus accuracy, not any individual's.",
                                   'The SPF variable is "Real GNP/GDP", spliced across the BEA\'s '
                                   '1991-92 switch from GNP to GDP.',
                                   '1995 is missing: no initial-release actual for 1995:Q4, the '
                                   'quarter the federal statistical agencies were closed.',
                                   'The Philadelphia Fed paused updates to the SPF Error '
                                   'Statistics files after the 22 August 2025 release, citing the '
                                   '2025 federal government shutdown, so the underlying file ends '
                                   'with realised data for 2025:Q2 and the annual series stops at '
                                   'target year 2024.',
                                   "Verification: recomputing the Fed's own Table 1A from this "
                                   'data file reproduces its published MAE and RMSE to the '
                                   'published two decimal places for every horizon and every one '
                                   'of the five realization measures (e.g. real GDP H=5, initial '
                                   'release, 1985:Q1-2023:Q1: MAE 1.93, RMSE 4.31, N=152).'],
                       'change2026': '',
                       'domain': 'macroeconomics',
                       'forecaster': 'evolving',
                       'forecasterNote': 'The forecaster is the SPF consensus, an evolving panel '
                                         'whose membership and tools change across the span; the '
                                         "Philadelphia Fed's no-change and autoregressive "
                                         'benchmarks, reported alongside in the same files, are '
                                         'the fixed controls.',
                       'frequency': 'annual',
                       'group': 'spf',
                       'lastPeriod': '',
                       'lead': '0 quarters, nowcast (H=1)',
                       'preTrend': 'Weakly negative and not distinguishable from flat over the '
                                   'full span: -0.009 pp per year (se 0.008, t = -1.13) over '
                                   '1969-2024 off a 1.46 pp mean, i.e. about 0.6% a year. The '
                                   'nowcast is roughly a third more accurate than the '
                                   'four-quarter-ahead forecast (mean 1.46 vs 2.25 pp) but has '
                                   'improved no faster.',
                       'scale': 'linear',
                       'seasonal': False,
                       'short': 'SPF real GDP · nowcast',
                       'slug': 'macro-spf-rgdp-q1',
                       'subtitle': 'Mean absolute error of the SPF MEDIAN forecast of the '
                                   'annualised quarter-over-quarter growth rate of US real GNP/GDP '
                                   'at a fixed horizon of zero quarters (Philadelphia Fed H=1: the '
                                   'forecast for quarter T made in the survey conducted during '
                                   'quarter T, when about one month of that quarter has already '
                                   'happened), averaged over the four quarters of each target '
                                   'year. Scored against the initial (first) release. Target years '
                                   '1969-2024. Short-horizon contrast to macro-spf-rgdp-1y.',
                       'title': 'SPF forecast error for US real GDP growth, current quarter',
                       'trendQuality': 'regular',
                       'unit': 'percentage points',
                       'upstream': ['https://www.philadelphiafed.org/surveys-and-data/real-time-data-research/error-statistics',
                                    'https://www.philadelphiafed.org/surveys-and-data/real-time-data-research/survey-of-professional-forecasters',
                                    'https://www.philadelphiafed.org/-/media/FRBP/Assets/Surveys-And-Data/survey-of-professional-forecasters/data-files/RGDP/SPF_Error_Statistics_RGDP_3_AICt.txt']},
 'macro-spf-unemployment-1y': {'aiExposure': 'none - human panel, no credited machine-learning '
                                             'entrant. The Fed notes that for the unemployment '
                                             'rate a simple autoregressive benchmark augmented '
                                             'with monthly data "rivals" the SPF, which says more '
                                             'about how predictable the series is than about the '
                                             'panel.',
                               'bend': 'The Great Moderation shows clearly and is the only stretch '
                                       'with a significant trend: within 1984-2007 the error falls '
                                       'at -0.015 pp per year (t = -1.83) to a mean of 0.51 pp, '
                                       'against 0.68 pp before 1984. It then rises - 0.64 pp over '
                                       '2008-2019 (2009 alone 3.14 pp), 3.42 pp in 2020-2021 (2020 '
                                       'alone 4.43 pp) - before falling back to 0.41 pp over '
                                       '2022-2024, the lowest era mean in the record. Excluding '
                                       '2008, 2009, 2020 and 2021 the trend is -0.007 pp per year '
                                       '(t = -1.97), about 1.4% a year off the 0.51 pp non-crisis '
                                       'mean. Unemployment is the most forecastable of the four '
                                       'series in normal times and the least forecastable in a '
                                       'recession, because it is a persistent level that only '
                                       'moves sharply when the labour market breaks.',
                               'caveats': ['Forecast error measures how predictable the world was, '
                                           'not only how skilful the forecasters were. Every large '
                                           'value in this series sits on an unusual year for the '
                                           'economy itself - 1974, 1980-82, 2008-09, 2020-21 - and '
                                           'the quiet 1984-2007 stretch coincides with the Great '
                                           'Moderation, a documented fall in the variance of US '
                                           'output growth. A flat error series is therefore '
                                           'consistent with forecasting methods improving while '
                                           'the thing being forecast got harder, and equally with '
                                           'neither changing. Nothing in these data separates the '
                                           'two.',
                                           'Vintage convention: the actual is the INITIAL (first) '
                                           'release, measure (1) of the five real-time measures '
                                           'the Philadelphia Fed publishes alongside each other '
                                           '(initial release; one, five and nine quarters after '
                                           'initial release; latest vintage). The Fed states it '
                                           "'takes no strong position' on which is right. The "
                                           "choice matters: for real GDP at H=5 over the Fed's own "
                                           '1985:Q1-2023:Q1 window, MAE is 1.93 against the '
                                           'initial release and 2.15 against the latest vintage, a '
                                           '11% difference. Initial release was chosen because it '
                                           'is the only measure available on a consistent basis '
                                           'back to 1968 for all four variables, and because it is '
                                           'least contaminated by later benchmark revisions and '
                                           'definitional changes.',
                                           'The unemployment rate is forecast and scored as a '
                                           'LEVEL in percentage points, not a growth rate, so its '
                                           'values are not comparable in magnitude with the real '
                                           'GDP and CPI series in this group even though the unit '
                                           'label is the same.',
                                           'Because it is a slow-moving level, a no-change rule is '
                                           'a strong competitor: the measured error is small in '
                                           'normal times almost by construction, which flatters '
                                           'the series relative to the GDP ones.',
                                           'Each annual point is the mean of only four quarterly '
                                           'absolute errors, so year-to-year movement is noisy '
                                           'even when nothing structural changes. Read eras, not '
                                           'single years.',
                                           'The SPF was run by the American Statistical '
                                           'Association and NBER from 1968:Q4 and taken over by '
                                           'the Federal Reserve Bank of Philadelphia in 1990:Q2. '
                                           'Panel composition and size change throughout (roughly '
                                           '9 to 50 respondents); the forecast scored here is the '
                                           'cross-sectional MEDIAN, so the series measures '
                                           "consensus accuracy, not any individual's.",
                                           '1975 is missing: the survey of 1974:Q3 produced no '
                                           'usable four-quarter-ahead projection for 1975:Q3.',
                                           'The Philadelphia Fed paused updates to the SPF Error '
                                           'Statistics files after the 22 August 2025 release, '
                                           'citing the 2025 federal government shutdown, so the '
                                           'underlying file ends with realised data for 2025:Q2 '
                                           'and the annual series stops at target year 2024.',
                                           "Verification: recomputing the Fed's own Table 1A from "
                                           'this data file reproduces its published MAE and RMSE '
                                           'to the published two decimal places for every horizon '
                                           'and every one of the five realization measures (e.g. '
                                           'real GDP H=5, initial release, 1985:Q1-2023:Q1: MAE '
                                           '1.93, RMSE 4.31, N=152).'],
                               'change2026': '',
                               'domain': 'macroeconomics',
                               'forecaster': 'evolving',
                               'forecasterNote': 'The forecaster is the SPF consensus, an evolving '
                                                 "panel; the Fed's DARM benchmark (an "
                                                 'autoregression augmented with monthly data) is '
                                                 'the fixed control and is reported in the same '
                                                 'files to rival the panel on this variable.',
                               'frequency': 'annual',
                               'group': 'spf',
                               'lastPeriod': '',
                               'lead': '4 quarters (H=5)',
                               'preTrend': 'Slightly positive and not distinguishable from flat: '
                                           '+0.007 pp per year (se 0.007, t = +0.98) over '
                                           '1972-2024 off a 0.68 pp mean. No measurable '
                                           'improvement in 53 years.',
                               'scale': 'linear',
                               'seasonal': False,
                               'short': 'SPF unemployment · 1 year',
                               'slug': 'macro-spf-unemployment-1y',
                               'subtitle': 'Mean absolute error of the SPF MEDIAN forecast of the '
                                           'US civilian unemployment rate (a level, not a growth '
                                           'rate) at a fixed horizon of four quarters ahead (H=5), '
                                           'averaged over the four quarters of each target year. '
                                           'Scored against the initial release. Target years '
                                           '1972-2024.',
                               'title': 'SPF forecast error for the US unemployment rate, four '
                                        'quarters ahead',
                               'trendQuality': 'regular',
                               'unit': 'percentage points',
                               'upstream': ['https://www.philadelphiafed.org/surveys-and-data/real-time-data-research/error-statistics',
                                            'https://www.philadelphiafed.org/surveys-and-data/real-time-data-research/survey-of-professional-forecasters',
                                            'https://www.philadelphiafed.org/-/media/FRBP/Assets/Surveys-And-Data/survey-of-professional-forecasters/data-files/RGDP/SPF_Error_Statistics_RGDP_3_AICt.txt']}}


if __name__ == "__main__":
    _compare()
