#!/usr/bin/env python3
"""Offline deterministic build for /datasets/scientific-discoveries/.

Reads only the per-series ledgers under sources/<slug>/ and writes
series_meta.csv and points.csv in the layout of curve-bending-series, so the
Curve-Bending "Scientific discoveries" tab can draw them with the same code.

Annual ledgers become a cumulative count dated at each year end. The current
year is a part year: it is dated at the ledger's cut-off (THROUGH) and tagged
status=provisional. Catalogues also keep adding discoveries to past years, so
the most recent years are lower bounds.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import io
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE / "sources"
START_YEAR = 2000      # shared first year of the plotted window
PART_YEAR = 2026       # the year still in progress at the cut-off


def year_dec(d: dt.date) -> float:
    start = dt.date(d.year, 1, 1)
    return round(d.year + (d - start).days / ((dt.date(d.year + 1, 1, 1) - start).days), 4)


def rows(path: Path) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def exoplanets() -> dict[int, int]:
    return {int(r["disc_year"]): int(r["planets"]) for r in rows(SRC / "sci-exoplanets/exoplanets-by-discovery-year.csv")}


def asteroids() -> tuple[dict[int, int], int]:
    per, before = {}, 0
    for r in rows(SRC / "sci-near-earth-asteroids/nea-by-first-observation-year.csv"):
        if r["first_obs_year"].startswith("before"):
            before = int(r["asteroids"])
        else:
            per[int(r["first_obs_year"])] = int(r["asteroids"])
    return per, before


def mammals() -> dict[int, int]:
    c = Counter(int(r["authoritySpeciesYear"]) for r in rows(SRC / "sci-mammals/mdd-species-years.csv"))
    return dict(c)


def amphibians() -> dict[int, int]:
    return {int(r["year_described"]): int(r["species"]) for r in rows(SRC / "sci-amphibians/amphibiaweb-new-species-by-year.csv")}


def reptiles() -> list[tuple[str, int]]:
    return [(r["release_month"], int(r["species"])) for r in rows(SRC / "sci-reptiles/reptile-database-species-numbers.csv")]


SERIES = [
    dict(
        slug="sci-exoplanets", title="Confirmed exoplanets: cumulative",
        subtitle="Planets outside the Solar System confirmed in the NASA Exoplanet Archive, by year of discovery",
        flag="Two batch validations of Kepler space-telescope candidates (2014, 2016) dominate the history, and the archive adds planets to past years as papers are ingested.",
        kind="counts", ylabel="Planets confirmed to date",
        source_label="NASA Exoplanet Archive, Planetary Systems Composite Parameters table (pscomppars), counted by disc_year",
        source_url="https://exoplanetarchive.ipac.caltech.edu/docs/counts_detail.html",
        through="2026-12-18", start=START_YEAR,
    ),
    dict(
        slug="sci-near-earth-asteroids", title="Near-Earth asteroids: cumulative",
        subtitle="Asteroids whose orbits bring them within 1.3 astronomical units of the Sun, in NASA JPL's Small-Body Database, by year of first observation",
        flag="Dated by first observation in the fitted orbit, which is not always the discovery date, and the count follows survey telescope capacity.",
        kind="counts", ylabel="Asteroids catalogued to date",
        source_label="NASA JPL Small-Body Database Query API, near-Earth asteroids counted by first_obs year",
        source_url="https://ssd-api.jpl.nasa.gov/doc/sbdb_query.html",
        through="2026-12-17", start=START_YEAR,
    ),
    dict(
        slug="sci-mammals", title="Mammal species: cumulative descriptions",
        subtitle="Species recognised by the American Society of Mammalogists' Mammal Diversity Database, by the year each was first described",
        flag="",
        kind="counts", ylabel="Species described to date",
        source_label="Mammal Diversity Database (American Society of Mammalogists), species counted by authoritySpeciesYear",
        source_url="https://www.mammaldiversity.org/",
        through="2026-07-28", start=START_YEAR,
    ),
    dict(
        slug="sci-amphibians", title="Amphibian species described since 2008: cumulative",
        subtitle="Newly described frogs, salamanders and caecilians listed by AmphibiaWeb (University of California, Berkeley), by year of description",
        flag="",
        kind="counts", ylabel="Species described to date",
        source_label="AmphibiaWeb, Newly Described Species By Year",
        source_url="https://amphibiaweb.org/amphibian/newspecies.html",
        through="2026-12-18", start=2008,
    ),
    dict(
        slug="sci-reptiles", title="Reptile species recognised",
        subtitle="Total species in The Reptile Database at each of its releases",
        flag="Counts recognised species, so splitting or merging known species moves it as well as new finds, and releases are irregular (no flow view).",
        kind="snapshots", ylabel="Species recognised",
        source_label="The Reptile Database, Species Numbers",
        source_url="https://www.reptile-database.com/db-info/SpeciesStat.html",
        through="2026-10-15", start=2008,
    ),
]


def annual_points(per_year: dict[int, int], start: int, through: str, base_before: int = 0) -> list[tuple]:
    """Cumulative count at each year end from `start`, with the part year at its cut-off."""
    cum = base_before + sum(n for y, n in per_year.items() if y < start)
    out = [(f"{start - 1}-12-31", year_dec(dt.date(start - 1, 12, 31)), cum, "confirmed", "baseline: everything before the plotted window")]
    for y in range(start, max(per_year) + 1):
        n = per_year.get(y, 0)
        cum += n
        if y >= PART_YEAR:
            d = dt.date.fromisoformat(through)
            out.append((through, year_dec(d), cum, "provisional", f"part year: {n} so far, data through {through}"))
        else:
            out.append((f"{y}-12-31", year_dec(dt.date(y, 12, 31)), cum, "confirmed", ""))
    return out


def build(out_dir: Path) -> None:
    neo, neo_before = asteroids()
    pts = {
        "sci-exoplanets": annual_points(exoplanets(), START_YEAR, "2026-12-18"),
        "sci-near-earth-asteroids": annual_points(neo, START_YEAR, "2026-12-17", neo_before),
        "sci-mammals": annual_points(mammals(), START_YEAR, "2026-07-28"),
        "sci-amphibians": annual_points(amphibians(), 2008, "2026-12-18"),
        "sci-reptiles": [
            (m, year_dec(dt.date(int(m[:4]), int(m[5:]), 15)), n, "confirmed", "")
            for m, n in reptiles()
        ],
    }

    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["slug", "category", "subseries", "date", "year_dec", "value", "status", "note"])
    for s in SERIES:
        for date, yd, val, status, note in pts[s["slug"]]:
            w.writerow([s["slug"], "discoveries", "primary", date, yd, val, status, note])
    (out_dir / "points.csv").write_text(buf.getvalue(), encoding="utf-8")

    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["slug", "category", "title", "subtitle", "flag", "better", "kind", "ylabel", "source_label",
                "source_url", "through", "n_points", "latest_year", "latest_value"])
    for s in SERIES:
        p = pts[s["slug"]]
        w.writerow([s["slug"], "discoveries", s["title"], s["subtitle"], s["flag"], "up", s["kind"], s["ylabel"],
                    s["source_label"], s["source_url"], s["through"], len(p), p[-1][1], p[-1][2]])
    (out_dir / "series_meta.csv").write_text(buf.getvalue(), encoding="utf-8")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", type=Path, default=HERE)
    build(ap.parse_args().out_dir)
