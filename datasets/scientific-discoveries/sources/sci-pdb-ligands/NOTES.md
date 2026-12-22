# Small-molecule PDB ligands (Chemical Component Dictionary)

The archived JSON (`rcsb-ccd-growth.json`, 3,202 bytes) is saved verbatim from
the [RCSB Protein Data Bank](https://www.rcsb.org/) Search API v2
(`return_type: "mol_definition"`, date-histogram aggregation on
`rcsb_chem_comp_info.initial_release_date`, retrieved `2026-12-22`).

* Counts **50,808** dated unique small-molecule chemical components (out of
  50,824 total CCD entries; 16 fall outside the 1973–2026 release-year buckets)
  covering drugs, enzyme inhibitors, cofactors, metabolites, glycans, and
  synthetic chemical probes experimentally resolved in macromolecular structures
  (`1973–2026-12-22`; `2025: 3,668`, `2026: 3,409`; 2011–2025 median
  `2,357/yr`).
* Each distinct CCD chemical identifier counts once in its initial release year
  regardless of how many PDB entries contain it.
* Growth reflects both medicinal chemistry / fragment-screening crystallography
  campaigns and overall PDB experimental deposition volume. Because cumulative
  growth from 2000 to 2025 (`2,690 → 47,399`, `17.6×`) is much closer to linear
  on a log scale (`R²_log = 0.989` vs `R²_lin = 0.943`), the default cumulative
  y-axis uses a log scale.
