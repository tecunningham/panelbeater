# FDA novel drugs approved (New Molecular Entities & New Biologics)

The reduced ledger (`ledger.csv.gz`, 1,858 approved applications) is extracted
from the official [openFDA Drugs@FDA bulk archive](https://open.fda.gov/apis/drug/drugsfda/download/)
(`drug-drugsfda-0001-of-0001.json.zip`, 9.47 MB, `last_updated: 2026-12-21`;
SHA-256 pinned in `extract.py` and `sources/sources.json`).

* Includes every distinct FDA CDER application (`NDA` or `BLA`) with an
  approved original submission (`submission_type == "ORIG"`,
  `submission_status == "AP"`) classified as **TYPE 1** (New Molecular Entity
  or New Therapeutic Biologic) or **TYPE 1/4** (new combination containing a
  new molecular entity), dated by its earliest `ORIG AP` `submission_status_date`.
* Covers **1,858** novel drugs from **1942 through 2026-12-14** (`2023: 55`,
  `2024: 52`, `2025: 47`, `2026: 60`; 2011–2025 median `47/yr`).
* Counts closely track FDA CDER's annual Novel Drug Approvals reports (differing
  by 0–2 in years where CDER combines or reclassifies dual applications) and
  exclude CBER-regulated biologics (vaccines, blood products, and most cell/gene
  therapies) as well as generic (`ANDA`) and non-NME reformulation applications.
* Run `python3 datasets/scientific-discoveries/extract.py --check --only fda-drugs`
  to verify the pinned openFDA archive hash and reproduce `ledger.csv.gz`
  byte-for-byte.
