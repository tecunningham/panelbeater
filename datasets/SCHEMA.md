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
| `sources` | object[] | Optional, for multi-publisher datasets: `[{ "name", "url" }]`, one entry per publisher. Shown in place of `source_name`/`source_url`, each with its own link |
| `sources_note` | string | Optional: one plain line shown in place of the publisher list when every series has its own publisher |
| `series_sources` | object | Optional, for composite datasets: `{ "<series name>": [{ "name", "url" }] }` listing the actual inputs of each series. Zoomed views of one series credit these instead of the dataset-wide list |
| `citation` | string | Plain-text citation |
| `license` | string | Upstream license or terms |
| `method` | string | Factual note on retrieval, parsing, or transformation |
| `description` | string[] | 2–3 concise clinical paragraphs describing what the dataset measures/represents, how the upstream source constructs it, and key interpretive caveats |
| `source_quotes` | object[] | Verbatim primary-source excerpts `{ "quote", "source", "location", "url", "archived_file"? }` serving as auditable source-of-truth definitions |
| `limitations` | string[] | Short clinical bullet statements of known scope limits |
| `files` | object[] | Processed files `{ "path", "role", "description", "columns" }` |
| `dashboards` | string[] | Dashboard IDs that consume this dataset |
| `pipeline` | object | Optional audit metadata `{ "build_script": "build.py", "sources_manifest": "sources/sources.json", "audit_artifacts": ["sources/audit_*.png"] }` |

### Example `source_quotes` entry

```json
{
  "quote": "Exact verbatim excerpt copied from the upstream document or archived local source.",
  "source": "Primary publication or repository name",
  "location": "Section, page, figure, or file path",
  "url": "https://example.org/primary-source",
  "archived_file": "sources/original_file.pdf"
}
```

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

The diagram reads `retrieved_at` (or legacy `fetched_at`) for each archived file. When a retrieval log records its outcome, include optional `pull_status` on that entry. Omit it when the outcome is unknown. The site displays “pull status unreported” in that case. This is a snapshot record. It cannot reveal later failed attempts that were never logged.

For reduced files, `sha256` describes the committed bytes. Use `extract_script` for the dataset-relative script path and `originals` for a list of raw inputs with their own `url` and `sha256`. Explain the reduction in `notes`. See [Scientific Discoveries](scientific-discoveries/sources/sources.json).

## Optional `annotations.json` schema

Datasets may include an optional `annotations.json` file to record structured empirical context about a series, a specific breakpoint, or a date/year range without cluttering chart code:

```json
{
  "schema_version": 1,
  "annotations": [
    {
      "id": "erdos-cohort-freeze",
      "series": "math-erdos",
      "scope": "series",
      "label": "Fixed Aug-2025 cohort (N=992)",
      "note": "Holds the initial 992 catalogued problems constant so newly transcribed already-solved problems do not inflate counts.",
      "source_url": "https://github.com/teorth/erdosproblems"
    },
    {
      "id": "dennard-scaling-end",
      "series": "Moore's law",
      "scope": "point",
      "x": 2006,
      "label": "End of Dennard scaling",
      "note": "Single-thread clock-speed scaling plateaued around 2005–2006; transistor density continued via multicore."
    },
    {
      "id": "supply-shock",
      "series": "Solar PV",
      "scope": "range",
      "x1": 2004,
      "x2": 2008,
      "label": "Polysilicon shortage",
      "note": "Temporary module price plateau during the 2004–2008 polysilicon bottleneck."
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
  pip install -r requirements.txt
  python3 scripts/audit.py --offline
  ```
- **Online upstream drift audit (occasional async check — compares live URLs against archived SHA-256s without overwriting local files):**
  ```bash
  python3 scripts/audit.py --online
  ```
