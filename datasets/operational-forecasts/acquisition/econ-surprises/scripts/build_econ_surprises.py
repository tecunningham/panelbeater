"""Build a clean consensus-vs-first-release table for US (and other) economic
announcements, plus monthly/annual standardized absolute surprise summaries.

Inputs (downloaded, untrusted; read only as data):
  downloads/dataverse_kilian_vega_7VO7SR/mms_all_final2.tab   (Stata .dta, 1980-2008)
  downloads/hf_forexfactory_ehsanrs2/forex_factory_cache.csv  (2007-01 .. 2025-04-07)
  downloads/github_ehsanrs2_forexfactory_scraper/high_impact_events_calendar.csv
                                                               (high impact only, 2020-01 .. 2026-01-30)
Run:  python -I scripts/build_econ_surprises.py <econ-surprises dir>
"""
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

BASE = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
DL = BASE / "downloads"
OUT = BASE / "derived"
OUT.mkdir(exist_ok=True)

SD_CUTOFF = pd.Timestamp("2023-01-01")
MIN_PRE_OBS = 30

# ---------------------------------------------------------------------------
# MMS / Bloomberg survey medians from Kilian & Vega (2011, REStat) replication.
# Codes per the package readme.txt; NOTE codes 17/18 are swapped in the readme
# relative to the data (17 has values 408-1431 = new home sales, thousands SAAR;
# 18 has % m/m values = PCE). Code 70 duplicates 71/72 (UMich) and is dropped;
# code 32 (target-rate surprise) is not a consensus/actual pair and is dropped.
MMS = {
    1: ("US:UNEMPLOYMENT_RATE", "Unemployment rate", "percent"),
    2: ("US:CPI_MM", "CPI m/m", "percent m/m"),
    33: ("US:CORE_CPI_MM", "Core CPI m/m", "percent m/m"),
    8: ("US:PPI_MM", "PPI m/m", "percent m/m"),
    34: ("US:CORE_PPI_MM", "Core PPI m/m", "percent m/m"),
    7: ("US:NONFARM_PAYROLLS", "Nonfarm payrolls change", "thousands"),
    9: ("US:RETAIL_SALES_MM", "Retail sales m/m", "percent m/m"),
    11: ("US:INDUSTRIAL_PRODUCTION_MM", "Industrial production m/m", "percent m/m"),
    10: ("US:CAPACITY_UTILIZATION", "Capacity utilization", "percent"),
    4: ("US:HOUSING_STARTS", "Housing starts", "millions SAAR"),
    25: ("US:INITIAL_CLAIMS", "Initial jobless claims", "thousands"),
    3: ("US:DURABLE_GOODS_MM", "Durable goods orders m/m", "percent m/m"),
    17: ("US:NEW_HOME_SALES", "New home sales", "thousands SAAR"),
    18: ("US:PERSONAL_SPENDING_MM", "Personal consumption expenditures m/m", "percent m/m"),
    19: ("US:PERSONAL_INCOME_MM", "Personal income m/m", "percent m/m"),
    15: ("US:FACTORY_ORDERS_MM", "Factory orders m/m", "percent m/m"),
    12: ("US:BUSINESS_INVENTORIES_MM", "Business inventories m/m", "percent m/m"),
    13: ("US:CONSTRUCTION_SPENDING_MM", "Construction spending m/m", "percent m/m"),
    6: ("US:TRADE_BALANCE", "Trade balance", "USD billions"),
    14: ("US:CB_CONSUMER_CONFIDENCE", "Conference Board consumer confidence", "index"),
    16: ("US:ISM_MANUFACTURING", "ISM (NAPM) manufacturing index", "index"),
    5: ("US:LEADING_INDEX_MM", "Index of leading indicators m/m", "percent m/m"),
    21: ("US:CONSUMER_CREDIT", "Consumer credit", "USD billions"),
    20: ("US:FEDERAL_BUDGET", "Federal budget balance", "USD billions"),
    71: ("US:UMICH_SENTIMENT_PRELIM", "UMich consumer sentiment (prelim)", "index"),
    72: ("US:UMICH_SENTIMENT_FINAL", "UMich consumer sentiment (final)", "index"),
    26: ("US:GDP_ADVANCE", "GDP advance q/q SAAR", "percent q/q SAAR"),
    27: ("US:GDP_PRELIM", "GDP preliminary/second q/q SAAR", "percent q/q SAAR"),
    28: ("US:GDP_FINAL", "GDP final/third q/q SAAR", "percent q/q SAAR"),
}

# Forex Factory USD event name -> canonical id (only where definitions match MMS)
FF2CANON = {
    "Unemployment Rate": "US:UNEMPLOYMENT_RATE",
    "CPI m/m": "US:CPI_MM",
    "Core CPI m/m": "US:CORE_CPI_MM",
    "PPI m/m": "US:PPI_MM",
    "Core PPI m/m": "US:CORE_PPI_MM",
    "Non-Farm Employment Change": "US:NONFARM_PAYROLLS",
    "Retail Sales m/m": "US:RETAIL_SALES_MM",
    "Industrial Production m/m": "US:INDUSTRIAL_PRODUCTION_MM",
    "Capacity Utilization Rate": "US:CAPACITY_UTILIZATION",
    "Housing Starts": "US:HOUSING_STARTS",
    "Unemployment Claims": "US:INITIAL_CLAIMS",
    "Durable Goods Orders m/m": "US:DURABLE_GOODS_MM",
    "New Home Sales": "US:NEW_HOME_SALES",
    "Personal Spending m/m": "US:PERSONAL_SPENDING_MM",
    "Personal Income m/m": "US:PERSONAL_INCOME_MM",
    "Factory Orders m/m": "US:FACTORY_ORDERS_MM",
    "Business Inventories m/m": "US:BUSINESS_INVENTORIES_MM",
    "Construction Spending m/m": "US:CONSTRUCTION_SPENDING_MM",
    "Trade Balance": "US:TRADE_BALANCE",
    "CB Consumer Confidence": "US:CB_CONSUMER_CONFIDENCE",
    "ISM Manufacturing PMI": "US:ISM_MANUFACTURING",
    "CB Leading Index m/m": "US:LEADING_INDEX_MM",
    "Consumer Credit m/m": "US:CONSUMER_CREDIT",
    "Federal Budget Balance": "US:FEDERAL_BUDGET",
    "Prelim UoM Consumer Sentiment": "US:UMICH_SENTIMENT_PRELIM",
    "Revised UoM Consumer Sentiment": "US:UMICH_SENTIMENT_FINAL",
    "Advance GDP q/q": "US:GDP_ADVANCE",
    "Prelim GDP q/q": "US:GDP_PRELIM",
    "Final GDP q/q": "US:GDP_FINAL",
}

MULT = {"": 1.0, "K": 1e3, "M": 1e6, "B": 1e9, "T": 1e12}
UNIT_NAME = {"%": "percent", "K": "thousands", "M": "millions", "B": "billions", "T": "trillions", "": "level/index"}
VAL_RE = re.compile(r"^\s*(-?\d+(?:\.\d+)?)\s*([KMBT%]?)\s*$")


def parse_val(s):
    if not isinstance(s, str):
        return np.nan, None
    m = VAL_RE.match(s.replace(",", ""))
    if not m:
        return np.nan, None
    return float(m.group(1)), m.group(2)


def load_mms():
    d = pd.read_stata(DL / "dataverse_kilian_vega_7VO7SR" / "mms_all_final2.tab", convert_categoricals=False)
    rows = []
    for code, (cid, name, unit) in MMS.items():
        a, f = d[f"act{code}"], d[f"fore{code}"]
        m = a.notna() & f.notna()
        for (_, r), av, fv in zip(d[m].iterrows(), a[m], f[m]):
            rows.append(dict(
                indicator_id=cid, indicator_name=name, currency="USD",
                release_date=pd.Timestamp(int(r.year), int(r.month), int(r.day)).strftime("%Y-%m-%d"),
                release_datetime_utc="", time_known=False,
                forecast_consensus=round(float(fv), 6), actual_first_release=round(float(av), 6),
                units=unit, ff_previous_field=np.nan,
                forecast_type="MMS/Bloomberg survey median (as compiled by Kilian & Vega 2011)",
                source="kilian_vega_2011_dataverse_7VO7SR", source_event=f"act{code}/fore{code}"))
    return pd.DataFrame(rows)


def load_ff(path, src, tz_artifacts):
    d = pd.read_csv(path, dtype=str, usecols=range(7))
    d = d[d.Actual.notna() & d.Forecast.notna()].copy()
    d = d.drop_duplicates(["DateTime", "Currency", "Event"])
    local_time = d.DateTime.str[11:19]
    # local calendar date as recorded (offset preserved) -> release date
    d["release_date"] = d.DateTime.str[:10]
    if tz_artifacts:
        # In the 2007-2025 snapshot many events carry 00:00:00 / 23:59:59 local time,
        # which is a collection artefact / 'all day' marker, not the true release time.
        d["time_known"] = ~local_time.isin(["00:00:00", "23:59:59"])
    else:
        d["time_known"] = True
    utc = pd.to_datetime(d.DateTime, utc=True, format="ISO8601")
    d["release_datetime_utc"] = np.where(d.time_known, utc.dt.strftime("%Y-%m-%dT%H:%M:%SZ"), "")
    if not tz_artifacts:
        d["release_date"] = utc.dt.strftime("%Y-%m-%d")
    pa = d.Actual.map(parse_val)
    pf = d.Forecast.map(parse_val)
    pp = d.Previous.map(parse_val)
    d["a_num"], d["a_suf"] = [x[0] for x in pa], [x[1] for x in pa]
    d["f_num"], d["f_suf"] = [x[0] for x in pf], [x[1] for x in pf]
    d["p_num"], d["p_suf"] = [x[0] for x in pp], [x[1] for x in pp]
    d = d[d.a_num.notna() & d.f_num.notna()].copy()
    out = []
    for (cur, ev), g in d.groupby(["Currency", "Event"]):
        if g.a_suf.eq("%").any() != g.a_suf.eq("%").all() or g.f_suf.eq("%").any() != g.f_suf.eq("%").all():
            g = g[g.a_suf.eq("%") == g.f_suf.eq("%")]
        if g.empty:
            continue
        suf = g.a_suf.mode().iloc[0]
        if suf == "%":
            scale = lambda v, s: v
        else:
            scale = lambda v, s, base=MULT[suf]: v * MULT.get(s or "", 1.0) / base if s != "%" else np.nan
        g = g.assign(
            forecast_consensus=[scale(v, s) for v, s in zip(g.f_num, g.f_suf)],
            actual_first_release=[scale(v, s) for v, s in zip(g.a_num, g.a_suf)],
            ff_previous_field=[scale(v, s) if s is not None else np.nan for v, s in zip(g.p_num, g.p_suf)],
        )
        canon = FF2CANON.get(ev) if cur == "USD" else None
        g["indicator_id"] = canon or f"FF:{cur}:{ev}"
        g["indicator_name"] = ev
        g["currency"] = cur
        g["units"] = UNIT_NAME.get(suf, suf)
        g["forecast_type"] = "Forex Factory 'Forecast' field (aggregated expectation; methodology not verified, not guaranteed survey median)"
        g["source"] = src
        g["source_event"] = ev
        out.append(g)
    d = pd.concat(out)
    cols = ["indicator_id", "indicator_name", "currency", "release_date", "release_datetime_utc", "time_known",
            "forecast_consensus", "actual_first_release", "units", "ff_previous_field", "forecast_type", "source", "source_event"]
    return d[cols]


def main():
    mms = load_mms()
    ff = load_ff(DL / "hf_forexfactory_ehsanrs2" / "forex_factory_cache.csv", "forexfactory_hf_ehsanrs2_2007_2025", True)
    ffh = load_ff(DL / "github_ehsanrs2_forexfactory_scraper" / "high_impact_events_calendar.csv",
                  "forexfactory_github_high_impact_2020_2026", False)
    ff_end = ff.release_date.max()
    ffh = ffh[ffh.release_date > ff_end]

    # Overlap validation MMS vs FF (2007-2008)
    ov = mms.merge(ff[ff.indicator_id.str.startswith("US:")], on=["indicator_id", "release_date"], suffixes=("_mms", "_ff"))
    ov["actual_match"] = np.isclose(ov.actual_first_release_mms, ov.actual_first_release_ff, atol=0.051)
    ov["forecast_match"] = np.isclose(ov.forecast_consensus_mms, ov.forecast_consensus_ff, atol=0.051)
    val = ov.groupby("indicator_id").agg(n=("actual_match", "size"), actual_match_rate=("actual_match", "mean"),
                                         forecast_match_rate=("forecast_match", "mean")).round(3)
    val.to_csv(OUT / "validation_mms_vs_forexfactory_overlap_2007_2008.csv")
    print(val.to_string())
    print("overall", ov.actual_match.mean().round(3), ov.forecast_match.mean().round(3), len(ov))

    # Combined: MMS before 2007, Forex Factory from 2007 on
    allr = pd.concat([mms[mms.release_date < "2007-01-01"], ff, ffh], ignore_index=True)
    allr = allr.sort_values(["indicator_id", "release_date", "release_datetime_utc"]).reset_index(drop=True)
    # naive baseline: previous first-release actual of the same indicator
    allr["naive_prev_actual"] = allr.groupby("indicator_id").actual_first_release.shift(1)
    allr["surprise"] = allr.actual_first_release - allr.forecast_consensus
    allr["naive_error"] = allr.actual_first_release - allr.naive_prev_actual
    rd = pd.to_datetime(allr.release_date)
    pre = allr[rd < SD_CUTOFF]
    sd = pre.groupby("indicator_id").surprise.agg(["std", "count"]).rename(columns={"std": "sd_pre2023", "count": "n_pre2023"})
    allr = allr.merge(sd, left_on="indicator_id", right_index=True, how="left")
    ok = (allr.n_pre2023 >= MIN_PRE_OBS) & (allr.sd_pre2023 > 0)
    allr["std_abs_surprise"] = np.where(ok, allr.surprise.abs() / allr.sd_pre2023, np.nan)
    allr["std_abs_naive_error"] = np.where(ok, allr.naive_error.abs() / allr.sd_pre2023, np.nan)
    for c in ["surprise", "naive_error", "sd_pre2023", "std_abs_surprise", "std_abs_naive_error"]:
        allr[c] = allr[c].round(6)
    allr.to_csv(OUT / "econ_surprises_clean.csv", index=False)
    print("rows", len(allr), "indicators", allr.indicator_id.nunique())

    # Summaries
    s = allr[allr.std_abs_surprise.notna()].copy()
    s["month"] = s.release_date.str[:7]
    s["year"] = s.release_date.str[:4].astype(int)
    years_ff = s[(s.year >= 2008) & (s.year <= 2024)].groupby("indicator_id").year.nunique()
    panel = set(years_ff[years_ff == 17].index)
    scopes = {
        "US_all": s[s.currency == "USD"],
        "US_fixed_panel_2008_2024": s[s.indicator_id.isin(panel) & (s.currency == "USD")],
        "all_currencies": s,
    }

    def summ(g):
        return pd.Series({
            "n_releases": len(g),
            "n_indicators": g.indicator_id.nunique(),
            "mean_std_abs_surprise": g.std_abs_surprise.mean(),
            "median_std_abs_surprise": g.std_abs_surprise.median(),
            "n_with_naive": g.std_abs_naive_error.notna().sum(),
            "mean_std_abs_naive_error": g.std_abs_naive_error.mean(),
            "ratio_consensus_to_naive": g.std_abs_surprise[g.std_abs_naive_error.notna()].mean() / g.std_abs_naive_error.mean()
            if g.std_abs_naive_error.notna().any() else np.nan,
            "share_from_mms": (g.source.str.startswith("kilian")).mean(),
        })

    for per in ["month", "year"]:
        parts = []
        for name, g in scopes.items():
            r = g.groupby(per).apply(summ, include_groups=False).reset_index()
            r.insert(0, "scope", name)
            parts.append(r)
        res = pd.concat(parts)
        num = res.select_dtypes("float").columns
        res[num] = res[num].round(4)
        res.to_csv(OUT / f"econ_surprises_{'monthly' if per == 'month' else 'annual'}_summary.csv", index=False)
    pd.Series(sorted(panel), name="indicator_id").to_csv(OUT / "us_fixed_panel_indicators.csv", index=False)
    sd.reset_index().to_csv(OUT / "indicator_sd_pre2023.csv", index=False)


if __name__ == "__main__":
    main()
