"""Forecast-vs-final table for U.S. corn/soybean/wheat production from parsed WASDE releases.
Usage: python -I build.py OUT_DIR   (reads OUT_DIR/wasde_parsed_releases.csv)
"""
import sys
import numpy as np, pandas as pd
out = sys.argv[1]
d = pd.read_csv(f"{out}/wasde_parsed_releases.csv"); d = d[d.item == "production"]
d["rp"] = pd.PeriodIndex(d.release, freq="M")
# realized: value for MY Y in the first (final) column of the latest release listing Y there (post NASS revisions)
fin = d.sort_values("rp").groupby(["crop", "my_first"]).tail(1)[["crop", "my_first", "value_first", "release"]]
fin.columns = ["crop", "my", "realized", "realized_release"]; fin["realized_status"] = "final (first column)"
# provisional: latest 'Est.' column value for MYs not yet in the first column
est = d.sort_values("rp").groupby(["crop", "my_est"]).tail(1)[["crop", "my_est", "value_est", "release"]]
est.columns = ["crop", "my", "realized", "realized_release"]; est["realized_status"] = "provisional (Est. column)"
real = pd.concat([fin, est[~est.set_index(["crop", "my"]).index.isin(fin.set_index(["crop", "my"]).index)]])
# target (resolution) month: NASS annual summary - corn/soy January of Y+1; wheat (Small Grains Summary) September of Y
def target_month(crop, my):
    return pd.Period(f"{my+1}-01", "M") if crop in ("corn", "soybeans") else pd.Period(f"{my}-09", "M")
f = d[["release", "rp", "crop", "my_this", "value_this", "value_est", "file"]].rename(columns={"my_this": "my"})
f["target"] = [target_month(c, y) for c, y in zip(f.crop, f.my)]
f["h"] = [(t - r).n for t, r in zip(f.target, f.rp)]
f = f[f.h >= 0].merge(real, on=["crop", "my"], how="left")
clean = pd.DataFrame({"issue_month": f.release, "target_month": f.target.astype(str), "horizon_months": f.h,
    "forecaster": "USDA WAOB (WASDE; incorporates NASS crop forecasts from Aug/May)", "target_id": "US_" + f.crop + "_production_MY" + f.my.astype(str),
    "crop": f.crop, "marketing_year": f.my, "forecast_value": f.value_this, "realized": f.realized,
    "units": "million bushels", "naive_prev_year": f.value_est, "realized_status": f.realized_status,
    "realized_release": f.realized_release, "source_file": f.file}).sort_values(["crop", "issue_month"])
clean.to_csv(f"{out}/wasde_clean.csv", index=False)
e = clean.dropna(subset=["realized"]).copy()
e["ape"] = (e.forecast_value - e.realized).abs() / e.realized
e["ape_naive"] = (e.naive_prev_year - e.realized).abs() / e.realized
g = e.groupby(["marketing_year", "crop"]).agg(n=("ape", "size"), mape=("ape", "mean"), mape_naive=("ape_naive", "mean"),
    first_fcst_ape=("ape", "first"), last_fcst_ape=("ape", "last")).reset_index()
g["rel_mape"] = g.mape / g.mape_naive
g.round(5).to_csv(f"{out}/wasde_annual_summary.csv", index=False)
h = e.groupby(["marketing_year", "horizon_months"]).agg(n=("ape", "size"), mape=("ape", "mean"), mape_naive=("ape_naive", "mean")).reset_index()
h.round(5).to_csv(f"{out}/wasde_by_horizon_summary.csv", index=False)
print(len(clean), clean.marketing_year.min(), clean.marketing_year.max())
print(g.pivot(index="marketing_year", columns="crop", values="mape").round(4).to_string())
