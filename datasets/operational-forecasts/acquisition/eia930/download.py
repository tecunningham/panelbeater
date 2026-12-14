"""Download the complete EIA-930 six-month BALANCE files (all balancing authorities).

Usage: python3 download.py --dest /path/to/raw_dir

The raw files total ~1 GB and are NOT committed. EIA rewrites these files in
place (Last-Modified changes as data are revised), so every run records the
HTTP Last-Modified, ETag, size and SHA-256 in raw_manifest.json next to the
files. Commit that manifest to pin the exact vintage used.
"""
import argparse
import hashlib
import json
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

BASE = "https://www.eia.gov/electricity/gridmonitor/sixMonthFiles/"


def periods(last_year):
    yield 2015, "Jul_Dec"
    for y in range(2016, last_year + 1):
        yield y, "Jan_Jun"
        yield y, "Jul_Dec"


def fetch(url, path, tries=4):
    for k in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "research-downloader"})
            with urllib.request.urlopen(req, timeout=300) as r, open(path, "wb") as f:
                hdr = dict(r.headers)
                while chunk := r.read(1 << 20):
                    f.write(chunk)
            return hdr
        except Exception as e:  # noqa: BLE001
            if k == tries - 1:
                raise
            print("retry", url, e)
            time.sleep(5 * 2 ** k)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dest", type=Path, required=True)
    ap.add_argument("--last-year", type=int, default=datetime.now(timezone.utc).year)
    a = ap.parse_args()
    a.dest.mkdir(parents=True, exist_ok=True)
    out = []
    for y, half in periods(a.last_year):
        name = f"EIA930_BALANCE_{y}_{half}.csv"
        url = BASE + name
        path = a.dest / name
        try:
            hdr = fetch(url, path)
        except Exception as e:  # noqa: BLE001
            print("FAILED", url, e)
            out.append({"filename": name, "url": url, "error": str(e)})
            continue
        sha = hashlib.sha256(path.read_bytes()).hexdigest()
        out.append({"filename": name, "url": url,
                    "retrieved_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "last_modified": hdr.get("Last-Modified"), "etag": hdr.get("ETag"),
                    "bytes": path.stat().st_size, "sha256": sha})
        print(name, path.stat().st_size, hdr.get("Last-Modified"))
    (a.dest / "raw_manifest.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
