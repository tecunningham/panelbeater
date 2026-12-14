"""CNRFC deterministic hourly forecasts (American River group, 12Z) -> daily-mean flow forecast vs observed.
Usage: python -I process.py RAW_ZIP_DIR OUT_DIR
Each archived CSV spans issue-5d (observed/estimated, QINE) .. issue+10d (forecast). Forecast for day k (k=1..5) is the
mean over (issue+(k-1)d, issue+k d]. Realized = mean over the same window from the PAST segment of a later file
(first available issued 2,3,1,4 days after the window end). Naive = mean of the 24 h before issue in the same file.
"""
import sys, os, glob, io, zipfile
import numpy as np, pandas as pd
raw, out = sys.argv[1], sys.argv[2]
POINTS = ["FOLC1", "NFDC1", "HLLC1", "UNVC1", "ICHC1", "FMDC1"]  # QINE (observed/estimated inflow) in all years
frames = {}
for fn in sorted(glob.glob(os.path.join(raw, "*_american.zip"))):
    issue = pd.Timestamp(os.path.basename(fn)[:10][:8] + " 12:00")
    try:
        z = zipfile.ZipFile(fn); d = pd.read_csv(io.BytesIO(z.read(z.namelist()[0])), skiprows=[1])
    except Exception as e:
        print("bad", fn, e); continue
    d = d.rename(columns={d.columns[0]: "GMT"}); d["GMT"] = pd.to_datetime(d.GMT); d = d.set_index("GMT")
    frames[issue] = d[[c for c in POINTS if c in d.columns]].apply(pd.to_numeric, errors="coerce")
issues = sorted(frames)
day = pd.Timedelta("1D")
def wmean(df, col, a, b):
    if col not in df: return np.nan
    s = df[col][(df.index > a) & (df.index <= b)]
    return s.mean() if len(s) >= 20 else np.nan
rows = []
for I in issues:
    f = frames[I]
    for col in f.columns:
        naive = wmean(f, col, I - day, I)
        for k in range(1, 6):
            a, b = I + (k - 1) * day, I + k * day
            fc = wmean(f, col, a, b)
            obs, src = np.nan, None
            for lag in (2, 3, 1, 4):
                J = b + lag * day
                if J in frames:
                    v = wmean(frames[J], col, a, b)
                    if not np.isnan(v): obs, src = v, J; break
            rows.append((I, b, k, col, fc, obs, naive, src))
r = pd.DataFrame(rows, columns=["issue", "valid_end", "k", "point", "fc", "obs", "naive", "obs_file"])
clean = pd.DataFrame({"issue_time_utc": r.issue.dt.strftime("%Y-%m-%dT%H:%MZ"),
    "target_window_end_utc": r.valid_end.dt.strftime("%Y-%m-%dT%H:%MZ"), "horizon_days": r.k,
    "forecaster": "NWS CNRFC deterministic (forecaster-adjusted, QPF-forced)", "target_id": r.point + "_flow_24h_mean",
    "forecast_value": r.fc.round(4), "realized": r.obs.round(4), "units": "kcfs (24h mean)",
    "naive_persistence": r.naive.round(4), "realized_from_issue": r.obs_file.dt.strftime("%Y-%m-%d")})
os.makedirs(out, exist_ok=True)
clean.to_csv(f"{out}/cnrfc_american_clean.csv.gz", index=False, compression="gzip")
e = r.dropna(subset=["fc", "obs", "naive"]).copy()
e["ae"] = (e.fc - e.obs).abs(); e["ae_naive"] = (e.naive - e.obs).abs()
e["month"] = e.issue.dt.strftime("%Y-%m"); e["wy"] = (e.issue.dt.year + (e.issue.dt.month >= 10)).astype(int)
for per, fn in [("month", "cnrfc_monthly_summary.csv"), ("wy", "cnrfc_wateryear_summary.csv")]:
    g = e.groupby([per, "point", "k"]).agg(n=("ae", "size"), mae=("ae", "mean"), mae_naive=("ae_naive", "mean"),
                                           mean_obs=("obs", "mean")).reset_index()
    g["rel_mae"] = g.mae / g.mae_naive
    g.round(5).to_csv(f"{out}/{fn}", index=False)
g = e[e.point == "FOLC1"].groupby(["wy", "k"]).apply(lambda x: x.ae.sum() / x.ae_naive.sum()).unstack()
print(g.round(2).to_string()); print("issues", len(issues), issues[0], issues[-1], "rows", len(clean), "with obs", len(e))
