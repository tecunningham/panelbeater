#!/usr/bin/env python3
"""Combine the replication CSV (1996-07-31..2024-12-31) with our new parse of
SWPC RSGA + event lists (2025-01-01 onward) and compute monthly scores.

Usage: python3 -I build_outputs.py REPLICATION_CSV PARSED_CSV OUT_DIR [BUILD_PY_DATA_CSV]

Outputs in OUT_DIR:
  daily_combined.csv            wide, replication schema + source columns
  solar_flare_forecasts_long.csv one row per (issue date, horizon, class)
  monthly_scores.csv            Brier vs trailing-365-day climatology (build.py rules)
If BUILD_PY_DATA_CSV (the dashboard's data.csv) is given, prints a check that
our 24h M/X monthly scores reproduce build.py's on months present there.
"""
import calendar, csv, sys
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path
from statistics import mean

CUT = date(2025, 1, 1)
P = ["M_24", "M_48", "M_72", "X_24", "X_48", "X_72"]

def load(p):
    with open(p) as f:
        return {date.fromisoformat(r["Date"]): r for r in csv.DictReader(f)}

def days(month):
    return calendar.monthrange(*map(int, month.split("-")))[1]

def main(repl_csv, parsed_csv, out_dir, data_csv=None):
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    repl, new = load(repl_csv), load(parsed_csv)
    daily = {}
    for d, r in repl.items():
        daily[d] = dict(Date=d.isoformat(), **{k: r[k] for k in P}, M_true=r["M_true"], X_true=r["X_true"],
                        forecast_source="replication", outcome_source="replication",
                        xra_obs="", events_preliminary="")
    for d, r in new.items():
        if d < CUT:
            continue
        row = dict(Date=d.isoformat(), **{k: r[k] for k in P}, M_true=r["M_true"], X_true=r["X_true"],
                   forecast_source="new_parse_ncei_rsga" if r["M_24"] != "" else "",
                   outcome_source="new_parse_ncei_events_swpc_only" if r["M_true"] != "" else "",
                   xra_obs=r["xra_obs"], events_preliminary="")
        if r["events_created"]:
            cr = datetime.strptime(r["events_created"], "%Y %b %d %H%M UT").date()
            row["events_preliminary"] = int((cr - d).days < 3)
        daily[d] = row
    cols = ["Date"] + P + ["M_true", "X_true", "forecast_source", "outcome_source", "xra_obs", "events_preliminary"]
    with open(out / "daily_combined.csv", "w", newline="") as f:
        w = csv.DictWriter(f, cols, lineterminator="\n"); w.writeheader()
        for d in sorted(daily):
            w.writerow(daily[d])

    def outcome(d, cls):
        r = daily.get(d)
        if not r or r[cls + "_true"] in ("", None):
            return None
        return float(r[cls + "_true"])

    def outcome_ge_m(d):
        m, x = outcome(d, "M"), outcome(d, "X")
        return None if m is None or x is None else float(max(m, x))

    lcols = ["issue_date", "issued_at_utc", "horizon_h", "target_date", "target_start_utc", "target_end_utc",
             "class", "probability", "outcome", "outcome_M_or_greater", "forecast_source", "outcome_source",
             "outcome_xra_satellites", "outcome_preliminary"]
    with open(out / "solar_flare_forecasts_long.csv", "w", newline="") as f:
        w = csv.DictWriter(f, lcols, lineterminator="\n"); w.writeheader()
        for d in sorted(daily):
            r = daily[d]
            if r["M_24"] in ("", None):
                continue
            for h in (24, 48, 72):
                t = d + timedelta(days=h // 24)
                tr = daily.get(t, {})
                for cls in ("M", "X"):
                    y = outcome(t, cls)
                    w.writerow(dict(issue_date=d.isoformat(), issued_at_utc=f"{d.isoformat()}T22:00Z", horizon_h=h,
                                    target_date=t.isoformat(), target_start_utc=f"{t.isoformat()}T00:00Z",
                                    target_end_utc=f"{(t + timedelta(days=1)).isoformat()}T00:00Z",
                                    **{"class": cls}, probability=float(r[f"{cls}_{h}"]) / 100,
                                    outcome="" if y is None else int(y),
                                    outcome_M_or_greater="" if outcome_ge_m(t) is None else int(outcome_ge_m(t)),
                                    forecast_source=r["forecast_source"],
                                    outcome_source=tr.get("outcome_source", "") if y is not None else "",
                                    outcome_xra_satellites=tr.get("xra_obs", ""),
                                    outcome_preliminary=tr.get("events_preliminary", "")))

    # Monthly scores, build.py rules: target month grouping, climatology =
    # mean outcome over issue_date-1 .. issue_date-365 (>=350 days available),
    # month kept only if n >= 90% of days in month.
    scores = []
    for label, cls, ofun in (("M", "M", lambda d: outcome(d, "M")), ("X", "X", lambda d: outcome(d, "X")),
                             ("M_or_greater", "M", outcome_ge_m)):
        for h in (24, 48, 72):
            groups = defaultdict(list)
            for d, r in daily.items():
                if r["M_24"] in ("", None):
                    continue
                t = d + timedelta(days=h // 24)
                y = ofun(t)
                if y is None:
                    continue
                hist = [ofun(d - timedelta(days=i)) for i in range(1, 366)]
                hist = [v for v in hist if v is not None]
                if len(hist) < 350:
                    continue
                p = float(r[f"{cls}_{h}"]) / 100
                groups[t.strftime("%Y-%m")].append(((y - p) ** 2, (y - mean(hist)) ** 2, y, p,
                                                   r["forecast_source"] != "replication" or daily[t]["outcome_source"] != "replication"))
            for month in sorted(groups):
                rows = groups[month]
                bs, ref, ys, ps, newflag = zip(*rows)
                keep = len(rows) >= 0.9 * days(month)
                b, c = mean(bs), mean(ref)
                scores.append(dict(**{"class": label}, horizon_h=h, month=month, n=len(rows),
                                   days_in_month=days(month), meets_90pct_coverage=int(keep),
                                   brier=f"{b:.10g}", brier_climatology=f"{c:.10g}",
                                   ratio="" if not c else f"{b / c:.10g}",
                                   bss="" if not c else f"{1 - b / c:.10g}",
                                   event_rate=f"{mean(ys):.6g}", mean_prob=f"{mean(ps):.6g}",
                                   n_rows_using_new_parse=sum(newflag)))
    scols = list(scores[0])
    with open(out / "monthly_scores.csv", "w", newline="") as f:
        w = csv.DictWriter(f, scols, lineterminator="\n"); w.writeheader(); w.writerows(scores)
    print(f"daily rows {len(daily)}; monthly score rows {len(scores)}")

    if data_csv:
        ref = {}
        with open(data_csv) as f:
            for r in csv.DictReader(f):
                if r["series"] in ("M", "X"):
                    ref[(r["series"], r["month"])] = r
        ok = n = 0; bad = []
        for s in scores:
            k = (s["class"], s["month"])
            if s["horizon_h"] == 24 and k in ref and s["meets_90pct_coverage"]:
                n += 1
                same = int(ref[k]["n"]) == s["n"] and abs(float(ref[k]["raw"]) - float(s["brier"])) < 1e-8 \
                    and abs(float(ref[k]["baseline"]) - float(s["brier_climatology"])) < 1e-8
                ok += same
                if not same: bad.append(k)
        print(f"build.py reproduction (24h, months in data.csv): {ok}/{n} identical; mismatches: {bad[:10]}")

if __name__ == "__main__":
    main(*sys.argv[1:5])
