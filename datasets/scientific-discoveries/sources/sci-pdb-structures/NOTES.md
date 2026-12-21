# Experimental PDB structures

The archived JSON (`rcsb-pdb-growth.json`) is saved verbatim from the
[RCSB Protein Data Bank](https://www.rcsb.org/stats/growth/growth-released-structures)
Search API v2 date-histogram aggregation on `rcsb_accession_info.initial_release_date`
(retrieved 2026-12-21).

* Counts all **264,843** experimentally determined macromolecular structures
  (X-ray crystallography, cryo-EM, NMR, and related experimental methods)
  released in the PDB from **1976 through 2026-12-21** (`2025: 17,598`;
  `2026: 17,624` through 2026-12-21).
* Excludes computed structure models (AlphaFoldDB / ModelArchive), which RCSB
  indexes separately from core experimental PDB entries.
* Growth reflects experimental method breakthroughs (particularly cryo-EM
  since ~2015 and automated synchrotron crystallography) as well as community
  deposition volume, and provides a live 2026 structural-biology companion to
  the fixed CATH v4.4.0 fold-topology series.
