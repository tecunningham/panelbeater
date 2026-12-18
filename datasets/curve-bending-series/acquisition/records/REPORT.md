# records group: re-sourcing report

Ten slugs in curve-bending-series. Network step: `acquisition/records/fetch.py`, run
2026-12-14. Offline step: `derive/records.py` (stdlib only; `derive(src)` returns the
vendored cumulative-JSON shape for each slug). Archive: `sources/upstream/records/` (29 MB,
`sources.json` lists every file).

The construction logic comes from the reference clone's per-folder `figure.py` / `fetch.py`
and `lib/cumulative.py` (counts/events/remaining/staircase, x rounded to 4 dp, y exact).
`now` is the latest upstream date in each slug's archived data: the latest event, build or
commit date. For arXiv and Crossref the last period is still open, so `now` is the
retrieval date (2026-12-14) from sources.json. For GitHub the last quarter (2026-Q2) is
complete, so `now` is 2026.5. The vendored `now` was 2026.9309 for every slug.
`source_label` strings no longer say "vendored as <user csv>". Titles, subtitles and ylabels
are unchanged.

Hand-curated rows sit in `sources/upstream/records/annotations/*.csv`. Each row cites
original evidence (never the user's repo). `derive` checks every HTML/JSON quote against
the archived file. PDF quotes are checked by `fetch.py verify` (pdftotext); all 17 pass.

Blocked hosts: **web.archive.org** (egress policy, "Blocked by egress policy"). **fico.com**
(Incapsula bot wall; not circumvented). github.com API/codeload return 403, but `git clone`
and raw.githubusercontent.com work.

| slug | status | upstream | license |
|---|---|---|---|
| algorithms-cvrplib | rebuilt (exact) | galgos.inf.puc-rio.br/cvrplib/.../updates/?page=1..8 | public page, terms unstated |
| algorithms-enwik9 | rebuilt (series exact); tentative extended, partly hand-curated | prize.hutter1.net (http); mattmahoney.net/dc/text.html | public pages, terms unstated |
| algorithms-miplib | rebuilt-with-diffs | miplib.zib.de/news.html | (c) ZIB public page |
| algorithms-stockfish | rebuilt-with-diffs (upstream revisions + newer builds) | nextchessmove.com/dev-builds | public page, terms unstated |
| math-alphaevolve-records | transcribed (hand-curated; flagged) | arXiv 2506.13131, 2511.02864, 2601.05943, 1609.08000, 1901.09411, 1702.02631, 2201.05704; erich-friedman.github.io/packing/maxmin{,3}/ | arXiv per paper; Friedman pages terms unstated |
| math-frontiermath-open | rebuilt-with-diffs; dates hand-curated (flagged) | epoch.ai sitemap + 54 problem pages; Epoch substack, arXiv, Zenodo, roed314.github.io | Epoch pages CC BY 4.0 |
| math-optimization-constants | rebuilt-with-diffs (newer upstream) | github.com/teorth/optimizationproblems @13dfdb3d (2026-12-14) | per repo LICENSE |
| output-arxiv | rebuilt (exact except open month) | arxiv.org/stats/get_monthly_submissions | public statistics |
| output-crossref | rebuilt-with-diffs (live API drift) | api.crossref.org/works rows=0 per created year (no mailto sent) | Crossref metadata, CC0 |
| output-github-pushes | rebuilt (exact) | raw.githubusercontent.com/github/innovationgraph/main/data/git_pushes.csv | CC0-1.0 |

## Per slug

**algorithms-cvrplib.** The fetch.py parser runs on the 8 archived update pages. Page 9+
echoes page 8, so paging stops there. Result: 23/23 points, identical (max abs diff 0). `now`
is the latest log entry (2026.9473).

**algorithms-enwik9.** The series is parsed from the prize page's enwik9 record table: 8/8
points, identical. The "pre-prize" baseline row is included, as in the vendored series.
Tentative = awarded rows plus pending entries, in date order (the reference construction).
Pending entries are judgment, so they live in `annotations/enwik9_pending.csv` (6 rows, each
with status and total quotes verified against the LTCB page). The first 9 tentative points
are identical to vendored. 5 points are new pending entries (Sep 27 to Dec 8, 2026), down to
92.377889 MB. Judgment calls:
- cmix-lex-transformer lexth11c (99,313,750 bytes) is kept although it does not undercut zmix.
- Withdrawn "cmix-neif-pre*" versions and "not eligible" entries are excluded.

**algorithms-miplib.** The reference had a hand-classified CSV. It is replaced by a regex
classifier that applies the folder's documented Method rules to the News Log:
- categories are made disjoint for "N improved, of which F first known / O optimal";
- open-to-hard/easy status changes count as first feasible, minus any stated as
  infeasible/unbounded;
- "previously tagged infeasible was found feasible" counts as first feasible;
- "marked as optimal" counts as status-only.

Scope stays at releases from 2019-08-26 (solufile 8) onward, as vendored. That scope is a
judgment call: the 2018–mid-2019 releases also state counts.

Result: 31/31 points with identical dates. 28 of 30 releases match exactly. Two releases
differ, so the final total is 828 vs 823 (+5):
- **solufile 36** (2026-01-26, "2 instances updated from open to hard") gives 2; the vendored
  CSV has 0.
- **solufile 37** (2026-09-24, "3 instances updated from open to hard") gives 3; the vendored
  CSV has 0.

The vendored zeros were a curator choice that conflicts with the folder's stated rule. To
restore them, add an override CSV.

**algorithms-stockfish.** The fetch.py regex runs on the archived page (HTML-unescaped,
first occurrence of each sha, upstream order kept). Result: 2851 points vs 2823.
- Upstream back-filled 6 builds from 2010–11. That shifts positional alignment after row 17;
  the matched-index max abs diff of 8.97 Elo is that shift, not a value change.
- It re-tested 2026-12-06 builds (1 vendored value replaced, 4 added).
- 19 builds are dated after 2026-12-07, the newest 2026-12-13. Latest y is 155.61 (was 152.6).

**math-alphaevolve-records.** The reference series is a hand-researched literature table
for problems 6.5, 6.7, 6.48, 6.49 and 6.50 (record steps counted by year). Every step is now
a row in `annotations/alphaevolve_record_steps.csv` with an evidence URL and quote, checked
against archived arXiv PDFs/abstract pages and Friedman pages. Result: the first 23 points
are identical; total is 23 steps vs 22. One step is new: 6.50(2,16) "Found by Ryan Chi and
d/dx in September 2026" (Friedman maxmin page). `now` is 2026.9583 (Dec 2026, the latest
"Found by" date on the archived Friedman pages). Flagged rows (verified=no/partial):
- 6.5 step 1 (Motzkin–Ralston–Selfridge, 1956) is known only from Guy's UPINT C17, which is
  not archived.
- 6.48 step 0 (Cantrell, July 2006): Friedman's heiltri page is now 404 and Wayback is blocked.
- 6.50(2,16) step 2 (FICO Xpress): the value is confirmed by arXiv:2601.05943, but the "2025"
  date rests on the FICO blog (blocked). If that date cannot be confirmed, it moves to 2026.

**math-frontiermath-open.** Status chips are parsed mechanically from all 54 sitemap pages.
`derive` fails if any solved page lacks an annotation row. Solve dates are in
`annotations/frontiermath_solve_dates.csv`, each with a quote verified in an archived page.
The Hadamard date comes from the X status id linked on the page, decoded as a snowflake
timestamp in derive. Result: 13 dated solves vs 10. Two pages remain undated and omitted, as
before: explicit-deformations and genus-2-rational-points (the latter now names GPT-6 Astra
but still gives no date). Diffs:
- Three solves are new since the vendored snapshot: condorcet-winning-sets 2026-11-20,
  chowla-cosine 2026-11-26, smooth-poincare-4d 2026-12-04.
- inverse-galois is dated **2026-08-09**, the arXiv:2608.08538 v1 submission. The vendored
  date was 2026-08-11.
- q2-absolute-galois 2026-06-09 rests on Roe's account ("asked Fable on its June 9 release…
  came back overnight"), so the solve could be June 10.

**math-optimization-constants.** The reference parser is ported verbatim and run on the
tarred constants/*.md (reduced extract) at main HEAD. Check: on the clone at upstream commits
of 2026-12-07 (e.g. 72cebe9193), the port reproduces the vendored bounds CSV row-for-row
(1319 rows, identical record flags and years). At HEAD 13dfdb3d (2026-12-14) upstream has
1548 rows on 143 pages. Very active merging since Dec 8 gives 1159 record steps vs 966. The
first 3 points are identical; after that, newly inserted earlier-year steps shift the
positional alignment. The final x is 2026.0 in both.

**output-arxiv.** The first 426 points are identical. Only the open month differs: Dec 2026 is
19,038 submissions (was 6,322 at the earlier read), capped at 2026-12-14. The download no
longer carries a historical_delta column; it was unused anyway.

**output-crossref.** 17 rows are fetched again from the live API. Past years have drifted
down by 22 to 21,781 per year (deletions/merges upstream). 2026 year-to-date is 12.95M (was
12.61M). Max abs diff on matched cumulative points is 0.054M (rel 4e-4).

**output-github-pushes.** Sum over economies, EU aggregate row excluded: 27/27 points
identical.
