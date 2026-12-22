#!/usr/bin/env python3
"""Offline deterministic build for /datasets/scientific-discoveries/.

Reads only the per-series ledgers under sources/<slug>/ and writes
series_meta.csv and points.csv in the layout of curve-bending-series, so the
Curve-Bending "Scientific discoveries" tab can draw them with the same code.

Annual ledgers become a cumulative count dated at each year end. The current
year ends at each catalogue's cutoff and is tagged status=provisional.
Catalogues may revise earlier years.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import gzip
import io
import json
import re
from collections import Counter
from pathlib import Path

import rdata

HERE = Path(__file__).resolve().parent
SRC = HERE / "sources"
START_YEAR = 2000      # shared first year of the plotted window


def year_dec(d: dt.date) -> float:
    start = dt.date(d.year, 1, 1)
    return round(d.year + (d - start).days / ((dt.date(d.year + 1, 1, 1) - start).days), 4)


def rows(path: Path) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def annual_counts(records: list[dict], year: str, field: str, first: int, last: int) -> dict[int, int]:
    """Require continuous reporting in annual tables. Only event lists imply zero for gaps."""
    counts = {int(r[year]): int(r[field]) for r in records}
    if len(counts) != len(records) or set(counts) != set(range(first, last + 1)) or min(counts.values()) < 0:
        raise ValueError(f"Invalid, duplicate or missing {field} counts for {first}–{last}")
    return counts


def molecules() -> dict[int, int]:
    folder = SRC / "sci-molecules"
    records = json.loads((folder / "molecules.json").read_text(encoding="utf-8"))
    species = {r["label"]: r for r in records}
    detections = json.loads((folder / "detections.json").read_text(encoding="utf-8"))
    first = {}
    for d in detections:
        if d["type"] != "ISM/CSM" or d.get("status", "secure") != "secure":
            continue
        label = d["molecule"]
        if d["history"]["accepted"] is None or species[label]["isotopologue_of"] is not None:
            continue
        first[label] = min(d["year"], first.get(label, d["year"]))
    return dict(Counter(first.values()))


def mammals() -> dict[int, int]:
    records = rows(SRC / "sci-mammals/mdd-species-years.csv")
    if len({r["id"] for r in records}) != len(records):
        raise ValueError("Duplicate mammal species ID")
    return dict(Counter(int(r["authoritySpeciesYear"]) for r in records))


def fish_years(records) -> dict[int, int]:
    """Count one accepted binomial per authority year, checking for conflicting names."""
    names, counts = {}, Counter()
    for r in records:
        if r["status"] != "Validation":
            continue
        name, author = r["species"], r["author"]
        years = re.findall(r"\b[12]\d{3}\b", author)
        if len(years) != 1 or not name:
            raise ValueError(f"Ambiguous fish authority for {name}: {author}")
        if name in names and names[name] != author:
            raise ValueError(f"Conflicting fish authorities for {name}")
        if name not in names:
            names[name] = author
            counts[int(years[0])] += 1
    return dict(counts)


def fishes() -> dict[int, int]:
    # The two R tibbles only need ordinary data-frame columns.
    constructors = dict(rdata.conversion.DEFAULT_CLASS_MAP)
    constructors["tbl_df"] = constructors["data.frame"]
    archive = rdata.read_rds(SRC / "sci-fishes/ECoF_2026.11.rds", constructor_dict=constructors)
    all_species = archive["all_species"]
    accepted = all_species[all_species["status"] == "Validation"]
    if Counter(accepted["spid"]) != Counter(archive["taxonomy"]["spid"]):
        raise ValueError("Accepted fish IDs disagree with the archive taxonomy")
    return fish_years(accepted[["species", "author", "status"]].to_dict("records"))


def minerals() -> tuple[Counter, Counter]:
    records = rows(SRC / "sci-minerals/IMA_data.csv")
    if len({r["Database ID"] for r in records}) != len(records):
        raise ValueError("Duplicate mineral ID")
    counts, pending = Counter(), Counter()
    for r in records:
        # Restrict to straightforward approvals. A pending paper does not undo approval.
        status = r["IMA Status"]
        if status not in {"Approved", "Approved, Pending publication"}:
            continue
        year = int(r["Year First Published"])
        if year >= START_YEAR:
            counts[year] += 1
            if status == "Approved, Pending publication":
                pending[year] += 1
    return counts, pending


def ledger(slug, key):
    seen = set()
    with gzip.open(SRC / slug / "ledger.csv.gz", "rt", encoding="utf-8", newline="") as stream:
        for r in csv.DictReader(stream):
            if not r[key] or r[key] in seen:
                raise ValueError(f"Missing or duplicate {key} in {slug}")
            seen.add(r[key])
            yield r


def plant_year(date: str) -> int | None:
    # Kew sometimes reports a nominal year/range and a different actual publication year.
    s = (date or "").strip()
    if not s:
        return None
    m = re.search(r"\bpub(?:l)?\.?\s*(?:[A-Za-z.]+\s+)?\(?\s*(\d{4})\s*\)?\s*$", s)
    if m:
        return int(m.group(1))
    # Reject ambiguous bare year ranges (e.g. "(1988–1989)" or "(1806-1812)") without an actual publ. year.
    if re.search(r"\d{4}\s*[-–/]\s*\d{4}", s):
        return None
    yrs = re.findall(r"\b(1[789]\d{2}|20\d{2})\b", s)
    return int(yrs[0]) if len(yrs) == 1 else None


def plants():
    counts = Counter()
    for r in ledger("sci-plants", "accepted_id"):
        year = plant_year(r["original_date"])
        if r["original_id"] and year:
            counts[year] += 1
    return counts


def products(last):
    first = {}
    for r in ledger("sci-natural-products", "npaid"):
        group = r["structure_group"]
        year = int(r["year"])
        first[group] = min(first.get(group, year), year)
    return Counter(y for y in first.values() if y <= last)


def folds():
    counts = Counter()
    for r in ledger("sci-protein-folds", "topology"):
        if bool(r["release"]) != (int(r["unmatched"]) < int(r["pdb_count"])):
            raise ValueError(f"Inconsistent PDB coverage for {r['topology']}")
        if r["release"]:
            counts[dt.date.fromisoformat(r["release"]).year] += 1
    return counts


def enzyme_years(records, last: int) -> Counter:
    """Count each currently accepted EC number once in its original creation year."""
    created = {}
    for r in records:
        ec = r["ec_num"].strip()
        if not re.fullmatch(r"\d+\.\d+\.\d+\.\d+", ec):
            raise ValueError(f"Invalid EC number {ec!r}")
        if r["action"] != "created" or not r["created_year"]:
            continue
        yr = int(r["created_year"])
        if created.setdefault(ec, yr) != yr:
            raise ValueError(f"Conflicting creation years for {ec}")
    return Counter(y for y in created.values() if y <= last)


def nea_years() -> dict[int, int]:
    """Count near-Earth asteroids by first-observation year from verbatim JPL SBDB JSON."""
    payload = json.loads((SRC / "sci-near-earth-asteroids/jpl-neo-first-obs.json").read_text(encoding="utf-8"))
    if payload.get("fields") != ["first_obs"]:
        raise ValueError(f"Unexpected JPL SBDB fields: {payload.get('fields')}")
    counts = Counter()
    missing = 0
    for row in payload["data"]:
        fo = row[0] if row else None
        if not fo:
            missing += 1
            continue
        counts[int(fo[:4])] += 1
    if missing > 10:
        raise ValueError(f"Unexpected number of undated JPL NEAs: {missing}")
    return dict(counts)


MONTHS = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "july": 7, "aug": 8, "sep": 9, "sept": 9, "oct": 10, "nov": 11, "dec": 12,
}


def pulsars() -> dict[int, int]:
    counts = Counter()
    for r in ledger("sci-pulsars", "psr_id"):
        if not r["disc_year"]:
            raise ValueError(f"Undated pulsar {r['psr_id']}")
        counts[int(r["disc_year"])] += 1
    return dict(counts)


def spiders() -> dict[int, int]:
    html = (SRC / "sci-spiders/wsc-statistics.html").read_text(encoding="utf-8", errors="ignore")
    pairs = [(int(y), int(c)) for y, c in re.findall(r"\[new Date\((\d{4}),0,1\),\s*(\d+),", html)]
    if not pairs or len({y for y, _ in pairs}) != len(pairs):
        raise ValueError("Could not parse unique annual spider counts from wsc-statistics.html")
    return dict(pairs)


def dinosaurs(last: int) -> dict[int, int]:
    records = rows(SRC / "sci-dinosaurs/pbdb-dinosauria.csv")
    if len({r["orig_no"] for r in records}) != len(records):
        raise ValueError("Duplicate PBDB orig_no")
    seen_accepted = set()
    counts = Counter()
    undated = 0
    for r in records:
        if r.get("is_extant") == "extant":
            raise ValueError(f"Unexpected extant taxon in PBDB dinosaur extract: {r['taxon_name']}")
        if r.get("difference"):
            # Exclude subjective/objective synonyms and replaced names.
            continue
        acc = r["accepted_no"]
        if acc != r["orig_no"] or acc in seen_accepted:
            raise ValueError(f"Duplicate or mismatched PBDB accepted_no {acc}")
        seen_accepted.add(acc)
        m = re.search(r"\b(1[789]\d{2}|20[012]\d)\b", r.get("taxon_attr", ""))
        if not m:
            undated += 1
            continue
        yr = int(m.group(1))
        if yr <= last:
            counts[yr] += 1
    if undated > 10:
        raise ValueError(f"Too many undated PBDB dinosaur species: {undated}")
    return dict(counts)


def pdb_structures() -> dict[int, int]:
    payload = json.loads((SRC / "sci-pdb-structures/rcsb-pdb-growth.json").read_text(encoding="utf-8"))
    buckets = payload["facets"][0]["buckets"]
    counts = {int(b["label"]): int(b["population"]) for b in buckets}
    if sum(counts.values()) != int(payload["total_count"]):
        raise ValueError("RCSB PDB histogram sum disagrees with total_count")
    return counts


def pdb_ligands() -> dict[int, int]:
    payload = json.loads((SRC / "sci-pdb-ligands/rcsb-ccd-growth.json").read_text(encoding="utf-8"))
    buckets = payload["facets"][0]["buckets"]
    counts = {int(b["label"]): int(b["population"]) for b in buckets}
    diff = int(payload["total_count"]) - sum(counts.values())
    if not (0 <= diff <= 50):
        raise ValueError(f"Unexpected RCSB CCD histogram vs total_count diff: {diff}")
    return counts


def ecod_folds() -> dict[int, int]:
    counts = Counter()
    for r in ledger("sci-ecod-folds", "x_id"):
        if bool(r["accession_date"]) != (int(r["unmatched"]) < int(r["pdb_count"])):
            raise ValueError(f"Inconsistent wwPDB coverage for ECOD X-group {r['x_id']}")
        if r["accession_date"]:
            counts[dt.date.fromisoformat(r["accession_date"]).year] += 1
    return dict(counts)


def fda_drugs() -> dict[int, int]:
    counts = Counter()
    for r in ledger("sci-fda-drugs", "application_number"):
        counts[dt.date.fromisoformat(r["approval_date"]).year] += 1
    return dict(counts)


def reptiles() -> list[tuple[str, int]]:
    html = (SRC / "sci-reptiles/SpeciesStat.html").read_text(encoding="utf-8", errors="ignore")
    headers, totals = None, None
    for m in re.finditer(r"<tr[^>]*>(.*?)</tr>", html, re.S | re.I):
        cells = [
            re.sub(r"\s+", " ", re.sub(r"<[^>]+>|&nbsp;", " ", c)).strip()
            for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", m.group(1), re.S | re.I)
        ]
        if not cells:
            continue
        if len(cells) > 5 and re.fullmatch(r"[A-Za-z]+\s+\d{4}", cells[1]):
            headers = cells[1:]
        elif cells[0].lower().startswith("reptile species total"):
            totals = [int(c.replace(",", "")) for c in cells[1:]]
    if not headers or not totals or len(headers) != len(totals):
        raise ValueError("Could not parse Reptile Database SpeciesStat.html table")
    out = []
    for h, n in zip(headers, totals):
        mon, yr = h.split()
        out.append((f"{int(yr):04d}-{MONTHS[mon.lower()]:02d}", n))
    return out


SERIES = [
    dict(
        slug="sci-exoplanets", title="Confirmed exoplanets: cumulative",
        subtitle="Planets outside the Solar System confirmed in the NASA Exoplanet Archive, by year of discovery",
        flag="Kepler validated large batches of candidates in 2014 and 2016.",
        kind="counts", ylabel="Planets confirmed to date",
        source_label="NASA Exoplanet Archive, Planetary Systems Composite Parameters table (pscomppars), counted by disc_year",
        source_url="https://exoplanetarchive.ipac.caltech.edu/docs/counts_detail.html",
        through="2026-12-21", start=START_YEAR,
    ),
    dict(
        slug="sci-near-earth-asteroids", title="Near-Earth asteroids: cumulative",
        subtitle="Asteroids whose orbits bring them within 1.3 astronomical units of the Sun, in NASA JPL's Small-Body Database, by year of first observation",
        flag="Orbit fits can include images taken before discovery. Two undated objects are excluded from the dated total.",
        kind="counts", ylabel="Asteroids observed to date",
        source_label="NASA JPL Small-Body Database Query API, near-Earth asteroids counted by first_obs year",
        source_url="https://ssd-api.jpl.nasa.gov/doc/sbdb_query.html",
        through="2026-12-21", start=START_YEAR,
    ),
    dict(
        slug="sci-molecules", title="Molecules in space: cumulative",
        subtitle="Distinct molecules first detected in interstellar or circumstellar gas, excluding isotopic variants",
        flag="New telescope surveys can identify many molecules at once. The census is a pre-release snapshot.",
        kind="counts", ylabel="Molecules detected to date",
        source_label="Brett A. McGuire, astromol, secure ISM/CSM detections",
        source_url="https://github.com/bmcguir2/astromol/tree/9e6e0466cbb091b47b5dcff298945666447f885d/astromol/data",
        through="2026-10-07", start=START_YEAR,
    ),
    dict(
        slug="sci-minerals", title="New mineral species since 2000: cumulative",
        subtitle="IMA-approved minerals by the first year listed in RRUFF, excluding renamings and redefinitions",
        flag="Approval can precede a full paper. The archive date is an upper bound on coverage.",
        kind="counts", ylabel="Mineral species to date",
        source_label="International Mineralogical Association, RRUFF mineral list via DemoninCG",
        source_url="https://github.com/DemoninCG/minerals/blob/4ba08b2486320b59c8ccf19c30bb4369ef2d9386/IMA_data.csv",
        through="2026-08-07", start=START_YEAR,
    ),
    dict(
        slug="sci-pulsars", title="Radio pulsars discovered: cumulative",
        subtitle="Distinct pulsars in the ATNF Pulsar Catalogue (CSIRO, v2.9.0), by year of discovery publication",
        flag="New radio surveys (FAST, MeerKAT, CHIME) drive batch surges; 2026 reflects publications indexed through v2.9.0.",
        kind="counts", ylabel="Pulsars discovered to date",
        source_label="ATNF Pulsar Catalogue v2.9.0 (CSIRO), counted by discovery publication year",
        source_url="https://www.atnf.csiro.au/research/pulsar/psrcat/",
        through="2026-12-21", start=START_YEAR,
    ),
    dict(
        slug="sci-mammals", title="Mammal species described: cumulative",
        subtitle="Species in the Mammal Diversity Database by original name publication year",
        flag="A subspecies later elevated to species rank retains its original date.",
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
        slug="sci-fishes", title="Fish species described: cumulative",
        subtitle="Distinct species accepted in Eschmeyer’s Catalog of Fishes, by original description year",
        flag="Later synonym changes revise earlier counts. The November release omits part of 2026.",
        kind="counts", ylabel="Species described to date",
        source_label="Fricke, Eschmeyer & Van der Laan, Catalog of Fishes via Mattia Ghilardi’s ECoFarchive",
        source_url="https://github.com/mattiaghilardi/ECoFarchive/tree/625341f587a8b7dfd2e185a73fcd34fbe644b7c3",
        through="2026-11", start=START_YEAR,
    ),
    dict(
        slug="sci-spiders", title="Spider species described: cumulative",
        subtitle="Currently valid spider species in the World Spider Catalog (Natural History Museum Bern), by year of original description",
        flag="Annual statistics table covers completed calendar years through 2025 (v27 lists 54,409 valid species as of Dec 2026).",
        kind="counts", ylabel="Spider species to date",
        source_label="World Spider Catalog (Natural History Museum Bern), species described per year",
        source_url="https://wsc.nmbe.ch/statistics/",
        through="2025-12-31", start=START_YEAR,
    ),
    dict(
        slug="sci-dinosaurs", title="Fossil dinosaur species described: cumulative",
        subtitle="Valid extinct non-avian body-fossil dinosaur species in the Paleobiology Database (PBDB), by original description year",
        flag="Excludes Aves, extant taxa, ichnotaxa and ootaxa; 2 undated records and 1 early-online 2027 paper are omitted.",
        kind="counts", ylabel="Fossil species to date",
        source_label="Paleobiology Database (PBDB) REST API v1.2, valid non-avian Dinosauria body-fossil species",
        source_url="https://paleobiodb.org/",
        through="2026-12-21", start=START_YEAR,
    ),
    dict(
        slug="sci-fda-drugs", title="FDA novel drugs approved: cumulative",
        subtitle="Distinct FDA CDER Type 1 and Type 1/4 original approved NDAs and BLAs (New Molecular Entities & New Biologics) in Drugs@FDA",
        flag="Tracks CDER-regulated novel drug applications (excludes CBER vaccines/gene therapies and generics); closely matches CDER annual reports.",
        kind="counts", ylabel="Novel drugs approved to date",
        source_label="FDA Drugs@FDA via openFDA bulk archive, Type 1 & 1/4 ORIG approvals",
        source_url="https://open.fda.gov/apis/drug/drugsfda/download/",
        through="2026-12-21", start=START_YEAR,
    ),
    dict(
        slug="sci-pdb-ligands", title="Small-molecule PDB ligands: cumulative",
        subtitle="Unique small-molecule chemical components (drugs, inhibitors, cofactors, metabolites) released in the wwPDB Chemical Component Dictionary",
        flag="Counts each distinct CCD ligand once at initial release; reflects medicinal-chemistry crystallography and fragment screening.",
        kind="counts", ylabel="Unique ligands to date",
        source_label="RCSB Protein Data Bank, Chemical Component Dictionary release-year histogram",
        source_url="https://www.rcsb.org/",
        through="2026-12-22", start=START_YEAR,
    ),
    dict(
        slug="sci-plants", title="Vascular plant species described: cumulative",
        subtitle="Accepted non-hybrid species in Kew’s checklist, by publication year of the original name",
        flag="A later change of genus does not reset the date. The June snapshot has very few 2026 records.",
        kind="counts", ylabel="Plant species to date",
        source_label="Royal Botanic Gardens, Kew, World Checklist of Vascular Plants v16",
        source_url="https://doi.org/10.34885/nswv-8994",
        through="2026-06-04", start=START_YEAR,
    ),
    dict(
        slug="sci-natural-products", title="Microbial natural products: cumulative",
        subtitle="Distinct structures from bacteria or fungi by earliest original reference in the Natural Products Atlas",
        flag="A compound can already be known from another source. Coverage drops sharply after 2022.",
        kind="counts", ylabel="Distinct structures to date",
        source_label="Natural Products Atlas, September 2024 release",
        source_url="https://www.npatlas.org/download",
        through="2022-12-31", start=START_YEAR,
    ),
    dict(
        slug="sci-ecod-folds", title="Protein folds (ECOD X-groups): cumulative",
        subtitle="Distinct ECOD v296 homologous fold groups (X-groups) by earliest matched experimental wwPDB accession date",
        flag="Plateau after 2019 reflects both natural fold saturation and periodic manual curation of new X-groups in ECOD's weekly pipeline.",
        kind="counts", ylabel="ECOD X-groups to date",
        source_label="ECOD v296 (Dec 2026) and wwPDB entries.idx accession dates",
        source_url="http://prodata.swmed.edu/ecod/",
        through="2026-12-10", start=START_YEAR,
    ),
    dict(
        slug="sci-protein-folds", title="Protein folds (CATH): cumulative",
        subtitle="Distinct CATH topologies by earliest matched experimental Protein Data Bank release",
        flag="No first matches after 2014 in this classification. Curation delays and missing release dates limit interpretation.",
        kind="counts", ylabel="Protein topologies to date",
        source_label="CATH v4.4.0 and Protein Data Bank release dates",
        source_url="https://www.cathdb.info/",
        through="2022-12-31", start=START_YEAR,
    ),
    dict(
        slug="sci-pdb-structures", title="Experimental PDB structures: cumulative",
        subtitle="Experimentally determined macromolecular structures released in the RCSB Protein Data Bank, by year of initial release",
        flag="Tracks experimental structures (X-ray, cryo-EM, NMR), excluding computed structure models (AlphaFoldDB/ModelArchive).",
        kind="counts", ylabel="Experimental structures to date",
        source_label="RCSB Protein Data Bank, Search API v2 experimental entry release-year histogram",
        source_url="https://www.rcsb.org/stats/growth/growth-released-structures",
        through="2026-12-21", start=START_YEAR,
    ),
    dict(
        slug="sci-enzymes", title="Enzyme activities classified: cumulative",
        subtitle="Active IUBMB Enzyme Commission numbers counted once in their original creation year (excluding deleted and transferred aliases)",
        flag="Committee recognition lags experiments; transferred EC numbers keep their original creation year.",
        kind="counts", ylabel="Active EC numbers created to date",
        source_label="IUBMB Enzyme Nomenclature via ExplorEnz (daily XML dump)",
        source_url="https://www.enzyme-database.org/downloads.php",
        through="2026-12-21", start=START_YEAR,
    ),
    dict(
        slug="sci-reptiles", title="Reptile species recognised",
        subtitle="Total species in The Reptile Database at each of its releases",
        flag="Counts recognised species, so splitting or merging known species moves it as well as new finds, and releases are irregular (no flow view).",
        kind="snapshots", ylabel="Species recognised",
        source_label="The Reptile Database, Species Numbers",
        source_url="https://www.reptile-database.com/db-info/SpeciesStat.html",
        through="2026-10", start=2008,
    ),
]


def cutoff_date(through: str) -> dt.date:
    # Use a midpoint only for plotting releases that specify a month.
    return dt.date.fromisoformat(through + "-15" if len(through) == 7 else through)


def annual_points(per_year: dict[int, int], start: int, through: str, base_before: int = 0) -> list[tuple]:
    """Cumulative count at each year end from `start`, with the part year at its cut-off."""
    cutoff = cutoff_date(through)
    if max(per_year) > cutoff.year:
        raise ValueError(f"Events after cutoff {through}")
    cum = base_before + sum(n for y, n in per_year.items() if y < start)
    baseline = "baseline: everything before the plotted window" if cum else f"counts begin in {start}"
    out = [(f"{start - 1}-12-31", year_dec(dt.date(start - 1, 12, 31)), cum, "confirmed", baseline)]
    for y in range(start, cutoff.year + 1):
        n = per_year.get(y, 0)
        cum += n
        if y == cutoff.year and cutoff < dt.date(y, 12, 31):
            out.append((through, year_dec(cutoff), cum, "provisional", f"part year: {n} so far, data through {through}"))
        else:
            out.append((f"{y}-12-31", year_dec(dt.date(y, 12, 31)), cum, "confirmed", ""))
    return out


def build(out_dir: Path) -> None:
    planets = rows(SRC / "sci-exoplanets/exoplanets-by-discovery-year.csv")
    amphibians = rows(SRC / "sci-amphibians/amphibiaweb-new-species-by-year.csv")
    pts = {}
    for s in SERIES:
        slug = s["slug"]
        if slug == "sci-reptiles":
            pts[slug] = [
                (m, year_dec(dt.date(int(m[:4]), int(m[5:]), 15)), n, "confirmed", "")
                for m, n in reptiles()
            ]
            if pts[slug][-1][0] != s["through"]:
                raise ValueError("Reptile release date mismatch")
            continue

        last = cutoff_date(s["through"]).year
        if slug == "sci-exoplanets":
            # No 1993 discovery in the grouped archive response.
            counts = annual_counts(planets + [{"disc_year": "1993", "n": "0"}], "disc_year", "n", 1992, last)
        elif slug == "sci-near-earth-asteroids":
            counts = nea_years()
        elif slug == "sci-pulsars":
            counts = pulsars()
        elif slug == "sci-amphibians":
            counts = annual_counts(amphibians, "year_described", "species", s["start"], last)
        elif slug == "sci-spiders":
            counts = spiders()
        elif slug == "sci-dinosaurs":
            counts = dinosaurs(last)
        elif slug == "sci-fda-drugs":
            counts = fda_drugs()
        elif slug == "sci-pdb-ligands":
            counts = pdb_ligands()
        elif slug == "sci-plants":
            counts = plants()
        elif slug == "sci-natural-products":
            counts = products(last)
        elif slug == "sci-ecod-folds":
            counts = ecod_folds()
        elif slug == "sci-protein-folds":
            counts = folds()
        elif slug == "sci-pdb-structures":
            counts = pdb_structures()
        elif slug == "sci-enzymes":
            counts = enzyme_years(ledger("sci-enzymes", "ec_num"), last)
        elif slug == "sci-fishes":
            counts = fishes()
        elif slug == "sci-minerals":
            counts, pending = minerals()
        elif slug == "sci-mammals":
            counts = mammals()
        elif slug == "sci-molecules":
            counts = molecules()
        else:
            raise ValueError(slug)
        points = annual_points(counts, s["start"], s["through"])
        if slug == "sci-minerals":
            for i, (date, yd, val, status, note) in enumerate(points[1:], 1):
                year = int(date[:4])
                detail = f"{pending[year]} of {counts[year]} additions in {year} pending full publication"
                merged = f"{note}; {detail}" if note else detail
                points[i] = (date, yd, val, status, merged)
        pts[slug] = points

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
