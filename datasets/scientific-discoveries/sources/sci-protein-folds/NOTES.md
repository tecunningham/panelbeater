# First matched experimental structures of protein folds

Use the [CATH 4.4.0 domain list](https://github.com/Felixburton7/mdcath_sampling/blob/2336a5837c682a1ec44a7029f5dbeab74a31f898/cath-domain-list.txt)
dated 16 December 2024 and the [PDB release-date table](https://github.com/wells-wood-research/chronowska-stam-wood-2024-protein-design-archive/blob/7326a8d33ec08d862b982b76a34e761512f836cf/MMseqs2/all_pdb_release_dates.csv)
archived by Chronowska, Stam and Wood.

One fold means one distinct CATH class, architecture and topology tuple.
Collapse repeated domains within a PDB entry. Join by the four-character
entry ID and keep the earliest public release for each topology, breaking
same-day ties by ID. This counts experimental structures. Predictions,
sequence-only matches and additional structures of the same fold add nothing.

The table covers 225,681 PDB IDs. Of 158,187 distinct IDs in CATH, 3,428
lack a release date. Five topologies lack any date and 595 have at least
one missing ID, so some assigned dates may be late. Each ledger row
records the earliest match and matching coverage. 1,467 of 1,472 topologies
contribute.

The latest matched releases are in 2023. Use 2022 as the last full year.
Matched structures continue through this window but the latest first
match is in 2014. Later zeros describe this fixed classification. They
cannot establish that structural biologists stopped finding new folds.
