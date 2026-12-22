# Confirmed exoplanets (NASA Exoplanet Archive)

- Publisher: NASA Exoplanet Archive (Caltech/IPAC), https://exoplanetarchive.ipac.caltech.edu/
- Table: Planetary Systems Composite Parameters (`pscomppars`), one row per confirmed planet.
- Query (Table Access Protocol, TAP):
  `https://exoplanetarchive.ipac.caltech.edu/TAP/sync?query=select+disc_year,count(*)+as+n+from+pscomppars+group+by+disc_year+order+by+disc_year&format=csv`
- Retrieved 2026-12-21. `exoplanets-by-discovery-year.csv` is the **verbatim** TAP CSV response
  (295 bytes, SHA-256 pinned in `sources/sources.json`). The 34 rows sum to 6,488 confirmed planets
  (`2025: 382`, `2026: 399` through 2026-12-21).
- `disc_year` is the year of the discovery publication or announcement. The archive ingests papers with a lag
  and keeps adding planets to earlier years, so 2025 and 2026 are lower bounds; 2026 is also a part year.
- 2014 (872) and 2016 (1,503) are batch statistical validations of Kepler candidates, not a change in the
  discovery rate of the field.
- Terms: public NASA data; the archive asks users to acknowledge it (DOI 10.26133/NEA13).
