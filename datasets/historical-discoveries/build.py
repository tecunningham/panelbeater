"""Rebuild the historical series offline from volume records and the DCMS workbook."""
import argparse
import csv
from pathlib import Path
import re
import xml.etree.ElementTree as ET

import openpyxl

HERE = Path(__file__).resolve().parent
SRC = HERE / "sources"


def volume(path):
    root = ET.parse(path)
    short = root.findtext(".//{*}title[@type='short-Checklist']")
    number = int(re.fullmatch(r"P\.Oxy\. (\d+)", short).group(1))
    year = int(root.findtext("{*}date"))
    # Vols 79 and 82 give the range in the notes, not in the main title.
    title = root.findtext("{*}title")
    notes = " ".join(n.text or "" for n in root.findall("{*}note"))
    # In vol. 81 the contents are present only in the original BP summary.
    notes = root.findtext("{*}seg[@subtype='resume']") or notes
    span = re.search(r"([45]\d{3})-([45]\d{3})", title + " " + notes)
    first, last = map(int, span.groups())
    sections = []
    new_count = 0
    for label, lo, hi in re.findall(
        r"New (Literary(?: & Subliterary)?|Medical|Classical) Texts \((\d+)(?:-(\d+))?\)", notes
    ):
        start, end = int(lo), int(hi or lo)
        if not first <= start <= end <= last:
            raise ValueError(f"Section outside range in {path}")
        new_count += end - start + 1
        sections.append(f"New {label} Texts")
    return number, year, first, last, new_count or "", " / ".join(sections), path.name


def editions(volumes):
    # Volume 66 anchors the start of 2000, including the zero before 67 appeared.
    if volumes[0][:4] != (66, 1999, 4494, 4544) or volumes[-1][0] != 89:
        raise ValueError("Unexpected endpoints of the archived run")
    batches = {}
    for previous, current in zip(volumes, volumes[1:]):
        n, year, first, last, *_ = current
        if n != previous[0] + 1 or first != previous[3] + 1 or first > last or year < previous[1]:
            raise ValueError(f"Discontinuous numbering or dates at volume {n}")
        batches.setdefault(year, []).append(current)
    values = []
    last_year = volumes[-1][1]
    for year in range(2000, last_year + 1):
        batch = batches.get(year, [])
        values.append(sum(v[3] - v[2] + 1 for v in batch))
        mean = sum(values[-5:]) / 5 if len(values) >= 5 and year < last_year else ""
        detail = " · ".join(f"Vol. {n} ({lo}–{hi})" for n, _, lo, hi, *_ in batch)
        yield year, values[-1], mean, "provisional" if year == last_year else "published", detail or "No volume issued"


def treasure():
    book = openpyxl.load_workbook(SRC / "treasure/dcms.xlsx", data_only=True, read_only=True)
    table = list(book["Table A"].values)
    methods = list(book["Table C"].values)
    book.close()
    for i, header in enumerate(table[5][1:6], 1):
        year = int(str(header)[:4])
        nations = [table[row - 1][i] for row in (60, 85, 94)]
        total = table[96][i]
        if year != 2011 + i or sum(nations) != total:
            raise ValueError(f"Check country totals for {year}")
        detected = ""
        if year == 2015:
            if methods[5][0] != "Metal detecting" or methods[10][1] != total:
                raise ValueError("Check method breakdown in Table C")
            detected = methods[5][1]
        yield year, total, *nations, detected, "provisional" if "prov." in str(header) else "reported"


def build(out):
    out.mkdir(parents=True, exist_ok=True)
    volumes = sorted(volume(p) for p in (SRC / "oxyrhynchus").glob("*.xml"))
    tables = [
        ("volumes", "volume,year,first,last,new_text_entries,new_text_section,source", volumes[1:]),
        ("papyri", "year,entries,mean_5y,status,volumes", editions(volumes)),
        ("treasure", "year,cases,england,wales,northern_ireland,metal_detecting,status", treasure()),
    ]
    for name, fields, rows in tables:
        with (out / f"{name}.csv").open("w", encoding="utf-8", newline="") as fh:
            writer = csv.writer(fh, lineterminator="\n")
            writer.writerow(fields.split(","))
            writer.writerows(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", type=Path, default=HERE)
    build(parser.parse_args().out_dir)
