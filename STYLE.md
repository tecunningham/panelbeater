# Panelbeater Style Guide

Visual, editorial, and Observable Plot conventions for all dashboards in `panelbeater`.

> **General principle:** Every guideline below is a default, not a rigid rule. Deviate whenever a specific chart, data structure, or layout clearly reads better with an exception.

---

## 1. Axes & Labels

- **X-axis labels are centered below the axis by default.** Override Observable Plot's default right-aligned `"Label →"` placement with `labelAnchor: "center"`. Choose `marginBottom` to match tick height: `38–42px` for single-line numeric/categorical ticks, and **`50–52px` for `type: "utc"` date axes** whose two-line ticks (e.g. `Jan` / `2025`) otherwise collide with a centered label:
  ```js
  marginBottom: 52, // 50–52px for utc two-line ticks; 38–42px for single-line ticks
  x: {
    type: "utc",
    label: "Model release date",
    labelAnchor: "center",
  }
  ```
- **Y-axis labels read upwards by default.** On standard vertical-y charts (time series, scatters, log-log plots, vertical bars), rotate the y-axis title `-90°` along the left axis using Observable Plot's centered anchor:
  ```js
  marginLeft: 62, // leave clearance between tick labels and rotated title (typically 56–68px)
  y: {
    label: "Metric name (units)",
    labelAnchor: "center",
    grid: true,
  }
  ```
  - Choose `marginLeft` to fit both the widest y-axis tick label and the rotated axis title without collision (roughly `56–60px` for 2–3 character ticks like `0..100` or `1%..99%`; `62–68px` for wider ticks like `$600B`, `16 hr`, or `100K×`; `72–80px` for 6-character ticks like `$1000B`).
  - **Sensible exceptions:**
    - Horizontal bar charts, dumbbell charts, and forest plots with categorical y-axes (`y: { label: null }`).
    - Compact small-multiple facet sparklines that omit axis titles (`x: { label: null }`, `y: { label: null }`) because the card header already states the metric and units.
    - Dual-axis or custom-annotated panels where a horizontal top-left label or direct callout is clearer.
- **Explicit measure names and units.** Both axes should state the concrete underlying quantity (e.g., `"Effective researchers (1971 = 1)"` rather than `"R&D"`, `"Human-equivalent task horizon (p50, log scale)"` rather than `"Score"`).
- **Log-odds y-axes show percentages.** Never label log-odds ticks with raw logit values (`-2, 0, +2`); use `logitTicks()` and `fmtLogitPct()` from [`src/theme.js`](src/theme.js) so ticks read `1%, 10%, 50%, 90%, 99%`.
- **Separate panels for non-commensurable y-axes.** When two series use different evaluation corpora, scales, or estimands (e.g., OpenAI vs. Anthropic perplexity, or AI-vs-human vs. AI-vs-neutral persuasion effects), place them in separate aligned panels rather than forcing a shared y-axis.

---

## 2. Plot Layout & Visual Hierarchy

- **Clinical, zero-fluff chrome above plots.** Keep headers, titles, and controls compact so the chart appears immediately near the top of the viewport. Put methodology notes, caveats, downloads, and collapsible data-lineage drawers **below** the plot.
- **Screenshot-ready zoomed views.** Every zoomed view should be self-explanatory in isolation (title, units, key reference lines, direct labels or compact legend, and bottom provenance bar with Copy link / PNG / CSV / GitHub links).
- **Direct labels over legends where clean.** Prefer unobstructed end-of-line or inline labels (with light halo strokes and vertical collision relaxation) so readers can read implications directly off the chart without eye-tracking back and forth to a legend.
- **Two tab archetypes:**
  1. **Facet view** (default for most dashboards): responsive small-multiple grid surfacing the key series at a glance; clicking any card deep-links into its zoomed view. Keep sibling facets/panels within a view at **uniform width and plot height** (avoid mixing full-width and half-width cards unless one is a distinct summary chart).
  2. **Zoomed view**: full-width interactive plot with URL-synced controls (`replaceParams`) and hover tooltips (`Plot.tip`).
- **Visual grouping for multi-group facet views.** When a view renders multiple groups of facets (e.g., domains on Curve-Bending, time-horizon suites, benchmark areas, or perplexity time-series vs. capability panels), wrap each group in a faint framed container (`.facet-group` via `renderFacetGroup()` in [`src/components.js`](src/components.js)) with a subtle tinted background (`--group-bg`), crisp border (`--line-soft`), and integrated top group header.
- **Equal-magnitude geometry when comparing elasticities/ratios.** For log-log scaling plots (such as R&D vs. progress), enforce equal pixel-per-decade geometry (`1:1` square plot area so `45°` corresponds to elasticity `β = 1`), using a zoomed inset panel when outliers (e.g., Moore's Law) compress other series.
- **Pre-trend baseline, monotonic defaults & cardinal metrics for curve-bending.** Curve-bending series **must include pre-AI / pre-trend baseline data** so readers can judge whether a real inflection occurred relative to the historical trajectory (AI-era-only benchmarks without pre-trend, such as FrontierMath Open Problems, are excluded from the Overview). Default real-world progress series to monotonic quantities oriented so upward movement means more capability or tighter bounds (inverting error/loss/upper-bound metrics when helpful, with clear axis wording). Prefer **cardinal value metrics** (e.g., speedup factors, mathematical constant bounds, Elo, Brier/accuracy scores) or **closures from a fixed baseline problem set** over raw counts of contributions (such as arXiv paper counts or cumulative counts of record events), which can be inflated by smaller incremental contributions. Highlight `2026-onwards` consistently across curves.
- **Pre-trend linearity for curve-bending y-scales (`linear` vs. `log`).** Choose `linear` vs. `log` scaling so that the **pre-trend (pre-2026 baseline) is approximately linear**, making any post-2026 bend or acceleration immediately visible against a straight baseline. Default to `log` when pre-2026 growth or decay is exponential/multiplicative (e.g., training speedups, error-decay curves, exponential cumulative discovery catalogues such as exoplanets, near-Earth asteroids, or space molecules) and `linear` when the pre-2026 trajectory is roughly linear (e.g., annual flow counts, steady taxonomic accrual, linear CVE disclosure totals). Clearly note log scales on facet footers/axes and keep a `Linear / Log` toggle on zoomed views.

---

## 3. Color & Typography

- **Canonical lab palette (`src/theme.js`).** Always resolve AI lab colors via `getLabColor(lab)` (`LAB_COLORS`) so every lab keeps the exact same hex color across every dashboard.
- **Shared theme helper.** Always pass `style: plotStyle()` (or `plotStyle(true)` for compact facet cards) from [`src/theme.js`](src/theme.js) and read theme tokens via `getPlotTheme()`.
- **Editorial tone.** Clinical, concise, academic-economist prose. No promotional language, decorative KPI cards, or speculative narrative fluff.

---

## 4. Annotations (Series Context, Breakpoints & Ranges)

Important empirical caveats, regime shifts, definition changes, and structural breakpoints are tracked via structured per-dataset annotations (optional `annotations.json`; see [`datasets/SCHEMA.md`](datasets/SCHEMA.md)) rather than ad-hoc prose blocks above charts.

- **Three annotation scopes:**
  1. `series` — context about the series as a whole (e.g., cohort freeze, measurement convention, scope break). Rendered subtly as a muted `ⓘ` indicator or compact clinical note line below the plot.
  2. `point` (`x`, optional `y`) — a specific date/year breakpoint or event (e.g., methodology change, Dennard scaling end). Rendered as a thin muted dotted vertical line (`#64748b`, `strokeOpacity: 0.5`, `strokeDasharray: "2,3"`) with a small muted label and hover detail.
  3. `range` (`x1`, `x2`) — a specific time window (e.g., supply-chain shock, catalogue expansion period). Rendered as a very light neutral shaded band (`rgba(100,116,139,0.08)`) with a tiny top-edge muted label.
- **Visual restraint:** Annotations must stay visually subordinate to the primary data curve (and to deliberate highlights such as the Curve-Bending `2026+` crimson band). Use muted neutral slate (`--muted`), 9.5–11px type, and collapsible/hover detail rather than loud callout boxes.

---

## 5. Observable Plot Implementation Notes

- **Never pass accessor functions to `r`, `strokeWidth`, `dx`, or `dy`** in Observable Plot marks (Observable Plot treats functions on those channels unexpectedly or throws); split marks by group with constant scalar values instead.
- **Never use `Plot.tickY` on continuous `utc` x-scales**; use `Plot.ruleY` or `Plot.dot` as appropriate.
- **Preserve deep-linkability.** Sync non-default view state (filters, scale, selected series) to URL hash query parameters via `replaceParams()`.
