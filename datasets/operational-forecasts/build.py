"""Rebuild monthly matched forecast scores from the local archives."""
import calendar
import argparse
import csv
import gzip
import math
import random
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "sources"
GRIDS = "ISNE CISO ERCO MISO NYIS PJM SWPP".split()


def demand():
    # Full EIA-930 history for every grid (acquisition/eia930, pinned 2026-12-14 vintage).
    loads = defaultdict(dict)
    for path in sorted((ROOT / "acquisition" / "eia930" / "hourly").glob("eia930_demand_*.csv.gz")):
        with gzip.open(path, "rt") as f:
            for r in csv.DictReader(f):
                if r["ba"] in GRIDS:
                    loads[r["ba"]][datetime.strptime(r["utc_end"], "%Y-%m-%dT%H")] = (
                        float(r["d_mw"] or 0), float(r["df_mw"] or 0))

    monthly = defaultdict(dict)
    for grid, data in loads.items():
        groups = defaultdict(list)
        for t, (actual, forecast) in data.items():
            lag = data.get(t - timedelta(days=7), (0,))[0]
            # Drop gross reporting errors (forecast < half or > double reported demand), not forecast misses.
            if min(actual, forecast, lag) > 0 and 0.5 <= forecast / actual <= 2:
                groups[t.strftime("%Y-%m")].append((abs(actual-forecast), abs(actual-lag), actual))
        for month, rows in groups.items():
            if len(rows) < 0.9 * 24 * days(month):
                continue
            mae, naive, load = map(mean, zip(*rows))
            monthly[grid][month] = (len(rows), mae, naive, 100*mae/load, mae/naive)
    # Aggregate only after monthly scoring, with a constant operator panel.
    for month in set.intersection(*(set(monthly[g]) for g in GRIDS)):
        counts, raw, baseline, percent, ratio = zip(*(monthly[g][month] for g in GRIDS))
        monthly["US7"][month] = (sum(counts), mean(raw), mean(baseline), mean(percent), mean(ratio))
    return monthly


def wind():
    """NESO WINDFOR day-ahead (latest run before 12:00 London on D-1) vs Elexon metered wind
    (acquisition/uk-wind). WIND scores metered outturn; WIND_C scores outturn plus NESO wind
    curtailment (BOA volumes, from 2018-04), the unconstrained quantity the forecast targets."""
    monthly = defaultdict(dict)
    with (ROOT / "acquisition" / "uk-wind" / "data" / "monthly_errors.csv").open() as f:
        for r in csv.DictReader(f):
            if r["horizon"] != "day_ahead_noon_gate_london" or int(r["n"]) < 0.9 * 24 * days(r["month"]):
                continue
            cap = float(r["capacity_mw"])
            mae = float(r["mae_mw"])
            monthly["WIND"][r["month"]] = (int(r["n"]), mae, float(r["persistence_mae_mw"]),
                                           100 * mae / cap, float(r["ratio_mae_to_persistence"]))
            if r["mae_vs_outturn_plus_curtailment_mw"] and int(r["n_curtail_adj"] or 0) >= 0.9 * 24 * days(r["month"]):
                adj = float(r["mae_vs_outturn_plus_curtailment_mw"])
                monthly["WIND_C"][r["month"]] = (int(r["n_curtail_adj"]), adj, None, 100 * adj / cap, None)
    return monthly


def days(month):
    return calendar.monthrange(*map(int, month.split("-")))[1]


def solar():
    # Replication CSV through 2024, extended with SWPC RSGA/event-list parses for 2025-26
    # (acquisition/solar-flares; validated 100% against the replication on 2023-24).
    with (ROOT / "acquisition" / "solar-flares" / "data" / "daily_combined.csv").open() as f:
        records = {datetime.fromisoformat(r["Date"]): r for r in csv.DictReader(f)
                   if r["M_24"] and r["X_24"] and r["M_true"] != "" and r["X_true"] != ""}
    monthly = defaultdict(dict)
    for cls in ("M", "X"):
        outcomes = {t: float(r[cls+"_true"]) for t, r in records.items()}
        groups = defaultdict(list)
        for t, r in records.items():
            target = t + timedelta(days=1)
            if target not in outcomes:
                continue
            history = [outcomes.get(t-timedelta(days=i)) for i in range(1, 366)]
            history = [v for v in history if v is not None]
            if len(history) < 350:
                continue
            y = outcomes[target]
            p = float(r[cls+"_24"])/100
            assert 0 <= p <= 1 and y in (0, 1)
            groups[target.strftime("%Y-%m")].append(((y-p)**2, (y-mean(history))**2))
        for month, rows in groups.items():
            if len(rows) >= 0.9 * days(month):
                score, ref = map(mean, zip(*rows))
                monthly[cls][month] = (len(rows), score, ref, None, score/ref if ref else None)
    return monthly


def interval(values, cutoff):
    """Log-linear extrapolation with a circular moving-block residual bootstrap."""
    train = [(x, math.log(y)) for x, y in values if x < cutoff and y and y > 0]
    future = [x for x, _ in values if x >= cutoff]
    if len(train) < 60 or not future:
        return {}
    xs, ys = zip(*train)
    center = mean(xs)
    weights = [x-center for x in xs]
    ss = sum(w*w for w in weights)
    intercept = mean(ys)
    slope = sum(w*y for w, y in zip(weights, ys))/ss
    residuals = [y-intercept-slope*w for w, y in zip(weights, ys)]
    rng = random.Random(930)
    draws = defaultdict(list)
    n = len(train)
    for _ in range(1000):
        sample = []
        while len(sample) < n:
            start = rng.randrange(n)
            sample.extend(residuals[(start+j) % n] for j in range(12))
        a = intercept + sum(sample[:n])/n
        b = slope + sum(w*r for w, r in zip(weights, sample))/ss
        for x in future:
            draws[x].append(a + b*(x-center) + rng.choice(residuals))
    result = {}
    for x in future:
        ordered = sorted(draws[x])
        result[x] = tuple(math.exp(z) for z in (intercept+slope*(x-center), ordered[24], ordered[974]))
    return result


def build(out_dir):
    with (out_dir / "data.csv").open("w", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["series", "month", "n", "raw", "baseline", "percent", "ratio"] +
                        [f"{metric}_{year}_{stat}" for metric in ("raw", "percent", "ratio")
                         for year in (2023, 2026) for stat in ("trend", "low", "high")])
        for name, records in sorted({**demand(), **solar(), **wind()}.items()):
            months = sorted(records)
            times = [12*int(m[:4])+int(m[5:])-1 for m in months]
            fits = [interval([(x, records[m][i]) for x, m in zip(times, months)], year*12)
                    for i in (1, 3, 4) for year in (2023, 2026)]
            for x, month in zip(times, months):
                values = [*records[month], *(v for fit in fits for v in fit.get(x, [None]*3))]
                writer.writerow([name, month, *('' if v is None else f'{v:.10g}' for v in values)])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", type=Path, default=ROOT)
    build(parser.parse_args().out_dir)
