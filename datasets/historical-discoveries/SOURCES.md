# Historical discoveries

An ancient object can have separate dates for excavation, publication and
decipherment. Keep those events separate. The tab is exploratory and stays
outside the Curve-Bending Overview. A test of acceleration would need at
least 15 years before 2026, recent observations and a consistent definition
of a discovery. Only the publication series meets the time requirement here.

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

The [archived DCMS release](sources/treasure/dcms.xlsx) comes from the
[BBC Data Unit archive](https://github.com/BBC-Data-Unit/treasure-finds/tree/5a7ccc9b5429375e79b1d5340cb33642a45fa899).
Table A covers England, Wales and Northern Ireland in 2012–2016. Sum the
three countries and compare to the total in row 97. A case can cover many
objects. Table C attributes 967 of 1,005 cases in 2015 to metal detecting.
Only 2015 has a method breakdown in [treasure.csv](treasure.csv).

The 2016 observation is provisional in this release. Later years are
absent. Before extending the series, reconcile overlapping releases and
revisions, check geography and flag the 2023 change to the definition of
treasure in England and Wales. Search effort and reporting practice affect
the counts. They cannot measure the number of newly discovered sites.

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
python3 scripts/audit.py --dataset historical-discoveries --online
```
