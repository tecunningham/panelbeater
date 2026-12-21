"""Rebuild the historical series offline from volume records, the DCMS ODS tables, and the AADR ledger."""
import argparse
import csv
import gzip
import re
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE / "sources"

ODS_NS = {
    "table": "urn:oasis:names:tc:opendocument:xmlns:table:1.0",
    "text": "urn:oasis:names:tc:opendocument:xmlns:text:1.0",
    "office": "urn:oasis:names:tc:opendocument:xmlns:office:1.0",
}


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


def read_ods_table(ods_path: Path, sheet_name: str) -> list[list[str]]:
    with zipfile.ZipFile(ods_path) as zf:
        root = ET.fromstring(zf.read("content.xml"))
    for tbl in root.findall(".//table:table", ODS_NS):
        if tbl.attrib.get(f"{{{ODS_NS['table']}}}name") != sheet_name:
            continue
        rows = []
        for row in tbl.findall("table:table-row", ODS_NS):
            vals = []
            for cell in row.findall("table:table-cell", ODS_NS):
                rep = int(cell.attrib.get(f"{{{ODS_NS['table']}}}number-columns-repeated", "1"))
                val = cell.attrib.get(f"{{{ODS_NS['office']}}}value")
                if val is None:
                    val = " ".join("".join(p.itertext()) for p in cell.findall("text:p", ODS_NS)).strip()
                if rep > 30:
                    break
                vals.extend([val] * rep)
            if any(v for v in vals):
                rows.append(vals)
        return rows
    raise ValueError(f"Sheet {sheet_name!r} not found in {ods_path}")


def treasure():
    ods = SRC / "treasure/dcms_2024_2025.ods"
    t1a = read_ods_table(ods, "Table_1a")
    t4 = read_ods_table(ods, "Table_4")

    by_label = {r[0].strip(): r for r in t1a if r}
    headers = by_label["Country"]
    overall = by_label["Overall total"]
    england = by_label["Total England"]
    wales = by_label["Total Wales"]
    n_ireland = by_label["Total Northern Ireland"]

    md_2024 = None
    t4_total = None
    for r in t4:
        if r[0].strip() == "Metal detecting":
            md_2024 = int(float(r[1]))
        elif r[0].strip() == "Total":
            t4_total = int(float(r[1]))
    if md_2024 is None or t4_total is None:
        raise ValueError("Missing Metal detecting or Total row in Table_4")

    for i, header in enumerate(headers[1:], 1):
        h = str(header).strip()
        if not h or not re.match(r"^\d{4}", h):
            continue
        year = int(h[:4])
        nations = [int(float(row[i])) for row in (england, wales, n_ireland)]
        total = int(float(overall[i]))
        if sum(nations) != total:
            raise ValueError(f"Check country totals for {year}: {nations} != {total}")
        detected = ""
        if year == 2024:
            if t4_total != total:
                raise ValueError(f"Table_4 total {t4_total} != Table_1a 2024 total {total}")
            detected = md_2024
        status = "provisional" if "prov." in h.lower() else "reported"
        yield year, total, *nations, detected, status


def ancient_dna():
    seen = set()
    counts = Counter()
    with gzip.open(SRC / "ancient-dna/ledger.csv.gz", "rt", encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh):
            iid = r["individual_id"].strip()
            if not iid or iid in seen:
                raise ValueError(f"Missing or duplicate AADR individual_id {iid!r}")
            seen.add(iid)
            counts[int(r["pub_year"])] += 1
    first_year, last_year = min(counts), max(counts)
    if first_year != 2010 or last_year != 2026:
        raise ValueError(f"Unexpected AADR span: {first_year}-{last_year}")
    values = []
    cum = 0
    for year in range(first_year, last_year + 1):
        n = counts.get(year, 0)
        cum += n
        values.append(n)
        mean = round(sum(values[-5:]) / 5, 1) if len(values) >= 5 and year < last_year else ""
        status = "provisional" if year == last_year else "published"
        yield year, n, cum, mean, status


def build(out):
    out.mkdir(parents=True, exist_ok=True)
    volumes = sorted(volume(p) for p in (SRC / "oxyrhynchus").glob("*.xml"))
    tables = [
        ("volumes", "volume,year,first,last,new_text_entries,new_text_section,source", volumes[1:]),
        ("papyri", "year,entries,mean_5y,status,volumes", editions(volumes)),
        ("treasure", "year,cases,england,wales,northern_ireland,metal_detecting,status", treasure()),
        ("ancient_dna", "year,individuals,cumulative,mean_5y,status", ancient_dna()),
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
