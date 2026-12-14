"""Build clean FluSight ensemble/baseline forecast-vs-outcome table + weekly/monthly WIS summaries.
Usage: python -I process.py RAW_DIR OUT_DIR   (RAW_DIR = output of download.sh)
"""
import sys, glob, os
import numpy as np, pandas as pd

raw, out = sys.argv[1], sys.argv[2]
QS = [0.01, 0.025] + [round(0.05 * i, 2) for i in range(1, 20)] + [0.975, 0.99]

def load_old(model, outname):
    fs = sorted(glob.glob(f"{raw}/old/data-forecasts/{model}/*-{model}.csv"))
    df = pd.concat([pd.read_csv(f, dtype={"location": str}) for f in fs])
    df = df[df.type == "quantile"].copy()
    df["horizon"] = df.target.str.extract(r"^(\d+) wk")[0].astype(int) - 1  # old "1 wk ahead" == hub horizon 0
    df = df.rename(columns={"forecast_date": "issue_date", "quantile": "q"})
    df["era"] = "Flusight-forecast-data (2021/22-2022/23)"
    df["forecaster"] = outname
    return df[["issue_date", "target_end_date", "horizon", "location", "q", "value", "forecaster", "era"]]

def load_hub(model):
    fs = sorted(glob.glob(f"{raw}/hub/model-output/{model}/*-{model}.csv"))
    df = pd.concat([pd.read_csv(f, dtype={"location": str, "output_type_id": str}) for f in fs])
    df = df[(df.output_type == "quantile") & (df.target == "wk inc flu hosp") & (df.horizon.astype(str) != "-1")].copy()
    df["horizon"] = df.horizon.astype(int)
    df = df[df.horizon >= 0]
    df["q"] = df.output_type_id.astype(float)
    df = df.rename(columns={"reference_date": "issue_date"})
    df["era"] = "FluSight-forecast-hub (2023/24-)"
    df["forecaster"] = model
    return df[["issue_date", "target_end_date", "horizon", "location", "q", "value", "forecaster", "era"]]

q = pd.concat([load_old("Flusight-ensemble", "FluSight-ensemble"), load_old("Flusight-baseline", "FluSight-baseline"),
               load_hub("FluSight-ensemble"), load_hub("FluSight-baseline")])
q["q"] = q.q.round(3)
q = q[q.q.isin(QS)]

# realized values: latest hub target file; fall back to archived old-repo final truth for weeks before 2022-02-05
t_new = pd.read_csv(f"{raw}/hub/target-data/target-hospital-admissions.csv", dtype={"location": str})[["date", "location", "value"]]
t_new["truth_source"] = "hub target-hospital-admissions.csv (latest)"
t_old = pd.read_csv(f"{raw}/old/data-truth/truth-Incident Hospitalizations.csv", dtype={"location": str})[["date", "location", "value"]]
t_old["truth_source"] = "old repo truth-Incident Hospitalizations.csv (2023-11 vintage)"
t_old = t_old[pd.to_datetime(t_old.date) < pd.to_datetime(t_new.date.min())]
truth = pd.concat([t_new, t_old]).rename(columns={"date": "target_end_date", "value": "realized"})

key = ["issue_date", "target_end_date", "horizon", "location", "forecaster", "era"]
w = q.pivot_table(index=key, columns="q", values="value", aggfunc="first")
w = w[w.notna().sum(axis=1) == len(QS)]  # full quantile sets only
w = w.reset_index().merge(truth, on=["target_end_date", "location"], how="left")
y = w["realized"].to_numpy()
qa = w[QS].to_numpy()
tau = np.array(QS)
pin = np.where(y[:, None] < qa, (1 - tau) * (qa - y[:, None]), tau * (y[:, None] - qa))
w["wis"] = pin.sum(axis=1) / (len(QS) // 2 + 0.5)    # Bracher et al. 2021, K=11 intervals + median
w["abs_err_median"] = (w[0.5] - w["realized"]).abs()
w["cov95"] = ((y >= w[0.025]) & (y <= w[0.975])).astype(float)
w.loc[w.realized.isna(), ["wis", "abs_err_median", "cov95"]] = np.nan
clean = pd.DataFrame({
    "issue_date": w.issue_date, "target_end_date": w.target_end_date, "horizon_weeks": w.horizon,
    "forecaster": w.forecaster, "target_id": "wk inc flu hosp|" + w.location, "location": w.location,
    "forecast_median": w[0.5], "q025": w[0.025], "q975": w[0.975], "realized": w.realized,
    "units": "weekly confirmed influenza hospital admissions (count)", "wis": w.wis.round(3),
    "abs_err_median": w.abs_err_median, "cov95": w.cov95, "era": w.era, "truth_source": w.truth_source})
clean = clean.sort_values(["issue_date", "forecaster", "location", "horizon_weeks"])
os.makedirs(out, exist_ok=True)
clean.to_csv(f"{out}/flusight_clean.csv.gz", index=False, compression="gzip")

s = clean.dropna(subset=["wis"])
# pair ensemble with baseline on identical (issue, target, horizon, location) to get relative WIS
p = s.pivot_table(index=["issue_date", "target_end_date", "horizon_weeks", "location"], columns="forecaster",
                  values=["wis", "abs_err_median", "cov95"]).dropna()
p.columns = [f"{a}_{b}" for a, b in p.columns]
p = p.reset_index()
p["month"] = p.issue_date.str[:7]
for per, fn in [("month", "flusight_monthly_summary.csv"), ("issue_date", "flusight_weekly_summary.csv")]:
    g = p.groupby([per, "horizon_weeks"]).agg(
        n=("wis_FluSight-ensemble", "size"),
        n_locations=("location", "nunique"),
        wis_ensemble=("wis_FluSight-ensemble", "mean"), wis_baseline=("wis_FluSight-baseline", "mean"),
        mae_ensemble=("abs_err_median_FluSight-ensemble", "mean"), mae_baseline=("abs_err_median_FluSight-baseline", "mean"),
        cov95_ensemble=("cov95_FluSight-ensemble", "mean")).reset_index()
    g["rel_wis"] = g.wis_ensemble / g.wis_baseline
    g["rel_mae"] = g.mae_ensemble / g.mae_baseline
    g.round(4).to_csv(f"{out}/{fn}", index=False)
# season summary (season = Aug-Jul)
d = pd.to_datetime(p.issue_date)
p["season"] = np.where(d.dt.month >= 8, d.dt.year.astype(str) + "/" + (d.dt.year + 1).astype(str).str[2:],
                       (d.dt.year - 1).astype(str) + "/" + d.dt.year.astype(str).str[2:])
g = p.groupby(["season", "horizon_weeks"]).agg(n=("location", "size"), n_issue_dates=("issue_date", "nunique"),
        wis_ensemble=("wis_FluSight-ensemble", "mean"), wis_baseline=("wis_FluSight-baseline", "mean"),
        cov95_ensemble=("cov95_FluSight-ensemble", "mean")).reset_index()
g["rel_wis"] = g.wis_ensemble / g.wis_baseline
g.round(4).to_csv(f"{out}/flusight_season_summary.csv", index=False)
print(g.to_string())
print("clean rows", len(clean), "missing realized", clean.realized.isna().sum())
