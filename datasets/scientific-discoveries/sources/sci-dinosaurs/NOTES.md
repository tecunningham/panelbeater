# Fossil dinosaur species described

The archived CSV (`pbdb-dinosauria.csv`) is saved verbatim from the
[Paleobiology Database (PBDB)](https://paleobiodb.org/) REST API v1.2
(`base_name=Dinosauria^Aves&pres=regular&rank=species&taxon_status=valid&extant=no&show=attr`,
retrieved 2026-12-21).

* Restricting to `Dinosauria^Aves`, `pres=regular` (excluding ichnotaxa and
  ootaxa), `taxon_status=valid`, and `extant=no` yields 2,049 records; `build.py`
  further excludes 250 synonyms/replacements (`difference != ""`), leaving
  **1,799** strictly accepted extinct non-avian body-fossil dinosaur species.
* `build.py` extracts the original publication year from `taxon_attr`
  (`1827–2026`). Two undated records (`Mamenchisaurus gongjianensis` and
  `Lycorhinus parvidens`) and one early-online 2027 publication
  (`Nipponopelta yezoensis`, Oyabu et al. 2027) are excluded, leaving **1,796**
  dated accepted species through 2026-12-21 (`2025: 40`, `2026: 30`; 2011–2025
  median `44/yr`).
* Taxonomic revisions (synonymies, *nomina dubia*, and new valid combinations)
  and literature indexing lags in PBDB can revise recent counts.
