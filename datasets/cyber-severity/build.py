#!/usr/bin/env python3
"""Offline deterministic build for /datasets/cyber-severity/.

Counts per period and severity level for the seven Cyber-tab ledgers. Reads
only sources/ (reduced or vendored by fetch.py) plus the curl project's
vuln.json already archived in ../cyber-curl/sources/. Writes:

  data.csv    slug, period, year_dec, partial, severity, count
              a dense grid: every period from a series' first to its last, every
              level that series uses, zeros included. year_dec is the period END
              (2026-Q1 -> 2026.25), matching curve-bending-series/points.csv; a
              period still open at the snapshot is cut at the snapshot date.
  series.csv  one row per ledger: rating scheme, levels used, source, caveat.

Levels are normalised to Critical / High / Medium / Low / Unrated ("Moderate"
-> Medium, Microsoft's "Important" -> High, "Unknown" -> Unrated). The schemes are NOT commensurable across
ledgers (CVSS bands vs vendor ratings vs crash-type ratings).
"""

from __future__ import annotations

import argparse
import csv
import io
import json
from collections import Counter
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE / "sources"
LEVELS = ["Critical", "High", "Medium", "Low", "Unrated"]
NORM = {"Moderate": "Medium", "Important": "High", "Unknown": "Unrated", "": "Unrated"}
CUT = "2026-12-06"  # snapshot of the cumulative series in curve-bending-series
CURL_CUT = "2026-12-09"  # as_of of /datasets/cyber-curl/


def rows(name: str) -> list[dict]:
    with (SRC / name).open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def norm(s: str) -> str:
    s = (s or "").strip().capitalize()
    s = NORM.get(s, s)
    return s if s in LEVELS else "Unrated"


def qkey(d: str) -> str:
    return f"{d[:4]}-Q{(int(d[5:7]) - 1) // 3 + 1}"


def period_end(p: str) -> date:
    if "-Q" in p:
        y, q = int(p[:4]), int(p[-1])
        return date(y + (q == 4), q * 3 % 12 + 1, 1)
    y, m = int(p[:4]), int(p[5:7])
    return date(y + (m == 12), m % 12 + 1, 1)


def next_period(p: str) -> str:
    if "-Q" in p:
        y, q = int(p[:4]), int(p[-1])
        return f"{y + (q == 4)}-Q{q % 4 + 1}"
    y, m = int(p[:4]), int(p[5:7])
    return f"{y + (m == 12)}-{m % 12 + 1:02d}"


def year_dec(d: date) -> float:
    start = date(d.year, 1, 1)
    return round(d.year + (d - start).days / (date(d.year + 1, 1, 1) - start).days, 4)


def from_counts(name: str, key: str) -> Counter:
    return Counter({(r[key], norm(r["severity"])): int(r["count"]) for r in rows(name)})


def from_events(events: list[tuple[str, str]], cut: str, monthly: bool = False) -> Counter:
    c: Counter = Counter()
    for d, s in events:
        if d and d <= cut:
            c[(d[:7] if monthly else qkey(d), norm(s))] += 1
    return c


def curl_events() -> list[tuple[str, str]]:
    entries = json.loads((HERE.parent / "cyber-curl/sources/vuln.json").read_text(encoding="utf-8"))
    return [((e.get("published") or "")[:10], e.get("database_specific", {}).get("severity", "")) for e in entries]


SERIES = [
    # slug, title, unit, cut, scheme, source_label, source_url, note, loader
    ("cyber-nvd-disclosed", "NVD-published CVEs", "quarter", CUT,
     "CVSS base severity in NVD (v3.1, else v3.0, v4.0, v2)",
     "NVD records via fkie-cad/nvd-json-data-feeds", "https://github.com/fkie-cad/nvd-json-data-feeds",
     "Recent CVEs are often still Unrated because NVD has not scored them yet; rejected records are Unrated.",
     lambda: from_counts("nvd-severity-by-quarter.csv", "quarter")),
    ("cyber-kev-exploited", "Known Exploited Vulnerabilities", "quarter", CUT,
     "CVSS base severity of each KEV entry, joined from NVD",
     "CISA KEV catalogue (cisagov/kev-data) joined to NVD", "https://github.com/cisagov/kev-data",
     "CISA does not rate severity; the band is NVD's. Counted by catalogue-addition quarter.",
     lambda: from_events([(r["date_added"], r["severity"]) for r in rows("kev-cves.csv")], CUT)),
    ("cyber-oss-fuzz", "OSS-Fuzz vulnerability records", "quarter", CUT,
     "ClusterFuzz automatic crash-type severity (High / Medium / Low)",
     "OSV OSS-Fuzz archive", "https://osv.dev/list?q=ecosystem%3AOSS-Fuzz",
     "An automatic rating from the crash type, not a human assessment; there is no Critical level.",
     lambda: from_counts("ossfuzz-severity-by-quarter.csv", "quarter")),
    ("cyber-microsoft", "Microsoft-assigned CVEs", "month", CUT,
     "Microsoft's own maximum severity rating (Critical / Important / Moderate / Low)",
     "Microsoft Security Update Guide (MSRC CVRF API)", "https://api.msrc.microsoft.com/cvrf/v3.0/updates",
     "Microsoft rates each CVE per affected product; the most severe rating is kept. Important is shown as High and Moderate as Medium. Counted and dated by the same rule as the cumulative Microsoft series (snapshot 2026-12-06, prior to the 2026-12-09 cumulative refresh).",
     lambda: from_counts("msrc-severity-by-month.csv", "month")),
    ("cyber-firefox", "Firefox vulnerabilities (distinct CVEs)", "quarter", CUT,
     "Mozilla impact rating (Critical / High / Moderate / Low)",
     "Mozilla foundation-security-advisories", "https://github.com/mozilla/foundation-security-advisories",
     "A CVE mentioned at several impacts keeps the most severe. Moderate is shown as Medium.",
     lambda: from_events([(r["date"], r["impact"]) for r in rows("firefox-cves.csv")], CUT)),
    ("cyber-openssl", "OpenSSL vulnerabilities", "quarter", CUT,
     "OpenSSL project severity (Critical / High / Moderate / Low)",
     "OpenSSL release-metadata", "https://github.com/openssl/release-metadata/tree/main/secjson",
     "OpenSSL recorded no severity before 2014, so earlier CVEs are Unrated. Moderate is shown as Medium. Snapshot reflects the archived 2026-08-05 OpenSSL ledger (earlier than the 2026-11-30 cumulative series).",
     lambda: from_events([(r["published"], r["severity"]) for r in rows("openssl-cves.csv")], CUT)),
    ("cyber-curl", "curl vulnerabilities", "quarter", CURL_CUT,
     "curl project severity (Critical / High / Medium / Low)",
     "curl project vuln.json", "https://curl.se/docs/vuln.json",
     "The curl project's own rating; only two advisories are Critical.",
     lambda: from_events(curl_events(), CURL_CUT)),
]


def build(out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    data = io.StringIO()
    dw = csv.writer(data, lineterminator="\n")
    dw.writerow(["slug", "period", "year_dec", "partial", "severity", "count"])
    meta = io.StringIO()
    mw = csv.writer(meta, lineterminator="\n")
    mw.writerow(["slug", "title", "unit", "data_through", "scheme", "levels", "total", "source_label", "source_url", "note"])
    for slug, title, unit, cut, scheme, label, url, note, load in SERIES:
        counts = load()
        periods = sorted({p for p, _ in counts})
        levels = [lv for lv in LEVELS if any(counts[(p, lv)] for p in periods)]
        cut_date = date.fromisoformat(cut)
        p = periods[0]
        while True:
            end = period_end(p)
            partial = end > cut_date
            yd = year_dec(cut_date if partial else end)
            for lv in levels:
                dw.writerow([slug, p, f"{yd:.4f}", "yes" if partial else "no", lv, counts[(p, lv)]])
            if p == periods[-1]:
                break
            p = next_period(p)
        mw.writerow([slug, title, unit, cut, scheme, "|".join(levels), sum(counts.values()), label, url, note])
    (out_dir / "data.csv").write_text(data.getvalue(), encoding="utf-8")
    (out_dir / "series.csv").write_text(meta.getvalue(), encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", type=Path, default=HERE)
    build(ap.parse_args().out_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
