#!/usr/bin/env python3
"""Rebuild mdd-species-years.csv from the Mammal Diversity Database file on GitHub.

Online step. Pass a local copy of mdd.csv as the first argument to skip the download.
"""
import argparse
import csv
import hashlib
import io
import urllib.request
from pathlib import Path

COMMIT = "749c2de16a949099cfc13ccbd2b86d427641e844"
URL = f"https://raw.githubusercontent.com/mammaldiversity/mammaldiversity.github.io/{COMMIT}/assets/data/mdd.csv"
KEEP = ["id", "sciName", "order", "family", "authoritySpeciesYear", "extinct", "domestic"]

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", nargs="?", type=Path)
    parser.add_argument("--check", action="store_true", help="Compare the extract without writing it")
    args = parser.parse_args()
    raw = args.file.read_bytes() if args.file else urllib.request.urlopen(URL, timeout=120).read()
    if hashlib.sha256(raw).hexdigest() != "0d07a7e9409712fa86c1e3afadcf4c67bf4f9e16d5693a878e11ec1bf6860493":
        raise ValueError(f"Unexpected mdd.csv for {COMMIT}")
    rows = list(csv.DictReader(io.StringIO(raw.decode("utf-8"))))
    out = Path(__file__).with_name("mdd-species-years.csv")
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(KEEP)
    w.writerows([r[k] for k in KEEP] for r in rows)
    data = buf.getvalue().encode("utf-8")
    if args.check:
        if data != out.read_bytes():
            raise ValueError(f"{out.name} differs from the pinned source extract")
    else:
        out.write_bytes(data)
    print(f"{out.name}: {len(rows)} species")
