#!/usr/bin/env python3
"""Online refresh of sources/ for /datasets/cyber-severity/ (NOT run by the offline audit).

Run: python3 datasets/cyber-severity/fetch.py [--cache DIR]

The NVD, KEV and OSS-Fuzz originals are too large to vendor (about 125 MB
compressed), so this script reduces them to small count tables that build.py
then reads offline. Every reduction rule lives here:

  NVD       fkie-cad/nvd-json-data-feeds yearly files (a daily mirror of the NVD
            API 2.0 records). One severity per CVE: CVSS v3.1, else v3.0, else
            v4.0, else v2; within a version the NVD "Primary" assessment wins
            over a CNA "Secondary" one. No CVSS metric at all -> Unrated.
            Rejected records are kept (the NVD `totalResults` count that the
            curve-bending series uses keeps them too); they are Unrated.
  Microsoft the same NVD records restricted to sourceIdentifier
            secure@microsoft.com, by publication month.
  KEV       cisagov/kev-data catalogue, each CVE joined to its NVD severity.
  OSS-Fuzz  OSV OSS-Fuzz archive; severity is `affected[].ecosystem_specific.severity`
            (ClusterFuzz's automatic crash-type rating). Records whose OSV id
            year is before 2020 are dropped: they were backfilled in Jan 2021.

Everything is cut at CUT, the snapshot date of the cumulative cyber series in
/datasets/curve-bending-series/.
"""

from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import io
import json
import lzma
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE / "sources"
CUT = "2026-12-06"
NVD_URL = "https://github.com/fkie-cad/nvd-json-data-feeds/releases/latest/download/CVE-{year}.json.xz"
KEV_URL = "https://raw.githubusercontent.com/cisagov/kev-data/main/known_exploited_vulnerabilities.json"
OSV_URL = "https://osv-vulnerabilities.storage.googleapis.com/OSS-Fuzz/all.zip"
# Per-CVE ledgers kept (and rebuilt by their own fetch.py) in the sibling dataset; copied here unmodified.
LEDGERS = HERE.parent / "curve-bending-series" / "sources"
VENDORED = {
    "firefox-cves.csv": (LEDGERS / "cyber-firefox" / "firefox-cves.csv", "https://github.com/mozilla/foundation-security-advisories"),
    "openssl-cves.csv": (LEDGERS / "cyber-openssl" / "openssl-cves.csv", "https://github.com/openssl/release-metadata/tree/main/secjson"),
}
LEVELS = ["Critical", "High", "Medium", "Low", "Unrated"]


def get(url: str, cache: Path | None, name: str) -> bytes:
    if cache and (cache / name).exists():
        return (cache / name).read_bytes()
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "dataset-fetch"}), timeout=300) as r:
        body = r.read()
    if cache:
        cache.mkdir(parents=True, exist_ok=True)
        (cache / name).write_bytes(body)
    return body


def nvd_severity(metrics: dict) -> str:
    for key in ("cvssMetricV31", "cvssMetricV30", "cvssMetricV40", "cvssMetricV2"):
        arr = sorted(metrics.get(key) or [], key=lambda a: 0 if a.get("type") == "Primary" else 1)
        for a in arr:
            s = a.get("cvssData", {}).get("baseSeverity") or a.get("baseSeverity")
            if s:
                return s.capitalize()
    return "Unrated"


def quarter(d: str) -> str:
    return f"{d[:4]}-Q{(int(d[5:7]) - 1) // 3 + 1}"


def table(header: list[str], rows: list[list]) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(header)
    w.writerows(rows)
    return buf.getvalue().encode("utf-8")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", type=Path, default=None, help="directory of already-downloaded originals")
    cache = ap.parse_args().cache
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    out: dict[str, tuple[bytes, str, str]] = {}

    sev_of: dict[str, str] = {}
    nvd_q: collections.Counter = collections.Counter()
    ms_m: collections.Counter = collections.Counter()
    for year in range(1999, int(CUT[:4]) + 1):
        feed = json.loads(lzma.decompress(get(NVD_URL.format(year=year), cache, f"CVE-{year}.json.xz")))
        for c in feed["cve_items"]:
            s = nvd_severity(c.get("metrics") or {})
            sev_of[c["id"]] = s
            pub = c["published"][:10]
            if "2016-01-01" <= pub <= CUT:
                nvd_q[(quarter(pub), s)] += 1
            if "2021-01-01" <= pub <= CUT and c.get("sourceIdentifier") == "secure@microsoft.com":
                ms_m[(pub[:7], s)] += 1
    out["nvd-severity-by-quarter.csv"] = (
        table(["quarter", "severity", "count"], [[q, s, n] for (q, s), n in sorted(nvd_q.items())]),
        NVD_URL.format(year="<1999..2026>"),
        f"Derived by fetch.py: NVD records by publication quarter and CVSS base severity, published 2016-01-01..{CUT}.",
    )
    out["nvd-microsoft-severity-by-month.csv"] = (
        table(["month", "severity", "count"], [[m, s, n] for (m, s), n in sorted(ms_m.items())]),
        NVD_URL.format(year="<1999..2026>"),
        f"Derived by fetch.py: NVD records with sourceIdentifier secure@microsoft.com by publication month and CVSS base severity, 2021-01-01..{CUT}.",
    )

    kev = json.loads(get(KEV_URL, cache, "kev.json"))["vulnerabilities"]
    rows = sorted([v["cveID"], v["dateAdded"], sev_of.get(v["cveID"], "Unrated")] for v in kev if v["dateAdded"] <= CUT)
    out["kev-cves.csv"] = (
        table(["cve", "date_added", "severity"], rows),
        KEV_URL,
        f"Derived by fetch.py: CISA KEV entries added through {CUT}, each joined to its NVD CVSS base severity.",
    )

    z = zipfile.ZipFile(io.BytesIO(get(OSV_URL, cache, "all.zip")))
    oss: collections.Counter = collections.Counter()
    for name in z.namelist():
        d = json.loads(z.read(name))
        pub = (d.get("published") or "")[:10]
        if not pub or pub > CUT or int(d["id"].split("-")[1]) < 2020:
            continue
        sevs = [a.get("ecosystem_specific", {}).get("severity") for a in d.get("affected", [])]
        sevs = [s.capitalize() for s in sevs if s]
        s = next((lv for lv in LEVELS if lv in sevs), "Unrated")
        oss[(quarter(pub), s)] += 1
    out["ossfuzz-severity-by-quarter.csv"] = (
        table(["quarter", "severity", "count"], [[q, s, n] for (q, s), n in sorted(oss.items())]),
        OSV_URL,
        f"Derived by fetch.py: OSS-Fuzz OSV records (id year >= 2020) by publication quarter and ecosystem_specific.severity, through {CUT}.",
    )

    for name, (path, url) in VENDORED.items():
        out[name] = (path.read_bytes(), url, f"Per-CVE ledger copied unmodified from datasets/curve-bending-series/sources/{path.parent.name}/, where fetch.py builds it from the publisher.")

    SRC.mkdir(exist_ok=True)
    manifest = []
    for name, (body, url, notes) in sorted(out.items()):
        (SRC / name).write_bytes(body)
        manifest.append(
            {
                "filename": name,
                "url": url,
                "retrieved_at": now,
                "sha256": hashlib.sha256(body).hexdigest(),
                "bytes": len(body),
                "content_type": "text/csv",
                "notes": notes,
            }
        )
    (SRC / "sources.json").write_text(json.dumps({"schema_version": 1, "sources": manifest}, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
