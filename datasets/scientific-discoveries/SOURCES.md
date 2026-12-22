# Scientific discovery series

Use [the yearly view](https://tecunningham.github.io/panelbeater/#curve-bending/discoveries?view=flow)
to inspect the pace of discovery. The dotted reference is the median annual
addition across 2011–2025, including years with zero discoveries. The median
limits the influence of batch announcements. It is a descriptive reference,
not a forecast. A rising pre-existing trend can exceed it for many years.

Older catalogues end at their documented cutoff. Only the series with all
fifteen baseline years and current coverage have a median comparison.

The hollow 2026 point is a count through a catalogue-specific date. Do not
annualise it or interpret a drop from December to July as a slowdown. The
catalogues can backfill recent years. When refreshing, preserve the previous
snapshot in Git and compare revisions to overlapping years before attributing
a change in slope to new work.

## Selection and audit

Count distinct objects in a field-wide catalogue with a reproducible event date
and at least 15 years of history before 2026. Choose the event and inclusion
rules before inspecting the recent trend. Retain flat series. A survey can
discover many objects at once and a catalogue may validate a backlog in one
paper. These totals alone cannot identify an effect of AI.

| Catalogue | Event | Snapshot check |
|---|---|---|
| [NASA exoplanets](sources/sci-exoplanets/NOTES.md) | Discovery year of a currently confirmed planet | Verbatim TAP CSV sums to 6,488 through 2026-12-21. Kepler batches account for large jumps in 2014 and 2016. |
| [JPL near-Earth asteroids](sources/sci-near-earth-asteroids/NOTES.md) | Earliest observation used in the orbit fit | Verbatim SBDB JSON (43,699 total; 43,697 dated, 2 null `first_obs`, 2,826 in 2026 through 2026-12-21). |
| [McGuire molecule census](sources/sci-molecules/NOTES.md) | First secure detection in interstellar or circumstellar gas | 345 distinct molecules. All five historical totals match the publisher's regression data. |
| [IMA minerals](sources/sci-minerals/NOTES.md) | First listed year of an approved mineral species since 2000 | 2,265 qualifying IDs. Includes 290 pending full publication. Excludes revised and questionable entries. |
| [ATNF radio pulsars](sources/sci-pulsars/NOTES.md) | Discovery publication year of a distinct pulsar | Reduced ledger from ATNF Pulsar Catalogue v2.9.0 (`psrcat_pkg.tar.gz`): 4,502 pulsars (`1968–2026`, 0 undated; 563 in 2025, 94 in 2026). |
| [Mammal Diversity Database](sources/sci-mammals/NOTES.md) | First publication of the name of a species recognised today | Pinned original reproduced the 6,904-row extract byte for byte. A taxonomic promotion can count in an earlier year. |
| [AmphibiaWeb](sources/sci-amphibians/NOTES.md) | Description year | 2,900 descriptions since 2008. No inference about earlier totals. |
| [Eschmeyer’s Catalog of Fishes](sources/sci-fishes/NOTES.md) | Original description year of a currently accepted species | 37,805 valid records yield 37,804 distinct names. The 2025 count grew from 321 to 405 between November releases. |
| [World Spider Catalog](sources/sci-spiders/NOTES.md) | Original description year of a currently valid spider species | Verbatim statistics HTML (`1757–2025`, 53,614 species; 1,137 in 2025; v27 homepage lists 54,409 valid species as of Dec 2026). |
| [PBDB fossil dinosaurs](sources/sci-dinosaurs/NOTES.md) | Original description year of an accepted extinct non-avian body-fossil dinosaur species | Verbatim PBDB REST API v1.2 CSV (2,049 records; 250 synonyms excluded → 1,799 accepted, 1,796 dated through 2026-12-21; 40 in 2025, 30 in 2026). |
| [FDA novel drugs](sources/sci-fda-drugs/NOTES.md) | Approval year of a CDER Type 1 / Type 1/4 original NDA or BLA | Reduced ledger from openFDA Drugs@FDA bulk archive (`last_updated: 2026-12-21`): 1,858 novel drugs (`1942–2026-12-14`; 47 in 2025, 60 in 2026). |
| [PDB small-molecule ligands](sources/sci-pdb-ligands/NOTES.md) | Initial release year of a unique wwPDB Chemical Component Dictionary ligand | Verbatim RCSB Search API v2 JSON (`1973–2026-12-22`, 50,808 dated of 50,824 total compounds; 3,668 in 2025, 3,409 in 2026). |
| [Vascular plants](sources/sci-plants/NOTES.md) | Original name publication for an accepted non-hybrid species | 358,058 dated species after following original-name links and parsing nominal-vs-actual publication dates. The June 2026 snapshot includes 29 from 2026. |
| [Microbial natural products](sources/sci-natural-products/NOTES.md) | Earliest microbial reference per distinct structure | 36,344 through 2022. Subsequent reference years are sparsely indexed. |
| [Protein folds (ECOD)](sources/sci-ecod-folds/NOTES.md) | Earliest matched wwPDB accession date per ECOD v296 X-group | Reduced ledger from ECOD v296 (`2026-12-10`) + wwPDB `entries.idx`: 2,454 dated X-groups (2 unmatched; plateau after 2019 reflects fold saturation and periodic curation). |
| [Protein folds (CATH)](sources/sci-protein-folds/NOTES.md) | Earliest matched PDB release per CATH topology | 1,467 topologies have dates. No new matches after 2014 in the fixed classification through 2022. |
| [RCSB PDB structures](sources/sci-pdb-structures/NOTES.md) | Initial release year of an experimentally determined PDB structure | Verbatim RCSB Search API v2 JSON (`1976–2026-12-21`, 264,843 structures; 17,598 in 2025, 17,624 in 2026; excludes computed structure models). |
| [Enzyme classifications](sources/sci-enzymes/NOTES.md) | Original creation year of a currently active IUBMB EC number | 6,972 active EC numbers through 2026-12-21 (33 in 2026) from ExplorEnz daily XML; deleted and transferred aliases excluded to avoid double-counting. |
| [Reptile Database](sources/sci-reptiles/NOTES.md) | Recognised species at each release | Context only. Fourteen irregular snapshots parsed from verbatim `SpeciesStat.html` (include splits and mergers; no annual differences). |

Only the amphibian input remains a transcription; exoplanets, near-Earth asteroids, reptiles, spiders, fossil dinosaurs, PDB structures and PDB ligands are archived verbatim. The mammal, plant, natural-product, CATH fold, ECOD fold, enzyme, pulsar and FDA drug extracts differ from the full upstream archives by design (`extract.py --check` verifies them against pinned upstream SHA-256 hashes).

From the repository root, install the audit dependencies and run

```sh
python3 -m pip install -r requirements.txt
python3 scripts/audit.py --dataset scientific-discoveries
python3 -m unittest discover -s datasets/scientific-discoveries
python3 datasets/scientific-discoveries/sources/sci-mammals/fetch.py --check
```

The last command requires network access to the pinned GitHub file.

### Rechecking the reduced ledgers

The offline build reads seven compressed extracts (`plants`, `natural-products`,
`protein-folds`, `ecod-folds`, `enzymes`, `pulsars`, and `fda-drugs`). To check
them against the original downloads, install the optional reader with
`python3 -m pip install pyreadr==0.5.9` and run
`python3 datasets/scientific-discoveries/extract.py --check` (or pass
`--only enzymes pulsars fda-drugs ecod-folds` to check the stdlib-only ledgers). This verifies
the original hashes and reruns the selection before comparing decompressed
CSV bytes. The ordinary online audit compares raw and reduced files directly
and will report differences for extracts by design.

## Further candidates

These additional candidates still need verification. Require a dated
snapshot and cross-check the event definition before adding any of them.

| Candidate and starting point | Count once per | Main audit question |
|---|---|---|
| [New nuclides](https://people.nscl.msu.edu/~thoennes/isotopes/) | Proton and neutron number pair in the first credited identification paper | Can the attribution ledger separate new isotopes from new isomers, revised priorities and retractions? Accelerator commissioning is a major confounder. |
| [Bacterial & archaeal species (LPSN)](https://lpsn.dsmz.de/) | Validly published prokaryotic species by year | Obtain an open reproducible snapshot once LPSN download endpoints are accessible without manual auth. |

The pinned astromol tables also contain secure first detections in other
environments. Applying the same filter with only the environment changed gives
35 molecules in protoplanetary disks, 78 in external galaxies, 12 in exoplanet
atmospheres and 15 in ice. These answer where a molecule has been seen. The
same molecule can occur in several groups. Keep these separate from first
identifications in interstellar or circumstellar gas. The latest qualifying
extragalactic entry is dated 2022, so coverage needs checking before treating
later years as zero.
