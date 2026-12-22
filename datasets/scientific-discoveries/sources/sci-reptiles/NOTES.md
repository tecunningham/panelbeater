# Reptile species (The Reptile Database)

- Publisher: The Reptile Database (P. Uetz and others). Page: "Species Numbers",
  https://www.reptile-database.com/db-info/SpeciesStat.html
- Retrieved 2026-12-21. `SpeciesStat.html` is the **verbatim** upstream HTML page (11.4 KB, SHA-256 pinned
  in `sources/sources.json`). `build.py` parses the 14 release totals directly from the `Reptile species total`
  row, covering Feb 2008 through Oct 2026 (`12,671` recognised species).
- Releases give a month, not a day; `build.py` dates each at the 15th.
- This is a count of recognised species, not of discoveries: raising a subspecies to a species, or merging two
  species, moves it without anything new being found. The page says about 200 new species are described a year.
- Terms: only the release totals are reproduced here, with credit; the database's reuse terms were not
  reviewed in detail.
