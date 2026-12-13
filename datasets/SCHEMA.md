# Dataset Provenance Schema (`/datasets/<id>/`)

Every dataset lives in its own directory under `/datasets/<id>/` (lowercase kebab-case identifier).

## Directory layout

```text
datasets/<id>/
├── meta.json      # Required: clinical metadata & provenance record
├── data.csv       # Primary tabular data (or named CSVs listed in meta.json)
└── fetch.py       # Optional: reproducible retrieval / transform script
```

## Required fields in `meta.json`

| Field | Type | Description |
|---|---|---|
| `id` | string | Directory name (`^[a-z0-9-]+$`) |
| `title` | string | Concise, clinical title |
| `short_title` | string | Compact title for facet cards |
| `metric` | string | One-sentence definition of what is measured and unit |
| `unit` | string | Short unit label (e.g. `ECI points`, `disclosures / quarter`, `minutes`) |
| `cadence` | string | Observation frequency (e.g. `event`, `quarterly`, `monthly`, `annual`) |
| `coverage` | string | Time span and scope (e.g. `2023-02 to 2026-11 (257 models)`) |
| `as_of` | string | ISO date `YYYY-MM-DD` of the upstream snapshot |
| `source_name` | string | Upstream publisher / maintainer |
| `source_url` | string | Canonical upstream URL |
| `upstream_repo` | string | Optional intermediate repo URL if vendored from another collection |
| `citation` | string | Plain-text citation |
| `license` | string | Upstream license or terms |
| `method` | string | Factual note on retrieval, parsing, or transformation |
| `limitations` | string[] | Short clinical bullet statements of known scope limits |
| `files` | object[] | Array of `{ "path": "data.csv", "role": "primary", "description": "...", "columns": ["..."] }` |
| `dashboards` | string[] | Dashboard IDs that consume this dataset (supports cross-dashboard reuse) |

## Validation

Run `python3 scripts/validate.py` after adding or modifying any dataset. It validates every `meta.json`, checks CSV existence and header consistency, and regenerates `datasets/manifest.json`.
