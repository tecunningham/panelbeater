"""Season-level relative WIS of the FluSight ensemble, averaged across states.
Usage: python -I state_relative.py DATA_DIR   (DATA_DIR holds flusight_clean.csv.gz, the output of process.py)

For each season, horizon and state: rel = sum of ensemble WIS / sum of baseline WIS over the weeks both
models forecast. The season value is the geometric mean of rel across states (the mean of the state
log ratios), so every state counts equally and the size of the epidemic cancels within each state.
The national (US) row is left out because it is the sum of the states.
"""
import sys
import numpy as np, pandas as pd

d = sys.argv[1]
c = pd.read_csv(f"{d}/flusight_clean.csv.gz", dtype={"location": str}).dropna(subset=["wis"])
c = c[c.location != "US"]
p = c.pivot_table(index=["issue_date", "target_end_date", "horizon_weeks", "location"], columns="forecaster",
                  values="wis").dropna().reset_index()
dt = pd.to_datetime(p.issue_date)
p["season_start"] = np.where(dt.dt.month >= 8, dt.dt.year, dt.dt.year - 1)  # season = Aug-Jul, as in process.py
st = p.groupby(["season_start", "horizon_weeks", "location"]).agg(
    n=("issue_date", "size"), ens=("FluSight-ensemble", "sum"), base=("FluSight-baseline", "sum")).reset_index()
st = st[(st.ens > 0) & (st.base > 0)]
st["log_rel"] = np.log(st.ens / st.base)
dates = p.groupby(["season_start", "horizon_weeks"]).issue_date.agg(["min", "max", "nunique"])
g = st.groupby(["season_start", "horizon_weeks"]).agg(
    n=("n", "sum"), n_states=("location", "size"), wis_ensemble=("ens", "sum"), wis_baseline=("base", "sum"),
    mean_log_rel=("log_rel", "mean"), sd_log_rel=("log_rel", "std")).reset_index()
g["wis_ensemble"] /= g.n
g["wis_baseline"] /= g.n
g["rel_wis_state_geomean"] = np.exp(g.mean_log_rel)
g["rel_wis_pooled"] = g.wis_ensemble / g.wis_baseline
g = g.merge(dates.reset_index().rename(columns={"min": "first_issue", "max": "last_issue", "nunique": "n_issue_dates"}))
g.insert(1, "season", g.season_start.astype(str) + "/" + (g.season_start + 1).astype(str).str[2:])
g.round(4).to_csv(f"{d}/flusight_state_season_summary.csv", index=False)
print(g.round(4).to_string())
