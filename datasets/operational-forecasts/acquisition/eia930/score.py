"""Monthly day-ahead demand forecast errors for every EIA-930 balancing authority.

Usage: python3 -I score.py --hourly hourly --out eia930_monthly_errors.csv

Per BA x UTC month, over hours where reported demand D, day-ahead forecast DF and D at the
same UTC hour 168 h earlier are all > 0:
  n, coverage (n / hours in month), mean_load, mae, bias (mean DF-D), mape (% mean |e|/D),
  pct_mae (100*mae/mean_load), naive_mae (|D - D[t-168h]|, fixed seasonal-persistence rule
  that was available when the day-ahead forecast was issued), ratio (mae/naive_mae),
  mae_adj (same, scored against EIA-adjusted demand where available), n_extreme
  (hours with |DF-D|/D > 50%, kept in the averages and flagged here for screening),
  rmse, sd_error (SD of DF-D within the month: removes a constant monthly bias),
  pct_sd_error (100*sd_error/mean_load).
"""
import argparse
import calendar
import csv
import gzip
from pathlib import Path
from collections import defaultdict
from datetime import datetime, timedelta


def f(s):
    try:
        return float(s)
    except ValueError:
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hourly", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    data = defaultdict(dict)
    for path in sorted(Path(a.hourly).glob("eia930_demand_*.csv.gz")):
      with gzip.open(path, "rt") as g:
        for r in csv.DictReader(g):
            data[r["ba"]][datetime.strptime(r["utc_end"], "%Y-%m-%dT%H")] = (
                f(r["d_mw"]), f(r["df_mw"]), f(r["d_adjusted_mw"]))
    with open(a.out, "w", newline="") as o:
        w = csv.writer(o, lineterminator="\n")
        w.writerow(["ba", "month", "n", "coverage", "mean_load", "mae", "bias", "mape", "pct_mae",
                    "naive_mae", "ratio", "mae_adj", "n_extreme", "rmse", "sd_error", "pct_sd_error"])
        for ba in sorted(data):
            series = data[ba]
            acc = defaultdict(lambda: [0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0, 0, 0.0])
            for t, (d, df, adj) in series.items():
                lag = series.get(t - timedelta(hours=168), (None,))[0]
                if not (d and df and lag) or min(d, df, lag) <= 0:
                    continue
                m = acc[t.strftime("%Y-%m")]
                e = df - d
                m[0] += 1; m[1] += d; m[2] += abs(e); m[3] += e; m[4] += abs(e) / d
                m[5] += abs(d - lag)
                if adj and adj > 0:
                    m[6] += abs(df - adj); m[7] += 1
                m[8] += abs(e) / d > 0.5
                m[9] += e * e
            for mo in sorted(acc):
                n, load, ae, e, ape, nae, aae, nadj, ext, se = acc[mo]
                sd = max(se / n - (e / n) ** 2, 0) ** 0.5
                hours = 24 * calendar.monthrange(int(mo[:4]), int(mo[5:]))[1]
                w.writerow([ba, mo, n, f"{n/hours:.4f}", f"{load/n:.2f}", f"{ae/n:.3f}", f"{e/n:.3f}",
                            f"{100*ape/n:.4f}", f"{100*ae/load:.4f}", f"{nae/n:.3f}",
                            f"{ae/nae:.5f}" if nae else "", f"{aae/nadj:.3f}" if nadj else "", ext,
                            f"{(se/n)**0.5:.3f}", f"{sd:.3f}", f"{100*sd/(load/n):.4f}"])


if __name__ == "__main__":
    main()
