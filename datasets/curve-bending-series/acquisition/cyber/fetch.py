#!/usr/bin/env python3
"""Network step for the `cyber` group of curve-bending-series.

Downloads the original publishers' data behind the six cyber series and writes
raw files (or, where a file is too big, reduced extracts) into
datasets/curve-bending-series/sources/upstream/cyber/, plus sources.json.

    python3 acquisition/cyber/fetch.py            # every source
    python3 acquisition/cyber/fetch.py kev msrc   # a subset

Sources (the same upstreams the reference fetchers use):
  nvd      NVD CVE 2.0 bulk JSON feeds (nvdcve-2.0-YYYY.json.gz, 2002..current
           year). Each feed is 2-55 MB gzipped (the 2026 feed unzips to ~650 MB),
           so they are reduced to one row per CVE: id, published, vulnStatus.
           Optional cross-check (`nvd-api`): the NVD CVE API 2.0 totalResults per
           publication quarter, the count the reference fetcher used, with the
           unkeyed rate limit respected (8 s between calls).
  kev      CISA Known Exploited Vulnerabilities JSON feed (raw).
  ossfuzz  OSV OSS-Fuzz all.zip (raw, ~3 MB).
  openssl  openssl/release-metadata secjson/CVE-*.json at the current HEAD of
           main, archived byte-for-byte inside a deterministic tar.gz.
  mozilla  mozilla/foundation-security-advisories announce/**/*.yml at HEAD of
           master, archived byte-for-byte in a deterministic tar.gz, plus a
           reduced CSV (advisory, year, announced date, CVE) parsed with PyYAML
           so the offline derive step stays stdlib-only.
  msrc     MSRC CVRF API v3.0: the update index (raw) and every monthly
           "Security Updates" document. The documents are up to ~25 MB each
           (~365 MB in all), so each is reduced to one row per vulnerability entry
           (doc, CVE, CNA note, Chromium-title flag, earliest revision date);
           a per-document manifest records url / sha256 / bytes.

GitHub's codeload tarball endpoints are not reachable from every environment,
so the two GitHub repositories are fetched with a shallow `git clone`; the
commit hash is recorded.

Requires: Python 3.10+, git, PyYAML (mozilla step only).
"""

from __future__ import annotations

import csv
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
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATASET = HERE.parents[1]
OUT = DATASET / "sources" / "upstream" / "cyber"
SOURCES_JSON = OUT / "sources.json"
UA = "panelbeater-dataset-fetch/1.0"

NVD_FEED = "https://nvd.nist.gov/feeds/json/cve/2.0/nvdcve-2.0-{year}.json.gz"
NVD_API = "https://services.nvd.nist.gov/rest/json/cves/2.0"
KEV_URL = "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json"
OSSFUZZ_URL = "https://osv-vulnerabilities.storage.googleapis.com/OSS-Fuzz/all.zip"
OPENSSL_REPO = "https://github.com/openssl/release-metadata"
MOZILLA_REPO = "https://github.com/mozilla/foundation-security-advisories"
MSRC_API = "https://api.msrc.microsoft.com/cvrf/v3.0"


# ----------------------------------------------------------------- helpers
def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def get(url: str, accept: str | None = None, attempts: int = 6,
        delay: float = 10.0) -> tuple[bytes, str]:
    """GET with retries; returns (body, content-type)."""
    last = ""
    for attempt in range(attempts):
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        if accept:
            req.add_header("Accept", accept)
        try:
            with urllib.request.urlopen(req, timeout=600) as resp:
                return resp.read(), resp.headers.get("Content-Type", "")
        except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
            last = str(exc)
            wait = delay * (attempt + 1)
            print(f"    {url}: {last}; retry in {wait:.0f}s", file=sys.stderr)
            time.sleep(wait)
    raise RuntimeError(f"failed to fetch {url}: {last}")


def load_sources() -> list[dict]:
    if SOURCES_JSON.exists():
        return json.loads(SOURCES_JSON.read_text())
    return []


def save_entry(entry: dict) -> None:
    """Insert/replace one sources.json entry keyed by filename."""
    import fcntl

    with open(Path(tempfile.gettempdir()) / "panelbeater-cyber-sources.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        entries = [e for e in load_sources() if e["filename"] != entry["filename"]]
        entries.append(entry)
        entries.sort(key=lambda e: e["filename"])
        SOURCES_JSON.write_text(json.dumps(entries, indent=1) + "\n")


def write_file(rel: str, data: bytes) -> Path:
    path = OUT / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def entry_for(rel: str, data: bytes, url: str, content_type: str, license_: str,
              notes: str, retrieved_at: str, **extra) -> dict:
    out = {
        "filename": rel,
        "url": url,
        "retrieved_at": retrieved_at,
        "sha256": sha256(data),
        "bytes": len(data),
        "content_type": content_type,
        "license": license_,
        "notes": notes,
    }
    out.update(extra)
    return out


def gzip_bytes(data: bytes) -> bytes:
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", mtime=0, filename="") as gz:
        gz.write(data)
    return buf.getvalue()


def csv_bytes(header: list[str], rows: list[list]) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(header)
    w.writerows(rows)
    return buf.getvalue().encode("utf-8")


def deterministic_tar(files: list[tuple[str, bytes]]) -> bytes:
    """tar.gz of (name, bytes) with fixed metadata, sorted by name."""
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w", format=tarfile.PAX_FORMAT) as tar:
        for name, data in sorted(files):
            info = tarfile.TarInfo(name)
            info.size = len(data)
            info.mtime = 0
            info.mode = 0o644
            info.uid = info.gid = 0
            info.uname = info.gname = ""
            tar.addfile(info, io.BytesIO(data))
    return gzip_bytes(raw.getvalue())


def shallow_clone(repo: str, dest: Path) -> str:
    subprocess.run(["git", "clone", "--quiet", "--depth", "1", repo, str(dest)],
                   check=True, env={"GIT_LFS_SKIP_SMUDGE": "1", "PATH": "/usr/bin:/bin:/usr/local/bin",
                                    "HOME": str(Path.home())})
    return subprocess.run(["git", "-C", str(dest), "rev-parse", "HEAD"], check=True,
                          capture_output=True, text=True).stdout.strip()


# ----------------------------------------------------------------- sources
NVD_LINE = re.compile(r'^      "(id|published|vulnStatus)" : "([^"]*)"')


def reduce_nvd_feed(gz: bytes) -> tuple[list[list[str]], int]:
    """Stream a pretty-printed feed; return [id, published, vulnStatus] rows."""
    rows: list[list[str]] = []
    declared = -1
    current: dict[str, str] = {}
    with gzip.open(io.BytesIO(gz), "rt", encoding="utf-8") as fh:
        for line in fh:
            if declared < 0 and line.startswith('  "totalResults"'):
                declared = int(re.search(r"\d+", line).group())
            m = NVD_LINE.match(line)
            if not m:
                continue
            key, value = m.groups()
            if key == "id":
                if current:
                    rows.append([current.get("id", ""), current.get("published", ""),
                                 current.get("vulnStatus", "")])
                current = {"id": value}
            else:
                current.setdefault(key, value)
    if current:
        rows.append([current.get("id", ""), current.get("published", ""),
                     current.get("vulnStatus", "")])
    return rows, declared


def fetch_nvd() -> None:
    retrieved = now_iso()
    this_year = datetime.now(timezone.utc).year
    rows: list[list[str]] = []
    originals = []
    for year in range(2002, this_year + 1):
        url = NVD_FEED.format(year=year)
        data, _ = get(url)
        feed_rows, declared = reduce_nvd_feed(data)
        if declared != len(feed_rows):
            raise RuntimeError(f"{url}: parsed {len(feed_rows)} rows, feed declares {declared}")
        originals.append({"url": url, "sha256": sha256(data), "bytes": len(data),
                          "records": len(feed_rows)})
        rows.extend(feed_rows)
        print(f"  nvd feed {year}: {len(feed_rows)} records ({len(data)} bytes)")
    rows.sort()
    data = gzip_bytes(csv_bytes(["cve_id", "published", "vuln_status"], rows))
    rel = "nvd/nvd-cves-published.csv.gz"
    write_file(rel, data)
    save_entry(entry_for(
        rel, data, "https://nvd.nist.gov/vuln/data-feeds", "text/csv+gzip",
        "NVD data is a US Government work, public domain (see nvd.nist.gov/developers/terms-of-use)",
        "Reduced extract of the NVD CVE 2.0 JSON yearly bulk feeds: one row per CVE "
        "(id, published timestamp as given by NVD, vulnStatus incl. Rejected).",
        retrieved,
        original_url=[o["url"] for o in originals],
        original_sha256=[o["sha256"] for o in originals],
        original_bytes=[o["bytes"] for o in originals],
        reduction="stream each nvdcve-2.0-YYYY.json.gz for YYYY=2002..current, keep the "
                  "cve.id/cve.published/cve.vulnStatus fields of every record, check the "
                  "record count against the feed's totalResults, sort, write gzip CSV (mtime 0)",
    ))


def fetch_nvd_api() -> None:
    """Quarterly totalResults from the NVD API (reference construction), as a cross-check."""
    retrieved = now_iso()
    snapshot = datetime.now(timezone.utc)
    out = []
    for year in range(2016, snapshot.year + 1):
        edges = [f"{year}-01-01", f"{year}-04-01", f"{year}-07-01", f"{year}-10-01",
                 f"{year + 1}-01-01"]
        for q, (start, end) in enumerate(zip(edges, edges[1:]), 1):
            start_at = datetime.fromisoformat(start).replace(tzinfo=timezone.utc)
            if start_at > snapshot:
                break
            end_at = min(datetime.fromisoformat(end).replace(tzinfo=timezone.utc)
                         - timedelta(milliseconds=1), snapshot)
            qs = urllib.parse.urlencode({
                "resultsPerPage": 1,
                "pubStartDate": start_at.isoformat(timespec="milliseconds"),
                "pubEndDate": end_at.isoformat(timespec="milliseconds"),
            })
            for attempt in range(6):
                body, _ = get(f"{NVD_API}?{qs}")
                try:
                    total = int(json.loads(body)["totalResults"])
                    break
                except (ValueError, KeyError):
                    time.sleep(10 * (attempt + 1))
            else:
                raise RuntimeError(f"NVD API gave no JSON for {year}-Q{q}")
            out.append({"quarter": f"{year}-Q{q}", "pubStartDate": start_at.isoformat(),
                        "pubEndDate": end_at.isoformat(), "totalResults": total})
            print(f"  nvd api {year}-Q{q}: {total}")
            time.sleep(8.0)
    data = (json.dumps({"retrieved_at": retrieved, "api": NVD_API, "quarters": out},
                       indent=1) + "\n").encode()
    rel = "nvd/nvd-api-quarter-totals.json"
    write_file(rel, data)
    save_entry(entry_for(
        rel, data, NVD_API, "application/json",
        "NVD data is a US Government work, public domain",
        "Cross-check only (not read by derive): totalResults of the NVD CVE API 2.0 for each "
        "publication quarter (resultsPerPage=1, pubStartDate/pubEndDate), exactly the query "
        "the reference fetcher issued. Compiled from ~44 API replies.",
        retrieved,
    ))


def fetch_kev() -> None:
    retrieved = now_iso()
    data, ctype = get(KEV_URL)
    json.loads(data)
    rel = "kev/known_exploited_vulnerabilities.json"
    write_file(rel, data)
    save_entry(entry_for(
        rel, data, KEV_URL, ctype or "application/json",
        "CISA KEV catalog, US Government work, public domain (CC0 per cisa.gov KEV page)",
        "Raw CISA Known Exploited Vulnerabilities JSON feed.", retrieved))
    print(f"  kev: {len(data)} bytes")


def fetch_ossfuzz() -> None:
    retrieved = now_iso()
    data, ctype = get(OSSFUZZ_URL)
    rel = "oss-fuzz/all.zip"
    write_file(rel, data)
    save_entry(entry_for(
        rel, data, OSSFUZZ_URL, ctype or "application/zip",
        "OSV data: CC-BY 4.0 (osv.dev); OSS-Fuzz records per google/oss-fuzz-vulns",
        "Raw OSV OSS-Fuzz ecosystem archive (one OSV JSON record per file).", retrieved))
    print(f"  oss-fuzz: {len(data)} bytes")


def fetch_openssl() -> None:
    retrieved = now_iso()
    with tempfile.TemporaryDirectory() as tmp:
        dest = Path(tmp) / "release-metadata"
        commit = shallow_clone(OPENSSL_REPO, dest)
        files = [(f"secjson/{p.name}", p.read_bytes())
                 for p in sorted((dest / "secjson").glob("CVE-*.json"))]
    data = deterministic_tar(files)
    rel = "openssl/release-metadata-secjson.tar.gz"
    write_file(rel, data)
    save_entry(entry_for(
        rel, data, f"{OPENSSL_REPO}/tree/{commit}/secjson", "application/gzip",
        "openssl/release-metadata repository (Apache-2.0)",
        f"Every secjson/CVE-*.json CVE 5 record from openssl/release-metadata at commit "
        f"{commit}, byte-for-byte, in a deterministic tar.gz (sorted, mtime 0). "
        f"{len(files)} records.",
        retrieved, commit=commit))
    print(f"  openssl: {len(files)} records at {commit}")


def fetch_mozilla() -> None:
    import yaml  # acquisition-only dependency

    retrieved = now_iso()
    with tempfile.TemporaryDirectory() as tmp:
        dest = Path(tmp) / "fsa"
        commit = shallow_clone(MOZILLA_REPO, dest)
        files = [(str(p.relative_to(dest)), p.read_bytes())
                 for p in sorted((dest / "announce").rglob("*.yml"))]
    tar = deterministic_tar(files)
    rel_tar = "mozilla/foundation-security-advisories-announce.tar.gz"
    write_file(rel_tar, tar)
    save_entry(entry_for(
        rel_tar, tar, f"{MOZILLA_REPO}/tree/{commit}/announce", "application/gzip",
        "mozilla/foundation-security-advisories (MPL-2.0)",
        f"All announce/**/*.yml advisories at commit {commit}, byte-for-byte, deterministic "
        f"tar.gz. {len(files)} files.", retrieved, commit=commit))

    # Reduction identical to the reference fetcher's records(): year from the
    # `announced:` line (fallback mfsaYYYY in the path), announced date parsed
    # "%B %d, %Y" after stripping ordinals, one row per CVE key in `advisories`.
    rows = []
    unparsed = 0
    for name, payload in files:
        text = payload.decode("utf-8", "replace")
        announced = re.search(r"^announced:[^\n]*?(20\d{2})", text, re.M)
        if announced:
            year = int(announced.group(1))
        else:
            fallback = re.search(r"mfsa(20\d{2})", name)
            if not fallback:
                continue
            year = int(fallback.group(1))
        try:
            parsed = yaml.safe_load(text) or {}
        except Exception:
            unparsed += 1
            continue
        announced_text = str(parsed.get("announced") or "")
        plain = re.sub(r"(\d{1,2})(st|nd|rd|th)\b", r"\1", announced_text)
        try:
            announced_date = datetime.strptime(plain, "%B %d, %Y").date().isoformat()
        except ValueError:
            announced_date = ""
        for key in (parsed.get("advisories") or {}):
            if not str(key).startswith("CVE"):
                continue
            rows.append([name, year, announced_date, str(key)])
    data = csv_bytes(["advisory_file", "year", "announced", "cve"], rows)
    rel = "mozilla/announce-cve-mentions.csv"
    write_file(rel, data)
    save_entry(entry_for(
        rel, data, f"{MOZILLA_REPO}/tree/{commit}/announce", "text/csv",
        "mozilla/foundation-security-advisories (MPL-2.0)",
        "Reduced extract of the archived announce tarball (needs PyYAML, so done here, "
        f"not in derive): one row per advisory-CVE mention. {unparsed} YAML files failed "
        "to parse and were skipped, as in the reference fetcher.",
        retrieved, original_url=f"{MOZILLA_REPO}/tree/{commit}/announce",
        original_sha256=sha256(tar), original_bytes=len(tar),
        reduction="for each announce yml: year = first 20YY on the `announced:` line (else "
                  "mfsa20YY in the path, else skip); yaml.safe_load; announced date via "
                  "strptime('%B %d, %Y') after stripping st/nd/rd/th ('' if unparseable); "
                  "one row per key of `advisories` starting with 'CVE'"))
    print(f"  mozilla: {len(files)} files, {len(rows)} CVE mentions at {commit}")


def fetch_msrc() -> None:
    retrieved = now_iso()
    index_raw, ctype = get(f"{MSRC_API}/updates", accept="application/json")
    write_file("msrc/updates.json", index_raw)
    save_entry(entry_for(
        "msrc/updates.json", index_raw, f"{MSRC_API}/updates", ctype,
        "Microsoft Security Response Center CVRF API (public, no key; Microsoft terms of use)",
        "Raw MSRC CVRF v3.0 update index.", retrieved))
    index = json.loads(index_raw)
    docs = sorted(u["ID"] for u in index["value"]
                  if "Security Updates" in (u.get("DocumentTitle") or ""))
    manifest = []
    rows = []
    for doc_id in docs:
        url = f"{MSRC_API}/cvrf/{doc_id}"
        body, _ = get(url, accept="application/json")
        doc = json.loads(body)
        manifest.append({"id": doc_id, "url": url, "retrieved_at": now_iso(),
                         "sha256": sha256(body), "bytes": len(body)})
        n = 0
        for entry in doc.get("Vulnerability") or []:
            cve = entry.get("CVE") or ""
            cna = None
            for note in entry.get("Notes") or []:
                if note.get("Type") == 8:
                    cna = note.get("Title")
                    break
            title = (entry.get("Title") or {}).get("Value") or ""
            dates = [r["Date"][:10] for r in entry.get("RevisionHistory") or [] if r.get("Date")]
            rows.append([doc_id, cve, "" if cna is None else cna,
                         "1" if cna is None else "0",
                         "1" if title.startswith("Chromium:") else "0",
                         min(dates) if dates else ""])
            n += 1
        print(f"  msrc {doc_id}: {n} entries ({len(body)} bytes)")
    data = gzip_bytes(csv_bytes(
        ["doc_id", "cve", "cna", "cna_missing", "chromium_title", "first_revision"], rows))
    rel = "msrc/msrc-vulnerability-entries.csv.gz"
    write_file(rel, data)
    man = (json.dumps(manifest, indent=1) + "\n").encode()
    write_file("msrc/documents.json", man)
    save_entry(entry_for(
        "msrc/documents.json", man, f"{MSRC_API}/cvrf/", "application/json",
        "Microsoft Security Response Center CVRF API",
        "Manifest of every monthly 'Security Updates' CVRF document fetched (url, sha256, "
        "bytes); the documents themselves are too large to archive.", retrieved))
    save_entry(entry_for(
        rel, data, f"{MSRC_API}/cvrf/", "text/csv+gzip",
        "Microsoft Security Response Center CVRF API",
        f"Reduced extract of {len(docs)} CVRF documents (JSON): one row per Vulnerability entry.",
        retrieved, original_url="see msrc/documents.json (one URL per document)",
        original_sha256="see msrc/documents.json", original_bytes=sum(m["bytes"] for m in manifest),
        reduction="for each index entry whose DocumentTitle contains 'Security Updates': GET "
                  "/cvrf/<ID> with Accept: application/json; per Vulnerability entry keep CVE, "
                  "the Title of its Type-8 note (issuing CNA; '' and cna_missing=1 if none), "
                  "whether its Title starts with 'Chromium:', and the min RevisionHistory Date[:10]"))


import urllib.parse  # noqa: E402  (used by fetch_nvd_api)

STEPS = {"nvd": fetch_nvd, "nvd-api": fetch_nvd_api, "kev": fetch_kev,
         "ossfuzz": fetch_ossfuzz, "openssl": fetch_openssl, "mozilla": fetch_mozilla,
         "msrc": fetch_msrc}


def main(argv: list[str]) -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    wanted = argv or list(STEPS)
    failed = []
    for name in wanted:
        print(f"[{name}]")
        try:
            STEPS[name]()
        except Exception as exc:  # report and keep going
            print(f"  FAILED {name}: {exc}", file=sys.stderr)
            failed.append(name)
    if failed:
        print("failed: " + ", ".join(failed), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
