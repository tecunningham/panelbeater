# Scientific discovery series

Use [the yearly view](https://tecunningham.github.io/panelbeater/#curve-bending/discoveries?view=flow)
to inspect the pace of discovery. The dotted reference is the median annual
addition across 2011–2025, including years with zero discoveries. The median
limits the influence of batch announcements. It is a descriptive reference,
not a forecast. A rising pre-existing trend can exceed it for many years.

The hollow 2026 point is a count through a catalogue-specific date. Do not
annualise it or interpret a drop from December to July as a slowdown. The
catalogues can backfill recent years. When refreshing, preserve the previous
snapshot in Git and compare revisions to overlapping years before attributing
a change in slope to new work.

## Selection and audit

Count distinct objects in a field-wide catalogue with a reproducible event date
and at least 15 years of history before 2026. Choose the event and inclusion
rules before inspecting the recent trend. Retain flat series. A survey can
discover many objects at once and a catalogue may validate a backlog in one
paper. These totals alone cannot identify an effect of AI.

| Catalogue | Event | Snapshot check |
|---|---|---|
| [NASA exoplanets](sources/sci-exoplanets/NOTES.md) | Discovery year of a currently confirmed planet | Annual transcription sums to 6,488. Kepler batches account for large jumps in 2014 and 2016. |
| [JPL near-Earth asteroids](sources/sci-near-earth-asteroids/NOTES.md) | Earliest observation used in the orbit fit | Dated rows sum to 43,451. The original unfiltered query returned 43,452. Leave the unmatched object unassigned. Prefer a future cross-check against CNEOS discovery dates. |
| [McGuire molecule census](sources/sci-molecules/NOTES.md) | First secure detection in interstellar or circumstellar gas | 345 distinct molecules. All five historical totals match the publisher's regression data. |
| [Mammal Diversity Database](sources/sci-mammals/NOTES.md) | First publication of the name of a species recognised today | Pinned original reproduced the 6,904-row extract byte for byte. A taxonomic promotion can count in an earlier year. |
| [AmphibiaWeb](sources/sci-amphibians/NOTES.md) | Description year | 2,900 descriptions since 2008. No inference about earlier totals. |
| [Reptile Database](sources/sci-reptiles/NOTES.md) | Recognised species at each release | Context only. Fourteen irregular snapshots include splits and mergers. No annual differences. |

The NASA, JPL, amphibian and reptile inputs are transcriptions. Offline checks
verify the archived tables and transformations. They cannot confirm the original
responses. The mammal extract differs from the full upstream CSV by design.

From the repository root, run

```sh
python3 scripts/audit.py --dataset scientific-discoveries
python3 -m unittest discover -s datasets/scientific-discoveries
python3 datasets/scientific-discoveries/sources/sci-mammals/fetch.py --check
```

The last command requires network access to the pinned GitHub file.

## Further candidates

These are proposed screens for a future data collection pass. Require a dated
snapshot and cross-check the event definition before adding any of them.

| Candidate and starting point | Count once per | Main audit question |
|---|---|---|
| [New nuclides](https://people.nscl.msu.edu/~thoennes/isotopes/) | Proton and neutron number pair in the first credited identification paper | Can the attribution ledger separate new isotopes from new isomers, revised priorities and retractions? Accelerator commissioning is a major confounder. |
| [New mineral species](https://www.ima-mineralogy.org/Minlist.htm) | Accepted mineral species in its first description year | Can new descriptions be separated from redefinitions, renamings and grandfathered minerals? Approval and publication years differ. |
| [Pulsars](https://www.atnf.csiro.au/research/pulsar/psrcat/) | Distinct pulsar by discovery reference | Check discovery dates against papers and resolve aliases across surveys. Separate survey launch effects from search improvements. |
| [Fossil taxa](https://paleobiodb.org/) | Accepted genus by original description year | Exclude occurrence records and quantify synonym revisions. Check recent literature coverage before interpreting a downturn. |
| [Fish species](https://www.calacademy.org/scientists/projects/eschmeyers-catalog-of-fishes) | Valid species by original description year | Compare annual new descriptions with surviving names. A taxonomic revision can change the historical series. |

The pinned astromol tables also contain secure first detections in other
environments. Applying the same filter with only the environment changed gives
35 molecules in protoplanetary disks, 78 in external galaxies, 12 in exoplanet
atmospheres and 15 in ice. These answer where a molecule has been seen. The
same molecule can occur in several groups. Keep these separate from first
identifications in interstellar or circumstellar gas. The latest qualifying
extragalactic entry is dated 2022, so coverage needs checking before treating
later years as zero.
