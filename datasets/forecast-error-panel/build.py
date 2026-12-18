"""Unified forecast-error panel: every series gets the same metadata, inclusion rule and trend test.

Inputs (offline, all already in this repository):
  ../forecast-skill/series_meta.csv, points.csv           110 annual verification series
  ../operational-forecasts/data.csv                       EIA-930 grids, GB wind, NOAA flares (monthly)
  ../operational-forecasts/acquisition/...                STEO, CNRFC, AirNow, FluSight, WASDE,
                                                          ENTSO-E/OPSD, economic and EPS surprises,
                                                          ECMWF monthly scores
Outputs: series.csv (one row per series) and points.csv (one row per series x period).

Inclusion rule, applied identically to every series:
  prospective forecast (issued before the outcome, not a benchmark rerun or hindcast)
  evolving forecaster (not a fixed formula kept as a control)
  forecast lead <= 183 days
  >= 100 realizations a year (approximate, from the source design)
  >= 5 years of data before 2026
  data in 2026
Series with a known comparability break pass or fail the rule as usual but are left out of the
summary statistic; the break is shown on their card.

Headline measure: error divided by the error of a naive baseline scored on the same outcomes, where
the source provides one (this removes swings in how hard the period was to forecast). Otherwise the
native error. The native-error test is always reported alongside.

Trend test: log(measure) ~ a + b t, plus calendar-month effects for monthly series, fitted on
periods before 2026. dev = mean log residual of 2026 periods against the extrapolation. Intervals
come from a circular moving-block bootstrap of pre-2026 residuals (block 12 for monthly, 2 for
annual), refitting the trend each draw. Level comparison: mean log measure in 2026 minus the mean
over the same calendar months of 2023-2025 (no trend assumed).
"""
import argparse
import csv
import gzip
import math
import random
import re
from collections import defaultdict
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parent
DS = ROOT.parent
OPS = DS / "operational-forecasts"
ACQ = OPS / "acquisition"
CUT = 2026.0
LEVEL_YEARS = 3  # the level comparison uses this many years before CUT
# NHC publishes its annual tables the spring after the season. Until then the 2026 value is computed
# by nhc_provisional.py from NHC's public forecast and working best-track files (ATCF).
NHC_PROVISIONAL = ROOT / "sources" / "nhc_2026_provisional.csv"
NHC_ATCF_URL = "https://ftp.nhc.noaa.gov/atcf/"
# Football seasons are dated by the year they start, and forecast-skill only scores complete seasons.
# The season in progress is scored here from the same archived match files, as a provisional value.
FOOTBALL_MATCHES = DS / "forecast-skill" / "sources" / "upstream" / "other" / "football-data" / "big5_season_files_reduced.csv.gz"
FOOTBALL_URL = "https://www.football-data.co.uk/data.php"


def football_provisional(year):
    """(Brier, matches, leagues, last match date) for the big-five season starting in `year`.

    Same rule as forecast-skill/derive/other.py: Bet365 pre-match odds, overround removed
    proportionally, three-outcome Brier averaged over played matches.
    """
    code = f"{year % 100:02d}{(year + 1) % 100:02d}"
    scores, leagues, last = [], set(), ""
    with gzip.open(FOOTBALL_MATCHES, "rt", encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            if r["season"] != code or r["FTR"] not in ("H", "D", "A"):
                continue
            try:
                inv = [1 / float(r[c]) for c in ("B365H", "B365D", "B365A")]
            except (ValueError, ZeroDivisionError):
                continue
            scores.append(sum((v / sum(inv) - (r["FTR"] == k)) ** 2 for v, k in zip(inv, "HDA")))
            leagues.add(r["league"])
            d, m, y = r["Date"].split("/")
            last = max(last, f"{int(y) % 100 + 2000}-{m}-{d}")
    return (mean(scores), len(scores), len(leagues), last) if scores else None

DOMAINS = {
    "energy": "Energy", "weather": "Weather & environment", "space": "Space weather",
    "health": "Health", "economy": "Economy & markets", "sport-elections": "Sport & elections",
    "demography": "Demography & actuarial",
}
FS_DOMAIN = {"weather": "weather", "macroeconomics": "economy", "elections": "sport-elections",
             "actuarial": "demography", "medicine": "health", "sport": "sport-elections",
             "epidemiology": "health"}
# Approximate realizations per year and whether forecasts were issued in real time, by group.
FS_GROUP = {
    "ecmwf-acc": (730, True), "nhc-intensity": (300, True), "nhc-track": (300, True),
    "imf-weo": (190, True), "imf-weo-country": (190, True), "imf-weo-country-skill": (190, True),
    "imf-weo-country-rank": (190, True), "imf-weo-country-relative": (190, True), "spf": (1, True),
    "polling-error": (10, True), "us-generic-ballot": (1, True), "us-presidential": (1, True),
    "us-sengov-polling": (35, True), "sport-forecast": (2000, True), "epi-forecast": (2500, True),
    # Medical risk scores: performance re-estimated on fixed cohorts, not issued in real time.
    "cvd-10y": (1000, False), "ehrshot": (1000, False), "mimic3-ihm": (1000, False),
    "physionet2012": (1000, False), "cardiac-surgery": (1000, False), "icu-severity": (1000, False),
    "sepsis-mortality": (1000, False),
}
# Plain-language line for each card, spelling out acronyms. Matched on the start of the
PROVENANCE_NOTE = {
    "copied": "Copied from the per-series ledger in forecast-skill/sources/skill/; not yet re-derived from the original publisher, whose files could not be fetched.",
    "partly_copied": "Some points copied from the per-series ledger in forecast-skill/sources/skill/ (not yet re-derived; see forecast-skill/reconciliation.csv).",
}

# forecast-skill slug; series without a match fall back to their title.
FS_ABOUT = (
    ("wx-ecmwf", "European Centre for Medium-Range Weather Forecasts (ECMWF) global model: height of the 500 hPa pressure surface over the northern hemisphere, the standard yardstick for large-scale weather"),
    ("wx-nhc-track", "US National Hurricane Center (NHC) official forecasts of the position of Atlantic tropical storms and hurricanes"),
    ("wx-nhc-intensity", "US National Hurricane Center (NHC) official forecasts of the peak wind speed of Atlantic tropical storms and hurricanes"),
    ("macro-imf", "International Monetary Fund (IMF) World Economic Outlook (WEO) forecasts of next-year real GDP growth"),
    ("macro-spf", "Survey of Professional Forecasters (SPF): the Philadelphia Fed's quarterly panel of US macroeconomic forecasters"),
    ("elec-us-pres-aapor", "National US presidential polls as scored by the American Association for Public Opinion Research (AAPOR)"),
    ("elec-us-pres-rcp", "RealClearPolitics (RCP) final national polling average for US presidential elections"),
    ("act-ssa", "US Social Security Administration (SSA) Trustees Report projections"),
    ("act-wpp-e0", "UN World Population Prospects (WPP) projections of life expectancy at birth, by country"),
    ("act-wpp-imr", "UN World Population Prospects (WPP) projections of infant mortality, by country"),
    ("act-europop", "Eurostat population projections (EUROPOP): death rates by age and sex in European countries"),
    ("act-onsuk-qx", "UK Office for National Statistics (ONS) projections of death rates by age and sex"),
    ("act-le-onsuk", "UK official (ONS, formerly GAD) projections of life expectancy"),
    ("act-population-onsuk", "UK official (ONS, formerly GAD) projections of total population"),
    ("med-ehrshot", "EHRSHOT: a public benchmark for predicting clinical outcomes from electronic health records (EHR)"),
    ("med-mimic3", "MIMIC-III: a public database of intensive care unit (ICU) stays, used to benchmark in-hospital mortality prediction"),
    ("med-physionet2012", "PhysioNet 2012 challenge: predicting in-hospital death from the first 48 hours of an intensive care unit (ICU) stay"),
    ("sport-football", "Bookmaker odds on European football (soccer) matches, converted to win/draw/loss probabilities"),
    ("sport-spi", "FiveThirtyEight's Soccer Power Index (SPI) match forecasts"),
    ("sport-nba", "FiveThirtyEight's Elo rating model for NBA basketball games (a fixed formula, kept as a control)"),
    ("sport-nfl", "FiveThirtyEight's Elo rating model for NFL American football games (a fixed formula, kept as a control)"),
    ("epi-covid", "US COVID-19 Forecast Hub ensemble of submitted models, scored by weighted interval score (WIS) relative to a baseline model"),
)
COLUMNS = ["slug", "domain", "domain_label", "title", "short", "about", "forecaster", "target", "lead",
           "lead_days", "cadence", "metric", "unit", "baseline", "prospective", "evolving",
           "n_per_year", "first", "last", "n_points", "n_pre", "pre_years", "included",
           "in_summary", "fails", "break_note", "note", "measure", "n_post", "slope_pct_yr", "dev_pct",
           "dev_lo_pct", "dev_hi_pct", "level_pct", "raw_slope_pct_yr", "raw_dev_pct", "raw_dev_lo_pct",
           "raw_dev_hi_pct", "raw_level_pct", "source", "source_url", "upstream_url", "note_url"]


def lead_days(text, group):
    t = text.lower()
    for pat, mult in ((r"(\d+(?:\.\d+)?)\s*(?:y\b|year)", 365), (r"(\d+)\s*months?", 30.4),
                      (r"(\d+)\s*quarters?", 91.3), (r"(\d+)\s*weeks?", 7),
                      (r"(\d+)\s*days?", 1), (r"(\d+)\s*h\b", 1 / 24)):
        m = re.findall(pat, t)
        if m:
            return max(float(x) for x in m) * mult
    if "two weeks" in t:
        return 14
    if "three weeks" in t:
        return 21
    if "kick-off" in t or "pre-match" in t or "pre-game" in t:
        return 1
    if group in ("cardiac-surgery",):
        return 30
    return 2  # in-hospital outcomes predicted from the first 24-48 h of stay


def mdate(month):
    y, m = map(int, month.split("-"))
    return y + (m - 0.5) / 12


def num(s):
    try:
        v = float(s)
        return v if math.isfinite(v) else None
    except (TypeError, ValueError):
        return None


# ---------- inputs ----------

def forecast_skill():
    pts, urls = defaultdict(list), defaultdict(set)
    with (DS / "forecast-skill" / "points.csv").open() as f:
        for r in csv.DictReader(f):
            urls[r["slug"]].add(r["url"])
            if r["fitted"] == "true" and num(r["y"]):
                pts[r["slug"]].append({"t": float(r["t"]), "y": float(r["y"])})
    prov = defaultdict(lambda: [0, 0.0, 0])  # (measure, lead h) -> forecasts, summed error, storms
    with NHC_PROVISIONAL.open() as f:
        for r in csv.DictReader(f):
            k = prov[r["measure"], r["lead_h"]]
            k[0] += int(r["n"])
            k[1] += float(r["sum_error"])
            k[2] += int(r["n"]) > 0
    out = []
    with (DS / "forecast-skill" / "series_meta.csv").open() as f:
        for r in csv.DictReader(f):
            # Retrospective medical series (a fixed cohort or test split scored by successive methods)
            # are supervised-learning error, not forecasts; they live in ../prediction-error-panel.
            if r["domain"] == "medicine":
                continue
            n, prosp = FS_GROUP.get(r["group"], (200, True))
            note, note_url = "", ""
            m = re.fullmatch(r"wx-nhc-(track|intensity)-(\d+)h", r["slug"])
            if m and pts[r["slug"]] and max(p["t"] for p in pts[r["slug"]]) < CUT:
                cases, total, storms = prov[m.group(1), m.group(2)]
                if cases:
                    pts[r["slug"]].append({"t": CUT, "y": round(total / cases, 1), "n": cases, "flag": "provisional"})
                    note = (f"The {CUT:.0f} value is provisional. NHC publishes its official table the following spring, "
                            f"so it was computed for this site from NHC's public forecast and working best-track files: "
                            f"{cases} forecasts from {storms} storm{'s' if storms > 1 else ''} in a very quiet season. "
                            f"The same calculation reproduces NHC's published 2025 value to within 0.1")
                else:
                    note = (f"No {CUT:.0f} value is possible from NHC's working best-track files: no storm lasted long "
                            f"enough for a {m.group(2)}-hour forecast to be verified")
            if r["slug"] == "sport-football-odds-brier" and pts[r["slug"]] and max(p["t"] for p in pts[r["slug"]]) < CUT:
                prov_fb = football_provisional(int(CUT))
                if prov_fb:
                    brier, matches, leagues, last = prov_fb
                    pts[r["slug"]].append({"t": CUT, "y": round(brier, 5), "n": matches, "flag": "provisional"})
                    note = (f"Seasons are dated by the year they start, so {CUT - 1:.0f} is the {CUT - 1:.0f}-{(CUT) % 100:02.0f} season. "
                            f"The {CUT:.0f} value is provisional: the {CUT:.0f}-{(CUT + 1) % 100:02.0f} season is still being played, "
                            f"so it covers the {matches} matches played up to {last} in the same {leagues} leagues. "
                            f"In past seasons the score over matches to the same date was within 4% of the full-season score")
                    note_url = FOOTBALL_URL
            # Link the exact upstream file when every point comes from one; otherwise the landing page.
            direct = urls[r["slug"]] - {""}
            about = next((text for prefix, text in FS_ABOUT if r["slug"].startswith(prefix)), r["title"])
            out.append(dict(
                slug="fs-" + r["slug"], domain=FS_DOMAIN[r["domain"]], title=r["title"], short=r["short"],
                about=about, upstream_url=direct.pop() if len(direct) == 1 else r["upstream_url"],
                forecaster=r["forecaster_note"] or r["title"], target=r["subtitle"], lead=r["lead"],
                lead_days=lead_days(r["lead"], r["group"]), cadence="annual", metric=r["unit"],
                unit=r["unit"], baseline="", prospective=prosp, evolving=r["forecaster"] != "fixed",
                n_per_year=n, break_note="", note=note or PROVENANCE_NOTE.get(r.get("provenance", ""), ""),
                note_url=note_url or (NHC_ATCF_URL if note else ""), source="forecast-skill",
                source_url=r["upstream_url"] or "https://github.com/tecunningham/panelbeater/tree/main/datasets/forecast-skill",
                points=sorted(pts[r["slug"]], key=lambda p: p["t"])))
    return out


def ops_series():
    rows = defaultdict(list)
    with (OPS / "data.csv").open() as f:
        for r in csv.DictReader(f):
            rows[r["series"]].append(r)
    grids = {"ISNE": "ISO New England", "PJM": "PJM", "MISO": "Midcontinent ISO", "ERCO": "ERCOT",
             "NYIS": "New York ISO", "CISO": "California ISO", "SWPP": "Southwest Power Pool"}
    about = {
        "ISNE": "ISO New England: the independent system operator (ISO) running the power grid of the six New England states",
        "PJM": "PJM Interconnection (named for Pennsylvania, New Jersey, Maryland): grid operator for 13 states from the mid-Atlantic to Illinois, and DC",
        "MISO": "Midcontinent Independent System Operator (MISO): grid operator for 15 central US states and Manitoba",
        "ERCO": "Electric Reliability Council of Texas (ERCOT): operator of the grid covering most of Texas",
        "NYIS": "New York Independent System Operator (NYISO): operator of the New York State grid",
        "CISO": "California Independent System Operator (CAISO): operator of the grid covering most of California",
        "SWPP": "Southwest Power Pool (SPP): grid operator for 14 central US states from Oklahoma to North Dakota",
    }
    eia930 = "https://www.eia.gov/electricity/gridmonitor/"
    breaks = {"PJM": "Error steps up by about half in January 2019 and stays there, which looks like a change in what PJM reports rather than in its forecasting",
              "CISO": "Forecast increasingly below reported demand from 2022, likely a storage or definition mismatch",
              "SWPP": "Level shift in May 2025 (bias +2 to +6 GW), likely a reporting or footprint change"}
    out = []

    def mk(key, metric_field, **kw):
        pts = [{"t": mdate(r["month"]), "y": num(r[metric_field]), "ratio": num(r["ratio"]), "n": r["n"]}
               for r in rows[key] if num(r[metric_field])]
        out.append(dict(points=pts, source="operational-forecasts",
                        source_url="https://github.com/tecunningham/panelbeater/tree/main/datasets/operational-forecasts",
                        cadence="monthly", prospective=True, evolving=True, note="", break_note="", **kw))

    for k, name in grids.items():
        mk(k, "percent", slug="grid-" + k, domain="energy", title=name + " day-ahead demand forecast",
           short=name, forecaster=name + " (via EIA-930)", target="Hourly demand, " + name,
           lead="Day ahead", lead_days=1.5, metric="Monthly MAE, % of mean load", unit="% of load",
           baseline="Demand at the same hour one week earlier", n_per_year=8760,
           about=about[k] + ". Its forecast of hourly electricity demand, made the day before",
           upstream_url=eia930)
        out[-1]["break_note"] = breaks.get(k, "")
    mk("WIND", "percent", slug="wind-gb", domain="energy", title="GB wind day-ahead forecast vs metered output",
       short="GB wind · vs metered", forecaster="NESO WINDFOR", target="Hourly GB metered wind output",
       about="National Energy System Operator (NESO), which runs Great Britain's grid: its day-ahead forecast of national wind generation",
       upstream_url="https://bmrs.elexon.co.uk/api-documentation/endpoint/datasets/WINDFOR",
       lead="Latest run before 12:00 London on D-1", lead_days=1.5, metric="Monthly MAE, % of wind capacity",
       unit="% of capacity", baseline="Output in the last whole hour before issue", n_per_year=8760)
    out[-1]["break_note"] = "Growing curtailment since about 2022 adds error the forecast does not target"
    mk("WIND_C", "percent", slug="wind-gb-curtail", domain="energy",
       title="GB wind day-ahead forecast vs output plus curtailment", short="GB wind · vs output + curtailment",
       forecaster="NESO WINDFOR", target="Hourly GB metered wind output plus curtailed wind",
       about="National Energy System Operator (NESO), which runs Great Britain's grid: its day-ahead forecast of national wind generation, scored against output plus wind that was paid to switch off",
       upstream_url="https://bmrs.elexon.co.uk/api-documentation/endpoint/datasets/WINDFOR",
       lead="Latest run before 12:00 London on D-1", lead_days=1.5, metric="Monthly MAE, % of wind capacity",
       unit="% of capacity", baseline="", n_per_year=8760)
    for k in ("M", "X"):
        # Raw Brier scores track the solar cycle (base rate), so flares are scored relative to a
        # climatological forecast: Brier / Brier of the trailing-365-day flare frequency.
        mk(k, "ratio", slug="flare-" + k, domain="space", title=f"NOAA SWPC {k}-class flare probability, next day",
           short=f"NOAA {k}-class flares", forecaster="NOAA SWPC", target=f"{k}-class flare on the next UTC day",
           lead="1 day", lead_days=1, metric="Monthly Brier score / climatology Brier score", unit="Brier ratio",
           baseline="Previous year's flare frequency (already the denominator)", n_per_year=365,
           about="US NOAA Space Weather Prediction Center (SWPC): daily probability of a solar flare of class "
                 + ("M (medium-large)" if k == "M" else "X (the largest)") + " on the next day",
           upstream_url="https://www.ngdc.noaa.gov/stp/space-weather/swpc-products/daily_reports/")
        for p in out[-1]["points"]:
            p["ratio"] = None
    out[-1]["break_note"] = "X-class flares are too rare to score monthly: the ratio to climatology swings between 0.6 and 70 around solar minimum"
    out[-2]["break_note"] = "Replication outcome labels (ASR catalogue) flag 25-40% more M-flare days in 2002-2016 than SWPC lists"
    return out


def monthly_from(path, keyf, valf, ratiof=None, nf=None, rowf=lambda r: True, need=1):
    acc = defaultdict(list)
    with path.open() as f:
        for r in csv.DictReader(f):
            if rowf(r):
                acc[keyf(r)].append(r)
    pts = []
    for k in sorted(acc):
        rs = acc[k]
        if len(rs) < need:
            continue
        y = valf(rs)
        if y and y > 0:
            pts.append({"t": k, "y": y, "ratio": ratiof(rs) if ratiof else None, "n": nf(rs) if nf else ""})
    return pts


def acq_series():
    base = dict(evolving=True, prospective=True, break_note="", note="",
                source_url="https://github.com/tecunningham/panelbeater/tree/main/datasets/operational-forecasts/acquisition")
    out = []
    steo_targets = {"COPRPUS", "NGPRPUS", "NGTCPUS", "NGWGPUS", "PATCPUSX", "WTIPUUS"}
    steo_seasonal = {"NGTCPUS", "NGWGPUS", "PATCPUSX"}  # consumption and storage: same month a year earlier

    def steo_ratio(rs):
        # Pooled percentage error over pooled naive percentage error. Each row is one forecast, so a
        # mean of row ratios is dominated by rows where the naive error happens to be near zero.
        top = bottom = 0.0
        for r in rs:
            naive = num(r["mae_seasonal" if r["target_id"] in steo_seasonal else "mae_naive"])
            mae, mape = num(r["mae"]), num(r["mape"])
            if naive is None or not mae or mape is None:
                continue
            top += mape
            bottom += naive * mape / mae
        return top / bottom if bottom > 0 else None

    out.append(dict(base, slug="steo", domain="energy", about="US Energy Information Administration (EIA) Short-Term Energy Outlook (STEO): monthly forecasts of US oil and gas production, consumption and prices",
        upstream_url="https://www.eia.gov/outlooks/steo/outlook.php",
        title="EIA Short-Term Energy Outlook, 1-6 months ahead",
        short="EIA STEO · 1-6 mo", forecaster="U.S. EIA", target="US crude, gas and petroleum output, demand and prices (6 series)",
        lead="1-6 months", lead_days=183, cadence="monthly", metric="MAPE across 6 series x 6 horizons, by issue month",
        unit="MAPE", baseline="Last observed month (production, prices) or the same month a year earlier (consumption, storage)", n_per_year=430, source="acquisition/other/eia-steo",
        note="Indexed by forecast issue month, not verification month.",
        points=monthly_from(ACQ / "other/eia-steo/data/steo_monthly_summary.csv", lambda r: mdate(r["issue_month"]),
                            lambda rs: mean(float(r["mape"]) for r in rs),
                            steo_ratio,
                            lambda rs: len(rs),
                            rowf=lambda r: r["target_id"] in steo_targets and 1 <= int(r["horizon_months"]) <= 6 and num(r["mape"]) is not None,
                            need=36)))
    out.append(dict(base, slug="cnrfc", domain="weather", about="US National Weather Service California Nevada River Forecast Center (CNRFC): daily river-flow forecasts for the American River, above Sacramento",
        upstream_url="https://www.cnrfc.noaa.gov/",
        title="CNRFC American River flow forecasts, 1-5 days",
        short="CNRFC river flow · 1-5 d", forecaster="NWS California-Nevada RFC", target="Daily flow at 6 American River points",
        lead="1-5 days", lead_days=5, cadence="monthly", metric="Pooled MAE / mean observed flow", unit="relative MAE",
        baseline="Mean flow over the 24 h before issue", n_per_year=11000, source="acquisition/other/cnrfc",
        break_note="Observation processing changed around 2017 (negative inflows disappear)",
        points=monthly_from(ACQ / "other/cnrfc/data/cnrfc_monthly_summary.csv", lambda r: mdate(r["month"]),
                            lambda rs: sum(float(r["mae"]) * int(r["n"]) for r in rs) / max(sum(float(r["mean_obs"]) * int(r["n"]) for r in rs), 1e-9),
                            lambda rs: sum(float(r["mae"]) * int(r["n"]) for r in rs) / max(sum(float(r["mae_naive"]) * int(r["n"]) for r in rs), 1e-9),
                            lambda rs: sum(int(r["n"]) for r in rs),
                            rowf=lambda r: num(r["mae"]) is not None and num(r["mean_obs"]) is not None and num(r["mae_naive"]) is not None)))
    for pol, short in (("OZONE", "ozone"), ("PM2.5", "PM2.5"), ("PM10", "PM10")):
        out.append(dict(base, slug="airnow-" + short.lower().replace(".", ""), domain="weather",
            about="AirNow, the US EPA's air-quality service: next-day Air Quality Index (AQI) forecasts for "
                  + {"OZONE": "ozone", "PM2.5": "fine particles (PM2.5)", "PM10": "coarse particles (PM10)"}[pol]
                  + ", issued by state and local agencies",
            upstream_url="https://files.airnowtech.org/?prefix=airnow/",
            title=f"AirNow next-day {short} AQI category forecasts", short=f"AirNow {short} · next day",
            forecaster="State and local air agencies (AirNow)", target=f"Observed next-day {short} AQI category, ~350-490 areas",
            lead="1 day", lead_days=1, cadence="monthly", metric="Share of forecasts in the wrong AQI category",
            unit="error rate", baseline="Yesterday's observed category", n_per_year=50000, source="acquisition/other/airnow",
            break_note="PM2.5 AQI breakpoints changed in May 2024" if pol == "PM2.5" else "",
            points=monthly_from(ACQ / "other/airnow/data/airnow_monthly_summary.csv", lambda r: mdate(r["month"]),
                                lambda rs: 1 - float(rs[0]["cat_accuracy"]),
                                lambda rs: (1 - float(rs[0]["cat_accuracy"])) / (1 - float(rs[0]["cat_accuracy_naive"])) if float(rs[0]["cat_accuracy_naive"]) < 1 else None,
                                lambda rs: rs[0]["n"], rowf=lambda r, p=pol: r["pollutant"] == p and num(r["cat_accuracy"]) is not None)))
    # FluSight is scored by season and relative to the FluSight-baseline model within each state, then
    # averaged across states in logs. Raw WIS moves with the size of the epidemic (a 25-fold range across
    # months); the state-level ratio removes that. The 2026/27 season is still running.
    flu = []
    with (ACQ / "other/flusight/data/flusight_state_season_summary.csv").open() as f:
        for r in csv.DictReader(f):
            if r["horizon_weeks"] == "1":
                flu.append({"t": float(r["season_start"]), "y": float(r["wis_ensemble"]),
                            "ratio": float(r["rel_wis_state_geomean"]), "n": int(r["n"]),
                            **({"flag": "provisional"} if float(r["season_start"]) >= CUT else {})})
                if float(r["season_start"]) >= CUT:
                    flu_now = f"{r['season']} covers only {r['n_issue_dates']} forecast weeks so far ({r['first_issue']} to {r['last_issue']})"
    out.append(dict(base, slug="flusight-1wk", domain="health", about="US Centers for Disease Control and Prevention (CDC) FluSight: an ensemble of submitted models forecasting weekly flu hospital admissions",
        upstream_url="https://github.com/cdcepi/FluSight-forecast-hub",
        title="CDC FluSight ensemble, 1-week-ahead flu admissions",
        short="FluSight · 1 week", forecaster="CDC FluSight ensemble", target="Weekly influenza hospital admissions, 52 states and territories",
        lead="1 week", lead_days=7, cadence="annual", metric="Mean weighted interval score (WIS) across states, by flu season", unit="WIS",
        baseline="FluSight-baseline model (last week's value carried forward), compared state by state and averaged across states",
        n_per_year=1500, source="acquisition/other/flusight", headline="ratio",
        # Forecasts of this target start in January 2022, so the first season is a half season.
        pre_years=4.4,
        note="Each point is a flu season, dated by the year it starts (2021 is January to June 2022 only). "
             "The headline is the ensemble's WIS divided by the baseline model's WIS within each state, averaged across states "
             "so that every state counts equally and the size of the epidemic cancels. "
             + flu_now + ", which are early-season weeks and not like-for-like with a full season. "
             "The admissions source changed from HHS Protect to NHSN.",
        points=flu))
    out.append(dict(base, slug="wasde", domain="economy", about="US Department of Agriculture (USDA) World Agricultural Supply and Demand Estimates (WASDE): monthly forecasts of the US harvest",
        upstream_url="https://esmis.nal.usda.gov/publication/world-agricultural-supply-and-demand-estimates",
        title="USDA WASDE US crop production forecasts",
        short="USDA WASDE · crops", forecaster="USDA WAOB", target="US corn, soybean and wheat production (final estimate)",
        lead="0-8 months", lead_days=243, cadence="annual", metric="Mean absolute % error across crops and vintages",
        unit="MAPE", baseline="Prior-year production", n_per_year=24, source="acquisition/other/usda-wasde",
        points=monthly_from(ACQ / "other/usda-wasde/data/wasde_annual_summary.csv", lambda r: float(r["marketing_year"]),
                            lambda rs: mean(float(r["mape"]) for r in rs),
                            lambda rs: mean(float(r["rel_mape"]) for r in rs if num(r["rel_mape"]) is not None),
                            lambda rs: sum(int(r["n"]) for r in rs), need=3)))
    zones = defaultdict(int)
    with (ACQ / "other/opsd-entsoe-load/data/entsoe_load_monthly_summary.csv").open() as f:
        for r in csv.DictReader(f):
            zones[r["zone"]] += 1
    full = {z for z, c in zones.items() if c == max(zones.values())} - {"NL", "GB"}
    out.append(dict(base, slug="entsoe-load", domain="energy", about="European Network of Transmission System Operators for Electricity (ENTSO-E): day-ahead electricity demand forecasts by national grid operators, from the Open Power System Data (OPSD) compilation",
        upstream_url="https://data.open-power-system-data.org/time_series/2020-10-06/",
        title="ENTSO-E day-ahead load forecasts (OPSD)",
        short="ENTSO-E load · day ahead", forecaster="European TSOs via ENTSO-E", target=f"Hourly load, {len(full)} zones",
        lead="Day ahead", lead_days=1.5, cadence="monthly", metric="Mean MAPE across zones", unit="MAPE",
        baseline="Load at the same hour one week earlier", n_per_year=8760, source="acquisition/other/opsd-entsoe-load",
        note="NL and GB excluded (definition problems). OPSD snapshot ends September 2020.",
        points=monthly_from(ACQ / "other/opsd-entsoe-load/data/entsoe_load_monthly_summary.csv", lambda r: mdate(r["month"]),
                            lambda rs: mean(float(r["mape"]) for r in rs), lambda rs: mean(float(r["rel_mape"]) for r in rs),
                            lambda rs: sum(int(r["n_hours"]) for r in rs),
                            rowf=lambda r: r["zone"] in full and num(r["mape"]) is not None and num(r["rel_mape"]) is not None,
                            need=len(full))))
    for hours in (72, 120, 168, 240):
        day = hours // 24
        out.append(dict(base, slug=f"ecmwf-monthly-d{day}", domain="weather",
            title=f"ECMWF 500 hPa height forecast error, day {day}, monthly",
            short=f"ECMWF 500 hPa · day {day} · monthly",
            about="European Centre for Medium-Range Weather Forecasts (ECMWF) global model: height of the 500 hPa pressure surface over the northern hemisphere, the standard yardstick for large-scale weather. Monthly scores, so 2026 is already observed",
            upstream_url=f"https://wmolcdnv.ecmwf.int/plot?field=z500&score=ccaf&domain=n.hem&reference=an&plotType=timeseries&steps={hours}&runningMean=1",
            forecaster="ECMWF operational deterministic forecast (00 and 12 UTC runs)",
            target="500 hPa geopotential height, northern extra-tropics, against ECMWF's own analysis",
            lead=f"{day} days", lead_days=day, cadence="monthly", metric="1 - anomaly correlation, monthly mean",
            unit="1 - ACC", baseline="", n_per_year=730, source="acquisition/ecmwf-wmo",
            note="Anomaly correlation is already measured against climatology, so there is no separate naive baseline. The annual version of this series is listed separately and waits for the full 2026 year.",
            points=monthly_from(ACQ / "ecmwf-wmo/data/ecmwf_z500_acc_monthly_summary.csv", lambda r: mdate(r["month"]),
                                lambda rs: float(rs[0]["one_minus_acc"]), None, lambda rs: "",
                                rowf=lambda r, h=str(hours): r["step_hours"] == h)))
    centres = {
        "UKMO": ("UK Met Office", "UK Met Office (UKMO) global model"),
        "NCEP": ("NCEP (US)", "US National Centers for Environmental Prediction (NCEP) global model, the GFS"),
        "DWD": ("DWD (Germany)", "Deutscher Wetterdienst (DWD), Germany's weather service: global model"),
        "JMA": ("JMA (Japan)", "Japan Meteorological Agency (JMA) global model"),
        "CMC": ("CMC (Canada)", "Canadian Meteorological Centre (CMC) global model"),
        "KMA": ("KMA (Korea)", "Korea Meteorological Administration (KMA) global model"),
        "BOM": ("BoM (Australia)", "Australian Bureau of Meteorology (BoM) global model"),
        "CMA": ("CMA (China)", "China Meteorological Administration (CMA) global model"),
        "NCMRWF": ("NCMRWF (India)", "India's National Centre for Medium Range Weather Forecasting (NCMRWF) global model"),
        "RUMS": ("Roshydromet (Russia)", "Russia's hydrometeorological service (Roshydromet, listed by WMO as RUMS): global model"),
    }
    for code, (label, about) in centres.items():
        out.append(dict(base, slug=f"wmo-{code.lower()}-d5", domain="weather",
            title=f"{label} 500 hPa height forecast error, day 5, monthly", short=f"{label} 500 hPa · day 5",
            about=about + ". Scored on the same target as ECMWF: height of the 500 hPa pressure surface over the northern hemisphere",
            upstream_url="https://wmolcdnv.ecmwf.int/plot?field=z500&score=ccaf&domain=n.hem&reference=an&plotType=timeseries&steps=120&runningMean=1",
            forecaster=label + " operational deterministic forecast",
            target="500 hPa geopotential height, northern extra-tropics, against the centre's own analysis",
            lead="5 days", lead_days=5, cadence="monthly", metric="1 - anomaly correlation, monthly mean",
            unit="1 - ACC", baseline="", n_per_year=365 if code in ("JMA", "NCMRWF") else 730, source="acquisition/ecmwf-wmo",
            note={"JMA": "12 UTC run only; the 00 UTC run is reported for half the period.",
                  "NCMRWF": "00 UTC run only.",
                  "RUMS": "Reported to the nearest 0.5 correlation points, so monthly values are coarse."}.get(code, ""),
            break_note="Irregular record: missing months, a run of values repeated from 2021, and implausible readings in 2026" if code == "NCMRWF" else "",
            points=monthly_from(ACQ / "ecmwf-wmo/data/wmo_centres_z500_acc_d5_monthly_summary.csv", lambda r: mdate(r["month"]),
                                lambda rs: float(rs[0]["one_minus_acc"]), None, lambda rs: "",
                                rowf=lambda r, c=code: r["centre"] == c)))
    out.append(dict(base, slug="econ-surprise-us", domain="economy", about="Consensus forecasts for scheduled US economic data releases (jobs, inflation, activity surveys), compared with the first published figure",
        upstream_url="https://huggingface.co/datasets/Ehsanrs2/Forex_Factory_Calendar",
        title="US economic release consensus vs first release",
        short="US macro consensus", forecaster="Market consensus (Forex Factory)", target="First releases of a fixed panel of US indicators",
        lead="Days before release", lead_days=7, cadence="monthly", metric="Mean |actual - consensus| / indicator SD (pre-2023)",
        unit="standardized surprise", baseline="Previous release value", n_per_year=400,
        source="acquisition/econ-surprises",
        note="Starts 2008 to keep one consensus source; Forex Factory does not document how its consensus is formed. Aggregates only.",
        break_note="From April 2025 the source covers high-impact releases only, so later months are a different mix of indicators",
        points=monthly_from(ACQ / "econ-surprises/derived/econ_surprises_monthly_summary.csv", lambda r: mdate(r["month"]),
                            lambda rs: float(rs[0]["mean_std_abs_surprise"]), lambda rs: num(rs[0]["ratio_consensus_to_naive"]),
                            lambda rs: rs[0]["n_releases"],
                            rowf=lambda r: r["scope"] == "US_fixed_panel_2008_2024" and r["month"] >= "2008-01" and num(r["mean_std_abs_surprise"]) is not None)))
    out.append(dict(base, slug="eps-surprise-us", domain="economy", about="Analyst consensus for US companies' quarterly earnings per share (EPS), compared with the reported figure",
        upstream_url="https://huggingface.co/datasets/sovai/earnings_surprise",
        title="US quarterly EPS consensus at announcement",
        short="US EPS consensus", forecaster="Analyst consensus (sovai dataset)", target="Reported quarterly EPS, ~112k announcements",
        lead="At announcement", lead_days=1, cadence="monthly", metric="Mean |actual - consensus| / firm SD", unit="standardized surprise",
        baseline="", n_per_year=14000, source="acquisition/earnings",
        note="Consensus at announcement, not at a fixed 30/60/90-day horizon. No licence declared upstream; aggregates only.",
        points=monthly_from(ACQ / "earnings/derived/sovai_eps_surprise_monthly_summary.csv", lambda r: mdate(r["month"]),
                            lambda rs: num(rs[0]["mean_std_abs_surprise"]), None, lambda rs: rs[0]["n_announcements"],
                            rowf=lambda r: num(r["n_announcements"]) and float(r["n_announcements"]) >= 100)))
    # Elections and polls. Both files are derived tables read through a browser; see the folder's NOTES.md.
    def pooled(rs, col):
        return sum(float(r[col]) * int(r["n_obs"]) for r in rs) / sum(int(r["n_obs"]) for r in rs)

    out.append(dict(base, slug="polls-germany", domain="sport-elections",
        about="German pre-election polls for the Bundestag, the 16 state parliaments and the European Parliament, compared with the official result. Polls are those collected by dawum.de; results are from wahlrecht.de",
        upstream_url="https://dawum.de/",
        title="German federal and state election polls, final three weeks",
        short="German election polls", forecaster="German polling institutes (via dawum.de)",
        target="Party vote shares in 38 federal, state and European elections",
        lead="About 5 days", lead_days=5, cadence="annual", metric="Mean absolute error on party vote shares, percentage points",
        unit="percentage points", baseline="The party's share at the previous election to the same parliament",
        n_per_year=120, source="acquisition/election-polls",
        note="The last poll from each institute published 1 to 21 days before each election, eight party families. "
             "Elections per year vary from one to six, so the count of poll-party forecasts runs from 36 (2020) to 224 (2021); 120 is the mean. "
             "Election dates were checked against the election listings on wahlrecht.de. The Hamburg 2025 result is taken "
             "from wahlrecht's poll page because its result table for Hamburg still ends at 2020.",
        points=monthly_from(ACQ / "election-polls/data/german_polls_election_summary.csv", lambda r: float(r["date"][:4]),
                            lambda rs: pooled(rs, "mae_poll"),
                            lambda rs: pooled(rs, "mae_poll") / pooled(rs, "mae_prev"),
                            lambda rs: sum(int(r["n_obs"]) for r in rs))))

    def kalshi_ok(r):
        # 25JAN24 straddles the change of president, so its target is ambiguous.
        return r["event"] != "25JAN24" and all(num(r[c]) is not None for c in ("realized", "prev_realized", "median_h72"))

    def kalshi_mae(rs, col):
        return mean(abs(float(r[col]) - float(r["realized"])) for r in rs)

    out.append(dict(base, slug="kalshi-approval", domain="sport-elections",
        about="Kalshi, a US prediction market: weekly contracts on where the RealClearPolitics (RCP) average of presidential job-approval polls will stand on Friday",
        upstream_url="https://kalshi.com/markets/kxaprpotus",
        title="Kalshi market forecast of the RCP presidential approval average, 3 days ahead",
        short="Kalshi · presidential approval", forecaster="Kalshi traders (market-implied median)",
        target="RealClearPolitics presidential approval average each Friday",
        lead="3 days", lead_days=3, cadence="monthly", metric="Mean absolute error of the market-implied median, percentage points",
        unit="percentage points", baseline="The previous Friday's settled value (no change)",
        n_per_year=52, source="acquisition/election-polls",
        note="One forecast a week, so about 52 a year. The median is interpolated from mid-quotes across the week's price bins, 72 hours before settlement. "
             "The baseline is four days older than the market quote, so the ratio flatters the market; six days out, where the two are on equal footing, the market's error is about the same as no change. "
             "Weeks with a missing or wide quote are dropped. Where Kalshi records only the winning bin (15 weeks in 2026), the bin midpoint stands in for the settled value.",
        points=monthly_from(ACQ / "election-polls/data/kalshi_rcp_approval_weekly.csv", lambda r: mdate(r["close_date"][:7]),
                            lambda rs: kalshi_mae(rs, "median_h72"),
                            lambda rs: kalshi_mae(rs, "median_h72") / kalshi_mae(rs, "prev_realized") if kalshi_mae(rs, "prev_realized") > 0 else None,
                            lambda rs: len(rs), rowf=kalshi_ok, need=3)))
    return out


# ---------- trend test ----------

def fit(ts, ys):
    c = mean(ts)
    w = [t - c for t in ts]
    ss = sum(x * x for x in w)
    b = sum(x * y for x, y in zip(w, ys)) / ss
    a = mean(ys)
    return a, b, c


def trend(points, monthly, key="y"):
    """Pre-CUT log-linear trend of points[key], with calendar-month effects for monthly series."""
    pts = [(p["t"], math.log(p[key])) for p in points if p.get(key) and p[key] > 0]
    pre = [x for x in pts if x[0] < CUT]
    post = [x for x in pts if x[0] >= CUT]
    if not pre or pre[-1][0] - pre[0][0] < 4.5 or len(pre) < (36 if monthly else 5):
        return None
    ts, ys = zip(*pre)
    a, b, c = fit(ts, ys)
    month = (lambda t: int((t % 1) * 12)) if monthly else (lambda t: 0)
    raw = [y - a - b * (t - c) for t, y in pre]
    seas = defaultdict(float)
    if monthly:
        for m in range(12):
            r = [e for (t, _), e in zip(pre, raw) if month(t) == m]
            seas[m] = mean(r) if r else 0.0
    res = [e - seas[month(t)] for (t, _), e in zip(pre, raw)]
    block = 12 if monthly else 2
    rng = random.Random(2026)
    n = len(res)
    draws, devnull = defaultdict(list), []
    for _ in range(1000):
        s = []
        while len(s) < n:
            k = rng.randrange(n)
            s.extend(res[(k + j) % n] for j in range(block))
        s = s[:n]
        a2, b2, _ = fit(ts, [a + b * (t - c) + e for t, e in zip(ts, s)])
        future = []
        while len(future) < max(len(post), 1):
            k = rng.randrange(n)
            future.extend(res[(k + j) % n] for j in range(block))
        for (t, _), e in zip(post, future):
            draws[t].append(a2 + b2 * (t - c) + seas[month(t)] + e)
        if post:
            devnull.append(mean((a2 - a) + (b2 - b) * (t - c) + e for (t, _), e in zip(post, future)))
    out = {"a": a, "b": b, "c": c, "slope_pct_yr": 100 * (math.exp(b) - 1), "band": {}, "n_post": len(post),
           "norm": math.exp(mean(ys))}
    for t, _ in post:
        d = sorted(draws[t])
        out["band"][t] = (d[24], d[974])
    if post:
        dev = mean(y - a - b * (t - c) - seas[month(t)] for t, y in post)
        q = sorted(devnull)
        out.update(dev=dev, lo=dev - q[974], hi=dev - q[24])
        # Level comparison: the same calendar months in the LEVEL_YEARS years before CUT.
        months = {month(t) for t, _ in post}
        ref = [y for t, y in pre if t >= CUT - LEVEL_YEARS and month(t) in months]
        if len(ref) >= (len(months) if monthly else 2):
            out["level"] = mean(y for _, y in post) - mean(ref)
    return out


def period(t, monthly):
    return f"{int(t)}-{round((t - int(t)) * 12 + 0.5):02d}" if monthly else f"{t:g}"


def pct(x):
    return f"{100 * (math.exp(x) - 1):.2f}"


def build(out_dir):
    series = forecast_skill() + ops_series() + acq_series()
    for s in series:  # link the series' own folder, not the parent
        if s["source"].startswith("acquisition/"):
            s["source_url"] = "https://github.com/tecunningham/panelbeater/tree/main/datasets/operational-forecasts/" + s["source"]
    srows, prows = [], []
    for s in series:
        pts = [p for p in s.pop("points") if p["y"] and p["y"] > 0]
        if not pts:
            continue
        monthly = s["cadence"] == "monthly"
        pre = [p for p in pts if p["t"] < CUT]
        pre_years = (pre[-1]["t"] - pre[0]["t"] + (1 / 12 if monthly else 1)) if pre else 0
        pre_years = s.pop("pre_years", pre_years)  # a series can state a shorter true span
        fails = []
        if not s["prospective"]:
            fails.append("retrospective")
        if not s["evolving"]:
            fails.append("fixed formula")
        if s["lead_days"] > 183:
            fails.append(f"lead {s['lead']}")
        if s["n_per_year"] < 100:
            fails.append(f"~{s['n_per_year']} forecasts/yr")
        if pre_years < 5:
            fails.append(f"{pre_years:.1f} y before {CUT:.0f}")
        if pts[-1]["t"] < CUT:
            fails.append(f"no {CUT:.0f} data yet (ends {period(pts[-1]['t'], monthly)})")
        n_prov = sum(p["n"] for p in pts if p.get("flag") == "provisional")
        if 0 < n_prov < 100:
            fails.append(f"only {n_prov} forecasts verified in {CUT:.0f} (provisional)")
        raw = trend(pts, monthly)
        # Headline on error / naive baseline when nearly every period has one.
        with_ratio = [p for p in pts if p.get("ratio")]
        rel = trend(pts, monthly, "ratio") if len(with_ratio) >= 0.8 * len(pts) else None
        use_ratio = rel is not None and (raw is None or ("dev" in rel) == ("dev" in raw))
        # A series too short for a trend can still ask for the ratio as its headline.
        use_ratio = use_ratio or (s.pop("headline", "") == "ratio" and len(with_ratio) == len(pts))
        tr, key = (rel, "ratio") if use_ratio else (raw, "y")
        vals = [p[key] for p in (pre if len(pre) >= 3 else pts) if p.get(key)]
        norm = tr["norm"] if tr else math.exp(mean(math.log(v) for v in vals))
        included = not fails

        def stats(t, prefix=""):
            has = t is not None and "dev" in t
            return {prefix + "slope_pct_yr": f"{t['slope_pct_yr']:.2f}" if t else "",
                    prefix + "dev_pct": pct(t["dev"]) if has else "",
                    prefix + "dev_lo_pct": pct(t["lo"]) if has else "",
                    prefix + "dev_hi_pct": pct(t["hi"]) if has else "",
                    prefix + "level_pct": pct(t["level"]) if has and "level" in t else ""}

        srows.append({**s, "domain_label": DOMAINS[s["domain"]], "lead_days": f"{s['lead_days']:.3g}",
                      "first": period(pts[0]["t"], monthly), "last": period(pts[-1]["t"], monthly), "n_points": len(pts),
                      "n_pre": len(pre), "pre_years": f"{pre_years:.1f}", "included": included,
                      "in_summary": included and not s["break_note"] and tr is not None and "dev" in tr,
                      "fails": "; ".join(fails), "measure": "ratio" if use_ratio else "error",
                      "n_post": tr["n_post"] if tr else len(pts) - len(pre),
                      **stats(tr), **stats(raw, "raw_")})
        for p in pts:
            t = p["t"]
            band = tr["band"].get(t) if tr else None
            v = p.get(key)
            fitted = math.exp(tr["a"] + tr["b"] * (t - tr["c"])) / norm if tr else None
            prows.append([s["slug"], f"{t:.4f}", period(t, monthly), f"{p['y']:.6g}",
                          f"{v / norm:.6g}" if v else "",
                          f"{fitted:.6g}" if fitted else "",
                          f"{math.exp(band[0]) / norm:.6g}" if band else "",
                          f"{math.exp(band[1]) / norm:.6g}" if band else "",
                          f"{p['ratio']:.6g}" if p.get("ratio") else "", p.get("n", ""), p.get("flag", "")])
    with (out_dir / "series.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, COLUMNS, lineterminator="\n", extrasaction="ignore")
        w.writeheader()
        w.writerows(srows)
    with (out_dir / "points.csv").open("w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["slug", "t", "period", "y", "rel", "trend_rel", "low_rel", "high_rel", "ratio", "n", "flag"])
        w.writerows(prows)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", type=Path, default=ROOT)
    build(ap.parse_args().out_dir)
