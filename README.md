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
  - `benchmarks`: ECI log-odds over time (`eci`), benchmark facet grid (`facets`), cost, tokens and steps of benchmark runs (`costs`), inference-time scaling curves (`scaling`), perplexity (`perplexity`).
  - `curve-bending`: real-world metrics (`overview` facet default, plus `cyber`, `math-problems`, `math-bounds`, `optimization`, `forecast-error`, `prediction-error`, `lab-rd`, `other`).
  - `labs`: cross-lab facet overview and per-lab subtabs (`openai`, `anthropic`, `google-deepmind`, `xai`, `meta-ai`, `deepseek`).
  - `financials`: revenue, capex, valuations, inference costs.
  - `persuasion`: AI persuasion RCT meta-analysis forest plot + study breakdowns.
  - `r-and-d`: cumulative R&D vs cumulative progress (Bloom et al. + AI series).
  - `rsi`: interactive recursive self-improvement model with paced and unpaced ECI trajectories (`#rsi/model`). Edit labor and experiment growth (×/yr) and arrow elasticities. Efficiency and improvements are calculated. ECI levels track the OpenAI frontier from 2023 through today. Other historical series are simulated. The extended model is at `#rsi/extended`. Run model checks with `node --test tests/rsi.test.mjs` (Node 24).
- **Scratch dashboards** (`src/dashboards/scratch.js`): unlisted from the main nav; accessible via direct URL `#scratch/<id>` and the subtle footer `Scratch` index link.
- **Two tab archetypes**:
  - **Facet view**: responsive grid of compact Observable Plot small multiples; clicking any card deep-links to its zoomed view.
  - **Zoomed view**: screenshot-ready figure frame with interactive controls (URL-synced), hover tooltips (`Plot.tip`), one-click **Copy link**, **PNG** export, **CSV** download, **GitHub** provenance link, and collapsible **Data lineage** drawer.
- **Canonical visual language & style guide** ([`STYLE.md`](STYLE.md), [`src/theme.js`](src/theme.js)): fixed hex color per AI lab, clinical zero-fluff chrome, centered x-axis labels, and upward-reading rotated y-axis labels (`labelAnchor: "center"`) by default across dashboards.
- **Deep-linking** (`src/router.js`): hash routing (`#<dashboard>/<tab>?k=v`) preserves tab, filters, scale, and selected series in the URL.

## Dataset provenance & auditing (`/datasets/<id>/`)

See [`datasets/SCHEMA.md`](datasets/SCHEMA.md). Every dataset folder stores:
- `meta.json` — clinical metadata, citations, limitations, and dashboard usage
- `data.csv` (or named CSVs) — processed data served directly from repo root
- `sources/` + `sources/sources.json` — unmodified archived local copies of online originals (PDFs, HTML snapshots, JSON, CSV) with SHA-256 hashes & retrieval timestamps
- `build.py` — 100% offline deterministic pipeline regenerating processed CSVs from `sources/` (plus `sources/audit_*.png` verification overlays for PDF/image digitization)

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
