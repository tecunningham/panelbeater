# forecast-skill — group `other` (sport, elections, epidemiology, medicine/clinical ML)

## Slugs owned (31)

sport: `sport-football-odds-brier`, `sport-football-closing-brier`, `sport-nba-brier`, `sport-nfl-brier`, `sport-spi-brier`
elections: `elec-generic-ballot`, `elec-sengov-polling-avg`, `elec-polling-error-us`, `elec-polling-error-world`,
`elec-us-pres-gallup`, `elec-us-pres-rcp`, `elec-us-pres-aapor`
epidemiology: `epi-covid-relwis-1wk`, `epi-covid-relwis-4wk`
medicine: `med-mimic3-ihm-all`, `med-physionet2012-auc-all`, `med-physionet2012-rerun-2026`, `med-ehrshot-operational-all`,
`med-ehrshot-rerun-2026`, `med-cardiac-ad2016-auroc`, `med-cardiac-ad2016-calib`, `med-cvd-kpsc-pce-prevent`,
`med-cvd-qr4-england-women40`, `med-cvd-thin-men`, `med-cvd-thin-women`, `med-icu-keegan2012-auroc`,
`med-icu-keegan2012-brier`, `med-icu-kuzniewicz2008-auroc`, `med-sepsis-raith-icu`, `med-sepsis-seymour-icu`,
`med-sepsis-seymour-nonicu`

## Files

- `acquisition/other/fetch.py` — network step (needs `requests`; `pyarrow` only for the Papers-with-Code parquet cut).
  `python3 fetch.py` runs every family and then `verify` (checks each transcription against its document).
- `sources/upstream/other/` — archived files + `sources.json` (`files`, `authored_files`, `not_archived` = documents
  hashed but not archived, `failures`). 22 archived files, 6.2 MB (see "Size reduction").
- `sources/upstream/other/transcriptions.csv` — 99 hand-transcribed values (paper tables/abstracts/AAPOR report), each
  with document, page/table location and a verbatim quote; `fetch.py verify` found 99/99 quotes in the document text
  (`transcriptions_verified.txt`).
- `derive/other.py` — offline, stdlib only. `derive(src)` returns slug -> object in the `DATA.series` structure
  (metadata copied verbatim into `SERIES_META`; points `{credit, fitted, label, t, url, y}` computed; `t` = decimal year
  rounded to 4 like the page). `python3 derive/other.py` prints the comparison below. A slug whose upstream is missing
  is omitted from the result.

## Summary

| status | n | slugs |
|---|---|---|
| rebuilt, identical to vendored (all fields) | 9 | sport-football-odds-brier, sport-football-closing-brier, elec-sengov-polling-avg, elec-polling-error-us, elec-us-pres-gallup, elec-us-pres-rcp, epi-covid-relwis-1wk, epi-covid-relwis-4wk, med-physionet2012-auc-all |
| transcribed, identical to vendored | 16 | elec-us-pres-aapor and every med-* except med-physionet2012-auc-all and med-sepsis-seymour-nonicu |
| rebuilt-with-diffs | 3 | elec-generic-ballot (2026 row 5.4 vs 5.3), elec-polling-error-world (3 labels), sport-nba-brier (69 of 77 seasons) |
| transcribed-with-diffs | 1 | med-sepsis-seymour-nonicu (LODS point dropped) |
| failed | 2 | sport-nfl-brier, sport-spi-brier (web.archive.org unreachable) |

25 of the 29 returned series are byte-identical to the vendored objects (metadata and every point).

## Per slug

### Sport
- **sport-football-odds-brier** — rebuilt, 24/24 points, max |diff| 0. football-data.co.uk season CSVs
  `mmz4281/{yyzz}/{E0,D1,I1,SP1,F1}.csv`, 2002-03..2025-26 ("free to use", notes.txt). Brier from B365H/D/A normalised
  inverse odds; match counts also identical. Upstream also has the 2026-27 season in progress; excluded by the rule
  "season complete (>= 1,700 played matches)".
- **sport-football-closing-brier** — rebuilt, 13/13, max |diff| 0. PSCH/D/A. Season used only if >= 90% of played
  matches carry the closing odds; this reproduces the vendored exclusion of 2025-26 (only 898 matches with Pinnacle
  closing odds).
- **sport-nba-brier** — rebuilt-with-diffs: 69 of 77 points. The 1946-47..2014-15 seasons are computed from
  FiveThirtyEight's own GitHub file `fivethirtyeight/data/nba-elo/nbaallelo.csv` (CC BY 4.0; `forecast` column, NBA+ABA,
  one row per game via `_iscopy==0`): all 69 values and game counts identical to vendored; only `url` differs (GitHub
  instead of Wayback). The 8 seasons 2015-16..2022-23 need `nba_elo.csv`, which exists only as a Wayback snapshot:
  **failed** (see below). derive uses the Wayback file automatically if a later fetch archives it.
- **sport-nfl-brier** — **failed**. Only source is `web.archive.org/web/2024id_/https://projects.fivethirtyeight.com/nfl-api/nfl_elo.csv`
  (the GitHub repo never contained the CSV; checked its full history). Proxy: `web.archive.org:443 — ws_closed_mid_exchange
  (the tunnel to the egress proxy closed before the exchange completed)`, every attempt (curl and requests, several
  snapshot timestamps). archive.org's availability API works and lists a 2025-03-06 snapshot, but web.archive.org itself
  is unreachable from this session. Computation code is in derive (2*(elo_prob1-home_win)^2, ties 0.5; tested on a
  synthetic file).
- **sport-spi-brier** — **failed**, same reason (`soccer-api/club/spi_matches.csv` Wayback only).

### Elections
- **elec-generic-ballot** — rebuilt-with-diffs. 1998-2022: 538 `raw_polls.csv` (CC BY 4.0), `House-G-US` polls with
  `time_to_election <= 21`, |mean margin_poll − margin_actual| — 13/13 identical (incl. n per cycle). 2026 (unfitted,
  as vendored): RCP final average D+8.8 (52.1−43.3) from Wikipedia's GenericBallotAgg table (CC BY-SA, raw wikitext
  archived) vs the national House vote from The Green Papers Nationwide Overview, now D+14.17 (67,062,604 D vs 50,136,411 R
  of 119,472,298) → **5.4** vs vendored 5.3 (vendored read the page on 2026-12-05 at D+14.13). Upstream count is newer;
  kept. Max |diff| 0.1 (rel 1.9%).
- **elec-sengov-polling-avg** — rebuilt, 14/14 identical. raw_polls `Sen-G`/`Gov-G`, DEM-vs-REP, November elections of
  even cycles, >= 3 polls in last 21 days, race mean vs result, mean |error| per cycle (this filter reproduces the
  vendored race counts exactly, e.g. excluding runoffs/specials not held in November). 2026: mean |error| of the 27
  Senate/governor rows of Pew's table (HTML archived; Pew allows reuse with attribution) = 4.37, identical.
- **elec-polling-error-world** — rebuilt-with-diffs (labels only). Jennings & Wlezien replication data, Harvard Dataverse
  doi:10.7910/DVN/8421DX (CC0). The 248 MB `LONG_MI_NATURE_20180111` file is archived as a reduced extract (Dataverse
  variable subset of 9 columns, rows with 0 < daysbeforeED <= 7 as in the do-file; 43 KB gz; original url/sha256/bytes
  recorded). All 61 values identical. Labels differ in 3 years (2006, 2009, 2011: e.g. "10 election(s), 8 country/countries"
  vs vendored "9 ..."): the vendored labels counted distinct election *dates* across countries (2009 reads "6 election(s),
  7 country/countries"), derive counts country x election date. Judgment call: kept the correct count.
- **elec-polling-error-us** — rebuilt, 16/16 identical (same extract, US presidential rows).
- **elec-us-pres-gallup** — rebuilt, 20/20 identical. American Presidency Project table (HTML archived); two-party margin
  error from the printed shares; Democratic/Republican nominee per year is a small hand-coded mapping in derive.
- **elec-us-pres-rcp** — rebuilt, 5/5 identical. Same UCSB table; 2020 from Wikipedia "Opinion polling for United States
  presidential elections" (Nov row 51-44 vs 51.31-46.86), keeping the vendored judgment that UCSB's 2020 Trump figure
  (46.9 = his vote share) is a transcription error.
- **elec-us-pres-aapor** — transcribed, 7/7 identical. AAPOR 2020 Task Force report, Table 3 (PDF p.17) and the Figure 3
  narrative for 1980 (PDF p.16). No open licence: PDF hashed (sha256 in `not_archived`), not archived.

### Epidemiology
- **epi-covid-relwis-1wk / -4wk** — rebuilt, 12/12 and 11/11 identical. forecast-eval score cards
  `score_cards_nation_deaths.csv.gz` (archived, 1 MB): COVIDhub-ensemble mean WIS / COVIDhub-baseline mean WIS by
  calendar quarter of `target_end_date`, weeks where both are scored.

### Medicine / clinical ML
- **med-physionet2012-auc-all** — rebuilt, 14/14 identical. pwc-archive/evaluation-tables (CC BY-SA, revision pinned):
  the PhysioNet Challenge 2012 entry is cut from the 65 MB parquet into a 18 KB JSON (original sha/bytes recorded). Rows
  with an `AUC` value and a paper date; y = 1 − AUC. Labels for the Horn et al. reruns are a small mapping in derive.
- Transcribed, all values identical to vendored (y = 1 − AUROC unless noted), document / location in transcriptions.csv:
  - **med-mimic3-ihm-all** (17): arXiv 1703.07771 v1 (Table 2 p.8) and v2 (Figure 1 table p.3), 1711.03905 (Table 2 p.7),
    1811.12276 (Table 1 p.4), 1904.12206 (Table 1 p.11), 1911.06472 (Table 1 p.4), 1911.12216 (Table 1 p.7),
    2003.09291 (Table 2 p.5). Only 1904.12206 is CC BY-SA and archived; the others carry arXiv's non-exclusive licence,
    so only url/sha256 are recorded.
  - **med-physionet2012-rerun-2026** (12): GARLIC arXiv 2608.10969v1 Table 1 p.7 (CC BY; page text archived, PDF hashed).
  - **med-ehrshot-operational-all** (12): Hegselmann et al. arXiv 2502.17403 v6 Table 3 p.7 / Table S4 p.44 and v4
    Table 3 p.8 (CC BY-SA; page text archived, PDFs hashed).
  - **med-ehrshot-rerun-2026** (12): EHR-CSS arXiv 2611.41419v1 Table 1 p.7, column All (CC BY, archived).
  - **med-cvd-thin-men / -women** (3+3): Collins & Altman BMJ 2010 Table 3 (PMC2869403, CC BY-NC; JATS XML archived).
  - **med-cvd-qr4-england-women40** (3): Nat Med 2024 Results text (PMC11108771, CC BY; JATS XML archived, PDF hashed).
  - **med-cvd-kpsc-pce-prevent** (3): JAHA 2025 abstract (PMC12074788, CC BY-NC-ND; JATS XML archived, PDF hashed).
  - **med-icu-keegan2012-auroc / -brier** (4+4), **med-icu-kuzniewicz2008-auroc** (3), **med-sepsis-raith-icu** (3),
    **med-cardiac-ad2016-auroc** (3), **med-cardiac-ad2016-calib** (3; y = |predicted/observed − 1|): PubMed abstracts
    (efetch XML hashed, not archived: publisher copyright).
  - **med-sepsis-seymour-icu** (4): Seymour et al. JAMA 2016, PubMed abstract.
  - **med-sepsis-seymour-nonicu** — transcribed-with-diffs: 3 of 4 points. SIRS 0.76, SOFA 0.79, qSOFA 0.81 are in the
    abstract. The LODS value (vendored 0.82, "Results text") is only in the full text; the PMC author-manuscript page
    (PMC5433435) returns a reCAPTCHA challenge and Europe PMC has no full text for it, so the value could not be checked
    and was dropped rather than copied.

## Other judgment calls
- Metadata text (titles, caveats, preTrend, bend, ...) is copied verbatim from the page and may describe the vendored
  numbers (e.g. 2026 generic-ballot "5.3", NBA "77 seasons"); it was not edited.
- Web pages without an open licence (UCSB table, The Green Papers) were archived as factual tables for verification;
  drop them to url+sha if the coordinator prefers.
- `fitted=false` for the 2026 splice rows of elec-generic-ballot and elec-sengov-polling-avg (VALID_THROUGH 2022),
  matching the page.

## Size reduction (follow-up)

The archive was cut from 64 MB to 6.2 MB. Every derived value is unchanged: the `derive/other.py` comparison output is
identical, with 25/29 series identical to the vendored objects. `fetch.py verify` still checks 99/99 values, all against
archived text. Each reduced file's `sources.json` entry keeps the original url, sha256 and bytes and describes the
reduction. The reductions are deterministic (gzip level 9, mtime 0); re-running `fetch.py polls fte` reproduced the
same bytes.
- `fte/nbaallelo.csv` (18.2 MB) -> `fte/nbaallelo_reduced.csv.gz` (0.8 MB): rows with `_iscopy==0`, 10 columns.
- `polls/raw_polls.csv` (5.0 MB) -> `polls/raw_polls_reduced.csv.gz` (96 KB): House-G-US / Sen-G / Gov-G rows with
  time_to_election <= 21, 15 columns.
- 125 football-data season CSVs (14 MB) -> `football-data/big5_season_files_reduced.csv.gz` (0.6 MB): played matches
  (FTR in H/D/A), 13 columns plus season/league. The entry's `originals` list keeps url, sha256 and bytes per season file.
  The in-progress 2026-27 season is included, but derive excludes it because the season is incomplete. Its files change
  until May 2027, so a later fetch will give different bytes.
- arXiv 2608.10969v1 (14 MB), 2502.17403v4 and v6 (2.7-2.8 MB): only `pdftotext -layout` text of the pages carrying
  transcribed values is archived (`papers/*.pages.txt`: p.7; p.8; pp.7 and 44). The pdftotext version is recorded.
  `verify` reads these files.
- The PDFs of PMC11108771 (4.3 MB) and PMC12074788 (1.1 MB) are dropped (hashed under `not_archived`). Their JATS XML,
  which carries the transcribed text, stays archived.
- No other file is over 2 MB. The largest is arxiv-2611.41419v1.pdf at 1.1 MB.
