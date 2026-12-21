# Radio pulsars discovered

The reduced ledger (`ledger.csv.gz`) is extracted from the official
[ATNF Pulsar Catalogue](https://www.atnf.csiro.au/research/pulsar/psrcat/)
package (`psrcat_pkg.tar.gz`, version 2.9.0, CSIRO; Manchester et al., *AJ* 129:1993, 2005).

* Each of the **4,502** distinct pulsars is counted once by its discovery
  publication year, replicating ATNF's `definePosEpoch` rule (`PSRJ` reference
  year, falling back to `PSRB` or earliest parameter reference in the pulsar
  block when `PSRJ` carries no reference). All 4,502 records are dated
  (`1968–2026`, zero undated).
* New large-scale radio surveys (Parkes multibeam, FAST, MeerKAT, CHIME) create
  multi-hundred-pulsar discovery surges (e.g. 563 in 2025). The 2026 count (94)
  reflects publications indexed through v2.9.0.
* Run `python3 datasets/scientific-discoveries/extract.py --check` to verify
  that the pinned `psrcat_pkg.tar.gz` archive reproduces `ledger.csv.gz`
  byte-for-byte.
