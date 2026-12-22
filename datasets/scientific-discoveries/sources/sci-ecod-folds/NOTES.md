# Protein folds (ECOD X-groups)

The reduced ledger (`ledger.csv.gz`, 2,456 X-groups) is extracted from the
official [ECOD (Evolutionary Classification of Protein Domains)](http://prodata.swmed.edu/ecod/)
domain distribution (`ecod.latest.domains.txt`, version **v296**, generated
`2026-12-10`, 2,961,308 domains; Cheng et al., *PLOS Computational Biology*
2014) joined to the wwPDB accession index
(`https://files.wwpdb.org/pub/pdb/derived_data/index/entries.idx`, through
`2026-12-07`, 264,433 entries).

* Each ECOD **X-group** (possible homology / fold-level evolutionary group, the
  first integer in ECOD's `X.H.T.F` hierarchy) is dated by the earliest wwPDB
  accession date among all experimental PDB structures belonging to that X-group.
* Across v296, **2,454** X-groups match a dated wwPDB entry (`2` X-groups
  contain only unmatched PDB codes and are excluded from the dated total).
* Annual new X-groups grew steadily through 2016 (`94/yr`) and tapered sharply
  after 2018 (`2019: 19`, `2020–2026: 4` total, `2025: 0`, `2026: 0`; 2011–2025
  median `53/yr`). This plateau reflects both near-saturation of naturally
  occurring globular protein folds and the fact that ECOD's weekly automated
  pipeline maps new PDB entries onto existing X-groups while novel X-groups are
  created periodically by manual curation.
* Run `python3 datasets/scientific-discoveries/extract.py --check --only ecod-folds`
  to verify both pinned upstream SHA-256 hashes and reproduce `ledger.csv.gz`
  byte-for-byte.
