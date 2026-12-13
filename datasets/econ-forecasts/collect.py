#!/usr/bin/env python3
"""Reusable collection & archive maintenance CLI for datasets/econ-forecasts/.

Supports:
  --fetch-missing       Download primary sources referenced in catalog.json that
                        are not yet present in sources/ and register them in
                        sources/sources.json.
  --update-sources-json Recompute SHA-256 checksums and byte lengths for every
                        file in sources/ while preserving URLs and notes.
  --verify-quotes       Rebuild CSVs and print a quote-verification audit summary.
  --add-template        Print a blank JSON object template for adding a forecast
                        to catalog.json.

Usage:
    python3 datasets/econ-forecasts/collect.py --verify-quotes
    python3 datasets/econ-forecasts/collect.py --fetch-missing --verify-quotes
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import subprocess
import sys
import urllib.error
import urllib.request
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
CATALOG_PATH = HERE / "catalog.json"
SOURCES_DIR = HERE / "sources"
SOURCES_MANIFEST = SOURCES_DIR / "sources.json"
BUILD_SCRIPT = HERE / "build.py"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def load_sources_manifest() -> dict:
    if SOURCES_MANIFEST.is_file():
        return json.loads(SOURCES_MANIFEST.read_text(encoding="utf-8"))
    return {"dataset": "econ-forecasts", "sources": []}


def save_sources_manifest(manifest: dict) -> None:
    manifest["sources"] = sorted(manifest.get("sources", []), key=lambda s: s["filename"])
    SOURCES_MANIFEST.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


def fetch_missing(timeout: int = 25) -> None:
    catalog = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    manifest = load_sources_manifest()
    by_name = {s["filename"]: s for s in manifest.get("sources", [])}
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    seen: set[str] = set()
    fetched = 0
    for item in catalog.get("quantitative", []):
        fname = item.get("archived_source_file") or ""
        url = item.get("source_url") or ""
        if not fname or not url or fname in seen:
            continue
        seen.add(fname)
        dest = SOURCES_DIR / fname
        if dest.is_file():
            continue
        print(f"Fetching {fname} <- {url}")
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "Mozilla/5.0 (panelbeater-econ-forecasts-collector/1.0)"},
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                body = resp.read()
            dest.write_bytes(body)
            by_name[fname] = {
                "filename": fname,
                "url": url,
                "fetched_at": now_iso,
                "bytes": len(body),
                "sha256": sha256_file(dest),
                "notes": f"Primary source for {item.get('authors_full', item['forecast_id'])}",
            }
            fetched += 1
            print(f"  saved ({len(body):,} bytes)")
        except urllib.error.HTTPError as exc:
            print(f"  HTTP {exc.code} error for {url}: {exc}", file=sys.stderr)
        except Exception as exc:
            print(f"  failed to fetch {url}: {exc}", file=sys.stderr)

    manifest["sources"] = list(by_name.values())
    save_sources_manifest(manifest)
    print(f"Fetched {fetched} new archive file(s).")


def update_sources_json() -> None:
    manifest = load_sources_manifest()
    by_name = {s["filename"]: s for s in manifest.get("sources", [])}
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    updated = []
    for fpath in sorted(SOURCES_DIR.iterdir()):
        if not fpath.is_file() or fpath.name == "sources.json":
            continue
        existing = by_name.get(fpath.name, {})
        updated.append(
            {
                "filename": fpath.name,
                "url": existing.get("url", ""),
                "fetched_at": existing.get("fetched_at", now_iso),
                "bytes": fpath.stat().st_size,
                "sha256": sha256_file(fpath),
                "notes": existing.get("notes", ""),
            }
        )
    manifest["sources"] = updated
    save_sources_manifest(manifest)
    print(f"Updated sources/sources.json ({len(updated)} archived files).")


def verify_quotes() -> int:
    subprocess.run([sys.executable, str(BUILD_SCRIPT)], check=True)
    report_path = HERE / "audit_report.csv"
    with report_path.open("r", encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    counts = Counter(r["quote_status"] for r in rows)
    print(f"Quote audit across {len(rows)} quantitative forecasts:")
    for k, v in sorted(counts.items()):
        print(f"  {k:22s}: {v}")
    bad = [r for r in rows if r["quote_status"] in ("unmatched", "partial_match", "no_archive")]
    if bad:
        print("\nEntries needing quote review:")
        for r in bad:
            print(
                f"  - {r['forecast_id']} ({r['archived_source_file']}): "
                f"{r['quote_status']} ({r['chunks_matched']}/{r['chunks_total']})"
            )
    return 0


def print_template() -> None:
    template = {
        "forecast_id": "author_2027",
        "series_id": "author",
        "date_published": "2027-01-15",
        "author_short": "Author (2027)",
        "authors_full": "Author, A. (2027)",
        "institution": "Institution",
        "forecaster_group": "economist_academic",
        "broad_group": "Economists & institutions",
        "claim_type": "forecast",
        "claim_subtype": "central_forecast",
        "measure": "GDP",
        "region": "US",
        "horizon_start": 2025,
        "horizon_end": 2035,
        "horizon_label": "2025-2035",
        "excess_low": 0.2,
        "excess_high": 0.8,
        "excess_stated": 0.5,
        "is_implied": False,
        "point_method": "stated_central",
        "baseline_pct": 2.0,
        "methodology": "task_based_hulten",
        "source_title": "Paper or Report Title",
        "source_url": "https://example.org/paper.pdf",
        "archived_source_file": "author_2027.pdf",
        "quote": "Verbatim quote from the archived primary source supporting the numerical estimate.",
        "notes": "Brief clinical note on baseline subtraction or annualization.",
    }
    print(json.dumps(template, indent=2))


def main() -> int:
    parser = argparse.ArgumentParser(description="Maintain econ-forecasts sources and quote audit.")
    parser.add_argument("--fetch-missing", action="store_true", help="Fetch missing archived sources.")
    parser.add_argument("--update-sources-json", action="store_true", help="Recompute SHA-256 in sources.json.")
    parser.add_argument("--verify-quotes", action="store_true", help="Rebuild CSVs and summarize quote audit.")
    parser.add_argument("--add-template", action="store_true", help="Print a blank catalog.json forecast entry.")
    args = parser.parse_args()

    if not any((args.fetch_missing, args.update_sources_json, args.verify_quotes, args.add_template)):
        parser.print_help()
        return 0
    if args.add_template:
        print_template()
    if args.fetch_missing:
        fetch_missing()
    if args.update_sources_json:
        update_sources_json()
    if args.verify_quotes:
        return verify_quotes()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
