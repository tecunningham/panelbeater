#!/usr/bin/env python3
"""Network step for the `ledgers` group of curve-bending-series.

Downloads the ORIGINAL documents that the ten hand-compiled ledgers rest on
(Wikipedia pages at pinned revision ids, Clay Mathematics Institute pages,
Gurobi press releases, GitHub READMEs at pinned commits, arXiv abstracts and
papers, record-setters' own announcements) into

    datasets/curve-bending-series/sources/upstream/ledgers/docs/

and writes sources/upstream/ledgers/sources.json (one entry per file).

Derived extracts made here (all recorded in sources.json with the reduction):
  * docs/*.pdf.txt     `pdftotext -layout` of an archived PDF, so the offline
                       derive step can check quotes with the stdlib only.
  * docs/arxiv_<id>.excerpt.txt  for arXiv papers under the arXiv
                       non-exclusive distribution licence the PDF itself is NOT
                       archived (URL + sha256 + bytes recorded); only the short
                       passage the ledger quotes is kept.
  * docs/git_<repo>.json  commit history extract (sha, committer date in UTC,
                       subject, and the README lines that state the record)
                       made from an anonymous `git clone --bare`.

The ledger CSVs themselves (sources/upstream/ledgers/<slug>.csv) are
hand-transcribed from these documents; every row carries doc + location +
verbatim evidence, which derive/ledgers.py checks against the archived files.

Usage:  python3 fetch.py            # fetch everything, write sources.json
        python3 fetch.py --only wiki_rsa_numbers.json   (refetch one file)
Requires: network, git, pdftotext (poppler-utils).
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATASET = HERE.parents[1]
OUT = DATASET / "sources" / "upstream" / "ledgers"
DOCS = OUT / "docs"
UA = "panelbeater-research/1.0 (dataset provenance archiving; python-urllib)"
BROWSER_UA = "Mozilla/5.0 (panelbeater-research provenance archiving)"

WIKI_LICENSE = "CC BY-SA 4.0 (Wikipedia text)"
ARXIV_NONEX = "arXiv non-exclusive distribution licence 1.0 (PDF not redistributed)"
CCBY = "CC BY 4.0 (per arXiv listing)"
PUB = "publisher copyright; archived for provenance only"

# Wikipedia pages pinned to the revision read on 2026-12-14.
WIKI = [
    ("wiki_rsa_numbers.json", "RSA numbers", 1386368002),
    ("wiki_hilberts_problems.json", "Hilbert's problems", 1390720774),
    ("wiki_landaus_problems.json", "Landau's problems", 1357581813),
    ("wiki_smales_problems.json", "Smale's problems", 1388223030),
    ("wiki_computational_complexity_of_matrix_multiplication.json",
     "Computational complexity of matrix multiplication", 1390928938),
    ("wiki_matrix_multiplication_algorithm.json", "Matrix multiplication algorithm", 1391467614),
    ("wiki_sha1.json", "SHA-1", None),  # latest revision; revid recorded in notes
]

# filename, url, license, notes, user-agent
PAGES = [
    # ---- Clay Mathematics Institute
    ("clay_millennium_problems.html", "https://www.claymath.org/millennium-problems/", PUB,
     "CMI list page: 'Active problems' / 'Unsolved problems' / 'Solved problems' sections"),
    ("clay_poincare_conjecture.html", "https://www.claymath.org/millennium/poincare-conjecture/", PUB,
     "Status badge 'Solved'; preprints 2002 and 2003"),
    ("clay_navier_stokes_equation.html", "https://www.claymath.org/millennium/navier-stokes-equation/", PUB,
     "Status badge 'Active'"),
    ("clay_riemann_hypothesis.html", "https://www.claymath.org/millennium/riemann-hypothesis/", PUB,
     "Status badge 'Active'"),
    ("clay_news_navier_stokes_announcement.html", "https://www.claymath.org/news/navier-stokes-announcement/", PUB,
     "CMI statement of 11 September 2026"),
    ("clay_news_millennium_prize_problems_update.html",
     "https://www.claymath.org/news/millennium-prize-problems-update/", PUB, "CMI statement of 4 December 2026"),
    ("clay_rules.html", "https://www.claymath.org/millennium-problems/rules/", PUB, "Prize rules (2-year wait)"),
    # ---- Millennium / Smale claims
    ("openai_navier_stokes_blog.html", "https://openai.com/index/navier-stokes-solution/", PUB,
     "OpenAI announcement dated September 8, 2026"),
    ("github_openai_NavierStokesAndEuler_README.md",
     "https://raw.githubusercontent.com/openai/NavierStokesAndEuler/f9e8bc5b38b6e212696e8a30e3e91517af887bbd/README.md",
     "see repository", "README at commit f9e8bc5"),
    ("github_leanprover-community_riemann-hypothesis_README.md",
     "https://raw.githubusercontent.com/leanprover-community/riemann-hypothesis/48f2e3d4f7d56beca6d33b435fe22e3793f91cd0/README.md",
     "see repository", "README at commit 48f2e3d"),
    ("alpoge_remark.pdf", "https://alpo.ge/remark.pdf", PUB, "Alpoge's remark announcing the RH proof"),
    ("lean_blog_riemann_hypothesis.html", "https://leanprover-community.github.io/blog/posts/riemann-hypothesis/", PUB,
     "Lean community blog post dated 2026-11-21"),
    ("tao_2026-11-20_unforced.html",
     "https://terrytao.wordpress.com/2026/11/20/unforced-euler-singularity-unforced-navier-stokes-singularity-and-the-generalized-riemann-hypothesis/",
     PUB, "Tao blog, 2026-11-20: Alpoge-Buckmaster unforced Navier-Stokes claim"),
    ("github_openai_math_380.md",
     "https://raw.githubusercontent.com/openai/math/3344da59991ed94f9ba711217b29c1d760badfa6/lean/docs/380.md",
     "see repository", "Strongly polynomial LP Lean scope doc at commit 3344da5 (preprint dated November-24-2026)"),
    ("zenodo_21514514.json", "https://zenodo.org/api/records/21514514", "see record",
     "Zenodo record metadata: independent Lean 4 verification of the Alpoge-Fable Jacobian counterexample"),
    ("afp_jacobian_counterexample.html", "https://isa-afp.org/entries/Jacobian_Counterexample.html", "BSD (AFP entry)",
     "Archive of Formal Proofs entry dated July 20, 2026"),
    # ---- Gurobi press releases (the per-release 'whats-new' pages now redirect to 14.0)
    ("gurobi_pr_10.0.html", "https://www.gurobi.com/company/newsroom/gurobi-10-delivers-blazing-fast-speed", PUB,
     "Press release November 14, 2022"),
    ("gurobi_pr_11.0.html", "https://www.gurobi.com/company/newsroom/gurobi-11-delivers-global-nonlinear-solving", PUB,
     "Press release December 4, 2023"),
    ("gurobi_pr_12.0.html",
     "https://www.gurobi.com/company/newsroom/gurobi-12-0-brings-new-performance-improvements-innovative-nonlinear-capabilities-and-smarter-resource-management",
     PUB, "Press release November 19, 2024"),
    ("gurobi_pr_13.0.html",
     "https://www.gurobi.com/company/newsroom/gurobi-releases-version-13-0-with-improved-performance-and-new-solving-capabilities",
     PUB, "Press release November 18, 2025"),
    ("gurobi_pr_14.0.html",
     "https://www.gurobi.com/company/newsroom/gurobi-releases-version-14.0-with-major-performance-advances-to-expand-what%E2%80%99s-possible-with-optimization",
     PUB, "Press release November 17, 2026 (newer than the vendored ledger)"),
    ("gurobi_whats_new.html", "https://www.gurobi.com/product/whats-new", PUB,
     "Current 'what's new' page (14.0); old whats-new-gurobi-1x-0 URLs redirect here or 404"),
    # ---- CIFAR-10 speedrun
    ("github_KellerJordan_cifar10-airbench_README.md",
     "https://raw.githubusercontent.com/KellerJordan/cifar10-airbench/4c1b6d1e3889b037efadcfd5c0ea65b246592362/README.md",
     "MIT (repository)", "README at commit 4c1b6d1"),
    ("github_hiverge_cifar10-speedrun_README.md",
     "https://raw.githubusercontent.com/hiverge/cifar10-speedrun/06c60727547042c847d919c5848e807e8119d582/README.md",
     "see repository", "README at commit 06c6072"),
    ("fulcrum_fable_cifar_speedrun.html", "https://fulcrum.inc/2026/07/09/fable-cifar-speedrun.html", PUB,
     "Fulcrum write-up, datePublished 2026-07-09"),
    ("arxiv_2404.00498_abs.html", "https://export.arxiv.org/abs/2404.00498", "arXiv listing", "airbench paper listing"),
    # ---- RSA factoring
    ("caramba_rsa250.txt", "https://caramba.loria.fr/rsa250.txt", PUB, "RSA-250 announcement, February 28, 2020"),
    ("caramba_dlp240-rsa240.txt", "https://caramba.loria.fr/dlp240-rsa240.txt", PUB, "RSA-240 / DLP-240 announcement"),
    ("cognition_factoring_rsa-260.html", "https://cognition.com/blog/factoring-rsa-260", PUB,
     "Cognition blog 2026.09.09; RSA-260 run table end 2026-09-03 01:48:57"),
    ("saweis_rsa-896.html", "https://saweis.net/posts/rsa-896.html", PUB, "Weis: RSA-896 factored September 19, 2026"),
    ("iacr_eprint_2010-006.html", "https://eprint.iacr.org/2010/006", PUB, "RSA-768 paper listing"),
    # ---- arXiv listings (abstract pages)
    ("arxiv_2606.13313_abs.html", "https://export.arxiv.org/abs/2606.13313", "arXiv listing", "Aubrun, after Klartag"),
    ("arxiv_2312.10026_abs.html", "https://export.arxiv.org/abs/2312.10026", "arXiv listing", "Campos-Jenssen-Michelen-Sahasrabudhe"),
    ("arxiv_1105.3779_abs.html", "https://export.arxiv.org/abs/1105.3779", "arXiv listing", "Vance"),
    ("arxiv_2504.05042_abs.html", "https://export.arxiv.org/abs/2504.05042", "arXiv listing", "Klartag v1 2025-04-07"),
    ("arxiv_2606.05105_abs.html", "https://export.arxiv.org/abs/2606.05105", "arXiv listing", "Abuya-Gargava-Zhao"),
    ("arxiv_2511.02864_abs.html", "https://export.arxiv.org/abs/2511.02864", "arXiv listing", "AlphaEvolve mathematics paper"),
    ("arxiv_2404.16349v1_abs.html", "https://export.arxiv.org/abs/2404.16349v1", "arXiv listing", "Alman et al. v1 (2.371339)"),
    ("arxiv_2404.16349_abs.html", "https://export.arxiv.org/abs/2404.16349", "arXiv listing", "Alman et al. current (v3)"),
    ("arxiv_2608.16884_abs.html", "https://export.arxiv.org/abs/2608.16884", "arXiv listing", "Dupont et al. 2026"),
    ("arxiv_2503.01800_abs.html", "https://export.arxiv.org/abs/2503.01800", "arXiv listing", "Deng-Hani-Ma Hilbert 6"),
]

# arXiv PDFs: archived whole when CC BY; otherwise only an excerpt.
PDFS = [
    ("arxiv_2606.13313.pdf", "https://export.arxiv.org/pdf/2606.13313", CCBY, True, None),
    ("arxiv_2511.02864.pdf", "https://export.arxiv.org/pdf/2511.02864", CCBY, True, None),
    ("arxiv_2312.10026.pdf", "https://export.arxiv.org/pdf/2312.10026v1", ARXIV_NONEX, False,
     (r"Here the trivial lower bound", r"improve Minkowski.s bound by a factor of order d log d in all dimensions\.")),
    ("arxiv_1105.3779.pdf", "https://export.arxiv.org/pdf/1105.3779v1", ARXIV_NONEX, False,
     (r"century by Minkowski", r"best lower bound currently known\.")),
]

# Repos whose commit history is itself the dated record ledger.
GIT = {
    "KellerJordan/cifar10-airbench": dict(path="README.md",
                                          pattern=r"airbench9[0-9][a-z_]*\.py[^|\n]*\|\s*9[0-9.]+%\s*\|\s*[0-9.]+ ?s"),
    "hiverge/cifar10-speedrun": dict(path="README.md",
                                     pattern=r"in just [0-9.]+ seconds|cifar10_speedrun\.py`\*\*\s*\|\s*\*\*[0-9.]+%\*\*\s*\|\s*\*\*[0-9.]+s"),
    "tysam-code/hlb-CIFAR10": dict(path="README.md", pattern=r"~<[0-9.]+[^,\n]*?seconds on an A100|under 10 seconds on an A100",
                                   tags=True),
    "openai/NavierStokesAndEuler": dict(path=None, pattern=None),
}


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def get(url: str, ua: str = BROWSER_UA, tries: int = 6) -> tuple[bytes, str]:
    last = None
    for attempt in range(tries):
        req = urllib.request.Request(url, headers={"User-Agent": ua})
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                return resp.read(), resp.headers.get("Content-Type", "")
        except urllib.error.HTTPError as err:
            last = err
            if err.code in (429, 503):
                wait = int(err.headers.get("Retry-After") or 15) + 2
                time.sleep(min(wait, 90))
                continue
            raise
        except (urllib.error.URLError, TimeoutError, ConnectionError) as err:
            last = err
            time.sleep(5 * (attempt + 1))
    raise RuntimeError(f"failed {url}: {last}")


def entry(filename: str, url: str, data: bytes, ctype: str, license_: str, notes: str, **extra) -> dict:
    rec = {"filename": f"docs/{filename}", "url": url, "retrieved_at": now_iso(),
           "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data),
           "content_type": ctype, "license": license_, "notes": notes}
    rec.update(extra)
    return rec


def save(filename: str, data: bytes) -> None:
    (DOCS / filename).write_bytes(data)


def pdftotext(pdf: Path) -> bytes:
    return subprocess.run(["pdftotext", "-layout", str(pdf), "-"], check=True, capture_output=True).stdout


def fetch_wiki(only: set[str] | None) -> list[dict]:
    out = []
    for filename, title, revid in WIKI:
        if only and filename not in only:
            continue
        base = "https://en.wikipedia.org/w/api.php?action=query&format=json&formatversion=2&prop=revisions" \
               "&rvprop=ids|timestamp|content&rvslots=main"
        if revid:
            url = f"{base}&revids={revid}"
        else:
            url = f"{base}&titles={urllib.request.quote(title)}"
        data, ctype = get(url, ua=UA)
        page = json.loads(data)["query"]["pages"][0]
        rev = page["revisions"][0]
        save(filename, data)
        out.append(entry(filename, url, data, ctype, WIKI_LICENSE,
                         f"Wikipedia '{page['title']}' raw wikitext via MediaWiki API, revision id {rev['revid']} "
                         f"({rev['timestamp']}); permalink https://en.wikipedia.org/w/index.php?oldid={rev['revid']}",
                         revision_id=rev["revid"], revision_timestamp=rev["timestamp"]))
        time.sleep(4)  # be polite to the API (shared egress gets rate-limited)
    return out


def fetch_pages(only: set[str] | None) -> list[dict]:
    out = []
    for filename, url, license_, notes in PAGES:
        if only and filename not in only:
            continue
        data, ctype = get(url)
        save(filename, data)
        out.append(entry(filename, url, data, ctype, license_, notes))
        if filename.endswith(".pdf"):
            txt = pdftotext(DOCS / filename)
            save(filename + ".txt", txt)
            out.append(entry(filename + ".txt", url, txt, "text/plain; charset=utf-8", license_,
                             "pdftotext -layout extract of " + filename,
                             original_url=url, original_sha256=hashlib.sha256(data).hexdigest(),
                             original_bytes=len(data), reduction="pdftotext -layout (poppler)"))
        time.sleep(2 if "arxiv" in url else 0.5)
    return out


def fetch_pdfs(only: set[str] | None) -> list[dict]:
    out = []
    for filename, url, license_, keep, excerpt in PDFS:
        if only and filename not in only:
            continue
        data, ctype = get(url)
        sha = hashlib.sha256(data).hexdigest()
        with tempfile.TemporaryDirectory() as tmp:
            pdf = Path(tmp) / "x.pdf"
            pdf.write_bytes(data)
            txt = pdftotext(pdf)
        if keep:
            save(filename, data)
            out.append(entry(filename, url, data, ctype, license_, "full PDF"))
            save(filename + ".txt", txt)
            out.append(entry(filename + ".txt", url, txt, "text/plain; charset=utf-8", license_,
                             "pdftotext -layout extract of " + filename, original_url=url,
                             original_sha256=sha, original_bytes=len(data), reduction="pdftotext -layout (poppler)"))
        else:
            text = txt.decode("utf-8", "replace")
            start, end = excerpt
            m1 = re.search(start, text)
            m2 = re.search(end, text[m1.start():]) if m1 else None
            if not (m1 and m2):
                raise RuntimeError(f"excerpt markers not found in {url}")
            piece = text[m1.start(): m1.start() + m2.end()].encode()
            name = filename.replace(".pdf", ".excerpt.txt")
            save(name, piece)
            out.append(entry(name, url, piece, "text/plain; charset=utf-8", license_,
                             "short quoted passage only; the PDF is not redistributed",
                             original_url=url, original_sha256=sha, original_bytes=len(data),
                             reduction=f"pdftotext -layout, then the passage from /{start}/ to /{end}/"))
        time.sleep(3)
    return out


def git_history(repo: str, spec: dict) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        bare = Path(tmp) / "r.git"
        subprocess.run(["git", "clone", "-q", "--bare", f"https://github.com/{repo}", str(bare)], check=True,
                       timeout=600)
        def git(*args: str) -> str:
            return subprocess.run(["git", "-C", str(bare), *args], check=True, capture_output=True,
                                  text=True).stdout
        head = git("rev-parse", "HEAD").strip()
        fmt = "%H%x1f%cI%x1f%s"
        commits = []
        log_args = ["log", "--reverse", f"--format={fmt}"] + (["--", spec["path"]] if spec["path"] else [])
        for line in git(*log_args).splitlines():
            sha, cdate, subject = line.split("\x1f")
            utc = datetime.fromisoformat(cdate).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            rec = {"sha": sha, "committer_date": cdate, "committer_date_utc": utc, "subject": subject}
            if spec["pattern"]:
                try:
                    readme = git("show", f"{sha}:{spec['path']}")
                except subprocess.CalledProcessError:
                    readme = ""
                rec["record_lines"] = re.findall(spec["pattern"], readme)
            commits.append(rec)
        # keep the first commit, and every commit whose record lines changed
        kept, prev = [], None
        for rec in commits:
            key = json.dumps(rec.get("record_lines"))
            if prev is None or key != prev or not spec["pattern"]:
                kept.append(rec)
            prev = key
        result = {"repo": f"https://github.com/{repo}", "head": head, "path": spec["path"],
                  "pattern": spec["pattern"], "commits": kept}
        if spec.get("tags"):
            tags = []
            for line in git("for-each-ref", "refs/tags", "--format=%(refname:short) %(objectname)").splitlines():
                tag, sha = line.split(" ")
                cdate = git("show", "-s", "--format=%cI", sha).strip()
                body = git("show", "-s", "--format=%B", sha).strip()
                readme = git("show", f"{sha}:{spec['path']}")
                utc = datetime.fromisoformat(cdate).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                tags.append({"tag": tag, "sha": sha, "committer_date": cdate, "committer_date_utc": utc,
                             "message": body, "record_lines": re.findall(spec["pattern"], readme)})
            result["tags"] = tags
            # commit messages that state a time (the release notes themselves are GitHub
            # Releases objects, which this session cannot reach)
            msgs = []
            for line in git("log", "--format=%H%x1f%cI%x1f%B%x1e").split("\x1e"):
                if not line.strip():
                    continue
                sha, cdate, body = line.strip().split("\x1f", 2)
                if re.search(r"[0-9]+\.[0-9]+ ?s\b|seconds", body):
                    msgs.append({"sha": sha, "committer_date": cdate, "message": body.strip()})
            result["timed_commit_messages"] = msgs
        return result


def fetch_git(only: set[str] | None) -> list[dict]:
    out = []
    for repo, spec in GIT.items():
        filename = "git_" + repo.replace("/", "_") + ".json"
        if only and filename not in only:
            continue
        data = (json.dumps(git_history(repo, spec), indent=1, ensure_ascii=False) + "\n").encode()
        save(filename, data)
        out.append(entry(filename, f"https://github.com/{repo}", data, "application/json", "see repository",
                         "commit-history extract (record lines per README-changing commit; tags for hlb-CIFAR10)",
                         original_url=f"https://github.com/{repo}.git", original_sha256=None, original_bytes=None,
                         reduction="anonymous git clone --bare; git log of README.md; README lines matching "
                                   "`pattern` at each commit; only commits where those lines changed are kept"))
    # README at each hlb-CIFAR10 release tag (raw bytes)
    for tag in ["v0.1.0", "v0.2.0", "v0.3.0", "v0.4.0", "v0.5.0", "v0.6.0", "v0.7.0"]:
        filename = f"github_tysam-code_hlb-CIFAR10_README_{tag}.md"
        if only and filename not in only:
            continue
        url = f"https://raw.githubusercontent.com/tysam-code/hlb-CIFAR10/{tag}/README.md"
        data, ctype = get(url)
        save(filename, data)
        out.append(entry(filename, url, data, ctype, "see repository", f"README at release tag {tag}"))
    return out


def main(argv: list[str]) -> None:
    only = set(argv[argv.index("--only") + 1:]) if "--only" in argv else None
    DOCS.mkdir(parents=True, exist_ok=True)
    manifest_path = OUT / "sources.json"
    old = {e["filename"]: e for e in json.loads(manifest_path.read_text())} if manifest_path.exists() else {}
    failures = []
    new: list[dict] = []
    for step in (fetch_wiki, fetch_pages, fetch_pdfs, fetch_git):
        try:
            new.extend(step(only))
        except Exception as err:  # keep going; record the failure
            failures.append(f"{step.__name__}: {err}")
            print("FAILED", step.__name__, err, file=sys.stderr)
    for rec in new:
        old[rec["filename"]] = rec
    # Documents that could not be fetched (recorded so the REPORT can cite them).
    for rec in UNFETCHABLE:
        old.setdefault(rec["filename"], rec)
    # The hand-transcribed ledgers (written by hand, verified by derive/ledgers.py) are registered too.
    for path in sorted(OUT.glob("*.csv")):
        data = path.read_bytes()
        prev = old.get(path.name, {})
        if prev.get("sha256") != hashlib.sha256(data).hexdigest():
            old[path.name] = {
                "filename": path.name, "url": "", "retrieved_at": now_iso(),
                "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data), "content_type": "text/csv",
                "license": "n/a (hand-transcribed)",
                "notes": "Ledger transcribed from the archived documents in docs/; every row names the document, "
                         "location and verbatim quote(s), which derive/ledgers.py checks before building"}
    manifest = sorted(old.values(), key=lambda e: e["filename"])
    manifest_path.write_text(json.dumps(manifest, indent=1, ensure_ascii=False) + "\n")
    print(f"wrote {len(new)} entries; {len(failures)} failures")


UNFETCHABLE = [
    {"filename": "UNFETCHED/mersenneforum_rsa-270",
     "url": "https://www.mersenneforum.org/",
     "retrieved_at": None, "sha256": None, "bytes": 0, "content_type": None, "license": PUB,
     "notes": "NOT FETCHED: HTTP 403 from mersenneforum.org on 2026-12-14 (the reference Wikipedia cites for "
              "RSA-270's factorization)"},
    {"filename": "UNFETCHED/hiverge_blog_cifar-speedrun.html",
     "url": "https://web.archive.org/web/20260319051501/https://www.hiverge.ai/blog/cifar-speedrun",
     "retrieved_at": None, "sha256": None, "bytes": 0, "content_type": None, "license": PUB,
     "notes": "NOT FETCHED: live page 404; web.archive.org connections closed by the egress proxy "
              "(ws_closed_mid_exchange) on 2026-12-14"},
    {"filename": "UNFETCHED/github_releases_hlb-CIFAR10",
     "url": "https://github.com/tysam-code/hlb-CIFAR10/releases",
     "retrieved_at": None, "sha256": None, "bytes": 0, "content_type": None, "license": "see repository",
     "notes": "NOT FETCHED: GitHub HTML and REST API answer 403 'GitHub access to this repository is not "
              "enabled for this session'; release notes (exact v0.x times) unavailable"},
    {"filename": "UNFETCHED/myrtle_how-to-train-your-resnet",
     "url": "https://myrtle.ai/learn/how-to-train-your-resnet/",
     "retrieved_at": None, "sha256": None, "bytes": 0, "content_type": None, "license": PUB,
     "notes": "NOT FETCHED: HTTP 404 on 2026-12-14"},
    {"filename": "UNFETCHED/cado-nfs-discuss_2019-December_001139",
     "url": "https://lists.gforge.inria.fr/pipermail/cado-nfs-discuss/2019-December/001139.html",
     "retrieved_at": None, "sha256": None, "bytes": 0, "content_type": None, "license": PUB,
     "notes": "NOT FETCHED: egress proxy connect_unreachable (HTTP 502); RSA-240 announcement e-mail"},
    {"filename": "UNFETCHED/x.com_keller_jordan_tweets",
     "url": "https://x.com/kellerjordan0",
     "retrieved_at": None, "sha256": None, "bytes": 0, "content_type": None, "license": PUB,
     "notes": "NOT FETCHED: X posts (2.59 s record tweet 2024-11-10; Hiverge acknowledgement 2025-10-15) "
              "require login"},
]


if __name__ == "__main__":
    main(sys.argv[1:])
