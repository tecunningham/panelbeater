"""ENTSO-E day-ahead total load forecast vs actual (via OPSD 2020-10-06) -> clean hourly (subset) + daily/monthly summaries.
Usage: python -I process.py OPSD_60MIN_CSV OUT_DIR
"""
import sys, re
import numpy as np, pandas as pd
src, out = sys.argv[1], sys.argv[2]
hdr = pd.read_csv(src, nrows=0).columns
fc = [c for c in hdr if re.fullmatch(r"[A-Z]{2}(_[A-Z]{3})?_load_forecast_entsoe_transparency", c)]
zones = [c.replace("_load_forecast_entsoe_transparency", "") for c in fc]
zones = [z for z in zones if f"{z}_load_actual_entsoe_transparency" in hdr]
cols = ["utc_timestamp"] + [f"{z}_load_{k}_entsoe_transparency" for z in zones for k in ("forecast", "actual")]
d = pd.read_csv(src, usecols=cols, parse_dates=["utc_timestamp"])
d = d.set_index("utc_timestamp")
recs = []
for z in zones:
    x = pd.DataFrame({"forecast": d[f"{z}_load_forecast_entsoe_transparency"], "realized": d[f"{z}_load_actual_entsoe_transparency"]})
    x["naive_lag7d"] = x.realized.shift(24 * 7)  # actual load same hour one week earlier (known before day-ahead issue)
    x["zone"] = z
    recs.append(x.dropna(subset=["forecast", "realized"]))
a = pd.concat(recs).reset_index()
a = a[a.realized > 0]
a["ape"] = (a.forecast - a.realized).abs() / a.realized
a["ape_naive"] = (a.naive_lag7d - a.realized).abs() / a.realized
a["date"] = a.utc_timestamp.dt.strftime("%Y-%m-%d"); a["month"] = a.utc_timestamp.dt.strftime("%Y-%m")
for per, fn in [("date", "entsoe_load_daily_summary.csv.gz"), ("month", "entsoe_load_monthly_summary.csv")]:
    g = a.groupby(["zone", per]).agg(n_hours=("ape", "size"), mape=("ape", "mean"), mape_naive_lag7d=("ape_naive", "mean"),
                                     bias_mw=("forecast", "mean")).reset_index()
    g["bias_mw"] = g.bias_mw - a.groupby(["zone", per]).realized.mean().values
    g["rel_mape"] = g.mape / g.mape_naive_lag7d
    g.round(5).to_csv(f"{out}/{fn}", index=False, **({"compression": "gzip"} if fn.endswith("gz") else {}))
sub = a[a.zone.isin(["DE", "FR", "GB_GBN", "ES", "IT", "NL", "PL", "SE"])]
clean = pd.DataFrame({"issue_time": "D-1 (ENTSO-E rule: day-ahead, by ~2h before DA gate closure; not stored in data)",
    "target_time_utc": sub.utc_timestamp.dt.strftime("%Y-%m-%dT%H:%MZ"), "horizon": "day-ahead (approx 14-38 h)",
    "forecaster": "TSO via ENTSO-E Transparency (Day-ahead Total Load Forecast, 6.1.B)", "target_id": sub.zone + "_total_load",
    "forecast_value": sub.forecast.round(1), "realized": sub.realized.round(1), "units": "MW (hourly mean)",
    "naive_lag7d": sub.naive_lag7d.round(1)})
clean.to_csv(f"{out}/entsoe_load_clean_hourly_8zones.csv.gz", index=False, compression="gzip")
y = a.assign(year=a.utc_timestamp.dt.year).groupby(["zone", "year"]).agg(n=("ape", "size"), mape=("ape", "mean"), mape_naive=("ape_naive", "mean")).reset_index()
y.round(4).to_csv(f"{out}/entsoe_load_annual_summary.csv", index=False)
print(y[y.zone.isin(["DE", "FR", "GB_GBN", "ES", "IT", "NL", "PL"])].pivot(index="zone", columns="year", values="mape").round(3).to_string())
print("zones", len(zones), "rows", len(a), a.utc_timestamp.min(), a.utc_timestamp.max())
