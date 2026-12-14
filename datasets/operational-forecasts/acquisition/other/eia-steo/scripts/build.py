"""Build STEO forecast-vs-realized table and summaries from extract.py output.
Usage: python -I build.py STEO_LONG_CSV OUT_DIR
"""
import sys, os
import numpy as np, pandas as pd
src, out = sys.argv[1], sys.argv[2]
UNITS = {"WTIPUUS": "USD/bbl (WTI spot, monthly avg)", "BREPUUS": "USD/bbl (Brent spot, monthly avg)",
         "NGHHMCF": "USD/Mcf (Henry Hub spot, monthly avg)", "COPRPUS": "million b/d (US crude oil production)",
         "PATCPUSX": "million b/d (US petroleum products consumption)", "NGPRPUS": "Bcf/d (US dry gas production)",
         "NGTCPUS": "Bcf/d (US natural gas consumption)", "NGWGPUS": "Bcf (US working gas in storage, end of month)"}
d = pd.read_csv(src).drop(columns="sheet").drop_duplicates(["vintage", "series", "month"])
mi = lambda s: pd.PeriodIndex(s, freq="M")
d["vp"] = mi(d.vintage); d["mp"] = mi(d.month)
d["h"] = (d.mp - d.vp).apply(lambda x: x.n)

# --- vintage alignment check: history in vintage v vs vintage v+1 for same months
h = d[d.is_hist == 1][["vp", "series", "mp", "value"]]
nxt = h.copy(); nxt["vp"] = nxt.vp - 1
c = h.merge(nxt, on=["vp", "series", "mp"], suffixes=("", "_next"))
c["rel"] = (c.value - c.value_next).abs() / c.value_next.abs().clip(lower=1e-9)
chk = c.groupby(["vp", "series"]).rel.median().reset_index()
bad = chk[chk.rel > 0.02]
bad_v = set(bad[bad.series == "WTIPUUS"].vp)  # WTI spot history never revises: misalignment indicator
os.makedirs(out, exist_ok=True)
chk.assign(vintage=chk.vp.astype(str)).drop(columns="vp").round(5).to_csv(f"{out}/steo_vintage_alignment_check.csv", index=False)

# --- realized: value as published in the vintage issued 3 months after the target month (history),
#     fallback: latest vintage carrying it as history
hist = d[d.is_hist == 1]
r3 = hist[(hist.vp - hist.mp).apply(lambda x: x.n) == 3][["series", "mp", "value", "vintage"]].rename(
    columns={"value": "realized", "vintage": "realized_vintage"})
lat = hist.sort_values("vp").groupby(["series", "mp"]).tail(1)[["series", "mp", "value", "vintage"]].rename(
    columns={"value": "realized_latest", "vintage": "realized_latest_vintage"})
real = lat.merge(r3, on=["series", "mp"], how="left")
miss = real.realized.isna()
real.loc[miss, "realized"] = real.loc[miss, "realized_latest"]
real.loc[miss, "realized_vintage"] = real.loc[miss, "realized_latest_vintage"]

# naive: last historical month (vintage-1) as published in that same vintage
nv = hist[hist.h == -1][["vp", "series", "value"]].rename(columns={"value": "naive_persistence"})

# seasonal naive: same calendar month one year earlier, as published in the same vintage
sn = hist[["vp", "series", "mp", "value"]].rename(columns={"value": "naive_seasonal"}); sn["mp"] = sn.mp + 12
f = d[(d.is_hist == 0) & (d.h.between(0, 6))].merge(real, on=["series", "mp"], how="left").merge(nv, on=["vp", "series"], how="left")
f = f.merge(sn, on=["vp", "series", "mp"], how="left")
f = f[~f.vp.isin(bad_v)]
f["realized_is_settled"] = f.realized_vintage.notna() & (f.realized_vintage == (f.mp + 3).astype(str))
clean = pd.DataFrame({"issue_month": f.vintage, "target_month": f.month, "horizon_months": f.h,
    "forecaster": "EIA STEO (base case)", "target_id": f.series, "forecast_value": f.value,
    "realized": f.realized, "units": f.series.map(UNITS), "naive_persistence": f.naive_persistence, "naive_seasonal": f.naive_seasonal,
    "realized_vintage": f.realized_vintage, "realized_latest": f.realized_latest,
    "realized_is_settled_m3": f.realized_is_settled})
clean = clean.sort_values(["issue_month", "target_id", "horizon_months"])
clean.to_csv(f"{out}/steo_clean.csv.gz", index=False, compression="gzip")

e = clean.dropna(subset=["realized", "naive_persistence"]).copy()
e["ae"] = (e.forecast_value - e.realized).abs()
e["ape"] = e.ae / e.realized.abs()
e["ae_naive"] = (e.naive_persistence - e.realized).abs()
e["ae_seasonal"] = (e.naive_seasonal - e.realized).abs()
e["year"] = e.issue_month.str[:4]
for per, fn in [("issue_month", "steo_monthly_summary.csv"), ("year", "steo_annual_summary.csv")]:
    g = e.groupby([per, "target_id", "horizon_months"]).agg(n=("ae", "size"), mae=("ae", "mean"), mape=("ape", "mean"),
        mae_naive=("ae_naive", "mean"), mae_seasonal=("ae_seasonal", "mean")).reset_index()
    g["rel_mae"] = g.mae / g.mae_naive
    g["rel_mae_seasonal"] = g.mae / g.mae_seasonal
    g.round(5).to_csv(f"{out}/{fn}", index=False)
g = e.groupby(["year", "horizon_months"]).apply(lambda x: pd.Series({"n": len(x), "n_series": x.target_id.nunique(),
        "mean_log_rel_mae_by_series": np.log(x.groupby("target_id").ae.mean() / x.groupby("target_id").ae_naive.mean()).mean()})).reset_index()
g.round(4).to_csv(f"{out}/steo_annual_pooled.csv", index=False)
print("dropped misaligned vintages:", sorted(map(str, bad_v)))
print(bad.groupby("series").size())
print("clean rows", len(clean), "issue months", clean.issue_month.nunique(), clean.issue_month.min(), clean.issue_month.max())
print(g[g.horizon_months.isin([1, 3, 6])].pivot(index="year", columns="horizon_months", values="mean_log_rel_mae_by_series").round(2).to_string())
