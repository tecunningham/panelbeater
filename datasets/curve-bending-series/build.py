#!/usr/bin/env python3
"""Deterministic offline builder for datasets/curve-bending-series/.

Counts each of the 26 ledgers under sources/<slug>/ into a cumulative series
(sources/<slug>/series.py, shapes in lib/cumulative.py) and writes:
  - series_meta.csv (26 series metadata rows: slug, category, title, subtitle, better, kind, ylabel, source_label, source_url, n_points, latest_year, latest_value)
  - points.csv (long-format monotonic time-series rows: slug, category, subseries, year_dec, value)
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE / "sources"

SERIES_CATALOG = [
    # Cyber
    ("cyber", "cyber-nvd-disclosed", "NVD disclosed CVEs"),
    ("cyber", "cyber-kev-exploited", "CISA KEV exploited CVEs"),
    ("cyber", "cyber-oss-fuzz", "OSS-Fuzz vulnerabilities"),
    ("cyber", "cyber-openssl", "OpenSSL vulnerabilities"),
    ("cyber", "cyber-firefox", "Firefox security advisories"),
    ("cyber", "cyber-microsoft", "Microsoft MSRC CVEs"),
    # Math problems
    ("math-problems", "math-frontiermath-open", "FrontierMath Open Problems"),
    ("math-problems", "math-millennium", "Millennium Prize Problems"),
    ("math-problems", "math-hilbert", "Hilbert's 23 Problems"),
    ("math-problems", "math-smale", "Smale's 18 Problems"),
    ("math-problems", "math-landau", "Landau's Problems"),
    # Math bounds
    ("math-bounds", "math-sphere-packing", "Sphere packing bounds"),
    ("math-bounds", "math-sums-autoconvolution", "Autoconvolution & Sidon bounds"),
    ("math-bounds", "matrix-omega", "Matrix multiplication exponent ω"),
    ("math-bounds", "math-alphaevolve-records", "AlphaEvolve math records"),
    ("math-bounds", "math-optimization-constants", "Optimization constant records"),
    # Optimization
    ("optimization", "algorithms-miplib", "MIPLIB solved instances"),
    ("optimization", "algorithms-gurobi", "Gurobi MILP solver speedup"),
    ("optimization", "algorithms-enwik9", "Hutter Prize (enwik9 compression)"),
    ("optimization", "algorithms-cifar10", "CIFAR-10 airbench speedrun"),
    ("optimization", "algorithms-stockfish", "Stockfish chess Elo"),
    ("optimization", "algorithms-cvrplib", "CVRPLIB best-known routing bounds"),
    # Other / Output denominators
    ("other", "output-arxiv", "arXiv cumulative submissions"),
    ("other", "output-crossref", "Crossref cumulative DOIs"),
    ("other", "output-github-pushes", "GitHub cumulative push events"),
    ("other", "integer-factorization", "Integer factorization bit-length"),
]


# The archived upstream JSON gives a publisher name (not a link) as source_url for these series.
# Point each at the original publisher's page so series pages can link straight to it.
SOURCE_URL_OVERRIDES = {
    "math-millennium": "https://www.claymath.org/millennium-problems/",
    "math-hilbert": "https://en.wikipedia.org/wiki/Hilbert%27s_problems",
    "math-smale": "https://en.wikipedia.org/wiki/Smale%27s_problems",
    "math-landau": "https://en.wikipedia.org/wiki/Landau%27s_problems",
    "math-sums-autoconvolution": "https://arxiv.org/abs/2511.02864",
}

def cumulative_series(slug: str) -> dict:
    """Run sources/<slug>/series.py and return the cumulative series it records.

    Each folder under sources/ holds one publisher's ledger (CSV), the fetch.py
    that rebuilds it from the publisher where one exists, and series.py, which
    counts the ledger into a step function with the shapes in lib/cumulative.py.
    """
    import runpy
    import sys

    if str(HERE) not in sys.path:
        sys.path.insert(0, str(HERE))
    from lib import cumulative as shapes

    shapes.RESULTS.clear()
    runpy.run_path(str(SRC / slug / "series.py"))["cumulative"]()
    if len(shapes.RESULTS) != 1:
        raise SystemExit(f"{slug}: expected one series, got {len(shapes.RESULTS)}")
    return shapes.RESULTS[0]


def fmt(v: float) -> str:
    return f"{float(v):.6g}"


def fmt_year_dec(v: float) -> str:
    s = f"{float(v):.6f}".rstrip("0").rstrip(".")
    return s or "0"


def year_dec_to_date_str(v: float) -> str:
    from datetime import datetime, timezone, timedelta

    yr = int(v)
    frac = float(v) - yr
    if abs(frac) < 1e-4:
        return f"{yr:04d}"
    start = datetime(yr, 1, 1, tzinfo=timezone.utc)
    end = datetime(yr + 1, 1, 1, tzinfo=timezone.utc)
    dt = start + timedelta(seconds=frac * (end - start).total_seconds())
    return dt.strftime("%Y-%m-%d")


def write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fieldnames, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def build(out_dir: Path) -> None:
    meta_rows: list[dict[str, str]] = []
    pt_rows: list[dict[str, str]] = []

    sup_path = SRC / "unconfirmed_supplements.json"
    sup_data = json.loads(sup_path.read_text(encoding="utf-8")).get("series", {}) if sup_path.is_file() else {}

    for cat, slug, fallback_title in SERIES_CATALOG:
        d = cumulative_series(slug)
        title = str(d.get("title") or fallback_title)
        subtitle = str(d.get("subtitle") or "")
        better = str(d.get("better") or "up")
        kind = str(d.get("kind") or "counts")
        ylabel = str(d.get("ylabel") or "")
        source_label = str(d.get("source_label") or "")
        source_url = SOURCE_URL_OVERRIDES.get(slug) or str(d.get("source_url") or "")

        total_pts = 0
        latest_x = None
        latest_y = None
        unconf_x = None
        unconf_y = None
        primary_pairs: list[tuple[float, float]] = []
        primary_sub_lbl = "primary"

        for idx, s in enumerate(d.get("series", [])):
            sub_lbl = str(s.get("label") or ("primary" if idx == 0 else f"series_{idx+1}"))
            if idx == 0:
                primary_sub_lbl = sub_lbl
            xs = s.get("x", [])
            ys = s.get("y", [])
            # Downsample very dense series (>400 pts like stockfish) deterministically while preserving endpoints & step jumps
            pairs = [(float(x), float(y)) for x, y in zip(xs, ys) if x is not None and y is not None]
            if len(pairs) > 400:
                kept = [pairs[0]]
                step = max(1, len(pairs) // 250)
                for i in range(1, len(pairs) - 1):
                    if i % step == 0 or abs(pairs[i][1] - kept[-1][1]) / max(1e-9, abs(kept[-1][1])) > 0.004:
                        kept.append(pairs[i])
                kept.append(pairs[-1])
                pairs = kept

            if idx == 0:
                primary_pairs = pairs

            for xv, yv in pairs:
                pt_rows.append(
                    {
                        "slug": slug,
                        "category": cat,
                        "subseries": sub_lbl,
                        "date": year_dec_to_date_str(xv),
                        "year_dec": fmt_year_dec(xv),
                        "value": fmt(yv),
                        "status": "confirmed",
                        "note": "",
                    }
                )
                total_pts += 1
                if idx == 0:
                    latest_x = xv
                    latest_y = yv

        # Collect serious unconfirmed ("tentative") points from upstream JSON and/or audited supplements
        sup_cfg = sup_data.get(slug, {})
        replace_tent = bool(sup_cfg.get("replace_upstream_tentative", False))
        unconf_entries: list[tuple[float, float, str, str]] = []

        if not replace_tent and d.get("tentative"):
            t0 = d["tentative"][0]
            txs = t0.get("x", [])
            tys = t0.get("y", [])
            tpairs = [(float(x), float(y)) for x, y in zip(txs, tys) if x is not None and y is not None]
            # Keep only tentative points extending beyond the confirmed primary series
            confirmed_set = {(round(x, 6), round(y, 6)) for x, y in primary_pairs}
            for xv, yv in tpairs:
                if (round(xv, 6), round(yv, 6)) not in confirmed_set:
                    unconf_entries.append((xv, yv, year_dec_to_date_str(xv), "Tentative / unconfirmed record (tentative entry in the ledger)"))

        for sp in sup_cfg.get("points", []):
            xv = float(sp["year_dec"])
            unconf_entries.append(
                (xv, float(sp["value"]), str(sp.get("date") or year_dec_to_date_str(xv)), str(sp.get("note") or ""))
            )

        unconf_entries.sort(key=lambda r: r[0])
        for xv, yv, dstr, note in unconf_entries:
            pt_rows.append(
                {
                    "slug": slug,
                    "category": cat,
                    "subseries": primary_sub_lbl,
                    "date": dstr,
                    "year_dec": fmt_year_dec(xv),
                    "value": fmt(yv),
                    "status": "unconfirmed",
                    "note": note,
                }
            )
            total_pts += 1
            unconf_x = xv
            unconf_y = yv

        meta_rows.append(
            {
                "slug": slug,
                "category": cat,
                "title": title,
                "subtitle": subtitle,
                "better": better,
                "kind": kind,
                "ylabel": ylabel,
                "source_label": source_label,
                "source_url": source_url,
                "n_points": str(total_pts),
                "latest_year": fmt_year_dec(latest_x) if latest_x is not None else "",
                "latest_value": fmt(latest_y) if latest_y is not None else "",
                "unconfirmed_year": fmt_year_dec(unconf_x) if unconf_x is not None else "",
                "unconfirmed_value": fmt(unconf_y) if unconf_y is not None else "",
            }
        )

    write_csv(
        out_dir / "series_meta.csv",
        [
            "slug",
            "category",
            "title",
            "subtitle",
            "better",
            "kind",
            "ylabel",
            "source_label",
            "source_url",
            "n_points",
            "latest_year",
            "latest_value",
            "unconfirmed_year",
            "unconfirmed_value",
        ],
        meta_rows,
    )
    write_csv(
        out_dir / "points.csv",
        ["slug", "category", "subseries", "date", "year_dec", "value", "status", "note"],
        pt_rows,
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", type=Path, default=HERE)
    args = parser.parse_args()
    build(args.out_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
