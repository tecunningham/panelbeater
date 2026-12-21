"""Optional online verification of the reduced AADR ancient-DNA ledger."""
import argparse
import csv
import gzip
import hashlib
import io
import re
import urllib.request
from pathlib import Path

SRC = Path(__file__).resolve().parent / "sources"
AADR_URL = "https://dataverse.harvard.edu/api/access/datafile/13994515"
AADR_SHA256 = "4a8e15d0b8d5a8bd6c929ccab7ff83a17091dc91b5e0d8015d9896dd9a5f7f7a"


def fetch_aadr() -> bytes:
    req = urllib.request.Request(AADR_URL, headers={"User-Agent": "Mozilla/5.0 (panelbeater-audit)"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        raw = resp.read()
    if hashlib.sha256(raw).hexdigest() != AADR_SHA256:
        raise ValueError("Unexpected AADR v66.p1 .anno hash")
    return raw


def extract_aadr(raw: bytes) -> bytes:
    lines = raw.decode("utf-8", errors="replace").splitlines()
    indiv = {}
    for ln in lines[1:]:
        p = ln.split("\t")
        if len(p) <= 10:
            continue
        try:
            bp = float(p[10].strip())
        except ValueError:
            continue
        if bp <= 0:
            continue
        iid = p[2].strip() or p[0].strip()
        pub = p[5].strip()
        if not pub or pub == "..":
            pub = p[6].strip()
        doi = p[7].strip() if len(p) > 7 else ""
        if "unpublished" in pub.lower():
            continue
        yrs = [int(y) for y in re.findall(r"(?:19[89]\d|20[0-2]\d)", pub)]
        if not yrs and "s13059-023-03013-9" in doi:
            yrs = [2023]
        if not yrs:
            raise ValueError(f"Unparsed publication year for {iid}: {pub!r}")
        yr = min(yrs)
        if iid not in indiv or yr < indiv[iid][0]:
            indiv[iid] = (yr, pub, doi, int(round(bp)))
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["individual_id", "pub_year", "first_pub", "doi", "date_bp"])
    for iid in sorted(indiv):
        w.writerow([iid, *indiv[iid]])
    return buf.getvalue().encode("utf-8")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    data = extract_aadr(fetch_aadr())
    target = SRC / "ancient-dna/ledger.csv.gz"
    if args.check:
        if gzip.decompress(target.read_bytes()) != data:
            raise ValueError("Different extract for ancient-dna")
    else:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(gzip.compress(data, mtime=0))
    print("ancient-dna", len(data), "uncompressed bytes")
