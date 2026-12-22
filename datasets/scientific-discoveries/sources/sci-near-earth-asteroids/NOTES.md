# Near-Earth asteroids (NASA JPL Small-Body Database)

- Publisher: NASA Jet Propulsion Laboratory, Solar System Dynamics group. API documentation:
  https://ssd-api.jpl.nasa.gov/doc/sbdb_query.html
- A near-Earth asteroid has a perihelion distance under 1.3 astronomical units.
- Query:
  `https://ssd-api.jpl.nasa.gov/sbdb_query.api?fields=first_obs&sb-group=neo&sb-kind=a`
- Retrieved 2026-12-21. `jpl-neo-first-obs.json` is the **verbatim** JPL SBDB JSON response
  (655 KB, SHA-256 pinned in `sources/sources.json`). It contains 43,699 near-Earth asteroids:
  **43,697** dated (`2025: 4,352`, `2026: 2,826` through 2026-12-21) and 2 records with null `first_obs`
  excluded by `build.py`.
- `first_obs` is the first observation used in the orbit fit. For most objects that is the discovery
  apparition, but it can be earlier (older images found afterwards) or later (65803 Didymos shows 2022).
  JPL's CNEOS discovery statistics (https://cneos.jpl.nasa.gov/stats/totals.html) count by discovery date and
  would be the better source; that page builds its table in the browser and could not be read by script.
- Counts follow survey capacity (Catalina, Pan-STARRS, ATLAS, and from 2025 the Rubin Observatory).
- Terms: NASA/JPL public data, credit "NASA/JPL-Caltech".
