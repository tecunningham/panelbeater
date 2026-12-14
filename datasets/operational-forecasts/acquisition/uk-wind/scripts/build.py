#!/usr/bin/env python3
"""Build clean UK wind forecast-vs-outturn files from raw downloads.

Run with python3 -I.  All inputs are raw files written by download.py / curl
(see ../NOTES.md and ../sources.json).

    python3 -I build.py --elexon RAW_ELEXON_DIR --neso-demand DIR --neso-boa DIR \
        --neso-da FILE --desnz ET_6.1.xlsx --skill skill.json --out OUTDIR

Outputs (OUTDIR):
  windfor_runs_all.csv.gz        every WINDFOR value with lead > 0 (all vintages)
  hourly_outturn.csv.gz          hourly FUELHH wind, AGWS wind, wind BOA volume, capacity
  forecast_pairs.csv.gz          fixed-lead forecast/outturn pairs (+ persistence)
  monthly_errors.csv             monthly error metrics by horizon definition
  capacity_monthly.csv           capacity series used for normalisation
  crosscheck_skill.csv           our band metrics vs ukenergydata skill.json
"""
import argparse
import glob
import gzip
import json
import os

import numpy as np
import pandas as pd

BANDS = [(0, 6), (6, 12), (12, 24), (24, 36), (36, 48), (48, 72), (72, 168)]
NOMINAL_H = [1, 6, 12, 24, 48]
LON = "Europe/London"


def load_json_dir(d):
    rows = []
    for f in sorted(glob.glob(os.path.join(d, "*.json.gz"))):
        with gzip.open(f) as fh:
            rows.extend(json.load(fh))
    return pd.DataFrame(rows)


def settlement_to_utc(date_series, sp_series):
    """Settlement date (London local) + period (1-based, 30 min from local midnight) -> UTC start."""
    d = pd.to_datetime(date_series)
    midnight = d.dt.tz_localize(LON, ambiguous="raise", nonexistent="raise").dt.tz_convert("UTC")
    return midnight + pd.to_timedelta((sp_series.astype(int) - 1) * 30, unit="min")


def load_windfor(raw):
    w = load_json_dir(os.path.join(raw, "WINDFOR"))
    w["publish"] = pd.to_datetime(w.publishTime, utc=True)
    w["target"] = pd.to_datetime(w.startTime, utc=True)
    w = w[["publish", "target", "generation"]].drop_duplicates()
    dup = w.duplicated(["publish", "target"], keep=False)
    if dup.any():
        print("WINDFOR conflicting duplicates:", dup.sum())
        w = w.drop_duplicates(["publish", "target"], keep="last")
    w["lead_h"] = (w.target - w.publish).dt.total_seconds() / 3600
    print("WINDFOR rows", len(w), "runs", w.publish.nunique(), w.publish.min(), w.publish.max())
    return w


def load_fuelhh(raw):
    f = load_json_dir(os.path.join(raw, "FUELHH"))
    f = f[f.fuelType == "WIND"].copy()
    f["start"] = pd.to_datetime(f.startTime, utc=True)
    f["pub"] = pd.to_datetime(f.publishTime, utc=True)
    f = f.sort_values("pub").drop_duplicates("start", keep="last")
    hh = f.set_index("start").generation.astype(float).sort_index()
    hr = hh.groupby(hh.index.floor("h")).agg(["mean", "count"])
    hourly = hr["mean"].where(hr["count"] == 2)
    print("FUELHH half-hours", len(hh), hh.index.min(), hh.index.max())
    return hourly.rename("fuelhh_wind_mw")


def load_agws(raw):
    d = os.path.join(raw, "AGWS")
    if not glob.glob(os.path.join(d, "*.json.gz")):
        return None
    a = load_json_dir(d)
    a = a[a.psrType.isin(["Wind Onshore", "Wind Offshore"])].copy()
    a["start"] = pd.to_datetime(a.startTime, utc=True)
    a = a.sort_values(["documentRevisionNumber", "publishTime"]).drop_duplicates(["start", "psrType"], keep="last")
    hh = a.groupby("start").agg(q=("quantity", "sum"), k=("psrType", "nunique"))
    hh = hh.q.where(hh.k == 2)
    hr = hh.groupby(hh.index.floor("h")).agg(["mean", "count"])
    return hr["mean"].where(hr["count"] == 2).rename("agws_wind_mw")


def load_boa(d):
    parts = []
    for f in sorted(glob.glob(os.path.join(d, "boa_data_*.csv"))):
        b = pd.read_csv(f)
        b["start"] = settlement_to_utc(b.Date, b.Settlement_Period)
        parts.append(b[["start", "Generator_Name", "BOA_Volume"]])
    b = pd.concat(parts)
    hh = b.groupby("start").BOA_Volume.sum()  # MW (negative = output reduced)
    # BOA_Volume unit is MW (NESO field metadata); hourly mean MW = sum of the two half-hour values / 2
    hr = hh.groupby(hh.index.floor("h")).sum() / 2.0
    span = pd.date_range(hh.index.min().floor("h"), hh.index.max().floor("h"), freq="h", tz="UTC")
    return hr.reindex(span, fill_value=0.0).rename("boa_wind_mw")


def load_neso_da(path):
    d = pd.read_csv(path)
    d["start"] = pd.to_datetime(d.Datetime_GMT).dt.tz_localize("UTC")
    d["issue"] = pd.to_datetime(d.Forecast_Timestamp).dt.tz_localize("UTC")
    d = d.sort_values("issue").drop_duplicates("start", keep="last")
    return d


def load_capacity(desnz, neso_demand_dir, da):
    import openpyxl
    wb = openpyxl.load_workbook(desnz, read_only=True, data_only=True)

    def qrow(sheet):
        rows = list(wb[sheet].iter_rows(values_only=True))
        hi = next(i for i, r in enumerate(rows) if r[0] and str(r[0]).startswith("CUMULATIVE INSTALLED CAPACITY"))
        hdr = rows[hi]
        out = {}
        for name in ["Onshore wind", "Offshore wind - seabed", "Offshore wind - floating"]:
            r = next(r for r in rows[hi + 1:hi + 10] if r[0] and str(r[0]).startswith(name))
            for h, v in zip(hdr[1:], r[1:]):
                if h is None or v is None or not isinstance(v, (int, float)):
                    continue
                y, q = str(h).split()[0], str(h).split()[1][0]
                out.setdefault((int(y), int(q)), 0.0)
                out[(int(y), int(q))] += float(v)
        return out

    uk = qrow("Quarter")
    ni = qrow("Northern Ireland - Qtr")
    q = pd.DataFrame([{"year": y, "q": qq, "uk_wind_mw": v, "ni_wind_mw": ni.get((y, qq))} for (y, qq), v in uk.items()])
    q["gb_wind_mw"] = q.uk_wind_mw - q.ni_wind_mw
    q["quarter_end"] = pd.PeriodIndex.from_fields(year=q.year, quarter=q.q, freq="Q").end_time.normalize()

    # NESO embedded wind capacity (historic demand data), monthly mean
    emb = []
    for f in sorted(glob.glob(os.path.join(neso_demand_dir, "demanddata*.csv"))):
        x = pd.read_csv(f, usecols=lambda c: c.upper() in ("SETTLEMENT_DATE", "EMBEDDED_WIND_CAPACITY"))
        x.columns = [c.upper() for c in x.columns]
        x["d"] = pd.to_datetime(x.SETTLEMENT_DATE, format="mixed", dayfirst=False)
        emb.append(x)
    emb = pd.concat(emb)
    emb_m = emb.groupby(emb.d.dt.to_period("M")).EMBEDDED_WIND_CAPACITY.mean()

    # NESO transmission-connected operational wind capacity (DA forecast file), monthly median
    tx_m = da.groupby(da.start.dt.tz_localize(None).dt.to_period("M")).Capacity.median()

    months = pd.period_range("2016-03", "2026-12", freq="M")
    # interpolate DESNZ quarter-end GB capacity to month mid-points (linear in time)
    qs = q.dropna(subset=["gb_wind_mw"]).set_index("quarter_end").gb_wind_mw.sort_index()
    mid = months.to_timestamp() + pd.Timedelta(days=14)
    xs = qs.index.values.astype("datetime64[D]").astype(float)
    gb = np.interp(mid.values.astype("datetime64[D]").astype(float), xs, qs.values, right=np.nan)
    cap = pd.DataFrame({"month": months.astype(str), "desnz_gb_wind_mw": gb})
    cap["neso_embedded_wind_mw"] = emb_m.reindex(months).values
    cap["desnz_gb_minus_embedded_mw"] = cap.desnz_gb_wind_mw - cap.neso_embedded_wind_mw
    cap["neso_tx_wind_capacity_mw"] = tx_m.reindex(months).values
    # Primary normaliser: DESNZ GB wind capacity (UK minus NI, onshore+offshore) minus NESO's
    # embedded (distribution-connected) wind capacity estimate = approx. transmission-connected wind.
    # NESO's own transmission operational capacity (DA forecast file, from Apr 2018) is kept as an
    # alternative; it is flat at ~15.6 GW from 2020 to mid-2023 while DESNZ capacity grew, so it
    # looks stale in that period.
    ov = cap.dropna(subset=["neso_tx_wind_capacity_mw", "desnz_gb_minus_embedded_mw"])
    ratio = (ov.neso_tx_wind_capacity_mw / ov.desnz_gb_minus_embedded_mw).median()
    cap["capacity_mw"] = cap.desnz_gb_minus_embedded_mw
    cap["capacity_source"] = np.where(cap.capacity_mw.notna(), "DESNZ ET6.1 GB wind (quarter-end, interpolated) minus NESO embedded wind capacity", "")
    m2 = cap.capacity_mw.isna()
    cap["capacity_mw"] = cap.capacity_mw.ffill()
    cap.loc[m2 & cap.capacity_mw.notna(), "capacity_source"] = "carried forward from last DESNZ-based month (DESNZ not yet published)"
    cap.attrs["ratio"] = ratio
    return cap, q


def summarise(g, cap_by_month):
    e = g.forecast_mw - g.realized_mw
    pe = g.persistence_mw - g.realized_mw
    ok = pe.notna()
    out = {
        "n": len(g),
        "mean_lead_h": g.lead_h.mean(),
        "mae_mw": e.abs().mean(),
        "bias_mw": e.mean(),
        "sd_mw": e.std(),
        "rmse_mw": np.sqrt((e ** 2).mean()),
        "mean_realized_mw": g.realized_mw.mean(),
        "n_persistence": int(ok.sum()),
        "mae_model_on_persistence_rows_mw": e[ok].abs().mean() if ok.any() else np.nan,
        "persistence_mae_mw": pe[ok].abs().mean() if ok.any() else np.nan,
    }
    out["ratio_mae_to_persistence"] = out["mae_model_on_persistence_rows_mw"] / out["persistence_mae_mw"] if ok.any() else np.nan
    if "boa_wind_mw" in g and g.boa_wind_mw.notna().any():
        okb = g.boa_wind_mw.notna()
        eu = g.forecast_mw[okb] - (g.realized_mw[okb] - g.boa_wind_mw[okb])
        out["n_curtail_adj"] = int(okb.sum())
        out["mae_vs_outturn_plus_curtailment_mw"] = eu.abs().mean()
        out["bias_vs_outturn_plus_curtailment_mw"] = eu.mean()
    return pd.Series(out)


def main():
    ap = argparse.ArgumentParser()
    for a in ["elexon", "neso-demand", "neso-boa", "neso-da", "desnz", "skill", "out"]:
        ap.add_argument("--" + a, required=True)
    ap.add_argument("--max-month", default="2026-11", help="last complete target month scored")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)

    w = load_windfor(a.elexon)
    fuel = load_fuelhh(a.elexon)
    agws = load_agws(a.elexon)
    boa = load_boa(a.neso_boa)
    da = load_neso_da(a.neso_da)
    cap, capq = load_capacity(a.desnz, a.neso_demand, da)
    cap.to_csv(os.path.join(a.out, "capacity_monthly.csv"), index=False, float_format="%.1f")
    capq.drop(columns=["quarter_end"]).to_csv(os.path.join(a.out, "desnz_et61_quarterly_wind_capacity.csv"), index=False)

    # ---- hourly outturn table
    hourly = pd.concat([fuel, agws, boa] if agws is not None else [fuel, boa], axis=1, sort=True)
    hourly.index.name = "target_time_utc"
    hourly["month"] = hourly.index.tz_localize(None).to_period("M").astype(str)
    hourly["capacity_mw"] = hourly.month.map(cap.set_index("month").capacity_mw)
    hourly.drop(columns="month").to_csv(os.path.join(a.out, "hourly_outturn.csv.gz"), float_format="%.1f",
                                        date_format="%Y-%m-%dT%H:%MZ", compression={"method": "gzip", "mtime": 0})

    # ---- all prospective WINDFOR values
    wp = w[w.lead_h > 0].copy().sort_values(["publish", "target"])
    wp[["publish", "target", "lead_h", "generation"]].rename(columns={
        "publish": "issue_time_utc", "target": "target_time_utc", "generation": "forecast_mw"}).to_csv(
        os.path.join(a.out, "windfor_runs_all.csv.gz"), index=False, date_format="%Y-%m-%dT%H:%MZ",
        compression={"method": "gzip", "mtime": 0})
    print("dropped non-prospective WINDFOR values (lead<=0):", int((w.lead_h <= 0).sum()))

    fu = fuel.dropna()
    # persistence: mean outturn over the last whole clock hour ending at or before floor(issue to hour).
    # FUELHH for a half hour is published at the end of that half hour, so this hour is observable at issue.
    def attach(df):
        df = df.copy()
        df["realized_mw"] = df.target.map(fu)
        df["persistence_obs_hour"] = df.publish.dt.floor("h") - pd.Timedelta(hours=1)
        df["persistence_mw"] = df.persistence_obs_hour.map(fu)
        df["boa_wind_mw"] = df.target.map(boa)
        return df

    wp = attach(wp)
    wp["forecast_mw"] = wp.generation.astype(float)
    wp = wp.dropna(subset=["realized_mw"])
    wp["month"] = wp.target.dt.tz_localize(None).dt.to_period("M").astype(str)
    wp = wp[wp.month <= a.max_month]

    pairs = []
    # (a) latest run published at least H hours before the target hour
    for H in NOMINAL_H:
        s = wp[wp.lead_h >= H].sort_values("publish").drop_duplicates("target", keep="last").copy()
        s["horizon"] = f"latest_lead_ge_{H}h"
        pairs.append(s)
    # (b) classic day-ahead gate: for every hour of London day D+1, the latest run published before
    #     12:00 London time on day D (lead 12-36 h, largely insensitive to the run schedule).
    loc_tgt = wp.target.dt.tz_convert(LON)
    cutoff = (loc_tgt.dt.normalize() - pd.Timedelta(days=1)).dt.tz_localize(None) + pd.Timedelta(hours=12)
    cutoff = cutoff.dt.tz_localize(LON).dt.tz_convert("UTC")
    s = wp[wp.publish < cutoff].sort_values("publish").drop_duplicates("target", keep="last").copy()
    s = s[s.publish >= cutoff[s.index] - pd.Timedelta(hours=12)]  # require a run within the 12 h before the gate
    s["horizon"] = "day_ahead_noon_gate_london"
    pairs.append(s)
    pairs = pd.concat(pairs)
    pairs["forecaster"] = "NESO (National Grid ESO) WINDFOR via Elexon BMRS"

    # NESO day-ahead incentive forecast (half-hourly) -> hourly; only prospective rows
    dah = da.copy()
    dah["hour"] = dah.start.dt.floor("h")
    g = dah.groupby("hour").agg(forecast_mw=("Incentive_forecast", "mean"), k=("Incentive_forecast", "size"),
                               issue=("issue", "max"))
    g = g[g.k == 2]
    nda = pd.DataFrame({"publish": g.issue, "target": g.index, "generation": g.forecast_mw})
    nda["lead_h"] = (nda.target - nda.publish).dt.total_seconds() / 3600
    n_bad = int((nda.lead_h <= 0).sum())
    nda = attach(nda[nda.lead_h > 0])
    nda = nda.dropna(subset=["realized_mw"])
    nda["month"] = nda.target.dt.tz_localize(None).dt.to_period("M").astype(str)
    nda = nda[nda.month <= a.max_month]
    nda["horizon"] = "neso_da_incentive_forecast"
    nda["forecaster"] = "NESO day-ahead incentive wind forecast (NESO data portal)"
    print("NESO DA hourly rows with issue >= target dropped:", n_bad)
    pairs = pd.concat([pairs, nda])

    pairs["forecast_mw"] = pairs.generation.astype(float)
    pairs["target_id"] = "GB transmission-metered wind generation (FUELHH WIND), hourly mean MW"
    pairs["units"] = "MW"
    outp = pairs[["publish", "target", "lead_h", "horizon", "forecaster", "target_id", "forecast_mw", "realized_mw",
                  "units", "persistence_mw", "persistence_obs_hour", "boa_wind_mw"]].rename(columns={
        "publish": "issue_time_utc", "target": "target_time_utc", "lead_h": "horizon_hours",
        "horizon": "horizon_definition", "persistence_obs_hour": "persistence_obs_hour_utc",
        "boa_wind_mw": "wind_boa_curtailment_mw"}).sort_values(["horizon_definition", "target_time_utc"])
    assert (outp.issue_time_utc < outp.target_time_utc).all()
    outp.to_csv(os.path.join(a.out, "forecast_pairs.csv.gz"), index=False, float_format="%.1f",
                date_format="%Y-%m-%dT%H:%MZ", compression={"method": "gzip", "mtime": 0})

    # ---- monthly errors
    capm = cap.set_index("month")
    res = []
    for (mo, hz), gdf in pairs.groupby(["month", "horizon"]):
        r = summarise(gdf, capm)
        r["month"], r["horizon"] = mo, hz
        r["forecaster"] = gdf.forecaster.iloc[0]
        res.append(r)
    wp["band"] = pd.cut(wp.lead_h, [b[0] for b in BANDS] + [BANDS[-1][1]], right=False,
                        labels=[f"band_{x}-{y}h" for x, y in BANDS])
    for (mo, hz), gdf in wp.groupby(["month", "band"], observed=True):
        r = summarise(gdf, capm)
        r["month"], r["horizon"] = mo, str(hz)
        r["forecaster"] = "NESO (National Grid ESO) WINDFOR via Elexon BMRS"
        res.append(r)
    me = pd.DataFrame(res)
    me["capacity_mw"] = me.month.map(capm.capacity_mw)
    me["capacity_source"] = me.month.map(capm.capacity_source)
    me["mae_pct_capacity"] = 100 * me.mae_mw / me.capacity_mw
    me["neso_tx_capacity_mw"] = me.month.map(capm.neso_tx_wind_capacity_mw)
    me["mae_pct_neso_tx_capacity"] = 100 * me.mae_mw / me.neso_tx_capacity_mw
    me["persistence_mae_pct_capacity"] = 100 * me.persistence_mae_mw / me.capacity_mw
    me["mae_pct_mean_realized"] = 100 * me.mae_mw / me.mean_realized_mw
    cols = ["month", "forecaster", "horizon", "n", "mean_lead_h", "mae_mw", "mae_pct_capacity", "bias_mw", "sd_mw",
            "rmse_mw", "mean_realized_mw", "mae_pct_mean_realized", "n_persistence", "mae_model_on_persistence_rows_mw",
            "persistence_mae_mw", "persistence_mae_pct_capacity", "ratio_mae_to_persistence", "n_curtail_adj",
            "mae_vs_outturn_plus_curtailment_mw", "bias_vs_outturn_plus_curtailment_mw", "capacity_mw", "capacity_source", "neso_tx_capacity_mw", "mae_pct_neso_tx_capacity"]
    me = me[cols].sort_values(["horizon", "month"])
    me.to_csv(os.path.join(a.out, "monthly_errors.csv"), index=False, float_format="%.4g")

    # ---- cross-check against ukenergydata skill.json
    sk = json.load(open(a.skill))
    skd = pd.DataFrame(sk["rows"], columns=sk["fields"])
    skd["horizon"] = skd.band.map(lambda i: f"band_{BANDS[i][0]}-{BANDS[i][1]}h")
    mine = me[me.horizon.str.startswith("band_")][["month", "horizon", "n", "mae_mw", "bias_mw", "sd_mw"]]
    x = skd.merge(mine, on=["month", "horizon"], how="outer", suffixes=("_ukenergydata", "_ours"))
    x.to_csv(os.path.join(a.out, "crosscheck_skill.csv"), index=False, float_format="%.1f")
    both = x.dropna(subset=["mae", "mae_mw"])
    print("crosscheck rows", len(both), "median |dMAE|", (both.mae - both.mae_mw).abs().median(),
          "max |dMAE|", (both.mae - both.mae_mw).abs().max(), "n exact match share", (both.n_ukenergydata == both.n_ours).mean()
          if "n_ukenergydata" in both else None)
    print("median ratio NESO tx capacity / (DESNZ GB - embedded):", cap.attrs["ratio"])


if __name__ == "__main__":
    main()
