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
  - `benchmarks`: ECI log-odds over time (`eci`), benchmark facet grid (`facets`), perplexity (`perplexity`).
  - `curve-bending`: real-world metrics (`overview` facet default, plus `cyber`, `math-problems`, `math-bounds`, `optimization`, `forecasts`, `other`).
  - `labs`: cross-lab facet overview and per-lab subtabs (`openai`, `anthropic`, `google-deepmind`, `xai`, `meta-ai`, `deepseek`).
  - `financials`: revenue, capex, valuations, inference costs.
  - `persuasion`: AI persuasion RCT meta-analysis forest plot + study breakdowns.
  - `r-and-d`: cumulative R&D vs cumulative progress (Bloom et al. + AI series).
- **Scratch dashboards** (`src/dashboards/scratch.js`): unlisted from the main nav; accessible via direct URL `#scratch/<id>` and the subtle footer `Scratch` index link.
- **Two tab archetypes**:
  - **Facet view**: responsive grid of compact Observable Plot small multiples; clicking any card deep-links to its zoomed view.
  - **Zoomed view**: screenshot-ready figure frame with interactive controls (URL-synced), hover tooltips (`Plot.tip`), one-click **Copy link**, **PNG** export, **CSV** download, **GitHub** provenance link, and collapsible **Data lineage** drawer.
- **Canonical visual language** (`src/theme.js`): fixed hex color per AI lab shared across all dashboards.
- **Deep-linking** (`src/router.js`): hash routing (`#<dashboard>/<tab>?k=v`) preserves tab, filters, scale, and selected series in the URL.

## Dataset provenance (`/datasets/<id>/`)

See [`datasets/SCHEMA.md`](datasets/SCHEMA.md). Every dataset folder contains `meta.json` and raw CSV file(s) served directly from the repo root.

Validate all datasets and regenerate `datasets/manifest.json` (stdlib-only, <1s):

```bash
python3 scripts/validate.py
python3 scripts/validate.py --check
```
