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
    loads = defaultdict(dict)
    with gzip.open(SRC / "eba_hourly_wide.csv.gz", "rt") as f:
        for r in csv.DictReader(f):
            if r["ba"] in GRIDS and r["ba"] != "ISNE":
                loads[r["ba"]][datetime.fromisoformat(r["timestamp_utc"])] = (
                    float(r["D"] or 0), float(r["DF"] or 0))
    for path in sorted(SRC.glob("EIA930*.csv")):
        with path.open() as f:
            for r in csv.DictReader(f):
                t = datetime.strptime(r["UTC Time at End of Hour"], "%m/%d/%Y %I:%M:%S %p")
                loads["ISNE"][t] = (float(r["Demand (MW)"] or 0), float(r["Demand Forecast (MW)"] or 0))

    monthly = defaultdict(dict)
    for grid, data in loads.items():
        groups = defaultdict(list)
        for t, (actual, forecast) in data.items():
            lag = data.get(t - timedelta(days=7), (0,))[0]
            if min(actual, forecast, lag) > 0:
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


def days(month):
    return calendar.monthrange(*map(int, month.split("-")))[1]


def solar():
    with (SRC / "event_probabilities_with_classes_final.csv").open() as f:
        records = {datetime.fromisoformat(r["Date"]): r for r in csv.DictReader(f)}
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
        for name, records in sorted({**demand(), **solar()}.items()):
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
