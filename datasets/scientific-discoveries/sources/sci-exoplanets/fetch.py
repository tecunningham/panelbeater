#!/usr/bin/env python3
"""Rebuild exoplanets-by-discovery-year.csv from the NASA Exoplanet Archive TAP service.

Online step: run on a machine that can reach exoplanetarchive.ipac.caltech.edu.
"""
import csv
import io
import urllib.request
from pathlib import Path

URL = ("https://exoplanetarchive.ipac.caltech.edu/TAP/sync?query="
       "select+disc_year,count(*)+as+n+from+pscomppars+group+by+disc_year+order+by+disc_year&format=csv")

if __name__ == "__main__":
    req = urllib.request.Request(URL, headers={"User-Agent": "panelbeater-fetch/1.0"})
    text = urllib.request.urlopen(req, timeout=60).read().decode("utf-8")
    rows = list(csv.DictReader(io.StringIO(text)))
    out = Path(__file__).with_name("exoplanets-by-discovery-year.csv")
    with out.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["disc_year", "planets"])
        for r in rows:
            w.writerow([int(r["disc_year"]), int(r["n"])])
    print(f"{out.name}: {len(rows)} years, {sum(int(r['n']) for r in rows)} planets")
