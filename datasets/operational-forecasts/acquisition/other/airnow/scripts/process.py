"""AirNow next-day AQI forecasts (state/local agency forecasters) vs observed daily AQI.
Usage: python -I process.py RAW_DIR OUT_DIR [FULL_CLEAN_OUT.csv.gz]
RAW_DIR: per-day <YYYYMMDD>.FY.gz files from download.sh (F = forecast, Y = yesterday's observed daily AQI).
Forecast taken from the snapshot of day V-1 for valid day V (latest forecast issued <= V-1; lead = V - issue date).
Realized = Y record for day V (from snapshot V+1, else any snapshot). Naive = observed AQI/category for issue_date-1.
"""
import sys, os, glob, gzip
import numpy as np, pandas as pd
raw, out = sys.argv[1], sys.argv[2]
CAT = {"Good": 1, "Moderate": 2, "Unhealthy for Sensitive Groups": 3, "Unhealthy": 4, "Very Unhealthy": 5, "Hazardous": 6}
def aqi_cat(a):
    return np.select([a <= 50, a <= 100, a <= 150, a <= 200, a <= 300, a > 300], [1, 2, 3, 4, 5, 6], default=np.nan)
F, Y = [], []
for fn in sorted(glob.glob(os.path.join(raw, "*.FY.gz"))):
    snap = pd.Timestamp(os.path.basename(fn)[:8])
    try:
        lines = gzip.open(fn, "rt", encoding="latin-1").read().splitlines()
    except Exception as e:
        print("bad", fn, e); continue
    nxt = (snap + pd.Timedelta("1D")).strftime("%m/%d/%y")
    for l in lines:
        p = l.split("|")
        if len(p) < 15: continue
        if p[5] == "F" and p[1] != nxt: continue  # keep only next-day forecasts from each snapshot (memory)
        rec = (snap, sys.intern(p[0]), sys.intern(p[1]), p[5], sys.intern(p[7].strip()), sys.intern(p[8].strip()),
               sys.intern(p[11].strip().upper()), p[12].strip(), sys.intern(p[13].strip()), sys.intern(p[16].strip()) if len(p) > 16 else "")
        (F if p[5] == "F" else Y).append(rec)
cols = ["snap", "issue", "valid", "type", "area", "state", "pollutant", "aqi", "category", "agency"]
F = pd.DataFrame(F, columns=cols); Y = pd.DataFrame(Y, columns=cols)
for d in (F, Y):
    d["issue"] = pd.to_datetime(d.issue, format="%m/%d/%y", errors="coerce")
    d["valid"] = pd.to_datetime(d.valid, format="%m/%d/%y", errors="coerce")
    d["aqi"] = pd.to_numeric(d.aqi, errors="coerce")
    d["cat"] = d.category.map(CAT)
key = ["area", "state", "pollutant"]
# observed daily AQI: prefer the snapshot taken the day after valid
Y["pref"] = (Y.snap - Y.valid).dt.days == 1
obs = Y.dropna(subset=["valid"]).sort_values("pref").groupby(key + ["valid"]).tail(1)
obs = obs[key + ["valid", "aqi", "cat"]].rename(columns={"aqi": "obs_aqi", "cat": "obs_cat"})
obs["obs_cat"] = obs.obs_cat.fillna(pd.Series(aqi_cat(obs.obs_aqi.to_numpy()), index=obs.index))
# next-day forecasts: snapshot V-1, valid V
f = F[(F.valid - F.snap).dt.days == 1].copy()
f["lead_days"] = (f.valid - f.issue).dt.days
f = f[f.lead_days.between(1, 2)].drop_duplicates(key + ["valid"], keep="last")
f = f.merge(obs, on=key + ["valid"], how="left")
nv = obs.rename(columns={"valid": "issue", "obs_aqi": "naive_aqi", "obs_cat": "naive_cat"})
nv["issue"] = nv.issue + pd.Timedelta("1D")  # observation for issue_date-1
f = f.merge(nv, on=key + ["issue"], how="left")
f["fc_cat"] = f.cat.fillna(pd.Series(aqi_cat(f.aqi.to_numpy()), index=f.index))
clean = pd.DataFrame({"issue_date": f.issue.dt.strftime("%Y-%m-%d"), "target_date": f.valid.dt.strftime("%Y-%m-%d"),
    "horizon_days": f.lead_days, "forecaster": f.agency, "target_id": f.area + "|" + f.state + "|" + f.pollutant,
    "forecast_aqi": f.aqi, "forecast_category": f.fc_cat, "realized_aqi": f.obs_aqi, "realized_category": f.obs_cat,
    "units": "daily AQI (category 1=Good..6=Hazardous)", "naive_persistence_aqi": f.naive_aqi, "naive_persistence_category": f.naive_cat})
os.makedirs(out, exist_ok=True)
full = sys.argv[3] if len(sys.argv) > 3 else None   # optional path for the full clean table (large; not committed)
if full: clean.to_csv(full, index=False, compression="gzip")
SUB = {"Atlanta|GA", "Boston|MA", "Chicago|IL", "Dallas-Fort Worth|TX", "Denver-Boulder|CO", "Denver/Boulder|CO", "Denver|CO", "Houston-Galveston-Brazoria|TX", "Los Angeles|CA",
       "Phoenix|AZ", "New York City Region|NY", "Philadelphia|PA", "Salt Lake City|UT", "Seattle-Bellevue-Kent Valley|WA",
       "Metropolitan Washington|DC", "Sacramento|CA", "St. Louis|MO", "Detroit|MI", "Minneapolis-St. Paul|MN", "Pittsburgh|PA", "Baltimore|MD", "Charlotte|NC"}
sub = clean[clean.target_id.str.rsplit("|", n=1).str[0].isin(SUB)]
sub.to_csv(f"{out}/airnow_nextday_clean_subset.csv.gz", index=False, compression="gzip")
print("subset areas found", sub.target_id.str.rsplit("|", n=1).str[0].nunique(), "rows", len(sub))
e = clean.dropna(subset=["forecast_category", "realized_category"]).copy()
e["pollutant"] = e.target_id.str.split("|").str[2]
e["month"] = e.target_date.str[:7]
e["cat_hit"] = (e.forecast_category == e.realized_category).astype(float)
e["cat_hit_naive"] = np.where(e.naive_persistence_category.notna(), (e.naive_persistence_category == e.realized_category).astype(float), np.nan)
e["ae"] = (e.forecast_aqi - e.realized_aqi).abs()
e["ae_naive"] = np.where(e.forecast_aqi.notna(), (e.naive_persistence_aqi - e.realized_aqi).abs(), np.nan)
e["exceed_obs"] = e.realized_category >= 3; e["exceed_fc"] = e.forecast_category >= 3
g = e.groupby(["month", "pollutant"]).agg(n=("cat_hit", "size"), n_areas=("target_id", "nunique"),
    cat_accuracy=("cat_hit", "mean"), cat_accuracy_naive=("cat_hit_naive", "mean"),
    n_numeric=("ae", "count"), mae_aqi=("ae", "mean"), mae_aqi_naive=("ae_naive", "mean"),
    n_obs_usg_plus=("exceed_obs", "sum"), hits_usg_plus=("exceed_fc", lambda s: (s & e.loc[s.index, "exceed_obs"]).sum()),
    n_fc_usg_plus=("exceed_fc", "sum")).reset_index()
g.round(5).to_csv(f"{out}/airnow_monthly_summary.csv", index=False)
print(g.groupby(g.month.str[:4]).agg(n=("n", "sum"), acc=("cat_accuracy", "mean"), accn=("cat_accuracy_naive", "mean"), mae=("mae_aqi", "mean"), maen=("mae_aqi_naive", "mean")).round(3).to_string())
print("clean rows", len(clean), "with realized", clean.realized_category.notna().sum())
