#!/usr/bin/env python3
"""Download SWPC daily RSGA (Report of Solar-Geophysical Activity) and daily
event lists (YYYYMMDDevents.txt) from the NCEI/NGDC mirror of the SWPC
warehouse, one file per day, plus the replication repo CSV.

Usage: python3 download.py OUTDIR START END   (dates YYYY-MM-DD, inclusive)
Writes OUTDIR/rsga/, OUTDIR/events/ and OUTDIR/download_log.json
(url, retrieved_at, sha256, bytes, http status). Existing files are skipped.
"""
import hashlib, json, sys, time, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta, datetime, timezone
from pathlib import Path

BASE = "https://www.ngdc.noaa.gov/stp/space-weather/swpc-products/daily_reports"
KINDS = {"rsga": ("reports_solar_geophysical_activity", "{d:%Y%m%d}RSGA.txt"),
         "events": ("solar_event_reports", "{d:%Y%m%d}events.txt")}

def fetch(url, dest, tries=4):
    for k in range(tries):
        try:
            with urllib.request.urlopen(url, timeout=60) as r:
                data = r.read()
            dest.write_bytes(data)
            return {"status": 200, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return {"status": 404}
            err = str(e)
        except Exception as e:  # network
            err = repr(e)
        time.sleep(2 * (k + 1))
    return {"status": "error", "error": err}

def main(out, start, end):
    out = Path(out)
    logp = out / "download_log.json"
    log = json.loads(logp.read_text()) if logp.exists() else {}
    jobs = []
    d = start
    while d <= end:
        for kind, (sub, pat) in KINDS.items():
            name = pat.format(d=d)
            dest = out / kind / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            if dest.exists() and log.get(name, {}).get("status") == 200:
                continue
            jobs.append((f"{BASE}/{sub}/{d:%Y}/{d:%m}/{name}", dest, name))
        d += timedelta(days=1)
    def run(j):
        url, dest, name = j
        rec = fetch(url, dest)
        rec.update(url=url, retrieved_at=datetime.now(timezone.utc).isoformat(timespec="seconds"))
        return name, rec
    with ThreadPoolExecutor(4) as ex:
        for name, rec in ex.map(run, jobs):
            log[name] = rec
    logp.write_text(json.dumps(log, indent=1, sort_keys=True))
    bad = {k: v for k, v in log.items() if v.get("status") != 200}
    print(f"{len(jobs)} attempted; {len(bad)} not OK:", sorted(bad)[:50])

if __name__ == "__main__":
    main(sys.argv[1], date.fromisoformat(sys.argv[2]), date.fromisoformat(sys.argv[3]))
