#!/usr/bin/env python3
"""Network step for the `records` group of curve-bending-series.

Downloads the original publishers' pages/files behind ten series and writes
them byte-for-byte into datasets/curve-bending-series/sources/upstream/records/
(one sub-directory per source), plus sources.json.

    python3 acquisition/records/fetch.py                 # every source
    python3 acquisition/records/fetch.py cvrplib arxiv   # a subset

Sources (the same upstreams the reference fetch scripts use):
  cvrplib       CVRPLIB "Updates" log, every page (?page=1..N; the site echoes
                its last page for N past the end, so paging stops at a repeat).
  enwik9        Hutter Prize home page (record table; plain HTTP because the
                site's TLS certificate is broken) and Matt Mahoney's Large Text
                Compression Benchmark page (pending prize entries).
  miplib        MIPLIB 2017 News Log.
  stockfish     nextchessmove.com/dev-builds (build list embedded in the page).
  alphaevolve   Erich Friedman's packing pages still online (maxmin, maxmin3)
                and arXiv abstract pages + PDFs that carry the record dates.
                (heiltri/heilconvex are 404 now and web.archive.org is blocked
                by this environment's egress proxy; see REPORT.md.)
  frontiermath  epoch.ai sitemap + every FrontierMath open-problem page, plus
                the external announcement pages that date each solve.
  optimization  teorth/optimizationproblems: shallow-free git clone, then a
                deterministic tar.gz of constants/*.md at the newest commit on
                main, with the commit id/date recorded (reduced extract).
  arxiv         arXiv monthly submissions CSV download.
  crossref      Crossref REST API, one rows=0 count per created-year 2010..now
                (anonymous; no mailto is sent).
  github        github/innovationgraph data/git_pushes.csv (raw).
  verify        (offline) check the PDF quotes cited in
                annotations/alphaevolve_record_steps.csv with pdftotext.
  annotations   (offline) register annotations/*.csv sha256 in sources.json.

Requires: Python 3.10+, curl, git; pdftotext (poppler) for `verify` only.
"""

from __future__ import annotations

import gzip
import hashlib
import io
import json
import re
import subprocess
import sys
import tarfile
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATASET = HERE.parents[1]
OUT = DATASET / "sources" / "upstream" / "records"
SOURCES_JSON = OUT / "sources.json"
UA = "panelbeater-dataset-fetch/1.0"


# ----------------------------------------------------------------- helpers
def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def curl(url: str, retries: int = 3) -> tuple[bytes, str]:
    """GET url with curl (honours the proxy env); return (body, content-type)."""
    last = ""
    for attempt in range(retries):
        with tempfile.NamedTemporaryFile() as body:
            r = subprocess.run(
                ["curl", "--fail", "--silent", "--show-error", "--location",
                 "--max-time", "180", "-A", UA, "-o", body.name,
                 "-w", "%{content_type}", url],
                capture_output=True)
            if r.returncode == 0:
                return Path(body.name).read_bytes(), r.stdout.decode().strip()
            last = r.stderr.decode("utf-8", "replace").strip()
        time.sleep(3 * (attempt + 1))
    raise RuntimeError(f"failed to fetch {url}: {last}")


def load_sources() -> dict[str, dict]:
    if SOURCES_JSON.exists():
        return {e["filename"]: e for e in json.loads(SOURCES_JSON.read_text())}
    return {}


def save_sources(entries: dict[str, dict]) -> None:
    SOURCES_JSON.write_text(json.dumps(sorted(entries.values(), key=lambda e: e["filename"]),
                                       indent=1, ensure_ascii=False) + "\n")


def store(entries, filename: str, data: bytes, url: str, ctype: str, license: str,
          notes: str = "", **extra) -> None:
    path = OUT / filename
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    entries[filename] = {
        "filename": filename, "url": url, "retrieved_at": now_iso(),
        "sha256": sha256(data), "bytes": len(data), "content_type": ctype,
        "license": license, "notes": notes, **extra,
    }
    print(f"  {filename}: {len(data):,} bytes")


def get(entries, filename, url, license, notes="", **extra) -> bytes:
    data, ctype = curl(url)
    store(entries, filename, data, url, ctype, license, notes, **extra)
    return data


# ----------------------------------------------------------------- sources
def cvrplib(entries):
    base = "https://galgos.inf.puc-rio.br/cvrplib/index.php/en/updates/"
    for old in (OUT / "cvrplib").glob("updates_page_*.html"):
        entries.pop(f"cvrplib/{old.name}", None)
        old.unlink()
    prev = None
    for page in range(1, 41):
        data, ctype = curl(f"{base}?page={page}")
        if prev is not None and data == prev:
            print(f"  page {page} repeats page {page - 1}; stop")
            break
        store(entries, f"cvrplib/updates_page_{page:02d}.html", data, f"{base}?page={page}",
              ctype, "CVRPLIB website (PUC-Rio); public web page, terms unstated",
              "CVRPLIB Updates log page")
        prev = data
    else:
        raise RuntimeError("more than 40 CVRPLIB update pages")


def enwik9(entries):
    get(entries, "enwik9/prize.hutter1.net.html", "http://prize.hutter1.net/",
        "Hutter Prize website (Marcus Hutter); public web page, terms unstated",
        "Current and Previous Records table (enwik9). Read over plain HTTP: https "
        "on this host fails TLS.")
    get(entries, "enwik9/mattmahoney_dc_text.html", "https://mattmahoney.net/dc/text.html",
        "Large Text Compression Benchmark (Matt Mahoney); public web page, terms unstated",
        "Per-entry sections give pending Hutter-prize submissions with totals and dates")


def miplib(entries):
    get(entries, "miplib/news.html", "https://miplib.zib.de/news.html",
        "MIPLIB 2017 website (c) Zuse Institute Berlin; public web page",
        "MIPLIB 2017 News Log (solufile release announcements)")


def stockfish(entries):
    get(entries, "stockfish/nextchessmove_dev-builds.html", "https://nextchessmove.com/dev-builds",
        "nextchessmove.com; public web page, terms unstated",
        "Build list embedded as HTML-escaped JSON: [sha, ISO datetime, title, release, "
        "[elo vs SF15, err], ...]")


ARXIV_IDS = ["1609.08000", "1702.02631", "1901.09411", "2201.05704",
             "2506.13131", "2511.02864", "2601.05943"]


def alphaevolve(entries):
    for page in ("maxmin", "maxmin3"):
        get(entries, f"alphaevolve/friedman_{page}.html",
            f"https://erich-friedman.github.io/packing/{page}/",
            "Erich Friedman's Packing Center; public web page, terms unstated",
            "Record table with 'Found by X in Month YYYY' credits")
    for aid in ARXIV_IDS:
        get(entries, f"alphaevolve/arxiv_abs_{aid}.html", f"https://arxiv.org/abs/{aid}",
            "arXiv abstract page (metadata CC0)", "Submission history gives v1 date")
        get(entries, f"alphaevolve/arxiv_{aid}.pdf", f"https://arxiv.org/pdf/{aid}",
            "arXiv (per-paper license; arXiv non-exclusive distribution license at minimum)",
            "Full text; quotes in alphaevolve_record_steps.csv checked against it")


FM_PREFIX = "https://epoch.ai/frontiermath/open-problems/"
FM_EXTERNAL = {
    "frontiermath/ext_epoch_substack_first-ai-solution.html":
        "https://epochai.substack.com/p/first-ai-solution-on-frontiermath",
    "frontiermath/ext_arxiv_abs_2609.11912.html": "https://arxiv.org/abs/2609.11912",
    "frontiermath/ext_arxiv_abs_2608.08538.html": "https://arxiv.org/abs/2608.08538",
    "frontiermath/ext_zenodo_record_22826419.json": "https://zenodo.org/api/records/22826419",
    "frontiermath/ext_roed314_gq2_development_success.html":
        "https://roed314.github.io/gq2/development/success/",
}


def frontiermath(entries):
    sitemap = get(entries, "frontiermath/sitemap-pages-0.xml", "https://epoch.ai/sitemap-pages-0.xml",
                  "Epoch AI website", "Sitemap listing the open-problem pages")
    urls = sorted(set(re.findall(rf"{FM_PREFIX}[a-z0-9-]+", sitemap.decode())))
    urls = [u for u in urls if not u.endswith("/about")]
    for u in urls:
        get(entries, f"frontiermath/pages/{u.removeprefix(FM_PREFIX)}.html", u,
            "Epoch AI, CC BY 4.0 (stated on each page)", "FrontierMath open-problem page")
    for fn, u in FM_EXTERNAL.items():
        try:
            get(entries, fn, u, "publisher page; terms of the publisher",
                "External announcement used to date a solve")
        except RuntimeError as exc:
            print(f"  WARN {exc}")


def optimization(entries):
    repo = "https://github.com/teorth/optimizationproblems.git"
    with tempfile.TemporaryDirectory() as tmp:
        clone = Path(tmp) / "repo"
        subprocess.run(["git", "clone", "--quiet", "--single-branch", "--branch", "main",
                        repo, str(clone)], check=True)

        def git(*args):
            return subprocess.run(["git", "-C", str(clone), *args], capture_output=True,
                                  check=True).stdout

        rev = git("rev-parse", "HEAD").decode().strip()
        date = git("show", "-s", "--format=%cI", rev).decode().strip()
        names = sorted(n for n in git("ls-tree", "--name-only", rev, "constants/").decode().split()
                       if n.endswith(".md"))
        buf = io.BytesIO()
        with gzip.GzipFile(fileobj=buf, mode="wb", mtime=0) as gz:
            with tarfile.open(fileobj=gz, mode="w", format=tarfile.USTAR_FORMAT) as tar:
                for name in names:
                    blob = git("show", f"{rev}:{name}")
                    info = tarfile.TarInfo(name)
                    info.size, info.mtime, info.mode = len(blob), 0, 0o644
                    tar.addfile(info, io.BytesIO(blob))
        data = buf.getvalue()
        store(entries, "optimization/constants.tar.gz", data,
              f"https://github.com/teorth/optimizationproblems/tree/{rev}/constants",
              "application/gzip", "teorth/optimizationproblems repository (see its LICENSE)",
              f"Reduced extract: constants/*.md blobs ({len(names)} files) at main HEAD "
              f"{rev} (committed {date}), byte-for-byte, in a deterministic tar.gz",
              original_url=repo, commit=rev, commit_date=date,
              reduction="git clone; tar of constants/*.md at HEAD (mtime 0, sorted)")


def arxiv(entries):
    get(entries, "arxiv/get_monthly_submissions.csv", "https://arxiv.org/stats/get_monthly_submissions",
        "arXiv usage statistics (public download)", "month,submissions,historical_delta")


def crossref(entries):
    url = ("https://api.crossref.org/works?filter=from-created-date:{y}-01-01,"
           "until-created-date:{y}-12-31&rows=0")
    for y in range(2010, datetime.now(timezone.utc).year + 1):
        get(entries, f"crossref/works_created_{y}.json", url.format(y=y),
            "Crossref REST API; metadata is CC0 / facts", "total-results = DOI records created that year")
        time.sleep(1.5)


def github(entries):
    get(entries, "github/git_pushes.csv",
        "https://raw.githubusercontent.com/github/innovationgraph/main/data/git_pushes.csv",
        "github/innovationgraph data, CC0-1.0", "Per-economy quarterly git pushes")


def verify(entries):
    """Check PDF evidence quotes in annotations/alphaevolve_record_steps.csv.

    derive/records.py is stdlib-only and cannot read PDFs, so the quotes whose
    evidence is a PDF are checked here with poppler's pdftotext (needed only
    for this step). HTML quotes are checked by derive itself.
    """
    import csv
    bad = 0
    for row in csv.DictReader(open(OUT / "annotations" / "alphaevolve_record_steps.csv",
                                   encoding="utf-8")):
        if not row["evidence_file"].endswith(".pdf"):
            continue
        text = subprocess.run(["pdftotext", "-q", str(OUT / row["evidence_file"]), "-"],
                              capture_output=True, check=True).stdout.decode("utf-8", "replace")
        import unicodedata

        def norm(x):
            return " ".join(unicodedata.normalize("NFKC", x).split())
        ok = norm(row["evidence_quote"]) in norm(text)
        bad += not ok
        print(f"  {'ok ' if ok else 'BAD'} {row['quantity']} step {row['step']}: {row['evidence_quote'][:60]}")
    if bad:
        raise RuntimeError(f"{bad} PDF quotes not found")


def annotations(entries):
    """Register the hand-curated annotation CSVs (not downloaded) in sources.json."""
    for path in sorted((OUT / "annotations").glob("*.csv")):
        data = path.read_bytes()
        fn = f"annotations/{path.name}"
        entries[fn] = {
            "filename": fn, "url": "", "retrieved_at": now_iso(), "sha256": sha256(data),
            "bytes": len(data), "content_type": "text/csv", "license": "n/a (hand-curated)",
            "notes": "Hand-curated judgment rows; every row cites its original evidence URL "
                     "(evidence_url column) and, where archived, the quote checked by derive / verify",
        }
        print(f"  {fn}: {len(data):,} bytes")


STEPS = {"cvrplib": cvrplib, "enwik9": enwik9, "miplib": miplib, "stockfish": stockfish,
         "alphaevolve": alphaevolve, "frontiermath": frontiermath,
         "optimization": optimization, "arxiv": arxiv, "crossref": crossref, "github": github,
         "verify": verify, "annotations": annotations}


def main(argv: list[str]) -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    entries = load_sources()
    failed = []
    for name in argv or list(STEPS):
        print(f"[{name}]")
        try:
            STEPS[name](entries)
        except Exception as exc:  # record and continue
            print(f"  FAILED: {exc}")
            failed.append(name)
        save_sources(entries)
    if failed:
        print("failed:", ", ".join(failed))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
