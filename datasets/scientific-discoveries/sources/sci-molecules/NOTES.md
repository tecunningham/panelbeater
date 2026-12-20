# Molecules in interstellar and circumstellar gas

Brett A. McGuire, [astromol](https://zenodo.org/badge/latestdoi/360663606),
[production data on the pre-release refactor branch](https://github.com/bmcguir2/astromol/tree/9e6e0466cbb091b47b5dcff298945666447f885d/astromol/data).
The two unmodified JSON files and MIT license come from that commit, dated
7 October 2026. The snapshot date describes the database version. Literature
coverage can lag it. The older main branch stops at 2024.

Follow [CensusView.current().ism_detections](https://github.com/bmcguir2/astromol/blob/9e6e0466cbb091b47b5dcff298945666447f885d/astromol/census.py).
Keep ISM/CSM detections with accepted history and secure status (the default
in models.py). Join the molecule label to exclude isotopic variants. Count a
molecule only once in this environment, even if observed at multiple sites.
The detection year can differ from the year a result was accepted. Years with
no qualifying records count as zero. Telescopes, laboratory spectroscopy and
targeted surveys all affect the discovery rate.

[Publisher regression checks](https://github.com/bmcguir2/astromol/blob/9e6e0466cbb091b47b5dcff298945666447f885d/tests/baselines/production_data.json)
give 214 through 2019, 220 through 2020, 259 through 2021, 325 through 2024
and 345 in the current snapshot. When refreshing, pin both files at the same
revision, check the schema and refresh the checks and cutoff together.
