# Fish species by original description year

Fricke, R., Eschmeyer, W. N. & Van der Laan, R. (eds), [Eschmeyer’s Catalog
of Fishes](https://www.calacademy.org/scientists/projects/eschmeyers-catalog-of-fishes),
November 2026. The unmodified RDS file comes from Mattia Ghilardi’s
[ECoFarchive](https://github.com/mattiaghilardi/ECoFarchive/tree/625341f587a8b7dfd2e185a73fcd34fbe644b7c3),
the corrected November release archived on 7 December 2026. The archive
licence is included here. The catalogue gives month precision. The chart
uses mid-month for positioning and displays only the month.

The offline build uses Python's rdata package to read the two R tables. Of
64,362 rows in `all_species`, the 37,805 with `status == "Validation"` have
the same ID multiset as `taxonomy`. Synonyms do not contribute. IDs 23364
and 69587 both give *Tetrosomus reipublicae*, Whitley 1930. Count each
distinct accepted binomial once, rejecting conflicting authorities. This
leaves 37,804 names. Each authority contains one four-digit year. The
range 1829-38 for *Siganus doliatus* contributes 1829. The series counts
species accepted in this snapshot by original description year, even when
a name was elevated to species rank later.

The [November 2025 snapshot](https://github.com/mattiaghilardi/ECoFarchive/blob/abae2936dc189b863c01d3b0035bf8d110bfd885/archive/ECoF_2025.11.rds)
had 321 valid records dated 2025. The November 2026 snapshot has 405 for
that year. The difference includes later descriptions and catalogue revisions.
The 325 records dated 2026 likewise cover only part of the year.

To refresh, pin a corrected monthly archive, compare IDs against its taxonomy
and inspect duplicate names and authority date formats before updating tests.
Preserve the prior snapshot in Git so revisions can be measured.
