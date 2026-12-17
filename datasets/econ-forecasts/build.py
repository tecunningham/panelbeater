#!/usr/bin/env python3
"""Deterministic offline builder for datasets/econ-forecasts/.

Reads catalog.json and locally archived primary sources in sources/, verifies
verbatim quotes against extracted full text (PDF via PyMuPDF, HTML via stdlib
html.parser), computes canonical log-midpoint / series metadata, and writes:
  - forecasts.csv
  - qualitative.csv
  - benchmarks.csv
  - audit_report.csv

Zero network access. Byte-for-byte deterministic for scripts/audit.py.

Usage:
    python3 datasets/econ-forecasts/build.py
    python3 datasets/econ-forecasts/build.py --out-dir /tmp/test-out
"""

from __future__ import annotations

import argparse
import csv
import html
import json
import math
import re
import unicodedata
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path

# pymupdf is required: without it, quotes from archived PDFs cannot be verified and the
# build would silently write different forecasts.csv / audit_report.csv.
import pymupdf

HERE = Path(__file__).resolve().parent
CATALOG_PATH = HERE / "catalog.json"
SOURCES_DIR = HERE / "sources"


class _TextExtractor(HTMLParser):
    """Strip scripts/styles and collect visible text from HTML."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._skip_depth = 0
        self._parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() in ("script", "style", "noscript"):
            self._skip_depth += 1

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() in ("script", "style", "noscript") and self._skip_depth > 0:
            self._skip_depth -= 1

    def handle_data(self, data: str) -> None:
        if self._skip_depth == 0:
            self._parts.append(data)

    def get_text(self) -> str:
        return " ".join(self._parts)


def normalize_text(text: str) -> str:
    """Normalize Unicode punctuation, hyphenated line-wraps, and whitespace for quote matching."""
    text = html.unescape(text)
    text = unicodedata.normalize("NFKC", text)
    # Replace common typography variants
    replacements = {
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u2013": "-",
        "\u2014": "-",
        "\u2212": "-",
        "\u00ad": "",
        "\u00a0": " ",
        "\u2009": " ",
        "\u202f": " ",
        "\ufb01": "fi",
        "\ufb02": "fl",
    }
    for src, dst in replacements.items():
        text = text.replace(src, dst)
    # Rejoin PDF line-break hyphenations like "produc- tivity" -> "productivity"
    text = re.sub(r"([A-Za-z])-\s+([a-z])", r"\1\2", text)
    # Collapse whitespace & lowercase for matching
    text = re.sub(r"\s+", " ", text).strip().lower()
    text = re.sub(r"(\d)\s+%", r"\1%", text)
    return text


def normalize_alnum(text: str) -> str:
    """Relaxed punctuation-stripped normalization for fallback quote matching."""
    return re.sub(r"[^a-z0-9%]+", " ", normalize_text(text)).strip()


def extract_archive_text(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        doc = pymupdf.open(str(path))
        try:
            pages = [page.get_text("text") for page in doc]
        finally:
            doc.close()
        return "\n".join(pages)
    if suffix in (".html", ".htm", ".xml"):
        raw = path.read_text(encoding="utf-8", errors="replace")
        parser = _TextExtractor()
        parser.feed(raw)
        return parser.get_text()
    return path.read_text(encoding="utf-8", errors="replace")


def classify_archive_tier(filename: str) -> str:
    if not filename:
        return "none"
    if filename == "cunningham_2025_seed_post.html":
        return "seed_compilation"
    if filename == "econvitals_2026_fiscal_authorities.pdf":
        return "synthesis_report"
    return "primary_source"


def verify_quote(quote: str, norm_text: str, alnum_text: str, tier: str) -> tuple[str, int, int]:
    """Verify quote segments (split on '...' or '…') against normalized archive text."""
    if not norm_text:
        return ("no_archive", 0, 0)
    raw_chunks = re.split(r"(?:\.\.\.|…|\[\.\.\.\])", quote or "")
    chunks = [c.strip() for c in raw_chunks if len(normalize_alnum(c)) >= 8]
    if not chunks:
        return ("no_quote", 0, 0)

    matched = 0
    for chunk in chunks:
        c_norm = normalize_text(chunk)
        c_alnum = normalize_alnum(chunk)
        if (c_norm and c_norm in norm_text) or (c_alnum and c_alnum in alnum_text):
            matched += 1

    total = len(chunks)
    if matched == total:
        if tier == "primary_source":
            return ("verified_primary", matched, total)
        if tier == "synthesis_report":
            return ("verified_synthesis", matched, total)
        return ("verified_seed", matched, total)
    if matched > 0:
        return ("partial_match", matched, total)
    return ("unmatched", matched, total)


def compute_excess_mid(row: dict) -> float | None:
    stated = row.get("excess_stated")
    low = row.get("excess_low")
    high = row.get("excess_high")
    if stated is not None:
        return round(float(stated), 4)
    if low is not None and high is not None:
        lo = float(low)
        hi = float(high)
        if lo > 0 and hi > 0:
            return round(math.sqrt(lo * hi), 4)
        return round((lo + hi) / 2.0, 4)
    if low is not None:
        return round(float(low), 4)
    if high is not None:
        return round(float(high), 4)
    return None


def fmt_num(val: float | int | None) -> str:
    if val is None:
        return ""
    if isinstance(val, bool):
        return "true" if val else "false"
    if isinstance(val, int):
        return str(val)
    # Strip trailing zeros cleanly while keeping determinism
    s = f"{val:.4f}".rstrip("0").rstrip(".")
    return "0" if s == "-0" else s


def write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def build(out_dir: Path) -> None:
    catalog = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    quant = catalog.get("quantitative", [])
    qual = catalog.get("qualitative", [])
    bench = catalog.get("benchmarks", [])

    # Cache normalized archive text per filename
    archive_cache: dict[str, tuple[str, str]] = {}
    for item in quant:
        fname = item.get("archived_source_file") or ""
        if fname and fname not in archive_cache:
            fpath = SOURCES_DIR / fname
            if fpath.is_file():
                raw_txt = extract_archive_text(fpath)
                archive_cache[fname] = (normalize_text(raw_txt), normalize_alnum(raw_txt))
            else:
                archive_cache[fname] = ("", "")

    # Count repeat forecasts per series_id (ignoring empty)
    series_counts = Counter(item["series_id"] for item in quant if item.get("series_id"))

    # Sort quantitative forecasts deterministically by publication date, then forecast_id
    quant_sorted = sorted(quant, key=lambda r: (r["date_published"], r["forecast_id"]))

    forecast_fields = [
        "forecast_id",
        "series_id",
        "series_count",
        "date_published",
        "year_published",
        "author_short",
        "authors_full",
        "institution",
        "forecaster_group",
        "broad_group",
        "claim_type",
        "claim_subtype",
        "measure",
        "region",
        "horizon_start",
        "horizon_end",
        "horizon_label",
        "excess_mid",
        "excess_stated",
        "excess_low",
        "excess_high",
        "has_range",
        "is_implied",
        "point_method",
        "baseline_pct",
        "methodology",
        "source_title",
        "source_url",
        "archived_source_file",
        "archive_tier",
        "quote_status",
        "quote",
        "notes",
    ]

    audit_fields = [
        "forecast_id",
        "date_published",
        "author_short",
        "archived_source_file",
        "archive_tier",
        "quote_status",
        "chunks_matched",
        "chunks_total",
        "source_url",
    ]

    forecast_rows: list[dict[str, str]] = []
    audit_rows: list[dict[str, str]] = []

    for item in quant_sorted:
        mid = compute_excess_mid(item)
        lo = item.get("excess_low")
        hi = item.get("excess_high")
        has_range = lo is not None and hi is not None and float(lo) != float(hi)
        fname = item.get("archived_source_file") or ""
        tier = classify_archive_tier(fname)
        norm_txt, alnum_txt = archive_cache.get(fname, ("", ""))
        q_status, matched, total = verify_quote(item.get("quote", ""), norm_txt, alnum_txt, tier)
        sid = item.get("series_id", "")

        forecast_rows.append(
            {
                "forecast_id": item["forecast_id"],
                "series_id": sid,
                "series_count": str(series_counts.get(sid, 1)),
                "date_published": item["date_published"],
                "year_published": item["date_published"][:4],
                "author_short": item["author_short"],
                "authors_full": item["authors_full"],
                "institution": item["institution"],
                "forecaster_group": item["forecaster_group"],
                "broad_group": item["broad_group"],
                "claim_type": item["claim_type"],
                "claim_subtype": item.get("claim_subtype", ""),
                "measure": item["measure"],
                "region": item["region"],
                "horizon_start": fmt_num(item.get("horizon_start")),
                "horizon_end": fmt_num(item.get("horizon_end")),
                "horizon_label": item.get("horizon_label", ""),
                "excess_mid": fmt_num(mid),
                "excess_stated": fmt_num(item.get("excess_stated")),
                "excess_low": fmt_num(lo),
                "excess_high": fmt_num(hi),
                "has_range": "true" if has_range else "false",
                "is_implied": "true" if item.get("is_implied") else "false",
                "point_method": item.get("point_method", ""),
                "baseline_pct": fmt_num(item.get("baseline_pct")),
                "methodology": item.get("methodology", ""),
                "source_title": item.get("source_title", ""),
                "source_url": item.get("source_url", ""),
                "archived_source_file": fname,
                "archive_tier": tier,
                "quote_status": q_status,
                "quote": item.get("quote", ""),
                "notes": item.get("notes", ""),
            }
        )

        audit_rows.append(
            {
                "forecast_id": item["forecast_id"],
                "date_published": item["date_published"],
                "author_short": item["author_short"],
                "archived_source_file": fname,
                "archive_tier": tier,
                "quote_status": q_status,
                "chunks_matched": str(matched),
                "chunks_total": str(total),
                "source_url": item.get("source_url", ""),
            }
        )

    qual_fields = [
        "qual_id",
        "date_published",
        "author",
        "institution",
        "broad_group",
        "summary_stance",
        "quote",
        "source_url",
    ]
    qual_sorted = sorted(qual, key=lambda r: (r["date_published"], r["qual_id"]))
    qual_rows = [{k: str(item.get(k, "")) for k in qual_fields} for item in qual_sorted]

    bench_fields = [
        "bench_id",
        "category",
        "label",
        "value_pp",
        "low_pp",
        "high_pp",
        "period",
        "unit",
        "source",
        "notes",
    ]
    bench_rows = [
        {
            "bench_id": item["bench_id"],
            "category": item["category"],
            "label": item["label"],
            "value_pp": fmt_num(item.get("value_pp")),
            "low_pp": fmt_num(item.get("low_pp")),
            "high_pp": fmt_num(item.get("high_pp")),
            "period": item.get("period", ""),
            "unit": item.get("unit", ""),
            "source": item.get("source", ""),
            "notes": item.get("notes", ""),
        }
        for item in bench
    ]

    write_csv(out_dir / "forecasts.csv", forecast_fields, forecast_rows)
    write_csv(out_dir / "qualitative.csv", qual_fields, qual_rows)
    write_csv(out_dir / "benchmarks.csv", bench_fields, bench_rows)
    write_csv(out_dir / "audit_report.csv", audit_fields, audit_rows)


def main() -> int:
    parser = argparse.ArgumentParser(description="Build econ-forecasts CSV tables offline.")
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=HERE,
        help="Destination directory for generated CSVs (default: datasets/econ-forecasts/)",
    )
    args = parser.parse_args()
    build(args.out_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
