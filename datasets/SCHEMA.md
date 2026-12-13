# Dataset Provenance & Audit Schema (`/datasets/<id>/`)

Every dataset lives in its own directory under `/datasets/<id>/` (lowercase kebab-case identifier) and is structured for two-stage auditing:

1. **Upstream ↔ Local Archive audit:** check live online URLs against archived local copies (SHA-256 hashes & timestamps). Local originals are retained under `sources/` so analyses remain reproducible even if upstream URLs disappear or change.
2. **Local Archive → Processed Data audit:** deterministically re-run `build.py` offline against `sources/` only, verifying byte-for-byte reproduction of processed CSVs (and generating visual verification overlays for any PDF/image-digitized figures).

## Directory layout

```text
datasets/<id>/
├── meta.json             # Required: clinical metadata, citations, limitations, dashboard usage
├── data.csv              # Primary processed tabular data (or named CSVs listed in meta.json)
├── build.py              # Recommended: 100% offline deterministic transform from sources/ -> CSVs
└── sources/              # Archived unmodified upstream originals (PDFs, HTML, JSON, CSV)
    ├── sources.json      # Required when sources/ exists: URL, retrieved_at, sha256, bytes per file
    ├── <original-files>  # Exact local copies of online sources
    └── audit_*.png       # Visual audit overlays for any image/PDF-digitized charts
```

## Required fields in `meta.json`

| Field | Type | Description |
|---|---|---|
| `id` | string | Directory name (`^[a-z0-9][a-z0-9-]*$`) |
| `title` | string | Concise, clinical title |
| `short_title` | string | Compact title for facet cards |
| `metric` | string | One-sentence definition of what is measured and unit |
| `unit` | string | Short unit label |
| `cadence` | string | Observation frequency (`event`, `quarterly`, `monthly`, `annual`) |
| `coverage` | string | Time span and scope |
| `as_of` | string | ISO date `YYYY-MM-DD` of the upstream snapshot |
| `source_name` | string | Upstream publisher / maintainer |
| `source_url` | string | Canonical upstream URL |
| `upstream_repo` | string | Optional intermediate repo URL |
| `citation` | string | Plain-text citation |
| `license` | string | Upstream license or terms |
| `method` | string | Factual note on retrieval, parsing, or transformation |
| `limitations` | string[] | Short clinical bullet statements of known scope limits |
| `files` | object[] | Processed files `{ "path", "role", "description", "columns" }` |
| `dashboards` | string[] | Dashboard IDs that consume this dataset |
| `pipeline` | object | Optional audit metadata `{ "build_script": "build.py", "sources_manifest": "sources/sources.json", "audit_artifacts": ["sources/audit_*.png"] }` |

## `sources/sources.json` schema

```json
{
  "schema_version": 1,
  "sources": [
    {
      "filename": "gemini_4_carbon.pdf",
      "url": "https://storage.googleapis.com/deepmind-media/gemini/gemini_4_carbon_safety_report.pdf",
      "retrieved_at": "2026-12-13T16:46:00Z",
      "sha256": "<64-hex>",
      "bytes": 7456123,
      "content_type": "application/pdf",
      "notes": "Page 14 Fig. 3.1 (GCI v2) digitized via build.py"
    }
  ]
}
```

## Fast validation vs async audits

- **Fast validation (<1s, run after any dataset edit):**
  ```bash
  python3 scripts/validate.py
  python3 scripts/validate.py --check
  ```
- **Offline downstream pipeline audit (zero network — verifies SHA-256 hashes of all archived originals + re-runs every `build.py` into a temp dir and byte-diffs against committed CSVs):**
  ```bash
  python3 scripts/audit.py --offline
  ```
- **Online upstream drift audit (occasional async check — compares live URLs against archived SHA-256s without overwriting local files):**
  ```bash
  python3 scripts/audit.py --online
  ```
