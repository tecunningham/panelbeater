# Approved mineral species since 2000

The [International Mineralogical Association](https://ima-minerals.org/)
list distributed by [RRUFF](https://rruff.info/ima/) is archived here as the
[unmodified input CSV](https://github.com/DemoninCG/minerals/blob/4ba08b2486320b59c8ccf19c30bb4369ef2d9386/IMA_data.csv)
from DemoninCG’s mineral map. The [project credits](https://github.com/DemoninCG/minerals#data-provenance--licensing)
identify the source. This input precedes the project's Mindat enrichment.
7 August 2026 is the archive commit date. The underlying catalogue may be older.

Use one row per Database ID. Of 6,228 unique IDs, keep only the statuses
`Approved` and `Approved, Pending publication`. This excludes records flagged
as grandfathered, renamed, redefined or questionable, even if also approved.
Count by the integer value of `Year First Published` from 2000 onward. Pomite's
`02021` parses as 2021. The four qualifying rows with year zero are undated
and outside the series. The baseline is zero before 2000.

There are 2,265 qualifying entries since 2000. Of these, 290 await publication
in this snapshot. The catalogue assigns a year before some full descriptions
appear. The series measures approved species by the year recorded in RRUFF.
It cannot resolve exact discovery, approval or publication dates. For instance,
28 of 31 entries dated 2026 still await full publication. Dropping them would
create an artificial collapse near the end of the series.

To refresh, archive the original IMA table and verify that its fields and
status combinations still match these rules. Compare overlapping years for
renamings, changes of status and missing dates. Credit IMA and RRUFF.
