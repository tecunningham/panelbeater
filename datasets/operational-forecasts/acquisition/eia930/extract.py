"""Extract hourly demand forecasts and actuals for every balancing authority from the
EIA-930 six-month BALANCE files downloaded by download.py.

Usage: python3 -I extract.py --raw /path/to/raw_dir --out hourly/

Writes hourly/eia930_demand_<year>.csv.gz (one row per BA x UTC hour present in the files):
  ba, utc_end (ISO hour ending, UTC), df_mw (day-ahead demand forecast, as reported),
  d_mw (demand as reported), d_imputed_mw (EIA imputation, blank if none),
  d_adjusted_mw (EIA-adjusted demand)
and hourly/ba_regions.csv (ba, region, first and last UTC hour, source files).
Values are copied verbatim (commas stripped); nothing is filled in.
"""
import argparse
import csv
import gzip
from datetime import datetime
from pathlib import Path


def num(s):
    s = (s or "").replace(",", "").strip()
    return s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    files = sorted(a.raw.glob("EIA930_BALANCE_*.csv"),
                   key=lambda p: (int(p.stem.split("_")[2]), p.stem.endswith("Jul_Dec")))
    a.out.mkdir(parents=True, exist_ok=True)
    seen, writers, handles, bas = set(), {}, [], {}
    n = dup = 0
    if True:
        for p in files:
            with p.open(newline="", encoding="utf-8-sig") as f:
                for r in csv.DictReader(f):
                    t = datetime.strptime(r["UTC Time at End of Hour"], "%m/%d/%Y %I:%M:%S %p")
                    key = (r["Balancing Authority"], t)
                    if key in seen:
                        dup += 1
                        continue
                    seen.add(key)
                    vals = [num(r["Demand Forecast (MW)"]), num(r["Demand (MW)"]),
                            num(r.get("Demand (MW) (Imputed)")), num(r.get("Demand (MW) (Adjusted)"))]
                    if t.year not in writers:
                        h = gzip.open(a.out / f"eia930_demand_{t.year}.csv.gz", "wt", newline="",
                                      compresslevel=9)
                        handles.append(h)
                        writers[t.year] = csv.writer(h, lineterminator="\n")
                        writers[t.year].writerow(["ba", "utc_end", "df_mw", "d_mw", "d_imputed_mw",
                                                  "d_adjusted_mw"])
                    ts = t.strftime("%Y-%m-%dT%H")
                    writers[t.year].writerow([r["Balancing Authority"], ts, *vals])
                    b = bas.setdefault(r["Balancing Authority"], [r.get("Region", ""), ts, ts, set()])
                    b[1], b[2] = min(b[1], ts), max(b[2], ts)
                    b[3].add(p.stem.replace("EIA930_BALANCE_", ""))
                    n += 1
            print(p.name, n)
    for h in handles:
        h.close()
    with (a.out / "ba_regions.csv").open("w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["ba", "region", "first_utc_end", "last_utc_end", "n_files"])
        for k, (reg, lo, hi, fs) in sorted(bas.items()):
            w.writerow([k, reg, lo, hi, len(fs)])
    print("rows", n, "duplicates skipped", dup)


if __name__ == "__main__":
    main()
