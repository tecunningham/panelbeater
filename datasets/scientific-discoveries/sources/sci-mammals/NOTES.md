# Mammal species (Mammal Diversity Database)

- Publisher: American Society of Mammalogists, Mammal Diversity Database (MDD), https://www.mammaldiversity.org/
- File: `assets/data/mdd.csv` in https://github.com/mammaldiversity/mammaldiversity.github.io at commit
  749c2de16a949099cfc13ccbd2b86d427641e844 (2026-07-28), 9,303,589 bytes,
  sha256 0d07a7e9409712fa86c1e3afadcf4c67bf4f9e16d5693a878e11ec1bf6860493. The repository lists MDD v2.4 as
  its latest release.
- `mdd-species-years.csv` is a reduced extract of that file (7 of its 52 columns, all 6,904 rows, row order
  kept), written by `fetch.py`. The full file is not archived because of its size.
- The series counts every species in the file (113 recently extinct and 17 domestic included) by
  `authoritySpeciesYear`, the year the species name was first published. A subspecies later raised to a
  species keeps its original year, so taxonomic splits do not add to recent years.
- The snapshot is from July 2026: the 27 species dated 2026 are a part year, and species described in 2025
  can still be added in later releases.
- Terms: the repository carries an MIT licence; cite the Mammal Diversity Database.
