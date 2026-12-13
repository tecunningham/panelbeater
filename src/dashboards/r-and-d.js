/**
 * R&D Dashboard (#r-and-d/overview, #r-and-d/explorer).
 * Cumulative R&D effort vs cumulative technological progress across 9 Bloom, Jones,
 * Van Reenen & Webb (2020) domains and 9 Santa Fe Performance Curve Database
 * (Wright's law) technologies. Zero hardcoded observations: loads /datasets/rnd-goldmine/.
 */

import * as Plot from "@observablehq/plot";
import {
  checkboxControl,
  el,
  renderFacetCard,
  renderFacetGrid,
  renderLineageDrawer,
  renderZoomFrame,
  segmentedControl,
  selectControl,
} from "../components.js";
import { getMeta, loadCsv } from "../data.js";
import { navigate, replaceParams } from "../router.js";
import { getPlotTheme, plotStyle } from "../theme.js";

const DATASET_ID = "rnd-goldmine";
const BLOOM_COLOR = "#2c6fbb";
const WRIGHT_COLOR = "#c0622f";

const OVERLAY_PALETTE = [
  "#2563eb",
  "#d96b27",
  "#0f766e",
  "#7c3aed",
  "#dc2626",
  "#0284c7",
  "#ca8a04",
  "#db2777",
  "#4b5563",
];

let cachedData = null;

async function loadRndData() {
  if (cachedData) return cachedData;
  const [meta, rawBloom, rawWright, rawSummary] = await Promise.all([
    getMeta(DATASET_ID),
    loadCsv(DATASET_ID, "bloom_panel.csv"),
    loadCsv(DATASET_ID, "wright_panel.csv"),
    loadCsv(DATASET_ID, "summary.csv"),
  ]);

  const bloom = rawBloom.map((r) => ({
    domain: r.domain,
    category: r.category,
    year: Number(r.year),
    input_flow: Number(r.input_flow),
    cum_input: Number(r.cum_input),
    init_stock: Number(r.init_stock),
    g0: Number(r.g0),
    output: Number(r.output),
    progress: Number(r.progress),
    invert_output: r.invert_output === "true",
    input_unit: r.input_unit,
    output_unit: r.output_unit,
  }));

  const wright = rawWright.map((r) => ({
    technology: r.technology,
    year: Number(r.year),
    cum_production: Number(r.cum_production),
    unit_cost: Number(r.unit_cost),
    inv_cost: Number(r.inv_cost),
    input_unit: r.input_unit,
    output_unit: r.output_unit,
    source_file: r.source_file,
  }));

  const summary = rawSummary.map((r) => ({
    ...r,
    year_start: Number(r.year_start),
    year_end: Number(r.year_end),
    n_obs: Number(r.n_obs),
    beta: r.beta ? Number(r.beta) : null,
    elasticity: r.elasticity_inv_beta ? Number(r.elasticity_inv_beta) : null,
    learning_rate: r.learning_rate_pct ? Number(r.learning_rate_pct) : null,
    r2: r.r2 ? Number(r.r2) : null,
  }));

  cachedData = { meta, bloom, wright, summary };
  return cachedData;
}

function olsBeta(xs, ys) {
  // Fit ln(X) ~ beta * ln(Y) so slope on log(Y) vs log(X) is 1/beta
  if (xs.length < 2) return { beta: NaN, r2: NaN };
  const lxs = xs.map((v) => Math.log(v));
  const lys = ys.map((v) => Math.log(v));
  const n = lxs.length;
  const mx = lxs.reduce((s, v) => s + v, 0) / n;
  const my = lys.reduce((s, v) => s + v, 0) / n;
  let num = 0;
  let denY = 0;
  let denX = 0;
  for (let i = 0; i < n; i++) {
    num += (lxs[i] - mx) * (lys[i] - my);
    denX += (lxs[i] - mx) ** 2;
    denY += (lys[i] - my) ** 2;
  }
  const beta = denY > 1e-12 ? num / denY : NaN;
  const r2 = denX > 1e-12 && denY > 1e-12 ? (num * num) / (denX * denY) : NaN;
  return { beta, r2 };
}

/** Recompute cumulative input under alternate pre-sample stock assumptions. */
function recomputeBloomStock(rows, stockMode) {
  if (stockMode === "default") return rows;
  const sorted = [...rows].sort((a, b) => a.year - b.year);
  if (!sorted.length) return sorted;
  let initStock = 0;
  if (stockMode === "fast5") initStock = sorted[0].input_flow / 0.05;
  else if (stockMode === "none") initStock = 0;
  else initStock = sorted[0].init_stock;
  let running = initStock;
  return sorted.map((r) => {
    running += r.input_flow;
    return { ...r, cum_input: running };
  });
}

function buildBetaRays(x0, y0, xMax, yMax, betas = [0.5, 1, 2, 4, 8]) {
  const segs = [];
  const labels = [];
  const lx0 = Math.log10(x0);
  const ly0 = Math.log10(y0);
  const lxMax = Math.log10(xMax);
  const lyMax = Math.log10(yMax);
  const dxMax = Math.max(0.05, lxMax - lx0);
  const dyMax = Math.max(0.05, lyMax - ly0);

  for (const b of betas) {
    const slope = 1 / b; // d(log10 y) / d(log10 x)
    const dx = Math.min(dxMax, dyMax / slope);
    const dy = slope * dx;
    const xe = 10 ** (lx0 + dx);
    const ye = 10 ** (ly0 + dy);
    segs.push({ beta: b, x1: x0, y1: y0, x2: xe, y2: ye, isUnit: b === 1 });
    const lblText = b === 0.25 ? "β=¼" : b === 0.5 ? "β=½" : b === 1 ? "β=1 (45°)" : `β=${b}`;
    labels.push({
      beta: b,
      x: 10 ** (lx0 + dx * (b === 1 ? 0.82 : 0.94)),
      y: 10 ** (ly0 + dy * (b === 1 ? 0.82 : 0.94)),
      text: lblText,
      isUnit: b === 1,
    });
  }
  return { segs, labels };
}

function fmtShort(v) {
  if (!Number.isFinite(v)) return "";
  const av = Math.abs(v);
  if (av >= 1e9) return `${+(v / 1e9).toPrecision(2)}B`;
  if (av >= 1e6) return `${+(v / 1e6).toPrecision(2)}M`;
  if (av >= 1e3) return `${+(v / 1e3).toPrecision(2)}K`;
  if (av >= 1) return `${+v.toPrecision(2)}`;
  if (av >= 0.01) return `${+v.toPrecision(2)}`;
  return v.toExponential(0);
}

/* ==========================================================================
   TAB 1: OVERVIEW (FACET VIEW)
   ========================================================================== */
async function renderOverview(container, params) {
  const { meta, bloom, wright, summary } = await loadRndData();
  let mode = params.mode === "time" ? "time" : "loglog";

  const bloomMap = new Map();
  for (const r of bloom) {
    if (!bloomMap.has(r.domain)) bloomMap.set(r.domain, []);
    bloomMap.get(r.domain).push(r);
  }
  const wrightMap = new Map();
  for (const r of wright) {
    if (!wrightMap.has(r.technology)) wrightMap.set(r.technology, []);
    wrightMap.get(r.technology).push(r);
  }
  const sumByKey = new Map(summary.map((s) => [`${s.panel}|${s.series}`, s]));

  const bloomOrder = summary
    .filter((s) => s.panel === "bloom")
    .sort((a, b) => (a.beta || 99) - (b.beta || 99))
    .map((s) => s.series);

  const wrightOrder = summary
    .filter((s) => s.panel === "wright")
    .sort((a, b) => (b.learning_rate || 0) - (a.learning_rate || 0))
    .map((s) => s.series);

  const host = el("div");

  const renderFacets = () => {
    host.innerHTML = "";
    const theme = getPlotTheme();

    const bloomCards = bloomOrder.map((dom) => {
      const seq = bloomMap.get(dom) || [];
      const sm = sumByKey.get(`bloom|${dom}`);
      const x0 = seq[0]?.cum_input || 1;
      const y0 = seq[0]?.progress || 1;
      const idxSeq = seq.map((r) => ({
        ...r,
        xIdx: r.cum_input / x0,
        yIdx: r.progress / y0,
      }));
      const decades = idxSeq.filter((r) => r.year % 10 === 0);

      return renderFacetCard({
        title: dom,
        subtitle: `${seq[0]?.year}–${seq[seq.length - 1]?.year} · ${seq[0]?.output_unit}`,
        badge: sm && Number.isFinite(sm.beta) ? `β ≈ ${sm.beta.toFixed(1)}` : "—",
        badgeTone: sm && sm.beta < 1 ? "live" : "",
        footerLeft: sm ? `R²=${sm.r2.toFixed(2)}` : "",
        footerRight: "Explore →",
        onClick: () => navigate("r-and-d", "explorer", { panel: "bloom", series: dom, view: mode }),
        renderPlot: (width) => {
          if (mode === "time") {
            const pts = [
              ...idxSeq.map((r) => ({ year: r.year, val: r.yIdx, kind: "Progress (A)" })),
              ...idxSeq.map((r) => ({ year: r.year, val: r.xIdx, kind: "Cum. R&D (R̄)" })),
            ];
            return Plot.plot({
              width,
              height: 155,
              marginLeft: 40,
              marginRight: 10,
              marginTop: 10,
              marginBottom: 26,
              style: plotStyle(true),
              x: { label: null, tickFormat: (d) => String(d), ticks: 4 },
              y: { type: "log", label: null, tickFormat: fmtShort, ticks: 4, grid: true },
              marks: [
                Plot.line(pts.filter((p) => p.kind === "Cum. R&D (R̄)"), {
                  x: "year",
                  y: "val",
                  stroke: theme.muted,
                  strokeDasharray: "3,2",
                  strokeWidth: 1.4,
                }),
                Plot.line(pts.filter((p) => p.kind === "Progress (A)"), {
                  x: "year",
                  y: "val",
                  stroke: BLOOM_COLOR,
                  strokeWidth: 2,
                }),
              ],
            });
          }

          const xMax = Math.max(...idxSeq.map((r) => r.xIdx)) * 1.15;
          const yMax = Math.max(...idxSeq.map((r) => r.yIdx)) * 1.25;
          const { segs } = buildBetaRays(1, 1, xMax, yMax, [0.5, 1, 2, 4, 8]);

          return Plot.plot({
            width,
            height: 155,
            marginLeft: 42,
            marginRight: 10,
            marginTop: 10,
            marginBottom: 26,
            style: plotStyle(true),
            x: { type: "log", domain: [0.95, xMax], label: null, tickFormat: fmtShort, ticks: 4, grid: true },
            y: { type: "log", domain: [Math.min(0.92, Math.min(...idxSeq.map((r) => r.yIdx)) * 0.95), yMax], label: null, tickFormat: fmtShort, ticks: 4, grid: true },
            marks: [
              Plot.link(segs, {
                x1: "x1",
                y1: "y1",
                x2: "x2",
                y2: "y2",
                stroke: (d) => (d.isUnit ? theme.ink : theme.line),
                strokeWidth: (d) => (d.isUnit ? 1.1 : 0.7),
                strokeOpacity: (d) => (d.isUnit ? 0.65 : 0.6),
                strokeDasharray: (d) => (d.isUnit ? null : "2,2"),
              }),
              Plot.line(idxSeq, { x: "xIdx", y: "yIdx", stroke: BLOOM_COLOR, strokeWidth: 2.1 }),
              Plot.dot(decades, { x: "xIdx", y: "yIdx", fill: BLOOM_COLOR, r: 2.5 }),
            ],
          });
        },
      });
    });

    const wrightCards = wrightOrder.map((tech) => {
      const seq = wrightMap.get(tech) || [];
      const sm = sumByKey.get(`wright|${tech}`);
      const x0 = seq[0]?.cum_production || 1;
      const y0 = seq[0]?.inv_cost || 1;
      const idxSeq = seq.map((r) => ({
        ...r,
        xIdx: r.cum_production / x0,
        yIdx: r.inv_cost / y0,
      }));
      const decades = idxSeq.filter((r) => Math.round(r.year) % 10 === 0);

      return renderFacetCard({
        title: tech,
        subtitle: `${Math.round(seq[0]?.year)}–${Math.round(seq[seq.length - 1]?.year)} · ${sm ? `−${sm.learning_rate.toFixed(0)}%/doubling` : ""}`,
        badge: sm && Number.isFinite(sm.beta) ? `β ≈ ${sm.beta.toFixed(1)}` : "—",
        badgeTone: sm && sm.learning_rate >= 30 ? "live" : "",
        footerLeft: sm ? `b=${sm.elasticity.toFixed(2)} · R²=${sm.r2.toFixed(2)}` : "",
        footerRight: "Explore →",
        onClick: () => navigate("r-and-d", "explorer", { panel: "wright", series: tech, view: mode }),
        renderPlot: (width) => {
          if (mode === "time") {
            return Plot.plot({
              width,
              height: 155,
              marginLeft: 40,
              marginRight: 10,
              marginTop: 10,
              marginBottom: 26,
              style: plotStyle(true),
              x: { label: null, tickFormat: (d) => String(d), ticks: 4 },
              y: { type: "log", label: null, tickFormat: fmtShort, ticks: 4, grid: true },
              marks: [
                Plot.line(idxSeq, { x: "year", y: "xIdx", stroke: theme.muted, strokeDasharray: "3,2", strokeWidth: 1.4 }),
                Plot.line(idxSeq, { x: "year", y: "yIdx", stroke: WRIGHT_COLOR, strokeWidth: 2 }),
              ],
            });
          }

          const xMax = Math.max(...idxSeq.map((r) => r.xIdx)) * 1.15;
          const yMax = Math.max(...idxSeq.map((r) => r.yIdx)) * 1.25;
          const { segs } = buildBetaRays(1, 1, xMax, yMax, [0.5, 1, 2, 4, 8]);

          return Plot.plot({
            width,
            height: 155,
            marginLeft: 42,
            marginRight: 10,
            marginTop: 10,
            marginBottom: 26,
            style: plotStyle(true),
            x: { type: "log", domain: [0.95, xMax], label: null, tickFormat: fmtShort, ticks: 4, grid: true },
            y: { type: "log", domain: [Math.min(0.92, Math.min(...idxSeq.map((r) => r.yIdx)) * 0.95), yMax], label: null, tickFormat: fmtShort, ticks: 4, grid: true },
            marks: [
              Plot.link(segs, {
                x1: "x1",
                y1: "y1",
                x2: "x2",
                y2: "y2",
                stroke: (d) => (d.isUnit ? theme.ink : theme.line),
                strokeWidth: (d) => (d.isUnit ? 1.1 : 0.7),
                strokeOpacity: (d) => (d.isUnit ? 0.65 : 0.6),
                strokeDasharray: (d) => (d.isUnit ? null : "2,2"),
              }),
              Plot.line(idxSeq, { x: "xIdx", y: "yIdx", stroke: WRIGHT_COLOR, strokeWidth: 2.1 }),
              Plot.dot(decades, { x: "xIdx", y: "yIdx", fill: WRIGHT_COLOR, r: 2.5 }),
            ],
          });
        },
      });
    });

    host.append(
      el("div", { class: "facet-section-title" }, "Bloom, Jones, Van Reenen & Webb (2020) — Cumulative R&D vs Progress (start = 1, sorted by β)"),
      renderFacetGrid(bloomCards),
      el("div", { class: "facet-section-title", style: { marginTop: "20px" } }, "Wright's Law (Santa Fe PCDB) — Cumulative Production vs Inverted Unit Cost (start = 1, sorted by learning rate)"),
      renderFacetGrid(wrightCards)
    );
  };

  const controlsBar = el(
    "div",
    { class: "zoom-chrome", style: { marginBottom: "10px" } },
    el(
      "div",
      { class: "zoom-chrome-left" },
      segmentedControl(
        "Facet mode",
        [
          { value: "loglog", label: "Cum. Input vs Progress (log-log)" },
          { value: "time", label: "Time-series (Progress solid · Cum. Input dashed)" },
        ],
        mode,
        (v) => {
          mode = v;
          replaceParams({ mode: v === "loglog" ? "" : v });
          renderFacets();
        }
      )
    )
  );

  container.append(controlsBar, host, renderLineageDrawer(meta, DATASET_ID));
  renderFacets();
}

/* ==========================================================================
   TAB 2: R&D VS PROGRESS EXPLORER (ZOOMED VIEW)
   ========================================================================== */
async function renderExplorer(container, params) {
  const { meta, bloom, wright, summary } = await loadRndData();

  const bloomDomains = Array.from(new Set(bloom.map((r) => r.domain))).sort();
  const wrightTechs = Array.from(new Set(wright.map((r) => r.technology))).sort();

  const state = {
    view: ["loglog", "time", "overlay"].includes(params.view) ? params.view : "loglog",
    panel: params.panel === "wright" ? "wright" : "bloom",
    series:
      params.panel === "wright"
        ? wrightTechs.includes(params.series)
          ? params.series
          : "Solar PV"
        : bloomDomains.includes(params.series)
        ? params.series
        : "US TFP",
    stockMode: ["default", "fast5", "none"].includes(params.stock) ? params.stock : "default",
    showRays: params.rays !== "0",
  };

  const syncUrl = () => {
    replaceParams({
      view: state.view === "loglog" ? "" : state.view,
      panel: state.panel === "bloom" ? "" : state.panel,
      series: state.series,
      stock: state.stockMode === "default" ? "" : state.stockMode,
      rays: state.showRays ? "" : "0",
    });
  };

  let zoomHandle = null;
  const seriesSelectHost = el("span", { style: { display: "inline-flex" } });
  const stockSelectHost = el("span", { style: { display: state.panel === "bloom" ? "inline-flex" : "none" } });

  const rebuildSeriesSelect = () => {
    const opts = state.panel === "bloom" ? bloomDomains : wrightTechs;
    if (!opts.includes(state.series)) state.series = opts[0];
    seriesSelectHost.innerHTML = "";
    seriesSelectHost.style.display = state.view === "overlay" ? "none" : "inline-flex";
    seriesSelectHost.appendChild(
      selectControl(state.panel === "bloom" ? "Domain" : "Technology", opts, state.series, (v) => {
        state.series = v;
        syncUrl();
        if (zoomHandle) zoomHandle.redraw();
      })
    );
    stockSelectHost.style.display = state.panel === "bloom" ? "inline-flex" : "none";
  };
  rebuildSeriesSelect();

  stockSelectHost.appendChild(
    selectControl(
      "Pre-sample stock",
      [
        { value: "default", label: "R₀/g (g floor 2%)" },
        { value: "fast5", label: "R₀/5% (smaller stock)" },
        { value: "none", label: "0 (no pre-sample stock)" },
      ],
      state.stockMode,
      (v) => {
        state.stockMode = v;
        syncUrl();
        if (zoomHandle) zoomHandle.redraw();
      }
    )
  );

  const renderPlot = (width) => {
    const theme = getPlotTheme();
    const isBloom = state.panel === "bloom";

    if (state.view === "overlay") {
      const names = isBloom ? bloomDomains : wrightTechs;
      const allPts = [];
      const endLabels = [];
      names.forEach((name, i) => {
        const color = OVERLAY_PALETTE[i % OVERLAY_PALETTE.length];
        const seq = isBloom
          ? recomputeBloomStock(bloom.filter((r) => r.domain === name), state.stockMode)
          : wright.filter((r) => r.technology === name).sort((a, b) => a.year - b.year);
        if (!seq.length) return;
        const x0 = isBloom ? seq[0].cum_input : seq[0].cum_production;
        const y0 = isBloom ? seq[0].progress : seq[0].inv_cost;
        const pts = seq.map((r) => ({
          name,
          color,
          year: r.year,
          x: (isBloom ? r.cum_input : r.cum_production) / x0,
          y: (isBloom ? r.progress : r.inv_cost) / y0,
        }));
        allPts.push(...pts);
        const last = pts[pts.length - 1];
        const { beta } = olsBeta(pts.map((p) => p.x), pts.map((p) => p.y));
        endLabels.push({ ...last, label: `${name} (β≈${Number.isFinite(beta) ? beta.toFixed(1) : "—"})` });
      });

      const xMax = Math.max(...allPts.map((p) => p.x)) * 2.2;
      const yMax = Math.max(...allPts.map((p) => p.y)) * 1.4;
      const yMin = Math.min(0.88, Math.min(...allPts.map((p) => p.y)) * 0.9);
      const { segs, labels } = buildBetaRays(1, 1, xMax, yMax, [0.25, 0.5, 1, 2, 4, 8]);

      // Dodge right-edge endpoint labels vertically in log10-y space so labels never overlap
      const logSpan = Math.max(0.5, Math.log10(yMax) - Math.log10(yMin));
      const minGapLog = logSpan * 0.045;
      const dodgedLabels = [...endLabels]
        .sort((a, b) => a.y - b.y)
        .map((d) => ({ ...d, ly: Math.log10(d.y) }));
      for (let i = 1; i < dodgedLabels.length; i++) {
        if (dodgedLabels[i].ly - dodgedLabels[i - 1].ly < minGapLog) {
          dodgedLabels[i].ly = dodgedLabels[i - 1].ly + minGapLog;
        }
      }
      const labelDraw = dodgedLabels.map((d) => ({ ...d, yLbl: 10 ** d.ly }));

      return Plot.plot({
        width,
        height: 470,
        marginLeft: 54,
        marginRight: 185,
        marginTop: 18,
        marginBottom: 42,
        style: plotStyle(),
        x: { type: "log", domain: [0.95, xMax], label: isBloom ? "Cumulative R&D effort (start year = 1, log)" : "Cumulative production (start year = 1, log)", tickFormat: fmtShort, grid: true },
        y: { type: "log", domain: [yMin, yMax], label: isBloom ? "Cumulative progress A (start year = 1, log)" : "Inverse unit cost 1/c (start year = 1, log)", tickFormat: fmtShort, grid: true },
        marks: [
          state.showRays
            ? Plot.link(segs, {
                x1: "x1",
                y1: "y1",
                x2: "x2",
                y2: "y2",
                stroke: (d) => (d.isUnit ? theme.ink : theme.line),
                strokeWidth: (d) => (d.isUnit ? 1.5 : 0.9),
                strokeDasharray: (d) => (d.isUnit ? null : "3,3"),
              })
            : null,
          state.showRays
            ? Plot.text(labels, { x: "x", y: "y", text: "text", fontSize: 10, fill: (d) => (d.isUnit ? theme.ink : theme.muted), dy: -6 })
            : null,
          Plot.line(allPts, { x: "x", y: "y", z: "name", stroke: "color", strokeWidth: 2.1 }),
          Plot.dot(allPts, {
            x: "x",
            y: "y",
            fill: "color",
            r: 2.6,
            tip: true,
            title: (d) => `${d.name} (${Math.round(d.year)})\nCum. input: ${d.x.toFixed(2)}× start\nProgress: ${d.y.toFixed(2)}× start`,
          }),
          Plot.link(labelDraw, {
            x1: "x",
            y1: "y",
            x2: () => xMax * 0.96,
            y2: "yLbl",
            stroke: "color",
            strokeOpacity: 0.35,
            strokeWidth: 1,
            strokeDasharray: "2,2",
          }),
          Plot.text(labelDraw, {
            x: () => xMax * 0.98,
            y: "yLbl",
            text: "label",
            dx: 4,
            textAnchor: "start",
            fontSize: 10.5,
            fontWeight: 500,
            fill: "color",
            stroke: theme.panel,
            strokeWidth: 2.5,
            paintOrder: "stroke",
          }),
        ].filter(Boolean),
      });
    }

    // Single series: Bloom or Wright
    const seq = isBloom
      ? recomputeBloomStock(bloom.filter((r) => r.domain === state.series), state.stockMode)
      : wright.filter((r) => r.technology === state.series).sort((a, b) => a.year - b.year);
    if (!seq.length) return el("div", {}, "No observations.");

    const color = isBloom ? BLOOM_COLOR : WRIGHT_COLOR;
    const xRaw = (r) => (isBloom ? r.cum_input : r.cum_production);
    const yRaw = (r) => (isBloom ? r.progress : r.inv_cost);
    const { beta, r2 } = olsBeta(seq.map(xRaw), seq.map(yRaw));

    if (state.view === "time") {
      const x0 = xRaw(seq[0]);
      const y0 = yRaw(seq[0]);
      const tPts = [
        ...seq.map((r) => ({ year: r.year, val: yRaw(r) / y0, series: "Progress (A / 1/cost, start=1)" })),
        ...seq.map((r) => ({ year: r.year, val: xRaw(r) / x0, series: isBloom ? "Cumulative R&D (R̄, start=1)" : "Cumulative production (X, start=1)" })),
      ];
      return Plot.plot({
        width,
        height: 430,
        marginLeft: 56,
        marginRight: 28,
        marginTop: 22,
        marginBottom: 40,
        style: plotStyle(),
        x: { label: "Year", tickFormat: (d) => String(d), grid: true },
        y: { type: "log", label: "Index (first year = 1, log scale)", tickFormat: fmtShort, grid: true },
        marks: [
          Plot.line(tPts.filter((p) => p.series.startsWith("Cum")), {
            x: "year",
            y: "val",
            stroke: theme.muted,
            strokeDasharray: "4,3",
            strokeWidth: 2,
          }),
          Plot.line(tPts.filter((p) => p.series.startsWith("Progress")), {
            x: "year",
            y: "val",
            stroke: color,
            strokeWidth: 2.6,
          }),
          Plot.dot(tPts, {
            x: "year",
            y: "val",
            fill: (d) => (d.series.startsWith("Progress") ? color : theme.muted),
            r: 3.4,
            tip: true,
            title: (d) => `${state.series} (${Math.round(d.year)})\n${d.series}: ${d.val.toFixed(2)}× start`,
          }),
        ],
      });
    }

    // Single-series Log-Log: Cumulative Input (X) vs Progress (Y) with beta rays and decade labels
    const x0 = xRaw(seq[0]);
    const y0 = yRaw(seq[0]);
    const xMax = Math.max(...seq.map(xRaw)) * 1.25;
    const yMax = Math.max(...seq.map(yRaw)) * 1.3;
    const yMin = Math.min(...seq.map(yRaw)) * 0.9;
    const { segs, labels } = buildBetaRays(x0, y0, xMax, yMax, [0.25, 0.5, 1, 2, 4, 8, 16]);
    const decades = seq.filter((r) => Math.round(r.year) % 10 === 0);

    return Plot.plot({
      width,
      height: 450,
      marginLeft: 62,
      marginRight: 30,
      marginTop: 22,
      marginBottom: 42,
      style: plotStyle(),
      x: {
        type: "log",
        domain: [x0 * 0.92, xMax],
        label: `${seq[0].input_unit} (log scale) · OLS β ≈ ${Number.isFinite(beta) ? beta.toFixed(2) : "—"} (R² = ${Number.isFinite(r2) ? r2.toFixed(3) : "—"})`,
        tickFormat: fmtShort,
        grid: true,
      },
      y: {
        type: "log",
        domain: [yMin, yMax],
        label: isBloom ? seq[0].output_unit : `Inverse unit cost: 1 / (${seq[0].output_unit})`,
        tickFormat: fmtShort,
        grid: true,
      },
      marks: [
        state.showRays
          ? Plot.link(segs, {
              x1: "x1",
              y1: "y1",
              x2: "x2",
              y2: "y2",
              stroke: (d) => (d.isUnit ? theme.ink : theme.line),
              strokeWidth: (d) => (d.isUnit ? 1.6 : 0.9),
              strokeDasharray: (d) => (d.isUnit ? null : "3,3"),
            })
          : null,
        state.showRays
          ? Plot.text(labels, {
              x: "x",
              y: "y",
              text: "text",
              fontSize: 10.5,
              fontWeight: (d) => (d.isUnit ? 600 : 400),
              fill: (d) => (d.isUnit ? theme.ink : theme.muted),
              dy: -7,
              stroke: theme.panel,
              strokeWidth: 2.5,
              paintOrder: "stroke",
            })
          : null,
        Plot.line(seq, { x: xRaw, y: yRaw, stroke: color, strokeWidth: 2.6 }),
        Plot.dot(seq, {
          x: xRaw,
          y: yRaw,
          fill: color,
          stroke: theme.panel,
          strokeWidth: 1,
          r: 3.6,
          tip: true,
          title: (r) =>
            isBloom
              ? `${r.domain} (${r.year})\nCum. R&D: ${fmtShort(r.cum_input)} (${r.input_unit})\nAnnual flow: ${fmtShort(r.input_flow)}\nOutput: ${fmtShort(r.output)} (${r.output_unit})`
              : `${r.technology} (${Math.round(r.year)})\nCum. production: ${fmtShort(r.cum_production)}\nUnit cost: ${fmtShort(r.unit_cost)} (${r.output_unit})`,
        }),
        Plot.text(decades, {
          x: xRaw,
          y: yRaw,
          text: (r) => String(Math.round(r.year)),
          dx: 8,
          dy: 3,
          textAnchor: "start",
          fontSize: 10.5,
          fill: theme.ink,
          stroke: theme.panel,
          strokeWidth: 3,
          paintOrder: "stroke",
        }),
      ].filter(Boolean),
    });
  };

  const controls = [
    segmentedControl(
      "View",
      [
        { value: "loglog", label: "Log-log (R̄ vs A)" },
        { value: "time", label: "Time-series" },
        { value: "overlay", label: "All 9 overlay" },
      ],
      state.view,
      (v) => {
        state.view = v;
        rebuildSeriesSelect();
        syncUrl();
        if (zoomHandle) zoomHandle.redraw();
      }
    ),
    segmentedControl(
      "Dataset",
      [
        { value: "bloom", label: "Bloom et al. (R&D)" },
        { value: "wright", label: "Wright's Law (PCDB)" },
      ],
      state.panel,
      (v) => {
        state.panel = v;
        rebuildSeriesSelect();
        syncUrl();
        if (zoomHandle) zoomHandle.redraw();
      }
    ),
    seriesSelectHost,
    stockSelectHost,
    checkboxControl("Constant-β rays", state.showRays, (c) => {
      state.showRays = c;
      syncUrl();
      if (zoomHandle) zoomHandle.redraw();
    }),
  ];

  zoomHandle = renderZoomFrame({
    title: "Cumulative R&D Effort vs Technological Progress (Jones Fishing-Out Model & Wright's Law)",
    subtitle:
      "In the Jones model (Ȧ = R A^(1−β)), integrating yields A^β = A₀^β + β R̄, so log-log slope d ln(A)/d ln(R̄) ≈ 1/β. Flatter curves imply larger β (stronger diminishing returns / faster seam thinning); the bold 45° ray marks β = 1. Toggle pre-sample stock R₀/g to verify sensitivity.",
    datasetId: DATASET_ID,
    primaryFile: "bloom_panel.csv",
    meta,
    controls,
    renderPlot,
    backAction: { label: "Overview", onClick: () => navigate("r-and-d", "overview") },
  });

  // Compact summary table of all 18 series
  const sumTable = el(
    "div",
    { style: { marginTop: "14px" } },
    el("div", { class: "pers-subhead" }, "Fitted diminishing-returns parameter β and Wright learning rates across all 18 series (summary.csv)"),
    el(
      "div",
      { class: "pers-table-wrap" },
      el(
        "table",
        { class: "pers-table" },
        el(
          "thead",
          {},
          el(
            "tr",
            {},
            el("th", {}, "Panel"),
            el("th", {}, "Domain / Technology"),
            el("th", {}, "Span"),
            el("th", { class: "num" }, "n"),
            el("th", { class: "num" }, "β (fishing-out)"),
            el("th", { class: "num" }, "Elasticity (1/β)"),
            el("th", { class: "num" }, "Learning rate"),
            el("th", { class: "num" }, "Log-log R²")
          )
        ),
        el(
          "tbody",
          {},
          summary.map((s) =>
            el(
              "tr",
              {
                style: { cursor: "pointer" },
                onclick: () => {
                  state.panel = s.panel;
                  state.series = s.series;
                  if (state.view === "overlay") state.view = "loglog";
                  rebuildSeriesSelect();
                  syncUrl();
                  if (zoomHandle) zoomHandle.redraw();
                  window.scrollTo({ top: 0, behavior: "smooth" });
                },
              },
              el("td", {}, el("span", { class: `pers-tag ${s.panel === "bloom" ? "verified" : ""}` }, s.panel)),
              el("td", {}, el("strong", {}, s.series)),
              el("td", { class: "mono" }, `${s.year_start}–${s.year_end}`),
              el("td", { class: "num" }, String(s.n_obs)),
              el("td", { class: "num" }, s.beta !== null ? s.beta.toFixed(2) : "—"),
              el("td", { class: "num" }, s.elasticity !== null ? s.elasticity.toFixed(3) : "—"),
              el("td", { class: "num" }, s.learning_rate !== null ? `−${s.learning_rate.toFixed(1)}%/2×` : "—"),
              el("td", { class: "num" }, s.r2 !== null ? s.r2.toFixed(3) : "—")
            )
          )
        )
      )
    )
  );

  const lineage = zoomHandle.element.querySelector(".lineage-drawer");
  if (lineage) zoomHandle.element.insertBefore(sumTable, lineage);
  else zoomHandle.element.appendChild(sumTable);

  container.appendChild(zoomHandle.element);
}

export const rndDashboard = {
  id: "r-and-d",
  label: "R&D",
  description: "Cumulative R&D effort vs cumulative technological progress (Bloom et al. 2020 and Wright's Law).",
  defaultTab: "overview",
  tabs: [
    { id: "overview", label: "Overview", kind: "facet", render: renderOverview },
    { id: "explorer", label: "R&D vs Progress", kind: "zoom", render: renderExplorer },
  ],
};
