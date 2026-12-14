"""Download PJM historical hourly load forecast vintages (Data Miner 2 feed load_frcstd_hist)
and metered hourly load (hrl_load_metered).

Requires a free PJM API key (register at https://apiportal.pjm.com/, subscribe to the
"Data Miner 2" product). Set PJM_API_KEY. Not run in this repository's acquisition because
the API returned HTTP 401 without a key (2026-12-14). We deliberately did NOT reuse the
subscription key embedded in the Data Miner web app's public config.

Usage: PJM_API_KEY=... python3 download.py --start 2011-01-01 --end 2026-12-01 --dest raw/
"""
import argparse, csv, json, os, time, urllib.parse, urllib.request
from datetime import date, timedelta
from pathlib import Path

API = "https://api.pjm.com/api/v1/"
FEEDS = {
    # every vintage: evaluated_at (issue time) x forecast hour x area
    "load_frcstd_hist": ("forecast_hour_beginning_ept",
                         "evaluated_at_utc,evaluated_at_ept,forecast_hour_beginning_utc,forecast_hour_beginning_ept,forecast_area,forecast_load_mw"),
    "hrl_load_metered": ("datetime_beginning_ept",
                         "datetime_beginning_utc,datetime_beginning_ept,nerc_region,mkt_region,zone,load_area,mw,is_verified"),
}


def get(feed, start, end, key):
    filt, fields = FEEDS[feed]
    rows, first = [], 1
    while True:
        q = urllib.parse.urlencode({"rowCount": 50000, "startRow": first, "fields": fields,
                                    filt: f"{start:%m/%d/%Y 00:00} to {end:%m/%d/%Y 23:59}"})
        req = urllib.request.Request(API + feed + "?" + q, headers={"Ocp-Apim-Subscription-Key": key})
        with urllib.request.urlopen(req, timeout=300) as r:
            d = json.load(r)
        rows += d.get("items", [])
        if len(rows) >= d.get("totalRows", 0) or not d.get("items"):
            return rows
        first += 50000
        time.sleep(6)  # non-member limit is ~6 requests/minute


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", type=date.fromisoformat, default=date(2011, 1, 1))
    ap.add_argument("--end", type=date.fromisoformat, required=True)
    ap.add_argument("--dest", type=Path, required=True)
    a = ap.parse_args()
    key = os.environ["PJM_API_KEY"]
    a.dest.mkdir(parents=True, exist_ok=True)
    for feed in FEEDS:
        d = a.start
        while d <= a.end:
            e = min(d + timedelta(days=30), a.end)
            out = a.dest / f"{feed}_{d:%Y%m%d}.csv"
            if not out.exists():
                rows = get(feed, d, e, key)
                with out.open("w", newline="") as f:
                    w = csv.DictWriter(f, FEEDS[feed][1].split(","))
                    w.writeheader(); w.writerows(rows)
                print(out, len(rows))
                time.sleep(6)
            d = e + timedelta(days=1)


if __name__ == "__main__":
    main()
