"""Optional online verification of the reduced discovery ledgers. See SOURCES.md."""
import argparse
import csv
import gzip
import hashlib
import io
import re
import tarfile
import tempfile
import urllib.request
import xml.etree.ElementTree as ET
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
}


def fetch(key):
    url, expected = INPUTS[key]
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (panelbeater-audit)"})
    with urllib.request.urlopen(req, timeout=120) as response:
        raw = response.read()
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError(f"Unexpected content for {url}")
    return raw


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
