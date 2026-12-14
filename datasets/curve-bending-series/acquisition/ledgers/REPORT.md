# ledgers: rebuild report

Group `ledgers` covers ten hand-compiled ledgers that had no fetch script in the reference repository:
algorithms-cifar10, algorithms-gurobi, integer-factorization, math-hilbert, math-landau, math-millennium,
math-smale, math-sphere-packing, math-sums-autoconvolution, matrix-omega.

## How it is built

- `acquisition/ledgers/fetch.py` archives the original documents under `sources/upstream/ledgers/docs/`:
  - Wikipedia pages through the MediaWiki API at pinned revision ids (the wikitext, refs included).
  - GitHub READMEs at pinned commits, fetched from raw.githubusercontent.com.
  - Git histories, cloned anonymously with `git clone --bare`. Each is reduced to a JSON extract
    (`docs/git_*.json`) holding every commit and tag where the record lines of the README changed. The reduction
    is recorded in sources.json.
  - arXiv listing pages, plus the CC BY PDFs with a pdftotext `.txt` next to each.
  - arXiv PDFs under the non-exclusive licence. These get only a short quoted excerpt (`*.excerpt.txt`), with the
    original sha256 and byte count recorded.
  - Clay Mathematics Institute pages and statements, Gurobi newsroom press releases, the caramba/CADO
    announcements, the Cognition and saweis blog posts, Fulcrum, the Lean blog, Tao's blog, Zenodo and AFP.
  - Documents that could not be fetched are recorded in `sources.json` as `UNFETCHED/...` entries with the
    error.
  - Total size is about 20 MB.
- `sources/upstream/ledgers/<slug>.csv`: one ledger per slug, transcribed by hand from those documents.
  - Every row has `location`, `evidence` and `verified` (`yes` / `partial` / `no`), plus `verify_note`.
    `evidence` is one or more `docs/<file>::<verbatim quote>` items joined by ` || `.
  - `derive/ledgers.py` normalizes the document and checks every quote before building:
    - HTML is converted to text, Wikipedia JSON to wikitext, and PDFs are read from their `.txt`.
    - Quotes prefixed `raw:` are matched against the raw file.
    - Normalization covers NFKC, quote and dash styles, whitespace and case.
  - A quote that is missing raises an error. All quotes in all ten ledgers currently pass.
  - Rows enter a chart only if `include` is `yes` (where that column exists) and `verified` is not `no`.
- `derive/ledgers.py` is offline, deterministic and stdlib-only.
  - It builds the vendored `sources/<slug>.json` format with the logic of the reference `lib/cumulative.py`
    (staircase / events / ledger_remaining) and `lib/dates.py` (year_fraction), with x rounded to 4 places.
  - `python3 derive/ledgers.py` verifies the evidence and prints a comparison against the vendored files.
- `now` = 2026.9309: `lib/cumulative` writes `lib/dates.NOW` for its AS_OF_DATE 2026-12-07 into every sidecar,
  and we match that. Using the retrieval date (2026-12-14) would give 2026.95.
- `source_label` / `source_url` now name the original documents (Wikipedia permalinks `?oldid=REV`, arXiv
  listings, the Gurobi newsroom, claymath.org) instead of the reference repo's CSV names.
- Licenses:
  - Wikipedia: CC BY-SA 4.0.
  - arXiv 2511.02864 and 2606.13313: CC BY 4.0, archived whole.
  - arXiv 2312.10026 and 1105.3779: arXiv non-exclusive licence, excerpt only.
  - Other arXiv listings, press releases, blogs and Clay pages: publisher copyright, archived for provenance.
  - GitHub READMEs and git extracts: each repository's license (MIT for airbench and hlb-CIFAR10).
  - Zenodo record: CC BY. AFP entry: BSD.

Proxy and host failures, all recorded as `UNFETCHED` entries and not retried or routed around:

| Host | Result |
|---|---|
| github.com HTML and api.github.com | 403 "GitHub access to this repository is not enabled for this session". Anonymous git and raw.githubusercontent.com work. |
| web.archive.org | ws_closed_mid_exchange |
| lists.gforge.inria.fr (cado-nfs-discuss, 2019-12) | 502 connect_unreachable |
| mersenneforum.org | 403 |
| myrtle.ai "How to train your ResNet" | 404 |
| old gurobi.com whats-new-1x-0 pages | 404, or redirect to 14.0 |
| x.com | login required |

## Per slug

### algorithms-cifar10: rebuilt-with-diffs

**Sources**
- hlb-CIFAR10 README at tags v0.1.0–v0.7.0, plus tag dates from the git extract.
- KellerJordan/cifar10-airbench README history (git extract, pinned README 4c1b6d1).
- arXiv:2404.00498.
- hiverge/cifar10-speedrun README history (git extract, pinned 06c6072).
- Fulcrum "Fable" CIFAR speedrun write-up.

**Comparison:** 12 vendored points against 18 derived; 3 identical (18.1 s on 2022-12-29, 2.59 s on 2024-11-10,
1.828 s on 2026-07-09). Max |dy| on shared x is 0.09.

**hlb-CIFAR10 values (v0.2.0–v0.7.0)**
- The vendored exact times (12.31, 9.91, 7.68, 6.98, 6.84, 6.29) came from GitHub release notes. Those notes are
  unreachable (403), and vendored values may not be used as data.
- The derived steps therefore use the bound each tagged README states: 12.38, 10, 7 and 6.3 s. These rows are
  `verified=partial`.
- v0.4.0 and v0.6.0 are excluded (`include=no`) because the README bound did not change. This removes the
  vendored 7.68 and 6.84 points.

**airbench**
- 3.29 s is dated to arXiv v1, 2024-03-30. Vendored used 2024-04-05, the v2 date. The README showed 3.29 from
  2024-03-20.
- New point: 3.09 s on 2024-08-11 (airbench94_compiled commit).
- 2.73 s is dated by its commit, 2024-09-27. Vendored had 2024-07-15, which no fetched document supports.
- New point: 2.67 s on 2024-09-29.
- 2.66 s is excluded because the same day's 2.59 s superseded it 15 minutes later.

**Hiverge**
- The vendored single point (1.99 s on 2025-10-15) is replaced by every strict improvement in the README
  history: 2.09, 2.055, 2.03, 2.016, 2.015, 1.99 (2025-10-16) and 1.98 (2025-10-17).
- Judgment call: these are dated by commit date. When the repository became public could not be checked (the
  blog and X are unreachable), so the rows are `verified=partial`.

**Excluded rows**
- Page 2018 (26 V100-seconds): different hardware, and the date is unverifiable. Kept as `include=no`.

### algorithms-gurobi: rebuilt-with-diffs

**Sources:** Gurobi newsroom press releases for 10.0–14.0, each linked per row in `source_url`, plus the What's
New page. Each value is the MIP/MILP speed-up in the "overall" column, measured against the previous major
version.

**Comparison:** 5 vendored points against 6 derived; 4 identical.

**v13 (2025-11-18):** the factor is 1.082 (MIP 8.2%). Vendored used 0.6%, which is the LP row of the same table.

**v14 (2026-11-17):** new point at 1.26 (MIP 26%). The 14.0 release reports a single "average speed-up" column,
not the earlier overall / >100 s columns, so comparability with earlier releases is noted.

**Cumulative result:** the 2025 level is 1.5018 (vendored 1.3963) and the 2026 level is 1.8922.

**`source_url`:** changed from the dead `whats-new-gurobi-10-0` page to the 10.0 press release.

### integer-factorization: rebuilt-with-diffs

**Sources**
- Wikipedia "RSA numbers", rev 1386368002 (table plus per-number sections).
- caramba RSA-240/DLP-240 and RSA-250 announcements.
- Cognition RSA-260 post.
- Stephen Weis RSA-896 post.
- Wikipedia SHA-1 (SHAttered row, not charted).

**Comparison:** 13 vendored points against 15 derived; 12 identical.

**RSA-240:** dated 2019-11 (2019.875). Wikipedia says "November 2019" in both its table and its section.
- Vendored used 2019-12-02, the date of a mailing-list post that is unreachable (502).
- The caramba text carries no date. The RSA-250 announcement says "DLP-240 record announced in December
  2019".

**Added since the vendored snapshot**
- RSA-260 (260 digits) on 2026-09-03, by Eric Lu / Cognition with Devin.
- RSA-896 (270 digits) on 2026-09-19, by S. Weis with Claude.

**RSA-270 (2026-11-12):** `verified=partial`. The only source is Wikipedia, and the mersenneforum citation
returned 403. It is not a new digit record.

### math-hilbert: rebuilt-with-diffs

**Source:** Wikipedia "Hilbert's problems", rev 1390720774, status table. The ledger has 28 rows; the unpublished
24th problem is excluded.

**Comparison:** 13 vendored resolved points against 14 derived; 12 identical.

**Changes in the resolved series**
- Problem 14 is dated 1958, where vendored had 1959. Wikipedia: "... r=19, 4 in 1958."
- Problem 15 is now resolved in 2020. Vendored had it contested; Wikipedia marks it {{Yes}} for "1953–2020", and
  the ledger uses the end of that span.

**New tentative line:** 16 points, from two claimed rows.
- 6b in 2025: Deng–Hani–Ma, arXiv 2503.01800. Wikipedia marks it claimed / partial; vendored had it contested.
- 8a in 2026: Alpöge's Riemann hypothesis claim.

**Other statuses:** 1, 2, 5, 8c and 13 contested; 4 and 23 vague; the rest open.

### math-landau: rebuilt (identical)

**Source:** Wikipedia "Landau's problems", rev 1357581813: "As of 2026, all four problems are unresolved."

**Comparison:** 1/1 point identical.

### math-millennium: rebuilt (identical)

**Sources:** Clay Mathematics Institute problem pages, the 2026-09-11 Navier–Stokes statement and the 2026-12-04
Millennium Prize update. Both claims are still "Active" under the CMI rules, which require at least two years
after publication.

**Statuses**
- Poincaré: resolved 2003.
- Navier–Stokes: claimed 2026 (OpenAI, 2026-09-08).
- Riemann hypothesis: claimed 2026.
- The other four: open.

**Comparison:** series 2/2 and tentative 4/4 identical.

### math-smale: rebuilt-with-diffs

**Source:** Wikipedia "Smale's problems", rev 1388223030 (19 rows), plus the openai/math LP preprint, Tao's
2026-11-20 post, Zenodo 21514514 and the AFP Jacobian_Counterexample entry for the cited claims.

**Comparison:** resolved series 6/6 identical. Tentative line: 7 vendored points against 9 derived.

**New claimed rows (2026)**
- Problem 1: Riemann hypothesis.
- Problem 15: Alpöge–Buckmaster, unforced Navier–Stokes.
- Vendored had only problem 9 (linear programming) as claimed.

**Problem 18:** now open. Wikipedia: "Unresolved"; vendored had it contested.

**Problem 16:** kept resolved in 2026 with `verified=partial`. The Lean and Isabelle verifications exist, but
Wikipedia marks it {{partial}}.

**`source_url`:** now the Wikipedia permalink.

### math-sphere-packing: rebuilt-with-diffs

**Sources**
- arXiv:2312.10026 introduction (excerpt).
- arXiv:2606.13313, Aubrun 2026 survey (CC BY, archived).
- arXiv listings 1105.3779, 2312.10026, 2504.05042 and 2606.05105.

**Comparison:** 9 vendored points against 10 derived; 9 identical.

**Added:** Abuya–Gargava–Zhao (arXiv 2606.05105, 2026-06-03). It improves on Klartag by a log log N factor along
an infinite sequence of dimensions. Aubrun describes the argument as AI-generated.

**Judgment call:** Klartag stays dated 2025 (arXiv v1), although Aubrun cites the 2026 journal version.

### math-sums-autoconvolution: rebuilt (values identical)

**Source:** every value is in arXiv:2511.02864 (CC BY, pdftotext), Problems 6.3 and 6.44 and the bibliography.

**Comparison:** C_6.3 4/4 and C_6.44 8/8 identical.

**Notes**
- Reference [306] is Fan Zheng (arXiv:2506.01896). The vendored note called its authorship unconfirmed.
- The paper does not tie 0.88922 to a specific reference. It is dated 2010 from the Matolcsi–Vinuesa work the
  problem cites, and marked `verified=partial`.

### matrix-omega: rebuilt (identical)

**Source:** Wikipedia "Computational complexity of matrix multiplication", rev 1390928938, timeline table (16
rows). The 2024 and 2026 rows are cross-checked against the arXiv 2404.16349v1 and 2608.16884 listings.

**Comparison:** 16/16 points identical.

**Notes**
- The vendored citation, "Matrix multiplication algorithm#Sub-cubic", gives no chronology and still states
  2.371339 as the best bound, which is stale.
- 2404.16349 v3 (2026-08-19) now quotes 2.371177.
- The 2026 row (Dupont et al. with AlphaEvolve) is credited `ai`.

## Dropped rows

No row with a value in a chart was dropped for lacking a traceable original. Rows kept in the ledgers but
excluded from the charts:
- CIFAR: Page 2018, hlb v0.4.0, hlb v0.6.0, airbench 2.66 s, Hiverge 2.095 s.
- Non-record rows in the factorization ledger: DLP-240, SHAttered, and RSA numbers that set no digit record.

## unconfirmed_supplements.json (read only, not edited)

**math-millennium**
- Navier–Stokes, 2026-09-08: traces to the OpenAI blog and the Clay statement of 2026-09-11.
- Buckmaster & Alpöge unforced claim, Nov 20: traces to Tao's blog post of 2026-11-20.
- Riemann hypothesis, 2026-11-20:
  - "17.4M-line": the Lean blog says "17 million lines". The 17.4M figure was not found in any fetched
    original.
  - "certified by Lean FRO and Mathlib Initiative (Nov 21)": traces to the Lean blog of 2026-11-21 ("We hereby
    certify").
  - Clay update of Dec 4: traces.
  - "≥2-year review": traces to the CMI rules, item (ii).

**math-smale**
- Riemann hypothesis as problem 1: traces to Wikipedia "Smale's problems" (marked partial).

**math-hilbert**
- 6b, Deng–Hani–Ma, March 2025: traces to Wikipedia and arXiv 2503.01800.
- "Fields Medal July 2026": the Clay 2026 Fields news mentions Yu Deng.
- 8a via the Riemann hypothesis: traces as above.
