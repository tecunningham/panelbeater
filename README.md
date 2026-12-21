# panelbeater

Static, zero-build GitHub Pages dashboard hub built with vanilla ES modules and [Observable Plot](https://observablehq.com/plot/).

Live site: https://tecunningham.github.io/panelbeater/

## Local development

No install or build step required. Serve the repo root with any static HTTP server:

```bash
python3 -m http.server 8000
```

Open `http://localhost:8000` and refresh after editing any file in `src/` or `datasets/`.

## Architecture

- **Dashboards & subtabs** (`src/dashboards/`):
  - `benchmarks`: ECI log-odds over time (`eci`), composite indices (`indices`), time horizons (`time-horizon`), benchmark facet grid (`facets`), cost, tokens and steps of benchmark runs (`costs`), inference-time scaling curves (`scaling`), swarm scaling (`swarm`), perplexity (`perplexity`).
  - `curve-bending`: real-world metrics (`overview` facet default, plus `cyber`, `math-problems`, `math-bounds`, `optimization`, `discoveries`, `historical-discoveries`, `forecast-error`, `prediction-error`, `lab-rd`, `other`).
  - `labs`: cross-lab facet overview and per-lab subtabs (`openai`, `anthropic`, `google-deepmind`, `xai`, `meta-ai`, `deepseek`).
  - `financials`: revenue, capex, valuations, inference costs.
  - `econ-forecasts`: macro & AI-impact economic forecast timelines and breakdowns.
  - `persuasion`: AI persuasion RCT meta-analysis forest plot + study breakdowns.
  - `r-and-d`: cumulative R&D vs cumulative progress (Bloom et al. + AI series).
- **Scratch dashboards** (`src/dashboards/scratch.js`): unlisted from the main nav; accessible via direct URL `#scratch/<id>` and the subtle footer `Scratch` index link.
- **Two tab archetypes**:
  - **Facet view**: responsive grid of compact Observable Plot small multiples; clicking any card deep-links to its zoomed view.
  - **Zoomed view**: screenshot-ready figure frame with interactive controls (URL-synced), hover tooltips (`Plot.tip`), one-click **Copy link**, **PNG** export, **CSV** download, **GitHub** link, a **Data provenance** diagram and a collapsible **Data lineage** drawer.
- **Canonical visual language & style guide** ([`STYLE.md`](STYLE.md), [`src/theme.js`](src/theme.js)): fixed hex color per AI lab, clinical zero-fluff chrome, centered x-axis labels, and upward-reading rotated y-axis labels (`labelAnchor: "center"`) by default across dashboards.
- **Deep-linking** (`src/router.js`): hash routing (`#<dashboard>/<tab>?k=v`) preserves tab, filters, scale, and selected series in the URL.

## Dataset provenance & auditing (`/datasets/<id>/`)

See [`datasets/SCHEMA.md`](datasets/SCHEMA.md). Every dataset folder stores:
- `meta.json` — clinical metadata, citations, limitations, and dashboard usage
- `data.csv` (or named CSVs) — processed data served directly from repo root
- `sources/` + `sources/sources.json` — archived files, including documented extracts and transcriptions, with SHA-256 hashes and retrieval dates
- `build.py` — 100% offline deterministic pipeline regenerating processed CSVs from `sources/` (plus `sources/audit_*.png` verification overlays for PDF/image digitization)

On a chart detail page, follow **Data provenance** from publisher URLs to local files, processing scripts and chart data. **Trace a series** switches paths on comparison charts. **Check local file** compares the served bytes with the manifest’s SHA-256 on HTTPS or localhost. Pull dates and statuses come from the archive record. A matching local file says nothing about later attempts to contact the publisher.

When adding a chart, pass the contributing file names to `renderZoomFrame` through `provenance.files`. Paths are relative to `sources/` and a trailing slash includes a collection. Use a callback for changing controls and `choices` for multi-series charts. [Series selectors](src/series-sources.js) include examples of cross-dataset inputs. An unmapped chart is labelled **Dataset inputs**. With a local server running and Python Playwright and Chromium installed, run `python3 scripts/check_provenance.py http://127.0.0.1:3000/` to check detail pages, exercise selectors and verify linked repository paths.

Fast validation (<1s):

```bash
python3 scripts/validate.py
python3 scripts/validate.py --check
```

Two-stage async audits (archive SHA-256 verification + offline deterministic `build.py` byte-diff, plus optional live upstream URL check):

```bash
python3 scripts/audit.py              # offline: archive hashes + full build.py reproduction
python3 scripts/audit.py --online     # offline + check live upstream URLs for drift/availability
```


The [operational forecast source tracker](datasets/operational-forecasts/SOURCES.md) records coverage, access gaps and pending data retrievals.

The [scientific discoveries source notes](datasets/scientific-discoveries/SOURCES.md) explain the annual comparison, catalogue checks and criteria for adding series.
The [historical discoveries source notes](datasets/historical-discoveries/SOURCES.md) explain the difference between publication dates, reported finds and AI-assisted fieldwork.
