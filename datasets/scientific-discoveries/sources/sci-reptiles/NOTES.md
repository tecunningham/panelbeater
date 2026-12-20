# Reptile species (The Reptile Database)

- Publisher: The Reptile Database (P. Uetz and others). Page: "Species Numbers",
  https://www.reptile-database.com/db-info/SpeciesStat.html
- `reptile-database-species-numbers.csv` is the total-species column of the table of releases on that page,
  Feb 2008 to Oct 2026, read on 2026-12-18. The host is not reachable from the build machine, so the page was
  read through a web fetch service and the 14 rows typed in; two separate reads gave the same numbers. The raw
  page is not archived and there is no fetch script.
- Releases give a month, not a day; build.py dates each at the 15th.
- This is a count of recognised species, not of discoveries: raising a subspecies to a species, or merging two
  species, moves it without anything new being found. The page says about 200 new species are described a year.
- Terms: only the release totals are reproduced here, with credit; the database's reuse terms were not
  reviewed in detail.
