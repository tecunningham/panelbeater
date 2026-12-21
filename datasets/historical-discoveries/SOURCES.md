# Historical discoveries

An ancient object can have separate dates for excavation, publication and
decipherment. Keep those events separate. The tab is exploratory and stays
outside the Curve-Bending Overview. A test of acceleration would need at
least 15 years before 2026, recent observations and a consistent definition
of a discovery. Both the Oxyrhynchus papyri series and the ancient human
genomes series meet the 15-year pre-2026 baseline requirement.

## The Oxyrhynchus Papyri

The [Bibliographie Papyrologique records at Papyri.info](https://github.com/papyri/idp.data/tree/60c39b6a8dc693b45b856692547291ffd5e6fbb6/Biblio)
identify a continuous run of volumes. The archived XML files give their
publication years and inclusive item ranges. Each row in [volumes.csv](volumes.csv)
names its XML file in [sources/oxyrhynchus](sources/oxyrhynchus/).

* Use the P.Oxy. checklist number. Roman numerals in the prose can contain
  errors, as in [volume 72](sources/oxyrhynchus/20459.xml). Check both the
  volume sequence and the item sequence. Volume 66 ends at 4544 in 1999
  and anchors the first zero in 2000.
* Count items 4545–5703 in volumes 67–89 once each. Add volumes published
  in the same year. Volumes 73 and 74 give 37 + 52 = 89 entries in 2009.
  A year between consecutive releases has zero published entries.
  Missing volumes fail the build.
* The trailing mean in [papyri.csv](papyri.csv) includes years with no release.
  It falls from 54.8 entries per year in 2016–2020 to 30 in 2021–2025.
  Editorial timing matters. There were five volumes in the first interval
  and three in the second. The provisional 2026 total of 22 is excluded
  from the mean.
* Fifteen volume records explicitly label 106 entries as new literary,
  literary and subliterary, medical or classical texts. Use the original
  bibliography summary when present, including for [volume 81](sources/oxyrhynchus/95756.xml).
  A blank means no comparable section is documented. The most recent four
  volumes all lack comparable counts, so these sections cannot support a
  trend in newly discovered works.

Numbered entries include fragments, copies of known works and drawings.
Establishing first editions would require item-level evidence on previous
editions and fragments joined to known texts. An early citation in a
retrospective catalogue can date a whole group to one modern publication.

## Reported treasure cases

The [archived DCMS data tables](sources/treasure/dcms_2024_2025.ods) come
directly from the UK Department for Culture, Media and Sport's
[Reported Treasure Finds 2024 and 2025](https://www.gov.uk/government/statistics/reported-treasure-finds-2024-and-2025)
statistical release (published 10 December 2026).

* `Table_1a` covers reported treasure cases across England, Wales and Northern
  Ireland for **2012–2025** (14 years). `build.py` parses the ODS XML directly
  and verifies that England + Wales + Northern Ireland equals the overall
  total in every year.
* `Table_4` gives the discovery-method breakdown for 2024: **1,476 of 1,537**
  cases (96.0%) were found by metal detecting.
* The 2025 count (**1,779**) is explicitly marked provisional in DCMS's release
  and will be finalised in the next annual release.
* **Definitional break (July 2023):** The Treasure (Designation) (Amendment)
  Order 2023 came into force on 30 July 2023 in England and Wales, adding a
  significance-based category for metal finds over 200 years old regardless of
  precious-metal content. Search effort, metal-detecting participation and
  statutory scope all affect the counts, so increases after mid-2023 should not
  be attributed to discovery acceleration alone.

## Published ancient human genomes

The [archived AADR ledger](sources/ancient-dna/ledger.csv.gz) is a reduced
individual-level extract from the
[Allen Ancient DNA Resource (AADR v66.p1)](https://doi.org/10.7910/DVN/FFIDCW)
on Harvard Dataverse (`v66.p1_1240K.aadr.PUB.anno`, 13.4 MB, released 8 June
2026; Mallick et al., *Scientific Data* 11:182, 2024).

* `extract.py` filters AADR v66.p1 to published ancient human individuals with
  `Date mean in BP > 0` (excluding present-day individuals and 5 unpublished
  records), deduplicates on unique individual ID (**17,624** individuals), and
  assigns each individual's first-publication year from the `Publication`
  abbreviation (resolving 291 `StolarekFiglerowiczGenomeBiol` rows to `2023`
  via their DOI `10.1186/s13059-023-03013-9`).
* Annual published ancient individuals grew from 4 in 2010 to **3,836** in 2025
  (**17,564** cumulative through 2025; trailing five-year mean **2,475.2/yr**).
* Because AADR v66.p1 was released on 8 June 2026, the **2026** bar (**60**
  individuals) is provisional and reflects only early-2026 papers ingested
  before the release cut-off.
* Run `python3 datasets/historical-discoveries/extract.py --check` to verify
  that the upstream Harvard Dataverse file hash (`4a8e15d0...`) reproduces
  `sources/ancient-dna/ledger.csv.gz` byte-for-byte.

## AI-assisted projects

* [Sakai et al., PNAS (2024)](https://doi.org/10.1073/pnas.2407652121)
  report 303 newly identified figurative geoglyphs in the Nazca survey.
  This is the survey team's total. It does not establish how many extra
  figures AI alone enabled. To compare campaigns, record area searched,
  field effort, imagery resolution and the date of first confirmation for
  each feature. The paper is cited directly and is outside the file audit.
* The Vesuvius Challenge announced a [first word](https://scrollprize.org/firstletters)
  in October 2023. The [February 2024 prize](https://scrollprize.org/grandprize)
  required four passages of 140 characters each, with at least 85% of
  characters recoverable. A threshold gives no exact count of letters read.
  The [June 2026 announcement](https://scrollprize.org/firstscroll)
  concerns a different scroll, PHerc. 1667. The surviving core held the
  lower parts of about 22 columns. A rate would need consistent expert
  review and a ledger of newly readable positions on a fixed set of scrolls.

## Reproduction

The [manifest](sources/sources.json) pins each archived file and records its
checksum. With repository requirements installed, run from the repository root.

```sh
python3 datasets/historical-discoveries/build.py
python3 -m unittest discover -s datasets/historical-discoveries
python3 scripts/validate.py --check
python3 datasets/historical-discoveries/extract.py --check
python3 scripts/audit.py --dataset historical-discoveries --online
```
