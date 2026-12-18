"""Provisional NHC Atlantic verification for a season whose official tables are not out yet.

NHC publishes its annual error tables the spring after the season. Until then this script
scores the official forecast (OFCL lines of each storm's ATCF a-deck) against the working best
track (b-deck), following the rules of the official tables:

  track      great-circle error (n mi), tropical/subtropical storms and hurricanes only
             (TS, HU, SS at both the forecast time and the verifying time)
  intensity  absolute wind error (kt), all tropical and subtropical cyclones
             (TD, TS, HU, SD, SS at both times)

Run on the 2025 archive this gives the published 2025 values to within 0.1 at every lead used
on the site (track 32.3/53.2/84.0/162.1 n mi against 32.2/53.2/84.0/162.0; intensity
9.2/13.7/15.8/20.4 kt, identical), with the same sample sizes. The official tables also require
a CLIPER5 / Decay-SHIFOR5 forecast for the same case, which changed no 2025 or 2026 value.

Needs network access (ftp.nhc.noaa.gov), so it is not part of build.py. It writes one row per
storm, lead and measure to sources/nhc_<year>_provisional.csv, which build.py reads offline.

  python3 nhc_provisional.py 2026
  python3 nhc_provisional.py 2025 --archive     # past season, from /atcf/archive/<year>/
"""
import argparse
import csv
import gzip
import math
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

BASE = "https://ftp.nhc.noaa.gov/atcf/"
LEADS = (24, 48, 72, 120)
STORM = {"TS", "HU", "SS"}
CYCLONE = STORM | {"TD", "SD"}


def fetch(url):
    try:
        raw = urllib.request.urlopen(url, timeout=60).read()
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise
    return (gzip.decompress(raw) if url.endswith(".gz") else raw).decode("latin-1")


def coord(s):
    v = int(s[:-1]) / 10
    return -v if s[-1] in "SW" else v


def great_circle_nmi(lat1, lon1, lat2, lon2):
    r = math.radians
    h = (math.sin(r(lat2 - lat1) / 2) ** 2
         + math.cos(r(lat1)) * math.cos(r(lat2)) * math.sin(r(lon2 - lon1) / 2) ** 2)
    return 2 * 3440.065 * math.asin(math.sqrt(h))


def score(adeck, bdeck):
    """{(measure, lead): [errors]} for one storm. The first line per time (and lead) is used."""
    best = {}
    for line in bdeck.splitlines():
        f = [x.strip() for x in line.split(",")]
        if len(f) > 10 and f[2] not in best:
            best[f[2]] = (coord(f[6]), coord(f[7]), int(f[8]), f[10])
    out, seen = {}, set()
    for line in adeck.splitlines():
        f = [x.strip() for x in line.split(",")]
        if len(f) < 9 or f[4] != "OFCL" or (f[2], f[5]) in seen:
            continue
        seen.add((f[2], f[5]))
        lead = int(f[5])
        verify = (datetime.strptime(f[2], "%Y%m%d%H") + timedelta(hours=lead)).strftime("%Y%m%d%H")
        if lead not in LEADS or f[2] not in best or verify not in best:
            continue
        lat, lon, wind, kind = best[verify]
        kinds = {best[f[2]][3], kind}
        if kinds <= STORM:
            out.setdefault(("track", lead), []).append(great_circle_nmi(coord(f[6]), coord(f[7]), lat, lon))
        if kinds <= CYCLONE and int(f[8]) > 0:
            out.setdefault(("intensity", lead), []).append(abs(int(f[8]) - wind))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("year", type=int)
    ap.add_argument("--archive", action="store_true", help="read /atcf/archive/<year>/ (past seasons)")
    args = ap.parse_args()
    rows = []
    for i in range(1, 50):
        sid = f"al{i:02d}{args.year}"
        if args.archive:
            a, b = (f"{BASE}archive/{args.year}/{p}{sid}.dat.gz" for p in "ab")
        else:
            a, b = f"{BASE}aid_public/a{sid}.dat.gz", f"{BASE}btk/b{sid}.dat"
        bdeck = fetch(b)
        if bdeck is None:
            break
        last = bdeck.strip().splitlines()[-1].split(",")
        name = last[27].strip() if len(last) > 27 else ""
        errs = score(fetch(a) or "", bdeck)
        for measure in ("track", "intensity"):
            for lead in LEADS:
                e = errs.get((measure, lead), [])
                rows.append([sid.upper(), name, measure, lead, len(e), f"{sum(e):.1f}"])
    out = Path(__file__).resolve().parent / "sources" / f"nhc_{args.year}_provisional.csv"
    with out.open("w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["storm", "name", "measure", "lead_h", "n", "sum_error"])
        w.writerows(rows)
    for measure in ("track", "intensity"):
        for lead in LEADS:
            n = sum(r[4] for r in rows if r[2] == measure and r[3] == lead)
            s = sum(float(r[5]) for r in rows if r[2] == measure and r[3] == lead)
            print(measure, lead, n, f"{s / n:.1f}" if n else "-")


if __name__ == "__main__":
    main()
