#!/usr/bin/env python3
"""Download Elexon BMRS Insights API wind forecast (WINDFOR, every published run)
and wind outturn (FUELHH fuelType=WIND; AGWS/B1630 onshore+offshore) in monthly
chunks.  Raw API responses are written verbatim (gzipped) to OUTDIR/<dataset>/YYYY-MM.json.gz.

Usage:
    python3 download.py OUTDIR [--start 2016-03] [--end 2026-12] [--datasets WINDFOR,FUELHH,AGWS]

No API key needed.  Polite: one request at a time, >=1 s between requests,
retries with backoff.  Existing complete months are skipped (the current month
and the previous month are always refetched, as they can still change).
"""
import argparse
import datetime as dt
import gzip
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

API = "https://data.elexon.co.uk/bmrs/api/v1"
UA = "panelbeater-forecast-research/1.0 (python urllib)"
PAUSE = 1.0


def month_iter(start, end):
    y, m = map(int, start.split("-"))
    ey, em = map(int, end.split("-"))
    while (y, m) <= (ey, em):
        yield y, m
        m += 1
        if m == 13:
            y, m = y + 1, 1


def next_month(y, m):
    return (y + 1, 1) if m == 12 else (y, m + 1)


def url_for(ds, y, m):
    ny, nm = next_month(y, m)
    a = f"{y:04d}-{m:02d}-01"
    b = f"{ny:04d}-{nm:02d}-01"
    if ds == "WINDFOR":
        # every run published in [a, b); publishDateTimeTo is treated as inclusive by
        # the API, so stop one second before the next month (runs are on :30).
        q = {"publishDateTimeFrom": a + "T00:00:00Z", "publishDateTimeTo": f"{(dt.date(ny, nm, 1) - dt.timedelta(days=1)).isoformat()}T23:59:59Z"}
        return f"{API}/datasets/WINDFOR/stream?" + urllib.parse.urlencode(q)
    if ds == "FUELHH":
        last = (dt.date(ny, nm, 1) - dt.timedelta(days=1)).isoformat()
        q = {"settlementDateFrom": a, "settlementDateTo": last, "fuelType": "WIND"}
        return f"{API}/datasets/FUELHH/stream?" + urllib.parse.urlencode(q)
    if ds == "AGWS":
        last = (dt.date(ny, nm, 1) - dt.timedelta(days=1)).isoformat()
        q = {"publishDateTimeFrom": a + "T00:00:00Z", "publishDateTimeTo": last + "T23:59:59Z"}
        return f"{API}/datasets/AGWS/stream?" + urllib.parse.urlencode(q)
    raise ValueError(ds)


def fetch(url, tries=6):
    delay = 5
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=180) as r:
                body = r.read()
            json.loads(body)  # validate
            return body
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, ConnectionError) as e:
            code = getattr(e, "code", None)
            print(f"  retry {i+1}/{tries} after error {code or e}", file=sys.stderr)
            if code in (400, 404):
                raise
            time.sleep(delay)
            delay *= 2
    raise RuntimeError(f"failed: {url}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("outdir")
    ap.add_argument("--start", default="2016-03")
    ap.add_argument("--end", default=dt.date.today().strftime("%Y-%m"))
    ap.add_argument("--datasets", default="WINDFOR,FUELHH,AGWS")
    a = ap.parse_args()
    today = dt.date.today()
    fresh = {today.strftime("%Y-%m"), (today.replace(day=1) - dt.timedelta(days=1)).strftime("%Y-%m")}
    log = open(os.path.join(a.outdir, "download_log.jsonl"), "a")
    for ds in a.datasets.split(","):
        os.makedirs(os.path.join(a.outdir, ds), exist_ok=True)
        for y, m in month_iter(a.start, a.end):
            tag = f"{y:04d}-{m:02d}"
            path = os.path.join(a.outdir, ds, tag + ".json.gz")
            if os.path.exists(path) and tag not in fresh:
                continue
            url = url_for(ds, y, m)
            t0 = time.time()
            body = fetch(url)
            with gzip.open(path + ".tmp", "wb") as f:
                f.write(body)
            os.replace(path + ".tmp", path)
            n = len(json.loads(body))
            rec = {"dataset": ds, "month": tag, "url": url, "rows": n, "bytes": len(body),
                   "retrieved_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
            log.write(json.dumps(rec) + "\n"); log.flush()
            print(ds, tag, n, f"{time.time()-t0:.1f}s", flush=True)
            time.sleep(PAUSE)


if __name__ == "__main__":
    main()
