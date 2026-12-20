#!/usr/bin/env python3
"""Rebuild mdd-species-years.csv from the Mammal Diversity Database file on GitHub.

Online step. Pass a local copy of mdd.csv as the first argument to skip the download.
"""
import csv
import hashlib
import io
import sys
import urllib.request
from pathlib import Path

COMMIT = "749c2de16a949099cfc13ccbd2b86d427641e844"
URL = f"https://raw.githubusercontent.com/mammaldiversity/mammaldiversity.github.io/{COMMIT}/assets/data/mdd.csv"
KEEP = ["id", "sciName", "order", "family", "authoritySpeciesYear", "extinct", "domestic"]

if __name__ == "__main__":
    raw = Path(sys.argv[1]).read_bytes() if len(sys.argv) > 1 else urllib.request.urlopen(URL, timeout=120).read()
    print("mdd.csv sha256", hashlib.sha256(raw).hexdigest(), "bytes", len(raw))
    rows = list(csv.DictReader(io.StringIO(raw.decode("utf-8"))))
    out = Path(__file__).with_name("mdd-species-years.csv")
    with out.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(KEEP)
        for r in rows:
            w.writerow([r[k] for k in KEEP])
    print(f"{out.name}: {len(rows)} species")
