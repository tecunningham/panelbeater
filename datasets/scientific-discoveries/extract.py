"""Optional online verification of the reduced discovery ledgers. See SOURCES.md."""
import argparse
import csv
import gzip
import hashlib
import io
import json
import re
import tarfile
import tempfile
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from collections import defaultdict
from pathlib import Path

SRC = Path(__file__).resolve().parent / "sources"
RAW = "https://raw.githubusercontent.com/"
INPUTS = {
    "plants": (
        RAW + "matildabrown/rWCVPdata/c0c0be70f7b27afcf59a253d0a374e102bee293d/data/wcvp_names.rda",
        "162f17d95d59fb1f36dbb8b2b123c65f6286db6f41a75cbc9126c69227180aad"),
    "natural-products": (
        RAW + "xhhhher/MNP-Taxonomy-Classifier/6febd51e42056ea4f8b71c653244d7b4fe248d37/data/raw/NPAtlas_download_2024_09.tsv",
        "4fa5ce93cf5e271d65649f7f5c40e031b1e3d59144cb50c12c5fc9ee041cc72b"),
    "protein-folds": (
        RAW + "Felixburton7/mdcath_sampling/2336a5837c682a1ec44a7029f5dbeab74a31f898/cath-domain-list.txt",
        "d55f4b4624eef233bc9d82f5ab004530017d8409b0e84ff108f10f8a700e9ef1"),
    "dates": (
        RAW + "wells-wood-research/chronowska-stam-wood-2024-protein-design-archive/7326a8d33ec08d862b982b76a34e761512f836cf/MMseqs2/all_pdb_release_dates.csv",
        "d08a3d1b026f57cb63bbb735c49a4888d7686890fd04f94b59d0ef3346258458"),
    "enzymes": (
        "https://www.enzyme-database.org/downloads/enzyme-data.xml.gz",
        "499f01b221a46b90a03144e5141e2cca8fa4a81bf215ebdb69923ecf05046af8"),
    "pulsars": (
        "https://www.atnf.csiro.au/research/pulsar/psrcat/downloads/psrcat_pkg.tar.gz",
        "55daa29f71f344c8de4064969b5812d6cb3a9b851efae0bef004ac9d5f6740c0"),
    "ecod": (
        "http://prodata.swmed.edu/ecod/distributions/ecod.latest.domains.txt",
        "3ff5cee30f1206be9f3ae6ff0ad73579dd52118f136fe09bf0708e5ff689149e"),
    "wwpdb-entries": (
        "https://files.wwpdb.org/pub/pdb/derived_data/index/entries.idx",
        "ea0d13d5798eb1fc4eba688d5cecd8adcf5d6add2fdef90093265de9d11920db"),
    "fda-drugs": (
        "https://download.open.fda.gov/drug/drugsfda/drug-drugsfda-0001-of-0001.json.zip",
        "72d07b1a204a26914cf3b3256b514ba3b2408716de6546c15f613a22ae9100f9"),
}


def fetch(key):
    url, expected = INPUTS[key]
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (panelbeater-audit)"})
    with urllib.request.urlopen(req, timeout=120) as response:
        raw = response.read()
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError(f"Unexpected content for {url}")
    return raw


def stream_lines(key):
    url, expected = INPUTS[key]
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (panelbeater-audit)"})
    h = hashlib.sha256()
    with urllib.request.urlopen(req, timeout=300) as response:
        for raw_line in response:
            h.update(raw_line)
            yield raw_line
    if h.hexdigest() != expected:
        raise ValueError(f"Unexpected content for {url}")


def original_id(name, links):
    seen = set()
    while name in links:
        if name in seen:
            return None
        seen.add(name)
        name = links[name]
    return name


def plants():
    import pyreadr  # Needed only for this optional refresh, not the dashboard build.
    with tempfile.TemporaryDirectory() as tmp:
        archive = Path(tmp) / "names.rda"
        archive.write_bytes(fetch("plants"))
        names = pyreadr.read_r(str(archive))["wcvp_names"].set_index("plant_name_id")
    if not names.index.is_unique:
        raise ValueError("Duplicate plant name ID")
    species = names[(names.taxon_status == "Accepted") & (names.taxon_rank == "Species")
                    & names.genus_hybrid.isna() & names.species_hybrid.isna()]
    links = names.basionym_plant_name_id.dropna().to_dict()
    dates = names.first_published.fillna("").to_dict()
    changed = set(names.index[names.parenthetical_author.notna()])
    yield "accepted_id", "original_id", "original_date", "accepted_date"
    for ident in sorted(species.index):
        root = original_id(ident, links)
        # A parenthetical author signals a name change. Don't silently use
        # the combination date if its link to the original name is absent.
        if root is None or root in changed:
            yield int(ident), "", "", dates[ident]
        else:
            yield int(ident), int(root), dates[root], dates[ident]


def products():
    rows = csv.DictReader(io.StringIO(fetch("natural-products").decode()), delimiter="\t")
    yield "npaid", "structure_group", "year"
    groups = {}
    for row in rows:
        key = row["compound_inchikey"]
        if not re.fullmatch(r"[A-Z]{14}-[A-Z]{10}-[A-Z]", key):
            raise ValueError("Missing or malformed structure key")
        # Retain only the first catalogue ID for each full key as a group ID.
        yield row["npaid"], groups.setdefault(key, row["npaid"]), row["original_reference_year"]


def folds():
    releases = {}
    for row in csv.DictReader(io.StringIO(fetch("dates").decode())):
        code, date = row["Entry ID"].lower(), row["Release Date"]
        if releases.setdefault(code, date) != date:
            raise ValueError(f"Conflicting PDB dates for {code}")
    topologies = defaultdict(set)
    for line in fetch("protein-folds").decode().splitlines():
        if line.startswith("#") or not line.strip():
            continue
        domain, cls, arch, topology, *_ = line.split()
        topologies[f"{cls}.{arch}.{topology}"].add(domain[:4].lower())
    yield "topology", "earliest_pdb", "release", "pdb_count", "unmatched"
    for topology, codes in sorted(topologies.items()):
        dated = [(releases[c], c) for c in codes if c in releases]
        date, code = min(dated, default=("", ""))
        yield topology, code, date, len(codes), len(codes) - len(dated)


def enzymes():
    root = ET.fromstring(gzip.decompress(fetch("enzymes")))
    db = root.find("database")
    rows = []
    for td in db.findall("table_data"):
        if td.attrib.get("name") == "hist":
            for r in td.findall("row"):
                d = {f.attrib["name"]: (f.text or "").strip() for f in r.findall("field")}
                ec, act, hist = d.get("ec_num", ""), d.get("action", ""), d.get("history", "")
                m = re.search(r"\bcreated\s+(\d{4})\b", hist)
                rows.append((ec, act, m.group(1) if m else "", hist))
    rows.sort(key=lambda x: tuple(int(p) for p in x[0].split(".")) if re.fullmatch(r"\d+\.\d+\.\d+\.\d+", x[0]) else (9999,))
    yield "ec_num", "action", "created_year", "history"
    yield from rows


def _atnf_ref_year(ref: str) -> int | None:
    digits = [i for i, ch in enumerate(ref) if ch.isdigit()]
    if digits and digits[-1] >= 1 and ref[digits[-1] - 1].isdigit():
        dd = int(ref[digits[-1] - 1 : digits[-1] + 1])
        return 1900 + dd if dd > 65 else 2000 + dd
    return None


def pulsars():
    with tarfile.open(fileobj=io.BytesIO(fetch("pulsars")), mode="r:gz") as tf:
        db_txt = tf.extractfile("psrcat_tar/psrcat.db").read().decode("utf-8", errors="replace")
    rows = []
    for b in db_txt.split("@---")[1:]:
        m_j = re.search(r"(?m)^PSRJ[ \t]+(\S+)(?:[ \t]+(\S+))?", b)
        m_b = re.search(r"(?m)^PSRB[ \t]+(\S+)(?:[ \t]+(\S+))?", b)
        if not m_j and not m_b:
            continue
        psrj = m_j.group(1) if m_j else ""
        psrb = m_b.group(1) if m_b else ""
        ref, y = "", None
        for m in (m_j, m_b):
            if m and m.group(2):
                yr = _atnf_ref_year(m.group(2))
                if yr:
                    ref, y = m.group(2), yr
                    break
        if not y:
            cands = []
            for line in b.splitlines():
                if not line or line.startswith("#"):
                    continue
                parts = line.split()
                if len(parts) >= 3:
                    yr = _atnf_ref_year(parts[-1])
                    if yr:
                        cands.append((yr, parts[-1]))
            if cands:
                y, ref = min(cands)
        rows.append((psrj or psrb, psrb, ref, str(y) if y else ""))
    rows.sort(key=lambda r: r[0])
    yield "psr_id", "psrb", "disc_ref", "disc_year"
    yield from rows


def ecod_folds():
    pdb_dates = {}
    for raw_line in stream_lines("wwpdb-entries"):
        parts = raw_line.decode("utf-8", errors="replace").split("\t")
        if len(parts) >= 3 and re.fullmatch(r"[0-9A-Za-z]{4}", parts[0].strip()):
            m = re.fullmatch(r"(\d{2})/(\d{2})/(\d{2})", parts[2].strip())
            if m:
                mm, dd, yy = map(int, m.groups())
                yr = 1900 + yy if yy >= 70 else 2000 + yy
                pdb_dates[parts[0].strip().lower()] = f"{yr:04d}-{mm:02d}-{dd:02d}"
    x_pdbs = defaultdict(set)
    x_names = {}
    for raw_line in stream_lines("ecod"):
        if raw_line.startswith(b"#") or raw_line.startswith(b"uid\t"):
            continue
        parts = raw_line.decode("utf-8", errors="replace").split("\t")
        if len(parts) < 12:
            continue
        fparts = parts[3].strip().split(".")
        if len(fparts) < 3:
            continue
        x_id = fparts[0]
        x_pdbs[x_id].add(parts[4].strip().lower())
        if x_id not in x_names and parts[9].strip():
            x_names[x_id] = parts[9].strip()
    yield "x_id", "x_name", "earliest_pdb", "accession_date", "pdb_count", "unmatched"
    for x_id, codes in sorted(x_pdbs.items(), key=lambda kv: int(kv[0]) if kv[0].isdigit() else 0):
        dated = [(pdb_dates[c], c) for c in codes if c in pdb_dates]
        date, code = min(dated, default=("", ""))
        yield x_id, x_names.get(x_id, ""), code, date, len(codes), len(codes) - len(dated)


def fda_drugs():
    with zipfile.ZipFile(io.BytesIO(fetch("fda-drugs"))) as zf:
        obj = json.loads(zf.read(zf.namelist()[0]))
    rows = []
    for app in obj["results"]:
        app_no = (app.get("application_number") or "").strip()
        if not app_no:
            continue
        subs = app.get("submissions") or []
        t1 = [
            s for s in subs
            if s.get("submission_type") == "ORIG"
            and s.get("submission_status") == "AP"
            and s.get("submission_class_code") in ("TYPE 1", "TYPE 1/4")
            and re.fullmatch(r"\d{8}", str(s.get("submission_status_date") or ""))
        ]
        if not t1:
            continue
        t1.sort(key=lambda s: s["submission_status_date"])
        first = t1[0]
        d = first["submission_status_date"]
        iso = f"{d[:4]}-{d[4:6]}-{d[6:8]}"
        app_type = re.match(r"^[A-Z]+", app_no).group(0)
        ings = sorted({
            (ai.get("name") or "").strip()
            for p in (app.get("products") or [])
            for ai in (p.get("active_ingredients") or [])
            if (ai.get("name") or "").strip()
        })
        sponsor = (app.get("sponsor_name") or "").strip()
        rows.append((app_no, app_type, first["submission_class_code"], iso, sponsor, "; ".join(ings)))
    rows.sort(key=lambda r: (r[3], r[0]))
    yield "application_number", "app_type", "class_code", "approval_date", "sponsor", "ingredients"
    yield from rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--only", nargs="*", help="Limit extraction/check to specific ledger keys")
    args = parser.parse_args()
    all_extracts = [
        ("natural-products", products),
        ("protein-folds", folds),
        ("plants", plants),
        ("enzymes", enzymes),
        ("pulsars", pulsars),
        ("ecod-folds", ecod_folds),
        ("fda-drugs", fda_drugs),
    ]
    selected = set(args.only) if args.only else None
    for key, extract in all_extracts:
        if selected and key not in selected:
            continue
        target = SRC / ("sci-" + key) / "ledger.csv.gz"
        buffer = io.StringIO()
        csv.writer(buffer, lineterminator="\n").writerows(extract())
        data = buffer.getvalue().encode()
        if args.check:
            if gzip.decompress(target.read_bytes()) != data:
                raise ValueError(f"Different extract for {key}")
        else:
            target.write_bytes(gzip.compress(data, mtime=0))
        print(key, len(data), "uncompressed bytes", flush=True)
