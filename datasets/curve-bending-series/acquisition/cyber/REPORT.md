# cyber group: re-sourcing report

Archived inputs live in `sources/upstream/cyber/`, with one `sources.json` entry per file. They were all
retrieved 2026-12-14. `acquisition/cyber/fetch.py` downloads them again, and
`derive/cyber.py` rebuilds the six cumulative JSONs offline using only the standard library.
Running `python3 derive/cyber.py` prints the comparison below, and its output is deterministic (two runs gave identical output).

Construction follows `problems/cyber-*/fetch.py` + `figure.py`, `lib/cumulative.py`
(`counts_chart`/`write_sidecar`) and `lib/dates.py` (`period_bounds`, year fractions) in the
reference repo. `lib/credits.py` is not needed, because it only splits counts into AI, fuzz and other bands,
and the cumulative JSON does not carry those bands. `now` is set per slug to the latest date in the archived upstream data.
The final partial period is capped at that date, where the vendored files used the reference AS_OF date 2026-12-07 (x=2026.9309).
So every slug's last point moves, by design. All other metadata keys (title, subtitle, ylabel, kind, better, ylog,
source_label, source_url) are identical to the vendored files.

| slug | status | vendored last (x, y) | derived last (x, y) | completed periods |
|---|---|---|---|---|
| cyber-nvd-disclosed | rebuilt | 2026.9309, 364917 | 2026.9391 (2026-12-10), 370011 | 44/44 identical |
| cyber-kev-exploited | rebuilt | 2026.9309, 1814 | 2026.9418 (2026-12-11), 1826 | 21/21 identical |
| cyber-oss-fuzz | rebuilt-with-diffs | 2026.9309, 4048 | 2026.8871 (2026-11-21), 4050 | 26/27 identical; 2026-Q3 +2 |
| cyber-openssl | rebuilt-with-diffs (newer upstream) | 2026.75, 273 | 2026.9144 (2026-12-01), 313 | 67/68 identical; 2026-Q3 +24, one Q4 point added |
| cyber-firefox | rebuilt | 2026.9309, 2708 | 2026.9336 (2026-12-08), 2832 | 42/42 identical |
| cyber-microsoft | rebuilt-with-diffs | 2026.9309, 14125 | 2026.9391 (2026-12-10), 15455 | 123/124 identical; 2026-11 −1 |

## cyber-nvd-disclosed: rebuilt
- Upstream: NVD CVE 2.0 yearly bulk feeds `https://nvd.nist.gov/feeds/json/cve/2.0/nvdcve-2.0-YYYY.json.gz`,
  2002–2026, about 250 MB gzipped. The 2026 feed alone unzips to about 650 MB. Each feed's url, sha256 and bytes are recorded.
  - These are reduced to `nvd/nvd-cves-published.csv.gz`, with one row per CVE: id, published, vulnStatus. That gives 444,338 rows, and the parsed count matched each feed's `totalResults`.
- Also archived as a cross-check only: `nvd/nvd-api-quarter-totals.json`. It holds the reference construction itself, i.e. NVD API 2.0
  `totalResults` per publication quarter, fetched without a key (8 s between calls).
- License: US Government work, public domain.
- Comparison: all 44 completed quarters (2016-Q1..2026-Q3) are identical to the vendored values, max |dy| = 0.
  - The feed-derived quarters also equal the API totals for every quarter except 2026-Q4. There the feeds (generated 2026-12-10) have 44,223 and the live API (2026-12-14) has 46,082.
  - The last point is 2026-12-10, where the vendored file has 2026-12-07.
- Judgment calls:
  - Rejected CVEs are counted (19,503 overall), because the reference API query had no `noRejected` filter. The exact match confirms this.
  - Published timestamps are bucketed as NVD gives them (UTC).

## cyber-kev-exploited: rebuilt
- Upstream: `https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json`, archived raw
  (catalogVersion 2026.12.11, 1,826 entries). License: US Government work / public domain.
- `now` is the feed's `dateReleased` (2026-12-11). Quarters run 2016-Q1 through the current quarter, with the leading
  zero quarters trimmed, which makes 2021-Q4 the first.
- Comparison: the 21 completed points are identical. In 2026-Q4, 12 more additions appear after 2026-12-07 (1814 → 1826).

## cyber-oss-fuzz: rebuilt-with-diffs
- Upstream: `https://osv-vulnerabilities.storage.googleapis.com/OSS-Fuzz/all.zip`, archived raw (3.2 MB, 4,317 records).
  License: OSV data CC-BY 4.0.
- Rule, as in the reference: keep records whose id is `OSV-YYYY-*` with YYYY ≥ 2020, and bucket them by `published` quarter, using only quarters that occur.
  `now` is the latest `published` date, 2026-11-21, which is earlier than the vendored cap of 2026-12-07.
- Comparison: identical through 2026-Q2. The cumulative total at the end of 2026-Q3 is 4020, against 4018 vendored. That means 2 records published in Q3 2026 are in
  today's archive but were not in the vendored snapshot, presumably published late or re-dated. The final point is 4050 at 2026-11-21, against 4048 vendored at 2026-12-07.

## cyber-openssl: rebuilt-with-diffs (newer upstream)
- Upstream: `openssl/release-metadata`, `secjson/CVE-*.json` at HEAD `a96fff9d2ca0c010191bd94e075ce2bef05064b9`.
  The reference pinned `597a9a75…`, a 2026-08-05 snapshot. The 313 records are archived byte-for-byte in a deterministic tar.gz. License: Apache-2.0.
  - The repo was fetched by shallow `git clone`, because the GitHub tarball endpoint is blocked by this environment's proxy.
- Rule: one CVE per record, dated by `containers.cna.datePublic`, counted per quarter that occurs. `now` is the latest datePublic, 2026-12-01.
- Comparison: identical through 2026-Q2, i.e. the first 67 steps.
  - 2026-Q3 now has 25 disclosures instead of 1 (cumulative 297 vs 273), because the vendored snapshot stopped at 2026-08-05.
  - A 2026-Q4 point was added (cumulative 313).
  - This is newer upstream data, kept as the brief requires. The Aisle blog URLs in the reference fetcher only matter for AI attribution, so they are not used.

## cyber-firefox: rebuilt
- Upstream: `mozilla/foundation-security-advisories`, `announce/**/*.yml` at HEAD `350733a0a0e55ccf9dd63a4b81e24a5dcb6c249d`
  (638 files), archived byte-for-byte in a deterministic tar.gz. It was fetched by git clone for the same proxy reason as OpenSSL. License: MPL-2.0.
- YAML parsing needs PyYAML, so `fetch.py` reduces the tarball to `mozilla/announce-cve-mentions.csv` with the reference
  fetcher's exact logic: advisory file, announced year, parsed announced date and CVE, giving 8,448 mentions. The derive step reads that CSV.
- Rule: count distinct (announced-year, CVE) pairs, dated by the earliest parseable announcement and counted per quarter that occurs.
  Undated pairs are dropped from the line, as in the reference. `now` is 2026-12-08.
- Comparison: all 42 completed points are identical. 2026-Q4 adds 124 more CVEs through 2026-12-08, from 2708 to 2832.

## cyber-microsoft: rebuilt-with-diffs
- Upstream: MSRC CVRF API v3.0 (public, no key).
  - `msrc/updates.json` is the raw index.
  - All 132 monthly documents whose `DocumentTitle` contains "Security Updates" were fetched as JSON. They total about 365 MB, so they are listed in `msrc/documents.json` (url, sha256, bytes)
  and reduced to `msrc/msrc-vulnerability-entries.csv.gz`, with one row per Vulnerability entry: doc, CVE, Type-8 CNA note,
  Chromium-title flag and earliest revision date.
  - License: Microsoft terms of use for MSRC API data.
- Rule:
  - Count CVE-* entries whose CNA note is "Microsoft", or which have no CNA note.
  - Exclude titles starting with "Chromium:" and entries with no revision dates.
  - Date each CVE by its earliest revision across all documents, and count per month that occurs.
  - `now` is the latest such date, 2026-12-10.
- Comparison: 123 of 124 completed points are identical. The cumulative total at the end of 2026-11 is 14120, against 14121 vendored. One CVE that the vendored snapshot dated to
  November is now dated later or excluded, presumably because of a revision or CNA-note change upstream. December 2026 is much larger: 1,335 CVEs through 2026-12-10 against 4 through 2026-12-07,
  because the December Patch Tuesday (2026-12-08) falls after the vendored snapshot.

## Failures
None. The two GitHub repos could not be downloaded as codeload tarballs from this environment (proxy 403). A shallow `git clone`
worked, and `fetch.py` uses that.
