#!/usr/bin/env python3
"""Network step for forecast-skill, group `other` (sport, elections, epidemiology,
medicine / clinical ML series).

Downloads every upstream file the offline derive step (derive/other.py) needs into
sources/upstream/other/ and writes sources/upstream/other/sources.json.

Non-stdlib: `requests` (HTTP through the session proxy) and `pyarrow` (only to cut
the PhysioNet-2012 entry out of the Papers-with-Code archive parquet). The derive
step itself is stdlib-only.

Usage:  python3 fetch.py [family ...]      families: fte football polls jw web epi pwc papers verify
        (no argument = all, then verify)

Licensing policy applied here:
  * CC-licensed / public-domain / openly published data files: archived as-is.
  * Papers: the PDF (or JATS XML) is archived only when its licence permits
    redistribution (arXiv CC BY / CC BY-SA, PMC open-access CC BY / BY-NC / BY-NC-ND).
    Otherwise the document is downloaded to a temp dir, hashed and checked against
    transcriptions.csv, and only url + sha256 + bytes are recorded.
  * Files > 20 MB: a reduced extract is archived, with the original's url/sha256/bytes.
"""
from __future__ import annotations

import datetime as dt
import gzip
import hashlib
import html
import io
import json
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import requests

HERE = Path(__file__).resolve().parent
DATASET = HERE.parents[1]
OUT = DATASET / "sources" / "upstream" / "other"
MANIFEST = OUT / "sources.json"
UA = {"User-Agent": "Mozilla/5.0 (compatible; research-data-fetch/1.0)"}
TMP = Path(tempfile.mkdtemp(prefix="fs-other-"))

S = requests.Session()
S.headers.update(UA)


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def load_manifest() -> dict:
    if MANIFEST.exists():
        data = json.loads(MANIFEST.read_text())
        return {e["filename"]: e for e in data.get("files", [])}, data.get("not_archived", []), data.get("failures", [])
    return {}, [], []


ENTRIES, NOT_ARCHIVED, FAILURES = load_manifest()


def save_manifest() -> None:
    files = sorted((e for e in ENTRIES.values() if (OUT / e["filename"]).exists()), key=lambda e: e["filename"])
    na = sorted({e["url"]: e for e in NOT_ARCHIVED}.values(), key=lambda e: e["url"])
    fl = sorted({e["url"]: e for e in FAILURES}.values(), key=lambda e: e["url"])
    authored = []
    for rel, note in (("transcriptions.csv", "Hand transcription of paper/report values (one row per point) with page/table "
                                             "location and a verbatim quote; written by the curator, not downloaded."),
                      ("transcriptions_verified.txt", "Output of `fetch.py verify`: every transcriptions.csv quote found in "
                                                      "its document and the reported value inside it.")):
        if (OUT / rel).exists():
            b = (OUT / rel).read_bytes()
            authored.append({"filename": rel, "sha256": sha(b), "bytes": len(b), "notes": note})
    MANIFEST.write_text(json.dumps({"group": "other", "dataset": "forecast-skill", "files": files,
                                    "authored_files": authored, "not_archived": na, "failures": fl},
                                   indent=1) + "\n")


def get(url: str, tries: int = 3, **kw) -> requests.Response:
    last = None
    for i in range(tries):
        try:
            r = S.get(url, timeout=300, **kw)
            if r.status_code == 200:
                return r
            last = RuntimeError(f"HTTP {r.status_code}")
            if r.status_code in (403, 404, 407):
                break
        except requests.RequestException as exc:  # connection reset etc.
            last = exc
        time.sleep(3 * (i + 1))
    raise RuntimeError(f"{url}: {last}")


def archive(rel: str, url: str, content: bytes, *, ctype: str, license: str, notes: str = "", **extra) -> None:
    path = OUT / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    e = {"filename": rel, "url": url, "retrieved_at": now(), "sha256": sha(content), "bytes": len(content),
         "content_type": ctype, "license": license, "notes": notes}
    e.update(extra)
    ENTRIES[rel] = e
    FAILURES[:] = [x for x in FAILURES if x["url"] != url]
    print(f"  archived {rel} ({len(content):,} B)")


def fetch_archive(rel: str, url: str, *, license: str, notes: str = "") -> bytes:
    r = get(url)
    archive(rel, url, r.content, ctype=r.headers.get("content-type", "").split(";")[0], license=license, notes=notes)
    return r.content


def gz(text: str) -> bytes:
    """Deterministic gzip (mtime 0, level 9) so a re-run reproduces the archived bytes."""
    return gzip.compress(text.encode("utf-8"), compresslevel=9, mtime=0)


def csv_text(header: list[str], rows: list[list[str]]) -> str:
    import csv
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(header)
    w.writerows(rows)
    return buf.getvalue()


def decode(raw: bytes) -> str:
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("latin-1")


def fail(url: str, slugs: list[str], err: str) -> None:
    FAILURES.append({"url": url, "slugs": slugs, "attempted_at": now(), "error": err})
    print(f"  FAILED {url}: {err}")


def not_archived(url: str, content: bytes, *, license: str, why: str, local: str) -> None:
    NOT_ARCHIVED.append({"url": url, "retrieved_at": now(), "sha256": sha(content), "bytes": len(content),
                         "license": license, "reason_not_archived": why, "transcription_document_key": local})
    (TMP / local).write_bytes(content)
    print(f"  recorded (not archived) {url} ({len(content):,} B)")


# --------------------------------------------------------------------------- sport
FTE = [
    ("fte/nfl_elo.csv", "https://web.archive.org/web/2024id_/https://projects.fivethirtyeight.com/nfl-api/nfl_elo.csv",
     ["sport-nfl-brier"]),
    ("fte/nba_elo.csv", "https://web.archive.org/web/2023id_/https://projects.fivethirtyeight.com/nba-model/nba_elo.csv",
     ["sport-nba-brier"]),
    ("fte/spi_matches.csv",
     "https://web.archive.org/web/2024id_/https://projects.fivethirtyeight.com/soccer-api/club/spi_matches.csv",
     ["sport-spi-brier"]),
]


def fam_fte() -> None:
    print("FiveThirtyEight sports files")
    for rel, url, slugs in FTE:
        try:
            fetch_archive(rel, url, license="CC BY 4.0 (FiveThirtyEight data)",
                          notes="Wayback Machine id_ snapshot of the dead projects.fivethirtyeight.com endpoint")
        except Exception as exc:  # noqa: BLE001
            fail(url, slugs, str(exc))
    # The 1947-2015 NBA history is also in FiveThirtyEight's own GitHub repository.
    import csv
    url = "https://raw.githubusercontent.com/fivethirtyeight/data/master/nba-elo/nbaallelo.csv"
    raw = get(url).content
    cols = ["gameorder", "game_id", "lg_id", "year_id", "is_playoffs", "team_id", "opp_id", "game_location",
            "game_result", "forecast"]
    rows = [[r[c] for c in cols] for r in csv.DictReader(io.StringIO(decode(raw))) if r["_iscopy"] == "0"]
    archive("fte/nbaallelo_reduced.csv.gz", url, gz(csv_text(cols, rows)), ctype="application/gzip",
            license="CC BY 4.0 (fivethirtyeight/data repository)",
            notes="FiveThirtyEight 'Complete History of the NBA' game-level Elo file (1946-47 to 2014-15, NBA+ABA); "
                  "column forecast = pre-game Elo win probability of team_id.",
            original_url=url, original_sha256=sha(raw), original_bytes=len(raw),
            reduction="rows with _iscopy == '0' (each game once; the original lists every game twice), columns "
                      + ", ".join(cols) + "; values verbatim; CSV with \\n line ends; gzip level 9, mtime 0")


LEAGUES = ["E0", "D1", "I1", "SP1", "F1"]
FD_COLS = ["Div", "Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG", "FTR", "B365H", "B365D", "B365A", "PSCH", "PSCD", "PSCA"]


def fam_football() -> None:
    print("football-data.co.uk season files (big five leagues, 2002-03 .. latest complete season)")
    import csv
    out_rows, originals = [], []
    for y in range(2002, dt.date.today().year + 1):
        code = f"{y % 100:02d}{(y + 1) % 100:02d}"
        for lg in LEAGUES:
            url = f"https://www.football-data.co.uk/mmz4281/{code}/{lg}.csv"
            try:
                raw = get(url).content
            except Exception as exc:  # noqa: BLE001
                fail(url, ["sport-football-odds-brier", "sport-football-closing-brier"], str(exc))
                continue
            originals.append({"url": url, "sha256": sha(raw), "bytes": len(raw), "retrieved_at": now()})
            for r in csv.DictReader(io.StringIO(decode(raw))):
                if (r.get("FTR") or "").strip() not in ("H", "D", "A"):
                    continue  # unplayed / blank padding rows
                out_rows.append([code, lg] + [(r.get(c) or "").strip() for c in FD_COLS])
            time.sleep(0.3)
    archive("football-data/big5_season_files_reduced.csv.gz", "https://www.football-data.co.uk/data.php",
            gz(csv_text(["season", "league"] + FD_COLS, out_rows)), ctype="application/gzip",
            license="free to use (football-data.co.uk); see https://www.football-data.co.uk/notes.txt",
            notes="all big-five season files concatenated; one row per played match",
            originals=originals,
            reduction="for each mmz4281/{season}/{league}.csv (decoded utf-8-sig, else latin-1): rows with FTR in H/D/A, "
                      "columns " + ", ".join(FD_COLS) + " (missing column -> empty), values stripped; prefixed with "
                      "season code and league; CSV with \\n line ends; gzip level 9, mtime 0")
    fetch_archive("football-data/notes.txt", "https://www.football-data.co.uk/notes.txt", license="football-data.co.uk",
                  notes="column dictionary (B365H/D/A pre-match Bet365 odds; PSCH/D/A Pinnacle closing odds)")


# --------------------------------------------------------------------------- elections
def fam_polls() -> None:
    print("FiveThirtyEight pollster-ratings raw_polls.csv")
    import csv
    url = "https://raw.githubusercontent.com/fivethirtyeight/data/master/pollster-ratings/raw_polls.csv"
    raw = get(url).content
    cols = ["poll_id", "question_id", "race_id", "cycle", "location", "type_simple", "race", "pollster", "polldate",
            "electiondate", "time_to_election", "cand1_party", "cand2_party", "margin_poll", "margin_actual"]
    rows = [[r[c] for c in cols] for r in csv.DictReader(io.StringIO(decode(raw)))
            if r["type_simple"] in ("House-G-US", "Sen-G", "Gov-G") and int(r["time_to_election"]) <= 21]
    archive("polls/raw_polls_reduced.csv.gz", url, gz(csv_text(cols, rows)), ctype="application/gzip",
            license="CC BY 4.0 (fivethirtyeight/data repository)",
            notes="per-poll rows with margin_poll and margin_actual; frozen after the 2022 cycle",
            original_url=url, original_sha256=sha(raw), original_bytes=len(raw),
            reduction="rows with type_simple in (House-G-US, Sen-G, Gov-G) and time_to_election <= 21; columns "
                      + ", ".join(cols) + "; values verbatim; CSV with \\n line ends; gzip level 9, mtime 0")


JW_FILE = 3107210  # LONG_MI_NATURE_20180111 (.dta original, ingested as .tab)
JW_VARS = {"election": "v18293042", "round": "v18293038", "elecdate": "v18293052", "daysbeforeED": "v18293046",
           "poll_": "v18293031", "vote_": "v18293044", "partyid": "v18293034", "countryid": "v18293048",
           "country": "v18293047"}


def fam_jw() -> None:
    print("Jennings & Wlezien (2018) replication data, Harvard Dataverse doi:10.7910/DVN/8421DX (CC0)")
    base = "https://dataverse.harvard.edu/api"
    meta = get(f"{base}/datasets/:persistentId/?persistentId=doi:10.7910/DVN/8421DX").json()["data"]["latestVersion"]
    files = {f["dataFile"]["id"]: f["dataFile"] for f in meta["files"]}
    for fid, name in ((3107214, "JenningsWlezien_Dataverse_Fig2.do"), (4086925, "JenningsWlezien_Dataverse_Fig2 Corrected.do")):
        fetch_archive(f"polls/jw/{name.replace(' ', '_')}", f"{base}/access/datafile/{fid}", license="CC0 1.0",
                      notes=f"authors' Stata do-file ({name}); the derive step follows its Figure 2 'ABSOLUTE ERROR' block")
    # Original file: stream it once to hash it (248 MB, not archived).
    orig_url = f"{base}/access/datafile/{JW_FILE}?format=original"
    h = hashlib.sha256()
    n = 0
    with S.get(orig_url, stream=True, timeout=1800) as r:
        r.raise_for_status()
        for chunk in r.iter_content(1 << 20):
            h.update(chunk)
            n += len(chunk)
    # Reduced extract: the nine variables the do-file uses, rows with 0 < daysbeforeED <= 7 (do-file filter).
    sub_url = f"{base}/access/datafile/{JW_FILE}?variables=" + ",".join(JW_VARS.values())
    sub = get(sub_url).content.decode("utf-8")
    lines = sub.splitlines()
    head = lines[0].split("\t")
    di = head.index("daysbeforeED")
    keep = [lines[0]]
    for ln in lines[1:]:
        f = ln.split("\t")
        if f[di] == "":
            continue
        d = float(f[di])
        if d > 7 or d == 0:  # 'drop if daysbeforeED>7' / 'drop if daysbeforeED==0'
            continue
        keep.append(ln)
    content = gzip.compress(("\n".join(keep) + "\n").encode(), mtime=0)
    archive("polls/jw/LONG_MI_NATURE_20180111_final_week.tsv.gz", sub_url, content, ctype="application/gzip",
            license="CC0 1.0",
            notes="Reduced extract of the authors' replication dataset.",
            original_url=orig_url, original_sha256=h.hexdigest(), original_bytes=n,
            original_md5_dataverse=files[JW_FILE].get("md5"),
            reduction=("Dataverse variable subset (election, round, elecdate, daysbeforeED, poll_, vote_, partyid, "
                       "countryid, country) of the ingested tab file, then rows kept only if 0 < daysbeforeED <= 7, "
                       "exactly the do-file's 'drop if daysbeforeED>7 / drop if daysbeforeED==0' (missing dropped, as "
                       "Stata treats missing as > 7). gzip, mtime 0."),
            rows_subset=len(lines) - 1, rows_kept=len(keep) - 1)


def fam_web() -> None:
    print("Web pages: American Presidency Project, Wikipedia, Pew, The Green Papers")
    fetch_archive("polls/ucsb_election_year_presidential_preferences.html",
                  "https://www.presidency.ucsb.edu/statistics/data/election-year-presidential-preferences",
                  license="(c) The American Presidency Project (UCSB); factual table archived for verification",
                  notes="Gallup final estimates 1936-2012 and RealClearPolitics final averages 2008-2024 vs results")
    fetch_archive("polls/wikipedia_opinion_polling_for_us_presidential_elections.wiki",
                  "https://en.wikipedia.org/w/index.php?title=Opinion_polling_for_United_States_presidential_elections&action=raw",
                  license="CC BY-SA 4.0 (Wikipedia)", notes="raw wikitext; 2020 table row 'November' gives the RCP final average used for 2020")
    fetch_archive("polls/wikipedia_2026_us_house_elections.wiki",
                  "https://en.wikipedia.org/w/index.php?title=2026_United_States_House_of_Representatives_elections&action=raw",
                  license="CC BY-SA 4.0 (Wikipedia)", notes="raw wikitext; GenericBallotAgg section gives the final RealClearPolitics generic-ballot average")
    fetch_archive("polls/pew_first_look_polling_2026.html",
                  "https://www.pewresearch.org/short-reads/2026/11/12/a-first-look-at-polling-performance-in-2026/",
                  license="Pew Research Center: free reuse with attribution (pewresearch.org/about/terms-and-conditions)",
                  notes="race-level signed errors of the final polling averages, 2026 Senate/governor races")
    fetch_archive("polls/greenpapers_G26_house_vote_by_party.html", "https://www.thegreenpapers.com/G26/HouseVoteByParty.phtml",
                  license="(c) The Green Papers; factual vote tally archived for verification",
                  notes="unofficial 2026 national House popular vote by party (Nationwide Overview table)")


# --------------------------------------------------------------------------- epidemiology
def fam_epi() -> None:
    print("CMU Delphi / Reich Lab forecast-eval score cards (US national deaths)")
    fetch_archive("epi/score_cards_nation_deaths.csv.gz",
                  "https://forecast-eval.s3.us-east-2.amazonaws.com/score_cards_nation_deaths.csv.gz",
                  license="forecast-eval outputs (cmu-delphi/forecast-eval, MIT); underlying hub forecasts per-team licences",
                  notes="per-forecast WIS for every COVID-19 Forecast Hub model; last built Sep 2023")


# --------------------------------------------------------------------------- Papers with Code archive
PWC_REV = "7dd607a42427a2c27fcedc689a7415df58788c50"


def fam_pwc() -> None:
    import pyarrow.parquet as pq

    print("pwc-archive/evaluation-tables (Hugging Face), PhysioNet Challenge 2012 entry")
    name = "data/train-00000-of-00004.parquet"
    url = f"https://huggingface.co/datasets/pwc-archive/evaluation-tables/resolve/{PWC_REV}/{name}"
    content = get(url).content
    p = TMP / "pwc.parquet"
    p.write_bytes(content)
    t = pq.read_table(p)
    tasks = t.column("task").to_pylist()

    def clean(o):
        if isinstance(o, dict):
            return {k: clean(v) for k, v in o.items() if v is not None and v != []}
        if isinstance(o, list):
            return [clean(v) for v in o]
        return o

    found = None
    for i, task in enumerate(tasks):
        if task != "Time Series Classification":
            continue
        row = clean(t.slice(i, 1).to_pylist()[0])
        for d in row.get("datasets", []):
            if d.get("dataset") == "PhysioNet Challenge 2012":
                found = {"task": task, **d}
    if not found:
        raise RuntimeError("PhysioNet Challenge 2012 entry not found")
    out = json.dumps(found, indent=1, sort_keys=True).encode()
    archive("pwc/time-series-classification_physionet-challenge-2012.json", url, out, ctype="application/json",
            license="CC BY-SA 4.0 (pwc-archive/evaluation-tables)",
            notes="Papers with Code leaderboard as archived on 28 Jul 2025 (dataset revision pinned)",
            original_url=url, original_sha256=sha(content), original_bytes=len(content),
            reduction="row task=='Time Series Classification' -> datasets[dataset=='PhysioNet Challenge 2012'], "
                      "null/empty fields dropped, JSON with sorted keys")


# --------------------------------------------------------------------------- papers
ARXIV = {  # id: licence
    "1703.07771v1": None, "1703.07771v2": None, "1711.03905v1": None, "1811.12276v1": None,
    "1904.12206v1": "CC BY-SA 4.0", "1911.06472v1": None, "1911.12216v1": None, "2003.09291v1": None,
    "2608.10969v1": "CC BY 4.0", "2502.17403v4": "CC BY-SA 4.0", "2502.17403v6": "CC BY-SA 4.0",
    "2611.41419v1": "CC BY 4.0",
}
PMC_OA = {  # PMCID: (licence, pdf url or None)
    "PMC2869403": ("CC BY-NC 2.0 (BMJ open access, PMC OA subset)", None),
    "PMC12074788": ("CC BY-NC-ND 4.0 (PMC OA subset)", "https://pmc-oa-opendata.s3.amazonaws.com/PMC12074788.1/PMC12074788.1.pdf"),
    "PMC11108771": ("CC BY 4.0 (PMC OA subset)", "https://pmc-oa-opendata.s3.amazonaws.com/PMC11108771.1/PMC11108771.1.pdf"),
}
PUBMED = ["27112651", "18403657", "28114553", "22499827", "26903335"]
# Licensed PDFs over ~2 MB: only the text of the pages that carry transcribed values is archived.
PDF_PAGES = {"2608.10969v1": [7], "2502.17403v4": [8], "2502.17403v6": [7, 44]}


def pdftotext_version() -> str:
    r = subprocess.run(["pdftotext", "-v"], capture_output=True, text=True)
    return (r.stderr or r.stdout).splitlines()[0].strip()


def archive_pages(stem: str, url: str, pdf: bytes, pages: list[int], *, license: str) -> None:
    p = TMP / f"{stem}.pdf"
    p.write_bytes(pdf)
    parts = []
    for n in pages:
        t = subprocess.run(["pdftotext", "-layout", "-f", str(n), "-l", str(n), str(p), "-"],
                           capture_output=True, text=True, check=True).stdout
        parts.append(f"===== {stem}.pdf page {n} =====\n{t.rstrip(chr(12))}")
    text = "\n".join(parts)
    archive(f"papers/{stem}.pages.txt", url, text.encode("utf-8"), ctype="text/plain", license=license,
            notes="text of the PDF pages that carry transcribed values",
            original_url=url, original_sha256=sha(pdf), original_bytes=len(pdf),
            reduction=f"pdftotext -layout -f N -l N for pages {pages} ({pdftotext_version()}), each page preceded "
                      "by a '===== <file> page N =====' line; UTF-8")


AAPOR = "https://aapor.org/wp-content/uploads/2022/11/AAPOR-Task-Force-on-2020-Pre-Election-Polling_Report-FNL.pdf"


def fam_papers() -> None:
    print("Papers (arXiv, PMC open access, PubMed abstracts, AAPOR report)")
    for aid, lic in ARXIV.items():
        url = f"https://arxiv.org/pdf/{aid}"
        c = get(url).content
        if lic and aid in PDF_PAGES:
            archive_pages(f"arxiv-{aid}", url, c, PDF_PAGES[aid], license=f"{lic} (arXiv)")
        elif lic:
            archive(f"papers/arxiv-{aid}.pdf", url, c, ctype="application/pdf", license=f"{lic} (arXiv)")
        else:
            not_archived(url, c, license="arXiv non-exclusive distribution licence 1.0",
                         why="licence does not permit redistribution", local=f"arxiv-{aid}.pdf")
        time.sleep(3)
    for pmcid, (lic, pdf) in PMC_OA.items():
        fetch_archive(f"papers/pmc-{pmcid}.xml", f"https://www.ebi.ac.uk/europepmc/webservices/rest/{pmcid}/fullTextXML",
                      license=lic, notes="JATS full text from Europe PMC (open-access subset)")
        if pdf:  # the JATS XML above carries the full text; the PDF is only hashed (size)
            c = get(pdf).content
            not_archived(pdf, c, license=lic, why="redistributable, but the archived JATS XML has the same text; "
                         "PDF left out to keep the repository small", local=f"pmc-{pmcid}.pdf")
    for pmid in PUBMED:
        url = f"https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=pubmed&id={pmid}&retmode=xml"
        c = get(url).content
        not_archived(url, c, license="publisher copyright (abstract); NLM PubMed record",
                     why="abstract text is publisher copyright; transcribed values only", local=f"pubmed-{pmid}.xml")
        time.sleep(0.5)
    c = get(AAPOR).content
    not_archived(AAPOR, c, license="(c) AAPOR, no open licence stated", why="no redistribution licence",
                 local="aapor-2020-task-force-report.pdf")


# --------------------------------------------------------------------------- verify transcriptions
def doc_text(key: str) -> str:
    p = OUT / "papers" / key
    if not p.exists() and key.endswith(".pdf"):
        pages = OUT / "papers" / (key[:-4] + ".pages.txt")
        if pages.exists():
            return pages.read_text()
    if not p.exists():
        p = TMP / key
    if not p.exists():
        raise FileNotFoundError(key)
    if key.endswith(".pdf"):
        return subprocess.run(["pdftotext", "-layout", str(p), "-"], capture_output=True, text=True).stdout
    t = p.read_text(errors="replace")
    return html.unescape(re.sub(r"<[^>]+>", " ", t))


def norm(s: str) -> str:
    s = s.replace(",", " ").replace(" ", " ").replace("\xa0", " ")
    return re.sub(r"\s+", " ", s).strip()


def fam_verify() -> None:
    import csv
    print("Verifying transcriptions.csv quotes/values against the documents")
    cache: dict[str, str] = {}
    bad = 0
    rows = list(csv.DictReader((OUT / "transcriptions.csv").open()))
    for r in rows:
        key = r["document"]
        if key not in cache:
            try:
                cache[key] = norm(doc_text(key))
            except FileNotFoundError:
                cache[key] = ""
        txt = cache[key]
        q = norm(r["quote"])
        vals = [v for v in re.split(r"/", r["reported"])]
        ok = bool(txt) and q in txt and all(v in q or v in txt for v in vals)
        if not ok:
            bad += 1
            print(f"  NOT VERIFIED: {r['slug']} {r['label']} ({key})")
    print(f"  {len(rows) - bad}/{len(rows)} transcribed values verified")
    (OUT / "transcriptions_verified.txt").write_text(
        f"verified_at {now()}: {len(rows) - bad}/{len(rows)} rows of transcriptions.csv: quote found verbatim "
        "(commas/whitespace normalised) in the document text and reported value inside the quote.\n")


FAMILIES = {"fte": fam_fte, "football": fam_football, "polls": fam_polls, "jw": fam_jw, "web": fam_web,
            "epi": fam_epi, "pwc": fam_pwc, "papers": fam_papers, "verify": fam_verify}

if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    fams = sys.argv[1:] or list(FAMILIES)
    if "verify" in fams and "papers" not in fams:
        fams = ["papers"] + fams  # non-archived documents live only in the temp dir
    for f in fams:
        FAMILIES[f]()
        save_manifest()
