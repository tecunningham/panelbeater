"""Unified forecast-error panel: every series gets the same metadata, inclusion rule and trend test.

Inputs (offline, all already in this repository):
  ../forecast-skill/series_meta.csv, points.csv           110 annual verification series
  ../operational-forecasts/data.csv                       EIA-930 grids, GB wind, NOAA flares (monthly)
  ../operational-forecasts/acquisition/...                STEO, CNRFC, AirNow, FluSight, WASDE,
                                                          ENTSO-E/OPSD, economic and EPS surprises
Outputs: series.csv (one row per series) and points.csv (one row per series x period).

Inclusion rule, applied identically to every series:
  prospective forecast (issued before the outcome, not a benchmark rerun or hindcast)
  evolving forecaster (not a fixed formula kept as a control)
  forecast lead <= 183 days
  >= 100 realizations a year (approximate, from the source design)
  >= 5 years of data before 2023
  data in 2025 or later
Series with a known comparability break pass or fail the rule as usual but are left out of the
summary statistic; the break is shown on their card.

Trend test: log(error) ~ a + b t fitted on periods before 2023. dev = mean log residual of 2023+
periods against the extrapolated trend. Intervals come from a circular moving-block bootstrap of
pre-2023 residuals (block 12 for monthly, 2 for annual), refitting the trend each draw.
"""
import argparse
import csv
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
CUT = 2023.0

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
           "in_summary", "fails", "break_note", "note", "slope_pct_yr", "dev_pct", "dev_lo_pct",
           "dev_hi_pct", "source", "source_url", "upstream_url"]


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
    out = []
    with (DS / "forecast-skill" / "series_meta.csv").open() as f:
        for r in csv.DictReader(f):
            n, prosp = FS_GROUP.get(r["group"], (200, True))
            # Link the exact upstream file when every point comes from one; otherwise the landing page.
            direct = urls[r["slug"]] - {""}
            about = next((text for prefix, text in FS_ABOUT if r["slug"].startswith(prefix)), r["title"])
            out.append(dict(
                slug="fs-" + r["slug"], domain=FS_DOMAIN[r["domain"]], title=r["title"], short=r["short"],
                about=about, upstream_url=direct.pop() if len(direct) == 1 else r["upstream_url"],
                forecaster=r["forecaster_note"] or r["title"], target=r["subtitle"], lead=r["lead"],
                lead_days=lead_days(r["lead"], r["group"]), cadence="annual", metric=r["unit"],
                unit=r["unit"], baseline="", prospective=prosp, evolving=r["forecaster"] != "fixed",
                n_per_year=n, break_note="", note="", source="forecast-skill",
                source_url="https://github.com/tecunningham/panelbeater/tree/main/datasets/forecast-skill",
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
    breaks = {"CISO": "Forecast increasingly below reported demand from 2022, likely a storage or definition mismatch",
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
    out.append(dict(base, slug="steo", domain="energy", about="US Energy Information Administration (EIA) Short-Term Energy Outlook (STEO): monthly forecasts of US oil and gas production, consumption and prices",
        upstream_url="https://www.eia.gov/outlooks/steo/outlook.php",
        title="EIA Short-Term Energy Outlook, 1-6 months ahead",
        short="EIA STEO · 1-6 mo", forecaster="U.S. EIA", target="US crude, gas and petroleum output, demand and prices (6 series)",
        lead="1-6 months", lead_days=183, cadence="monthly", metric="MAPE across 6 series x 6 horizons, by issue month",
        unit="MAPE", baseline="Last observed month", n_per_year=430, source="acquisition/other/eia-steo",
        note="Indexed by forecast issue month, not verification month.",
        points=monthly_from(ACQ / "other/eia-steo/data/steo_monthly_summary.csv", lambda r: mdate(r["issue_month"]),
                            lambda rs: mean(float(r["mape"]) for r in rs),
                            lambda rs: mean(float(r["rel_mae"]) for r in rs if num(r["rel_mae"])) if any(num(r["rel_mae"]) for r in rs) else None,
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
    out.append(dict(base, slug="flusight-1wk", domain="health", about="US Centers for Disease Control and Prevention (CDC) FluSight: an ensemble of submitted models forecasting weekly flu hospital admissions",
        upstream_url="https://github.com/cdcepi/FluSight-forecast-hub",
        title="CDC FluSight ensemble, 1-week-ahead flu admissions",
        short="FluSight · 1 week", forecaster="CDC FluSight ensemble", target="Weekly influenza hospital admissions, 53 locations",
        lead="1 week", lead_days=7, cadence="monthly", metric="Mean weighted interval score (WIS)", unit="WIS",
        baseline="FluSight-baseline model", n_per_year=2700, source="acquisition/other/flusight",
        note="In-season months only; admissions source changed from HHS Protect to NHSN.",
        points=monthly_from(ACQ / "other/flusight/data/flusight_monthly_summary.csv", lambda r: mdate(r["month"]),
                            lambda rs: float(rs[0]["wis_ensemble"]), lambda rs: num(rs[0]["rel_wis"]), lambda rs: rs[0]["n"],
                            rowf=lambda r: r["horizon_weeks"] == "1")))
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
    out.append(dict(base, slug="econ-surprise-us", domain="economy", about="Consensus forecasts for scheduled US economic data releases (jobs, inflation, activity surveys), compared with the first published figure",
        upstream_url="https://huggingface.co/datasets/Ehsanrs2/Forex_Factory_Calendar",
        title="US economic release consensus vs first release",
        short="US macro consensus", forecaster="Market consensus (Forex Factory)", target="First releases of a fixed panel of US indicators",
        lead="Days before release", lead_days=7, cadence="monthly", metric="Mean |actual - consensus| / indicator SD (pre-2023)",
        unit="standardized surprise", baseline="Previous release value", n_per_year=400,
        source="acquisition/econ-surprises",
        note="Starts 2008 to keep one consensus source; Forex Factory does not document how its consensus is formed. Aggregates only.",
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
    return out


# ---------- trend test ----------

def fit(ts, ys):
    c = mean(ts)
    w = [t - c for t in ts]
    ss = sum(x * x for x in w)
    b = sum(x * y for x, y in zip(w, ys)) / ss
    a = mean(ys)
    return a, b, c


def trend(points, monthly):
    pre = [(p["t"], math.log(p["y"])) for p in points if p["t"] < CUT]
    post = [p for p in points if p["t"] >= CUT]
    if not pre or pre[-1][0] - pre[0][0] < 4.5 or len(pre) < (36 if monthly else 5):
        return None
    ts, ys = zip(*pre)
    a, b, c = fit(ts, ys)
    res = [y - a - b * (t - c) for t, y in pre]
    block = 12 if monthly else 2
    rng = random.Random(2023)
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
        for p, e in zip(post, future):
            draws[p["t"]].append(a2 + b2 * (p["t"] - c) + e)
        if post:
            devnull.append(mean((a2 - a) + (b2 - b) * (p["t"] - c) + e for p, e in zip(post, future)))
    out = {"a": a, "b": b, "c": c, "slope_pct_yr": 100 * (math.exp(b) - 1), "band": {}}
    for p in post:
        d = sorted(draws[p["t"]])
        out["band"][p["t"]] = (a + b * (p["t"] - c), d[24], d[974])
    if post:
        dev = mean(math.log(p["y"]) - a - b * (p["t"] - c) for p in post)
        q = sorted(devnull)
        out.update(dev=dev, lo=dev - q[974], hi=dev - q[24])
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
        last_year = int(pts[-1]["t"])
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
            fails.append(f"{pre_years:.1f} y before 2023")
        if last_year < 2025:
            fails.append(f"ends {last_year}")
        tr = trend(pts, monthly)
        norm = math.exp(mean(math.log(p["y"]) for p in (pre if len(pre) >= 3 else pts)))
        included = not fails
        srows.append({**s, "domain_label": DOMAINS[s["domain"]], "lead_days": f"{s['lead_days']:.3g}",
                      "first": period(pts[0]["t"], monthly), "last": period(pts[-1]["t"], monthly), "n_points": len(pts),
                      "n_pre": len(pre), "pre_years": f"{pre_years:.1f}", "included": included,
                      "in_summary": included and not s["break_note"] and tr is not None and "dev" in tr,
                      "fails": "; ".join(fails),
                      "slope_pct_yr": f"{tr['slope_pct_yr']:.2f}" if tr else "",
                      "dev_pct": pct(tr["dev"]) if tr and "dev" in tr else "",
                      "dev_lo_pct": pct(tr["lo"]) if tr and "dev" in tr else "",
                      "dev_hi_pct": pct(tr["hi"]) if tr and "dev" in tr else ""})
        for p in pts:
            t = p["t"]
            date = period(t, monthly)
            band = tr["band"].get(t) if tr else None
            fitted = math.exp(tr["a"] + tr["b"] * (t - tr["c"])) / norm if tr else None
            prows.append([s["slug"], f"{t:.4f}", date, f"{p['y']:.6g}", f"{p['y'] / norm:.6g}",
                          f"{fitted:.6g}" if fitted else "",
                          f"{math.exp(band[1]) / norm:.6g}" if band else "",
                          f"{math.exp(band[2]) / norm:.6g}" if band else "",
                          f"{p['ratio']:.6g}" if p.get("ratio") else "", p.get("n", "")])
    with (out_dir / "series.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, COLUMNS, lineterminator="\n", extrasaction="ignore")
        w.writeheader()
        w.writerows(srows)
    with (out_dir / "points.csv").open("w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["slug", "t", "period", "y", "rel", "trend_rel", "low_rel", "high_rel", "ratio", "n"])
        w.writerows(prows)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", type=Path, default=ROOT)
    build(ap.parse_args().out_dir)
