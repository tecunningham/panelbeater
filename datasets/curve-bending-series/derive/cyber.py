#!/usr/bin/env python3
"""Offline derive step for the `cyber` group of curve-bending-series.

    python3 derive/cyber.py      # print a comparison against sources/<slug>.json

`derive(src)` reads the archived upstream files in
sources/upstream/cyber/ (see acquisition/cyber/fetch.py) and returns, for each
of the six cyber slugs, the cumulative step-series dict in the format of
sources/<slug>.json (keys better, kind, now, series[{label,x,y}], source_label,
source_url, subtitle, title, ylabel, ylog).

Construction ported from tecunningham/ai-discovery-data:
  * problems/cyber-*/fetch.py  -> per-period counts (the folder CSVs)
  * problems/cyber-*/figure.py -> which CSV / periods feed counts_chart
  * lib/cumulative.py counts_chart + write_sidecar, lib/dates.py period_bounds:
      x starts at the first period's start with y=0; each period adds its count
      and steps at min(period end, now); x rounded to 4 places; y exact floats.
lib/credits.py only splits counts into AI/fuzz/other bands, which the
cumulative JSON does not carry, so it is not needed here.

`now` is the latest upstream date in the archived data (per slug), not the
wall clock or the reference repo's AS_OF_DATE; it is also the snapshot cap the
reference applied to the final partial period. Stdlib only, deterministic.
"""

from __future__ import annotations

import csv
import gzip
import io
import json
import re
import tarfile
import zipfile
from collections import Counter
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATASET = HERE.parent
DEFAULT_SRC = DATASET / "sources" / "upstream" / "cyber"
SLUGS = [
    "cyber-nvd-disclosed",
    "cyber-kev-exploited",
    "cyber-oss-fuzz",
    "cyber-openssl",
    "cyber-firefox",
    "cyber-microsoft",
]


# ------------------------------------------------------------ lib/dates.py
def day_fraction(day: date) -> float:
    """lib/dates.year_fraction for a full ISO date."""
    return day.year + (day.timetuple().tm_yday - 1) / 365.25


def period_bounds(label: str) -> tuple[float, float]:
    if re.fullmatch(r"\d{4}", label):
        year = int(label)
        return year, year + 1
    quarter = re.fullmatch(r"(\d{4})-Q([1-4])", label)
    if quarter:
        year, q = int(quarter.group(1)), int(quarter.group(2))
        return year + (q - 1) / 4, year + q / 4
    month = re.fullmatch(r"(\d{4})-(\d{2})", label)
    if month:
        year, m = int(month.group(1)), int(month.group(2))
        return year + (m - 1) / 12, year + m / 12
    raise ValueError(f"unrecognized period label: {label!r}")


def quarter_of(iso: str) -> str:
    return f"{iso[:4]}-Q{(int(iso[5:7]) + 2) // 3}"


def all_quarters(first_year: int, last: date) -> list[str]:
    """Every quarter from first_year-Q1 through the quarter containing `last`."""
    out = []
    for year in range(first_year, last.year + 1):
        for q in range(1, 5):
            if date(year, 3 * q - 2, 1) > last:
                break
            out.append(f"{year}-Q{q}")
    return out


# ------------------------------------------------------- lib/cumulative.py
def counts_series(*, title: str, ylabel: str, period_labels: list[str],
                  counts: list[float], now: date, source_label: str,
                  source_url: str,
                  subtitle: str = "Cumulative count of events to date") -> dict:
    """counts_chart() + write_sidecar(), data only."""
    now_f = day_fraction(now)
    running = 0.0
    xs = [period_bounds(period_labels[0])[0]]
    ys = [0.0]
    for label, count in zip(period_labels, counts):
        running += count
        xs.append(min(period_bounds(label)[1], now_f))
        ys.append(running)
    return {
        "kind": "counts",
        "better": "up",
        "title": title,
        "subtitle": subtitle,
        "ylabel": ylabel,
        "ylog": False,
        "now": round(now_f, 4),
        "source_label": source_label,
        "source_url": source_url,
        "series": [{"label": "", "x": [round(x, 4) for x in xs], "y": list(ys)}],
    }


def read_csv_gz(path: Path) -> list[dict]:
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


# ------------------------------------------------------------------ slugs
def nvd(src: Path) -> dict:
    """problems/cyber-nvd-disclosed: CVEs by NVD publication quarter from 2016.

    The reference asked the NVD API for totalResults per quarter window
    (pubStartDate..pubEndDate, no noRejected filter), so every record counts,
    Rejected ones included; here the same records come from the bulk feeds.
    """
    rows = read_csv_gz(src / "nvd" / "nvd-cves-published.csv.gz")
    per_q: Counter = Counter()
    latest = ""
    for row in rows:
        pub = row["published"][:10]
        latest = max(latest, pub)
        if pub[:4].isdigit() and int(pub[:4]) >= 2016:
            per_q[quarter_of(pub)] += 1
    now = date.fromisoformat(latest)
    quarters = all_quarters(2016, now)
    return counts_series(
        title="NVD-published CVEs: cumulative",
        ylabel="CVEs published to date",
        period_labels=quarters,
        counts=[per_q[q] for q in quarters],
        now=now,
        source_label="NVD API, counted by publication quarter",
        source_url="https://nvd.nist.gov/developers/vulnerabilities",
    )


def kev(src: Path) -> dict:
    """problems/cyber-kev-exploited: catalogue additions by dateAdded quarter,
    every quarter from 2016 through the current one, leading zeros trimmed."""
    feed = json.loads((src / "kev" / "known_exploited_vulnerabilities.json").read_bytes())
    per_q: Counter = Counter()
    for item in feed.get("vulnerabilities", []):
        added = item.get("dateAdded", "")
        if added[:4].isdigit():
            per_q[quarter_of(added)] += 1
    now = date.fromisoformat(feed["dateReleased"][:10])
    quarters = all_quarters(2016, now)
    first = next(i for i, q in enumerate(quarters) if per_q[q])
    quarters = quarters[first:]
    return counts_series(
        title="Known Exploited Vulnerabilities: cumulative additions",
        ylabel="CVEs added to date",
        period_labels=quarters,
        counts=[per_q[q] for q in quarters],
        now=now,
        source_label="CISA KEV feed, counted by catalogue-addition quarter",
        source_url="https://www.cisa.gov/known-exploited-vulnerabilities-catalog",
    )


def oss_fuzz(src: Path) -> dict:
    """problems/cyber-oss-fuzz: records with id-year >= 2020 bucketed by
    published quarter (only quarters that occur)."""
    per_q: Counter = Counter()
    latest = ""
    with zipfile.ZipFile(src / "oss-fuzz" / "all.zip") as archive:
        for name in sorted(archive.namelist()):
            match = re.match(r"OSV-(\d{4})-", name)
            if not match:
                continue
            record = json.loads(archive.read(name))
            try:
                published = date.fromisoformat((record.get("published") or "")[:10])
            except ValueError:
                published = None
            if published is None:
                continue
            latest = max(latest, published.isoformat())
            if int(match.group(1)) >= 2020:
                per_q[f"{published.year}-Q{(published.month + 2) // 3}"] += 1
    quarters = sorted(per_q)
    return counts_series(
        title="OSS-Fuzz vulnerability records: cumulative",
        ylabel="Records published to date",
        period_labels=quarters,
        counts=[per_q[q] for q in quarters],
        now=date.fromisoformat(latest),
        source_label="OSV OSS-Fuzz archive, bucketed by publication quarter",
        source_url="https://osv.dev/list?q=ecosystem%3AOSS-Fuzz",
    )


def openssl(src: Path) -> dict:
    """problems/cyber-openssl: one CVE per secjson record, dated by
    containers.cna.datePublic, counted per quarter that occurs."""
    per_q: Counter = Counter()
    latest = ""
    with tarfile.open(src / "openssl" / "release-metadata-secjson.tar.gz", "r:gz") as tar:
        for member in tar.getmembers():
            name = Path(member.name)
            if name.parent.name != "secjson" or not name.name.startswith("CVE-"):
                continue
            record = json.loads(tar.extractfile(member).read())
            cve = record["cveMetadata"]["cveId"]
            if name.name != f"{cve}.json":
                raise ValueError(f"{name.name} contains {cve}")
            published = record["containers"]["cna"].get("datePublic", "")[:10]
            if not published:
                raise ValueError(f"{cve} has no datePublic")
            latest = max(latest, published)
            per_q[quarter_of(published)] += 1
    quarters = sorted(per_q)
    return counts_series(
        title="OpenSSL vulnerabilities: cumulative disclosures",
        ylabel="Disclosures to date",
        period_labels=quarters,
        counts=[per_q[q] for q in quarters],
        now=date.fromisoformat(latest),
        source_label="OpenSSL release-metadata",
        source_url="https://github.com/openssl/release-metadata/tree/main/secjson",
    )


def firefox(src: Path) -> dict:
    """problems/cyber-firefox: distinct (announced-year, CVE) pairs, dated by
    the earliest parseable announcement, counted per quarter that occurs;
    undated pairs are dropped from the quarterly line, as in the reference."""
    rows = read_csv_gz(src / "mozilla" / "announce-cve-mentions.csv")
    first_date: dict[tuple[int, str], str] = {}
    for row in rows:
        key = (int(row["year"]), row["cve"])
        current = first_date.setdefault(key, row["announced"])
        if row["announced"]:
            first_date[key] = min(current, row["announced"]) if current else row["announced"]
    per_q: Counter = Counter(quarter_of(d) for d in first_date.values() if d)
    latest = max(d for d in first_date.values() if d)
    quarters = sorted(per_q)
    return counts_series(
        title="Firefox vulnerabilities: cumulative distinct CVEs",
        ylabel="Distinct CVEs to date",
        period_labels=quarters,
        counts=[per_q[q] for q in quarters],
        now=date.fromisoformat(latest),
        source_label="Mozilla foundation-security-advisories, counted in the vendored CSV",
        source_url="https://github.com/mozilla/foundation-security-advisories",
    )


def microsoft(src: Path) -> dict:
    """problems/cyber-microsoft: Microsoft-issued CVEs (CNA note says
    Microsoft, or no CNA note), excluding 'Chromium:' titles, dated by the
    earliest revision across all monthly 'Security Updates' documents,
    counted per month that occurs."""
    index = json.loads((src / "msrc" / "updates.json").read_bytes())
    docs = {u["ID"] for u in index["value"]
            if "Security Updates" in (u.get("DocumentTitle") or "")}
    initial: dict[str, str] = {}
    for row in read_csv_gz(src / "msrc" / "msrc-vulnerability-entries.csv.gz"):
        if row["doc_id"] not in docs or not row["cve"].startswith("CVE-"):
            continue
        if row["cna_missing"] == "0" and row["cna"] != "Microsoft":
            continue
        if row["chromium_title"] == "1" or not row["first_revision"]:
            continue
        cve, first = row["cve"], row["first_revision"]
        initial[cve] = min(initial.get(cve, first), first)
    per_m: Counter = Counter(d[:7] for d in initial.values())
    months = sorted(per_m)
    return counts_series(
        title="Microsoft security-update CVEs: cumulative",
        ylabel="CVEs to date",
        period_labels=months,
        counts=[per_m[m] for m in months],
        now=date.fromisoformat(max(initial.values())),
        source_label="MSRC Security Update Guide, counted in the vendored CSV",
        source_url="https://api.msrc.microsoft.com/cvrf/v3.0/updates",
    )


BUILDERS = {
    "cyber-nvd-disclosed": nvd,
    "cyber-kev-exploited": kev,
    "cyber-oss-fuzz": oss_fuzz,
    "cyber-openssl": openssl,
    "cyber-firefox": firefox,
    "cyber-microsoft": microsoft,
}


def derive(src: Path) -> dict[str, object]:
    src = Path(src)
    return {slug: BUILDERS[slug](src) for slug in SLUGS}


# ------------------------------------------------------------- comparison
def compare(slug: str, new: dict, old: dict) -> str:
    a = dict(zip(old["series"][0]["x"], old["series"][0]["y"]))
    b = dict(zip(new["series"][0]["x"], new["series"][0]["y"]))
    common = sorted(set(a) & set(b))
    abs_d = max((abs(b[x] - a[x]) for x in common), default=0.0)
    rel_d = max((abs(b[x] - a[x]) / abs(a[x]) for x in common if a[x]), default=0.0)
    worst = max(common, key=lambda x: abs(b[x] - a[x]), default=None)
    removed = sorted(set(a) - set(b))
    added = sorted(set(b) - set(a))
    meta = [k for k in old if k not in ("series", "now") and old.get(k) != new.get(k)]
    lines = [
        f"{slug}: vendored {len(a)} pts (now {old['now']}, last y {old['series'][0]['y'][-1]:g})"
        f" | derived {len(b)} pts (now {new['now']}, last y {new['series'][0]['y'][-1]:g})",
        f"  common x: {len(common)}; max |dy| {abs_d:g} (at x={worst}); max rel {rel_d:.4%}",
        f"  x only in vendored: {removed}",
        f"  x only in derived:  {added}",
    ]
    if meta:
        lines.append(f"  metadata keys differing: {meta}")
    return "\n".join(lines)


def main() -> None:
    out = derive(DEFAULT_SRC)
    for slug in SLUGS:
        old = json.loads((DATASET / "sources" / f"{slug}.json").read_text())
        print(compare(slug, out[slug], old))


if __name__ == "__main__":
    main()
