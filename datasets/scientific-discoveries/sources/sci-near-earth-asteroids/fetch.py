#!/usr/bin/env python3
"""Rebuild nea-by-first-observation-year.csv from the JPL Small-Body Database Query API.

Online step: run on a machine that can reach ssd-api.jpl.nasa.gov.
"""
import csv
import datetime as dt
import json
import urllib.parse
import urllib.request
from pathlib import Path

API = "https://ssd-api.jpl.nasa.gov/sbdb_query.api"
FIRST_YEAR = 1995


def count(constraint: str) -> int:
    q = {"fields": "pdes,first_obs", "sb-group": "neo", "sb-kind": "a", "limit": "1",
         "sb-cdata": json.dumps({"AND": [constraint]}, separators=(",", ":"))}
    with urllib.request.urlopen(API + "?" + urllib.parse.urlencode(q), timeout=60) as resp:
        return int(json.load(resp)["count"])


if __name__ == "__main__":
    out = Path(__file__).with_name("nea-by-first-observation-year.csv")
    with out.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["first_obs_year", "asteroids"])
        w.writerow([f"before-{FIRST_YEAR}", count(f"first_obs|LT|{FIRST_YEAR}-01-01")])
        for y in range(FIRST_YEAR, dt.date.today().year + 1):
            w.writerow([y, count(f"first_obs|RG|{y}-01-01|{y}-12-31")])
    print(out.name, "written")
