# Near-Earth asteroids (NASA JPL Small-Body Database)

- Publisher: NASA Jet Propulsion Laboratory, Solar System Dynamics group. API documentation:
  https://ssd-api.jpl.nasa.gov/doc/sbdb_query.html
- A near-Earth asteroid has a perihelion distance under 1.3 astronomical units.
- One query per year, reading the `count` field of the reply:
  `https://ssd-api.jpl.nasa.gov/sbdb_query.api?fields=pdes,first_obs&sb-group=neo&sb-kind=a&limit=1&sb-cdata={"AND":["first_obs|RG|<year>-01-01|<year>-12-31"]}`
  plus `first_obs|LT|1995-01-01` for everything earlier.
- Retrieved 2026-12-18; the newest object then was first observed 2026-12-17. The host is not reachable from
  the build machine, so each reply was read through a web fetch service and the count typed in; raw replies
  are not archived. Check: the rows sum to 43,451 against 43,452 from the same query with no date filter
  (one object off: either a record with no first-observation date or one added between queries).
  `fetch.py` rebuilds the file on a machine that can reach the API.
- `first_obs` is the first observation used in the orbit fit. For most objects that is the discovery
  apparition, but it can be earlier (older images found afterwards) or later (65803 Didymos shows 2022).
  JPL's CNEOS discovery statistics (https://cneos.jpl.nasa.gov/stats/totals.html) count by discovery date and
  would be the better source; that page builds its table in the browser and could not be read by script.
- Counts follow survey capacity (Catalina, Pan-STARRS, ATLAS, and from 2025 the Rubin Observatory).
- Terms: NASA/JPL public data, credit "NASA/JPL-Caltech".
