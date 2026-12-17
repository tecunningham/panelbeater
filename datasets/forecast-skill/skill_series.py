"""Load the realised forecast-error series under sources/skill/.

One CSV of dated values and one JSON of metadata per series. build.py calls
load_skill_series() and fits the trends. Standard library only.
"""

from __future__ import annotations

import json
import math
import re
from datetime import date
from pathlib import Path

# A series needs at least this many rows to be loaded.
MIN_POINTS = 3


def year_fraction(value: str) -> float:
    """A date as a decimal year: `1987`, `1987-06` and `1987-06-30` all work."""
    parts = [int(part) for part in str(value).strip().split("-")]
    if len(parts) == 1:
        return float(parts[0])
    if len(parts) == 2:
        return parts[0] + (parts[1] - 0.5) / 12
    day = date(*parts[:3])
    return day.year + (day.timetuple().tm_yday - 1) / 365.25


# Each series is sources/skill/<slug>.csv (one row per period) beside
# sources/skill/<slug>.json (what it measures, its lead, caveats, upstream
# links). sources/curation.json holds per-series overrides.
TRENDS = Path(__file__).resolve().parent / "sources"


def _round(value, digits: int = 7):
    """Trim float noise so the inlined JSON stays small and stable.

    Significant digits rather than decimal places: the payload carries both
    0.0000000012 (a clock uncertainty) and 41024320 (a prime's digit count), and
    rounding either to a fixed number of places throws away one or the other.
    """
    if value is None:
        return None
    if isinstance(value, float):
        if not math.isfinite(value):
            return None
        if value == 0:
            return 0
        exponent = math.floor(math.log10(abs(value)))
        rounded = round(value, digits - 1 - exponent)
        return int(rounded) if rounded.is_integer() and abs(rounded) < 1e15 else rounded
    return value


# Panel titles for the small-multiples grid on the skill page, where the full
# title does not fit above a 170-pixel chart. A series may carry its own
# "short" in its metadata; this is the fallback for the ones vendored before
# the grid existed. Presentation only: nothing is computed from these.
SKILL_SHORT = {
    "wx-nhc-track-24h": "NHC track · 24 h",
    "wx-nhc-track-48h": "NHC track · 48 h",
    "wx-nhc-track-72h": "NHC track · 72 h",
    "wx-nhc-track-120h": "NHC track · 120 h",
    "wx-nhc-intensity-24h": "NHC intensity · 24 h",
    "wx-nhc-intensity-48h": "NHC intensity · 48 h",
    "wx-nhc-intensity-72h": "NHC intensity · 72 h",
    "wx-nhc-intensity-120h": "NHC intensity · 120 h",
    "wx-ecmwf-acc-d3": "ECMWF 500 hPa · day 3",
    "wx-ecmwf-acc-d5": "ECMWF 500 hPa · day 5",
    "wx-ecmwf-acc-d7": "ECMWF 500 hPa · day 7",
    "wx-ecmwf-acc-d10": "ECMWF 500 hPa · day 10",
    "elec-polling-error-world": "Polls, 45 countries",
    "elec-polling-error-us": "Polls, US final week",
    "elec-us-pres-gallup": "Gallup final poll",
    "elec-us-pres-aapor": "US national polls (AAPOR)",
    "elec-us-pres-rcp": "RCP final average",
    "elec-generic-ballot": "House generic ballot",
    "med-mimic3-ihm-all": "ICU mortality · MIMIC-III benchmark",
    "med-physionet2012-auc-all": "ICU mortality · PhysioNet 2012",
    "med-physionet2012-rerun-2026": "PhysioNet 2012 · methods rerun",
    "med-ehrshot-operational-all": "EHRSHOT · incl. LLM encoders",
    "med-ehrshot-rerun-2026": "EHRSHOT · methods rerun",
    "med-ehrshot-mean14-best": "EHRSHOT · stated best",
    "med-cvd-thin-women": "Heart risk, UK women · 3 scores",
    "med-cvd-thin-men": "Heart risk, UK men · 3 scores",
    "med-cvd-kpsc-pce-prevent": "Heart risk, US · PCE vs PREVENT",
    "med-cvd-qr4-england-women40": "Heart risk, England · to QR4",
    "med-cvd-qrisk3-qr4-england-women": "Heart risk · QRISK3 vs QR4",
    "med-icu-keegan2012-auroc": "ICU scores, one cohort (2012)",
    "med-icu-keegan2012-brier": "ICU scores, one cohort · Brier",
    "med-icu-kuzniewicz2008-auroc": "ICU scores, one cohort (2008)",
    "med-cardiac-ad2016-auroc": "Cardiac surgery · 3 scores",
    "med-cardiac-ad2016-calib": "Cardiac surgery · calibration",
    "med-sepsis-seymour-icu": "Sepsis criteria · in the ICU",
    "med-sepsis-seymour-nonicu": "Sepsis criteria · outside the ICU",
    "med-sepsis-raith-icu": "Sepsis criteria · ANZ ICUs",
    "med-liver-meld-kim2021": "Liver waitlist · MELD versions",
    "med-af-stroke-friberg2012": "Stroke in AF · CHADS2 versions",
    "med-ews-pimentel2019": "Early warning · NEWS vs NEWS2",
    "med-euroscore-drift-calib": "EuroSCORE calibration drift",
    "elec-sengov-polling-avg": "Senate & governor polls",
    "macro-spf-rgdp-q1": "SPF real GDP · nowcast",
    "macro-spf-rgdp-1y": "SPF real GDP · 1 year",
    "macro-spf-unemployment-1y": "SPF unemployment · 1 year",
    "macro-spf-cpi-1y": "SPF CPI · 1 year",
    "macro-imf-world-1y": "IMF world GDP · autumn",
    "macro-imf-world-spring-1y": "IMF world GDP · spring",
    "macro-imf-g7-1y": "IMF G7 GDP · autumn",
    "macro-imf-country-1y": "IMF countries · median error",
    "macro-imf-country-mean-1y": "IMF countries · mean error",
    "macro-imf-country-spring-1y": "IMF countries · median, spring",
    "macro-imf-country-rel-1y": "IMF countries · relative growth",
    "macro-imf-country-rel-spring-1y": "IMF countries · relative, spring",
    "macro-imf-country-rank-1y": "IMF countries · ranking",
    "macro-imf-country-rank-spring-1y": "IMF countries · ranking, spring",
    "macro-imf-country-skill-1y": "IMF countries · vs naive rule",
    "macro-imf-country-skill-spring-1y": "IMF countries · vs naive, spring",
    "act-le-onsuk-male-10y": "UK life exp., men · 10 y",
    "act-le-onsuk-male-20y": "UK life exp., men · 20 y",
    "act-le-onsuk-female-10y": "UK life exp., women · 10 y",
    "act-le-onsuk-female-20y": "UK life exp., women · 20 y",
    "act-population-onsuk-10y": "UK population · 10 y",
    "act-population-onsuk-20y": "UK population · 20 y",
    "act-ssa-cost-4y": "SSA cost · 4 y",
    "act-ssa-benefits-4y": "SSA benefits · 4 y",
    "sport-football-closing-brier": "Football closing odds",
    "sport-football-odds-brier": "Football pre-match odds",
    "sport-spi-brier": "FiveThirtyEight SPI",
    "sport-nfl-brier": "NFL Elo",
    "sport-nba-brier": "NBA Elo",
    "epi-covid-relwis-1wk": "COVID hub · 1 week",
    "epi-covid-relwis-4wk": "COVID hub · 4 weeks",
    # trends/skill-hf/: the sub-annual series behind forecast-2026.html
    "sport-football-closing-vs-elo-m": "Football closing odds ÷ fixed Elo",
    "sport-football-odds-vs-elo-m": "Football pre-match odds ÷ fixed Elo",
    "sport-football-closing-vs-prematch-m": "Football closing ÷ pre-match odds",
    "sport-football-closing-brier-m": "Football closing odds · Brier",
    "sport-football-odds-brier-m": "Football pre-match odds · Brier",
    "sport-football-elo-brier-m": "Football fixed Elo · Brier",
    "sport-nfl-closing-vs-elo-m": "NFL moneyline ÷ fixed Elo",
    "sport-nfl-closing-brier-m": "NFL moneyline · Brier",
    "sport-nfl-elo-brier-m": "NFL fixed Elo · Brier",
    "sport-nba-closing-vs-elo-m": "NBA moneyline ÷ fixed Elo",
    "sport-nba-closing-brier-m": "NBA moneyline · Brier",
    "sport-nba-elo-brier-m": "NBA fixed Elo · Brier",
    "sport-tennis-closing-brier-m": "Tennis closing odds · Brier",
}


# The sub-annual folder holds families of series that differ in one or two
# slots of the slug (which grid, which lead, which model), so their panel
# titles are built from the slug rather than listed one by one. Presentation
# only, like SKILL_SHORT; a "short" in the series' own metadata still wins.
_GRID = {"be": "Belgium", "ciso": "CAISO", "erco": "ERCOT", "gb": "Britain",
         "isne": "ISO-NE", "miso": "MISO", "nyis": "NYISO", "pjm": "PJM",
         "swpp": "SPP"}


_HUB = {"covidhub": "COVID", "flusight": "FluSight", "rsvhub": "RSV",
        "respicast-ili": "RespiCast"}


_HUB_MODEL = {"ens": "ensemble", "base": "baseline", "googlesai": "Google SAI",
              "deepoutbreak": "DeepOutbreak", "xilabagents": "Xi-lab agents"}


_MACRO_VAR = {"rgdp": "GDP", "cpi": "CPI", "unemployment": "unemp.",
              "corecpi": "core CPI", "pce": "PCE", "corepce": "core PCE"}


_MACRO_LEAD = {"q1": "nowcast", "1y": "1 year"}


_NHC_WHO = {
    "": ("NHC", "NHC"),
    "gdmi": ("GDMI", "GDMI"),
    "ocd5": ("CLIPER5", "SHIFOR5"),
    "ofcl-gdmisample": ("NHC (GDMI set)", "NHC (GDMI set)"),
    "vs-ocd5": ("NHC ÷ CLIPER5", "NHC ÷ SHIFOR5"),
}


def _short_from_slug(slug: str) -> str:
    """A panel title for a slug in one of the sub-annual families, or ""."""
    match = re.fullmatch(r"energy-(load|wind|solar)-(da|naive7|naive48)-([a-z]+)"
                         r"(-asfiled)?(-rel)?-m", slug)
    if match:
        what, kind, grid, asfiled, rel = match.groups()
        where = _GRID.get(grid, grid.upper())
        if kind != "da":
            days = "7-day" if kind == "naive7" else "2-day"
            return f"{where} {what} · {days} persistence"
        if rel:
            return f"{where} {what} ÷ persistence"
        return f"{where} {what}" + (", as filed" if asfiled else " · day ahead")
    match = re.fullmatch(r"epi-(covidhub|flusight|rsvhub|respicast-ili)-([a-z]+)-"
                         r"(wisratio|cov95)-h(\d)-w", slug)
    if match:
        hub, model, metric, lead = match.groups()
        cover = " cover" if metric == "cov95" else ""
        return (f"{_HUB[hub]} {_HUB_MODEL.get(model, model)}{cover}"
                f" · {lead} wk")
    match = re.fullmatch(r"macro-(spf|nochange)-([a-z]+)-(q1|1y)(-rel)?-q", slug)
    if match:
        who, var, lead, rel = match.groups()
        var, lead = _MACRO_VAR.get(var, var), _MACRO_LEAD[lead]
        if rel:
            return f"SPF ÷ no-change · {var} {lead}"
        return f"{'SPF' if who == 'spf' else 'No-change'} {var} · {lead}"
    match = re.fullmatch(r"macro-clevfed-([a-z]+)-m", slug)
    if match:
        return f"Cleveland Fed · {_MACRO_VAR.get(match.group(1), match.group(1))}"
    fixed = {
        "macro-clevfed-cpi-spfdate-q": "Cleveland Fed CPI, SPF date",
        "macro-gdpnow-rgdp-final-q": "GDPNow · final nowcast",
        "macro-gdpnow-rgdp-spfdate-q": "GDPNow, SPF date",
        "macro-nyfed-rgdp-final-q": "NY Fed · final nowcast",
        "macro-stlfed-rgdp-final-q": "St. Louis Fed · final nowcast",
        "macro-spf-cpi-q1-relclevfed-q": "SPF ÷ Cleveland Fed · CPI",
        "macro-spf-rgdp-q1-relgdpnow-q": "SPF ÷ GDPNow · GDP",
        "wx-nws-torwarn-far-m": "Tornado warnings · false alarms",
        "wx-nws-torwarn-leadtime-m": "Tornado warnings · lead time",
        "wx-nws-torwarn-miss-m": "Tornado warnings · missed",
        "wx-clim-rmsanom-m": "500 hPa anomaly size (control)",
        "med-shmi-cstat-m": "NHS mortality models · mean",
        "med-shmi-cstat-median-m": "NHS mortality models · median",
        "fin-sp500-eps-surprise-q": "S&P 500 earnings surprise",
        "fin-sp500-eps-eoq-error-q": "Earnings consensus · quarter end",
        "fin-sp500-eps-soq-error-q": "Earnings consensus · quarter start",
        "fin-sp500-eps-naive-q": "Earnings · same as a year ago",
        "fin-sp500-eps-eoq-rel-q": "Earnings consensus ÷ naive",
        "fin-sp500-eps-beatmiss-q": "Earnings beats minus misses",
        "fin-tbill-fwd3m-m": "T-bill forward · 3 months",
        "fin-tbill-rw3m-m": "T-bill no-change · 3 months",
        "fin-tbill-fwd3m-rel-m": "T-bill forward ÷ no-change",
        "fin-vix-rv-1m-m": "VIX vs realised volatility",
        "fin-vix-naive-1m-m": "Last month's volatility (naive)",
        "fin-sofr-mpt-1q-q": "Options-implied SOFR · 1 quarter",
        "fin-sofr-nochange-1q-q": "SOFR no-change · 1 quarter",
        "swx-swpc-mflare-1d-m": "SWPC flare probability · Brier",
        "swx-persist-mflare-1d-m": "Flare persistence · Brier",
        "swx-clim-mflare-1d-m": "Flare climatology · Brier",
        "judg-fb-llm-super-ratio-overall-m": "Best LLM ÷ superforecasters",
        "judg-fb-llm-super-ratio-dataset-m": "LLM ÷ superforecasters · data qs",
        "judg-fb-llm-super-ratio-market-m": "LLM ÷ superforecasters · markets",
        "judg-fb-baseline-llm-super-ratio-overall-m": "No-tools LLM ÷ superforecasters",
        "judg-fb-top-llm-overall-m": "Best LLM · adjusted Brier",
        "judg-fb-superforecaster-overall-m": "Superforecasters · adj. Brier",
        "judg-fb-public-overall-m": "General public · adj. Brier",
        "judg-fb-release-best-overall-q": "Best LLM by release quarter",
        "judg-fb-release-best-fbrun-overall-q": "Best benchmark-run LLM, by release",
        "judg-fb-release-superforecaster-q": "Superforecasters (reference)",
        "judg-metaculus-pro-lead-over-bots-q": "Metaculus pros' lead over bots",
        "judg-metaculus-topbots-vs-gpt4o-q": "Metaculus top bots ÷ GPT-4o bot",
        "judg-metaculus-cp-logloss-q": "Metaculus community · log loss",
        "judg-kalshi-econ-rps-1d-q": "Kalshi economic releases · RPS",
        "judg-kalshi-econ-brier-1d-q": "Kalshi economic releases · Brier",
        "judg-polymarket-oneoff-brier-1d-m": "Polymarket one-offs · 1 day",
        "judg-polymarket-oneoff-brier-7d-m": "Polymarket one-offs · 7 days",
        "judg-polymarket-brier-1d-m": "Polymarket all markets · 1 day",
        "judg-polymarket-brier-7d-m": "Polymarket all markets · 7 days",
    }
    if slug in fixed:
        return fixed[slug]
    match = re.fullmatch(r"wx-nhc-(track|intensity)-(atl|epac)-"
                         r"(?:(gdmi|ocd5|ofcl-gdmisample|vs-ocd5)-)?(\d+)h-m", slug)
    if match:
        what, basin, variant, lead = match.groups()
        who = _NHC_WHO[variant or ""][0 if what == "track" else 1]
        basin = "Atl" if basin == "atl" else "EPac"
        what = "track" if what == "track" else "int."
        return f"{who} {basin} {what} {lead}h"
    match = re.fullmatch(r"wx-(ifs|aifs|persist)-(rmse|relpersist)-d(\d+)-m", slug)
    if match:
        who, metric, day = match.groups()
        who = {"ifs": "ECMWF physics (IFS)", "aifs": "ECMWF AI (AIFS)",
               "persist": "Persistence"}[who]
        tail = " ÷ persistence" if metric == "relpersist" else ""
        return f"{who}{tail} · day {day}"
    match = re.fullmatch(r"wx-aifs-ifs-ratio-d(\d+)-m", slug)
    if match:
        return f"ECMWF AI ÷ physics · day {match.group(1)}"
    match = re.fullmatch(r"wx-(cmc|ecmwf)-rmseob-d(\d+)-m", slug)
    if match:
        return f"{match.group(1).upper()} vs radiosondes · day {match.group(2)}"
    match = re.fullmatch(r"wx-emc-(gfs|aigfs|ecmwf)-acc-d5-q", slug)
    if match:
        return {"gfs": "GFS", "aigfs": "NOAA AI (AIGFS)",
                "ecmwf": "ECMWF"}[match.group(1)] + " · day 5 (EMC)"
    match = re.fullmatch(r"wx-([a-z]+)-(acc|rmse)(-rel)?-d(\d+)-m", slug)
    if match:
        centre, metric, rel, day = match.groups()
        what = ("500 hPa" if metric == "acc"
                else "RMSE ÷ climatology" if rel else "RMSE")
        return f"{centre.upper()} {what} · day {day}"
    match = re.fullmatch(r"act-(wpp-e0|wpp-imr|onsuk-qx|europop-qx)"
                         r"(?:-(rel|rank|naive|skill|chgskill))?-(\d+)y", slug)
    if match:
        family, variant, lead = match.groups()
        family = {"wpp-e0": "UN life exp.", "wpp-imr": "UN infant mort.",
                  "onsuk-qx": "UK death rates", "europop-qx": "EU death rates"}[family]
        variant = {None: "", "rel": " relative", "rank": " ranking",
                   "naive": " trend rule", "skill": " ÷ trend rule",
                   "chgskill": " change ÷ trend rule"}[variant]
        return f"{family}{variant} · {lead} y"
    match = re.fullmatch(r"swx-(swpc|persist)-(f107|ap)-(\d)d(-rel)?-m", slug)
    if match:
        who, what, day, rel = match.groups()
        what = "F10.7" if what == "f107" else "Ap index"
        if rel:
            return f"SWPC ÷ persistence · {what} {day} d"
        return f"{'SWPC' if who == 'swpc' else 'Persistence'} {what} · {day} d"
    match = re.fullmatch(r"transit-mbta-(subway|bus)-(\d+)to(\d+)min-m", slug)
    if match:
        mode, lo, hi = match.groups()
        return f"MBTA {mode} · {lo}–{hi} min ahead"
    match = re.fullmatch(r"energy-(steo|nochange)-(brent|wti|hh)-12m(-rel)?-m", slug)
    if match:
        who, fuel, rel = match.groups()
        fuel = {"brent": "Brent", "wti": "WTI", "hh": "Henry Hub"}[fuel]
        if rel:
            return f"EIA ÷ no-change · {fuel} 12 mo"
        return f"{'EIA' if who == 'steo' else 'No-change'} {fuel} · 12 mo"
    match = re.fullmatch(r"macro-(ecbspf|nochange-ea)-(hicp|rgdp)-1y(-rel)?-q", slug)
    if match:
        who, var, rel = match.groups()
        var = "HICP" if var == "hicp" else "GDP"
        if rel:
            return f"ECB SPF ÷ no-change · {var}"
        return f"{'ECB SPF' if who == 'ecbspf' else 'No-change'} euro {var} · 1 year"
    return ""


def _as_list(value) -> list:
    """A metadata field the pages iterate over, whatever shape it was written in.

    Most series give `caveats` and `upstream` as lists; a few give one string.
    The pages map over them, so a bare string must not reach the browser.
    """
    if value is None or value == "":
        return []
    return list(value) if isinstance(value, (list, tuple)) else [value]


def _period(value: str) -> tuple[int, int]:
    """(year, period within the year) of a date, for same-period comparisons.

    `2026-03` is (2026, 3); a quarterly row dated at its middle month falls out
    of the same rule. A full date is a weekly row and gets its ISO year and
    week, so that week 40 of one season is compared with week 40 of another.
    """
    parts = [int(part) for part in str(value).strip().split("-")]
    if len(parts) == 1:
        return parts[0], 0
    if len(parts) == 2:
        return parts[0], parts[1]
    iso = date(*parts[:3]).isocalendar()
    return iso[0], iso[1]


def load_skill_series(folder: str = "skill", section: str = "skill",
                      periods: bool = False) -> list[dict]:
    """Read sources/<folder>/: realised forecast-error series, one JSON per CSV.

    `folder` is "skill" for the annual series behind forecast-skill.html and
    "skill-hf" for the monthly, quarterly and weekly ones behind
    forecast-2026.html; `section` names their part of sources/curation.json.
    With `periods`, each point also carries its year, its period within the
    year and the sample size the row's note declares.

    Deliberately not routed through lib.bending.Series. Those are records, and
    Series asserts monotonicity and carries a fit grid this page does not use;
    these are levels that move both ways, and the only fit the page wants is one
    line through all of them, which it draws in the browser. What this does
    instead is validate the fields the page reads, apply the same curation
    overrides the other two pages get, and refuse a series whose direction it
    cannot honestly turn into an error.
    """
    import csv

    directory = TRENDS / folder
    if not directory.is_dir():
        return []
    # lib.bending.load_curation returns only the "series" section, which is all
    # it needs; the skill section is read here, the same way the forecast
    # topics read theirs.
    path = TRENDS / "curation.json"
    curation = (json.loads(path.read_text(encoding="utf-8")).get(section, {})
                if path.exists() else {})
    out: list[dict] = []
    for meta_path in sorted(directory.glob("*.json")):
        if meta_path.name.startswith("_"):
            continue
        meta = json.loads(meta_path.read_text())
        slug = meta.get("slug") or meta_path.stem
        meta.update(curation.get(slug, {}))
        if meta.get("skip"):
            print(f"  skipping {slug}: {meta.get('skip')}")
            continue
        direction = meta.get("direction", "lower_better")
        if direction != "lower_better":
            # The page's whole vocabulary — "error fell", "halves every N
            # years", the indexed chart — assumes lower is better. Rather than
            # guess at a conversion (one over? one minus? one minus what?), stop
            # and make the conversion an explicit curated decision.
            raise ValueError(
                f"{slug}: direction={direction!r}. Convert it to an error in "
                "the series itself, or add a sources/curation.json skill entry "
                "that says how, or skip it with a reason."
            )
        rows = list(csv.DictReader(
            (directory / f"{slug}.csv").read_text().splitlines()))
        fit_from = meta.get("fit_from")
        valid_through = meta.get("valid_through")
        points = []
        for row in rows:
            t = year_fraction(row["date"])
            value = float(row["value"])
            fitted = True
            if fit_from and t < year_fraction(str(fit_from)):
                fitted = False
            if valid_through and t > year_fraction(str(valid_through)) + 0.999:
                fitted = False
            point = {
                "t": _round(t, 8), "y": _round(value, 8),
                "label": row.get("label", ""),
                "credit": row.get("credit", "unknown"),
                "url": row.get("source_url", ""),
                "fitted": fitted,
            }
            if periods:
                point["yr"], point["per"] = _period(row["date"])
                declared = re.match(r"\s*n=(\d+)\s*;", row.get("note", ""))
                point["n"] = int(declared.group(1)) if declared else None
            points.append(point)
        points.sort(key=lambda row: row["t"])
        if len(points) < MIN_POINTS:
            print(f"  skipping {slug}: only {len(points)} rows")
            continue
        out.append({
            "slug": slug,
            "title": meta.get("title", slug),
            "subtitle": meta.get("subtitle", ""),
            "unit": meta.get("unit", ""),
            "scale": meta.get("scale", "linear"),
            "domain": meta.get("domain", "other"),
            "group": meta.get("group", ""),
            "lead": meta.get("lead", ""),
            "trendQuality": meta.get("trend_quality", "regular"),
            # "fixed" marks one unchanging formula replayed over history (an
            # Elo rating, a persistence baseline). Its error over time says
            # how predictable the target was, not whether forecasting got
            # better, so the page treats it as a control.
            "forecaster": meta.get("forecaster", "evolving"),
            "forecasterNote": meta.get("forecaster_note", ""),
            "short": (meta.get("short") or SKILL_SHORT.get(slug)
                      or _short_from_slug(slug)),
            "frequency": meta.get("frequency", "annual"),
            "seasonal": bool(meta.get("seasonal", False)),
            "lastPeriod": meta.get("last_period", ""),
            "change2026": meta.get("change_2026", ""),
            "preTrend": meta.get("pre_trend", ""),
            "bend": meta.get("bend", ""),
            "aiExposure": meta.get("ai_exposure", ""),
            "caveats": _as_list(meta.get("caveats")),
            "upstream": _as_list(meta.get("upstream")),
            "points": points,
        })
    return out
