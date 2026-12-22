# Enzyme activities classified

The reduced ledger (`ledger.csv.gz`, 8,343 history rows) is extracted from the
official daily IUBMB [ExplorEnz XML dump](https://www.enzyme-database.org/downloads.php)
(`enzyme-data.xml.gz`, retrieved 2026-12-21; SHA-256 pinned in `extract.py` and
`sources/sources.json`).

* `build.py` counts each currently active four-part EC number (`action == "created"`)
  once in its original `created_year`. Deleted (`349`) and transferred (`1,022`)
  aliases are excluded so reassigned enzymes (such as Class 7 translocases
  transferred from older classes in 2018) are not double-counted; the active
  target EC number retains its original creation year.
* Through `2026-12-21`, ExplorEnz records **6,972** active EC numbers from 1961
  through 2026 (`2025: 67`, `2026: 33`; 2011–2025 median `174/yr`).
* EC numbers date official IUBMB committee recognition of an enzymatic activity,
  which can lag experimental characterisation by years.
* Run `python3 datasets/scientific-discoveries/extract.py --check --only enzymes`
  to verify that the pinned ExplorEnz XML dump reproduces `ledger.csv.gz`
  byte-for-byte.
