# Amphibian species (AmphibiaWeb)

- Publisher: AmphibiaWeb, University of California, Berkeley. Page: "Newly Described Species By Year",
  https://amphibiaweb.org/amphibian/newspecies.html
- `amphibiaweb-new-species-by-year.csv` is the table at the top of that page (year described, number of
  species), 2008 to 2026, read on 2026-12-18. The host is not reachable from the build machine, so the page
  was read through a web fetch service and the 19 rows typed in; two separate reads gave the same numbers.
  The raw page is not archived and there is no fetch script.
- The page gives counts from 2008 only, so the cumulative series starts at zero at the end of 2007 rather than
  at the total number of amphibian species.
- AmphibiaWeb adds species to past years as it catches up with the literature, so recent years are lower
  bounds; 2026 is a part year.
- Terms: only the annual counts are reproduced here, with credit; AmphibiaWeb's reuse terms for its species
  accounts were not reviewed in detail.
