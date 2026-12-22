# Vascular plants

[R. Govaerts (ed.), World Checklist of Vascular Plants, Royal Botanic
Gardens, Kew, v16](https://doi.org/10.34885/nswv-8994), accessed by
[rWCVPdata on 4 June 2026](https://github.com/matildabrown/rWCVPdata/blob/c0c0be70f7b27afcf59a253d0a374e102bee293d/inst/CITATION).
The [data dictionary](https://github.com/matildabrown/rWCVPdata/blob/c0c0be70f7b27afcf59a253d0a374e102bee293d/man/wcvp_names.Rd)
describes the identifiers and publication fields.

The snapshot has 1,448,984 names. [extract.py](../../extract.py) keeps
358,113 accepted species with neither hybrid flag. Each accepted ID counts
once, even if the taxon was originally described below species rank.
Follow the chain of basionym IDs back to the original name. Leave unresolved
cycles and names with a parenthetical author but no original link undated.
The ledger keeps the current name's publication date for comparison.

Use a plain parenthesised year, day-month-year string (e.g. “(15 Sept. 1896)”),
or the actual publication year in a nominal-vs-actual string such as
“(1988 publ. 1989)” or “(2008-2009 publ. 2013)”, while rejecting ambiguous bare
year ranges such as “(1988–1989)”. Exclude 55 unresolved or ambiguously dated
records in total. That leaves 358,058 observations, including 2,358 dated
2018. The original names help remove spurious peaks from genus changes.
The 29 observations for 2026 reflect a partial catalogue with indexing lag.
