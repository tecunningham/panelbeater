import { researchInputs, aiResearchInputs } from "../series-sources.js";
/**
 * R&D Dashboard (#r-and-d/investment, #r-and-d/experience, #r-and-d/ai).
 * Cumulative R&D effort vs cumulative technological progress across 12 Jones-law
 * domains (9 Bloom, Jones, Van Reenen & Webb 2020 + 3 modern hardware/biotech/software
 * extensions), 12 Wright's-law technologies (9 Santa Fe PCDB + 3 modern clean-energy
 * curves), and 12 AI R&D / experience curves + 14 published literature estimates of
 * returns to AI research. Zero hardcoded observations: loads /datasets/rnd-goldmine/
 * and /datasets/ai-rd-scaling/.
 *
 * Log-log plots use exact 1:1 equal-decade square geometry (innerW === innerH and
 * equal log10 spans on X and Y) so equal multiplicative changes produce equal pixel
 * displacements and β = 1 is visually 45°. Outlier-aware zoomed 1:1 panels handle
 * multi-order-of-magnitude outliers such as Moore's law, DNA sequencing, Solar PV,
 * Transistors, and DRAM.
 */

import * as Plot from "@observablehq/plot";
import {
  checkboxControl,
  el,
  renderFacetCard,
  renderFacetGrid,
  renderFacetGroup,
  renderLineageDrawer,
  renderZoomFrame,
  segmentedControl,
  selectControl,
} from "../components.js";
import { getMeta, loadCsv } from "../data.js";
import { navigate, replaceParams } from "../router.js";
import { getPlotTheme, plotStyle } from "../theme.js";
import { renderIdeasTab } from "./ai-ideas.js";

const DATASET_ID = "rnd-goldmine";
const AI_DATASET_ID = "ai-rd-scaling";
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
  "#059669",
  "#4f46e5",
  "#b45309",
  "#4b5563",
];

let cachedData = null;
let cachedAiData = null;

async function loadAiRndData() {
  if (cachedAiData) return cachedAiData;
  const [meta, rawJones, rawWright, rawSummary, rawLit, rawInputs] = await Promise.all([
    getMeta(AI_DATASET_ID),
    loadCsv(AI_DATASET_ID, "ai_jones_panel.csv"),
    loadCsv(AI_DATASET_ID, "ai_wright_panel.csv"),
    loadCsv(AI_DATASET_ID, "ai_summary.csv"),
    loadCsv(AI_DATASET_ID, "literature_estimates.csv"),
    loadCsv(AI_DATASET_ID, "ai_input_points.csv"),
  ]);

  const jones = rawJones.map((r) => ({
    domain: r.domain,
    category: r.category,
    date: r.date,
    year: Number(r.year),
    input_flow: Number(r.input_flow),
    cum_input: Number(r.cum_input),
    init_stock: Number(r.init_stock),
    output: Number(r.output),
    progress: Number(r.progress),
    raw_metric: r.raw_metric,
    input_unit: r.input_unit,
    output_unit: r.output_unit,
    source_short: r.source_short,
    note: r.note,
  }));

  const wright = rawWright.map((r) => ({
    technology: r.technology,
    category: r.category,
    date: r.date,
    year: Number(r.year),
    cum_experience: Number(r.cum_experience),
    unit_metric: Number(r.unit_metric),
    progress: Number(r.progress),
    raw_metric: r.raw_metric,
    input_unit: r.input_unit,
    output_unit: r.output_unit,
    is_inverse_cost: r.is_inverse_cost === "true",
    source_short: r.source_short,
    note: r.note,
  }));

  const summary = rawSummary.map((r) => ({
    ...r,
    n_obs: Number(r.n_obs),
    beta: r.beta ? Number(r.beta) : null,
    elasticity: r.elasticity_inv_beta ? Number(r.elasticity_inv_beta) : null,
    learning_rate: r.learning_rate_pct ? Number(r.learning_rate_pct) : null,
    r2: r.r2 ? Number(r.r2) : null,
  }));

  const literature = rawLit.map((r) => ({
    ...r,
    r_central: r.r_central ? Number(r.r_central) : null,
    r_lo: r.r_lo ? Number(r.r_lo) : null,
    r_hi: r.r_hi ? Number(r.r_hi) : null,
    beta: r.beta ? Number(r.beta) : null,
    lambda: r.lambda ? Number(r.lambda) : null,
    phi: r.phi ? Number(r.phi) : null,
    phi_lo: r.phi_lo ? Number(r.phi_lo) : null,
    phi_hi: r.phi_hi ? Number(r.phi_hi) : null,
  }));

  const inputPoints = new Map();
  for (const r of rawInputs) {
    if (!inputPoints.has(r.series)) inputPoints.set(r.series, []);
    inputPoints.get(r.series).push({
      date: r.date,
      year: Number(r.year),
      cum_input: Number(r.cum_input),
      init_stock: Number(r.init_stock),
      raw_input: r.raw_input,
      estimated: r.status === "estimated",
    });
  }

  cachedAiData = { meta, jones, wright, summary, literature, inputPoints };
  return cachedAiData;
}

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
    input_interpolated: r.input_interpolated === "true",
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

/* --------------------------------------------------------------------------
   EXPLICIT MEASURE LABELS (derived from CSV input_unit / output_unit metadata)
   -------------------------------------------------------------------------- */
function getMeasureLabels(row, isBloom) {
  if (!row) {
    return {
      xFull: "Cumulative R&D effort",
      yFull: "Cumulative progress",
      xShort: "Cum. R&D effort",
      yShort: "Progress",
      inputMeasure: "Cumulative R&D effort",
      outputMeasure: "Cumulative progress",
    };
  }

  if (isBloom) {
    const dom = row.domain;
    const iu = row.input_unit || "R&D effort";
    const ou = row.output_unit || "Progress";
    const inputMeasure = `Cum. ${iu}`;
    let outputMeasure = ou;
    let xShort = inputMeasure
      .replace("researcher-years", "res-yrs")
      .replace("semiconductor", "semi.")
      .replace("heart-disease publications", "heart papers")
      .replace("cancer publications", "cancer papers")
      .replace("NIPA IP-investment", "NIPA IP R&D")
      .replace("NVIDIA+AMD+Intel SEC R&D", "NVDA+AMD+INTC R&D")
      .replace("PubMed DNA-sequencing publications", "PubMed seq. papers");
    let yShort = ou;

    if (row.invert_output) {
      const cleanOut = ou.replace(/,\s*inverted\)/i, ")").replace(/\s*\(inverted\)/i, "");
      if (dom.toLowerCase().includes("cancer")) {
        outputMeasure = `1 / Cancer ${cleanOut}`;
        yShort = "1 / Cancer deaths per 100K (50+)";
      } else if (dom.toLowerCase().includes("heart")) {
        outputMeasure = `1 / Heart-disease ${cleanOut}`;
        yShort = "1 / Heart deaths per 100K (65–74)";
      } else if (dom === "DNA sequencing") {
        outputMeasure = "1 / Cost per human genome (USD)";
        yShort = "1 / Genome cost ($)";
      } else {
        outputMeasure = `1 / (${cleanOut})`;
        yShort = outputMeasure;
      }
    } else if (dom.toLowerCase().includes("yield")) {
      const crop = dom.replace(/\s+yields$/i, "");
      const unitMatch = ou.match(/\(([^)]+)\)/);
      const unit = unitMatch ? unitMatch[1] : "";
      outputMeasure = `${crop} yield (${unit}, HP-smoothed)`;
      yShort = `${crop} yield (${unit})`;
    } else if (dom === "Moore's law") {
      outputMeasure = "Transistor density (1971 = 1)";
      yShort = "Transistor density (1971 = 1)";
    } else if (dom === "AI / GPU hardware") {
      outputMeasure = "Frontier ML OP/s per Watt (Epoch AI)";
      yShort = "Frontier ML OP/s per W";
    } else if (dom === "Stockfish chess engine") {
      outputMeasure = "Win-odds multiplier vs 2008 (10^(ΔElo/400))";
      yShort = "Win-odds vs 2008 (10^(ΔElo/400))";
    } else if (dom === "New molecular entities") {
      outputMeasure = "Cum. FDA NME drug approvals (since 1940)";
      yShort = "Cum. FDA NME approvals";
    } else if (dom === "US TFP") {
      outputMeasure = "US TFP index (BLS MFP + R&D/IPP)";
      yShort = "US TFP (BLS MFP + R&D)";
    }

    return {
      xFull: inputMeasure,
      yFull: outputMeasure,
      xShort,
      yShort,
      inputMeasure,
      outputMeasure,
    };
  }

  // Wright's law (Santa Fe PCDB & Modern Energy/Storage)
  const iu = row.input_unit || "Cumulative production";
  const ou = row.output_unit || "Unit price";
  const inputMeasure = iu;
  const outputMeasure = `1 / ${ou}`;
  const xShort = iu
    .replace(/^Cumulative\s+/i, "Cum. ")
    .replace("thousand short tons", "k short tons")
    .replace("installed capacity", "capacity")
    .replace("global wind capacity", "wind capacity")
    .replace("global production", "production");
  const yShort = `1 / ${ou}`
    .replace("Price per ", "Price/")
    .replace("Module price per W (2025 USD)", "Module $/W ($25)")
    .replace("Cell price per kWh (2024 USD)", "Cell $/kWh ($24)")
    .replace("Onshore wind LCOE (USD/kWh)", "Wind LCOE ($/kWh)")
    .replace(" (2005 USD)", " ($05)")
    .replace(" (1958 USD)", " ($58)")
    .replace(" (USD)", " ($)")
    .replace(" (yen)", " (¥)")
    .replace(" (DKK)", " (DKK)")
    .replace("1,000 bits", "1k bits")
    .replace("megabyte", "MB");

  return {
    xFull: inputMeasure,
    yFull: outputMeasure,
    xShort,
    yShort,
    inputMeasure,
    outputMeasure,
  };
}

function olsBeta(xs, ys, isBloom = true) {
  // Jones (Bloom): fit ln(X) ~ beta * ln(Y); Wright: fit ln(Y) ~ b * ln(X), beta = 1/b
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
  const r2 = denX > 1e-12 && denY > 1e-12 ? (num * num) / (denX * denY) : NaN;
  if (isBloom) {
    const beta = denY > 1e-12 ? num / denY : NaN;
    return { beta, r2 };
  }
  const b = denX > 1e-12 ? num / denX : NaN;
  const beta = Number.isFinite(b) && Math.abs(b) > 1e-9 ? 1 / b : NaN;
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

/**
 * Input dots for time-series views: one per source figure, at that figure's own date.
 * Filled = reported; hollow = estimated or projected.
 */
function inputDots(points, { x = "year", y = "xIdx", r = 2.2, ...options } = {}) {
  const theme = getPlotTheme();
  return Plot.dot(points, {
    x,
    y,
    r,
    fill: (d) => (d.estimated ? theme.panel : theme.muted),
    stroke: theme.muted,
    strokeWidth: 1,
    ...options,
  });
}

/** AI input figures inside the plotted window, indexed to the input's value at the first outcome. */
function indexInputPoints(points, seq, x0, dropInitStock = false) {
  const first = seq[0].year;
  const last = seq[seq.length - 1].year;
  return (points || [])
    .filter((p) => p.year >= first && p.year <= last)
    .map((p) => ({ ...p, xIdx: Math.max(1e-6, p.cum_input - (dropInitStock ? p.init_stock : 0)) / x0 }));
}

function fmtShort(v) {
  if (!Number.isFinite(v)) return "";
  const av = Math.abs(v);
  if (av === 0) return "0";
  if (av >= 1e12) return `${+(v / 1e12).toPrecision(2)}T`;
  if (av >= 1e9) return `${+(v / 1e9).toPrecision(2)}B`;
  if (av >= 1e6) return `${+(v / 1e6).toPrecision(2)}M`;
  if (av >= 1e3) return `${+(v / 1e3).toPrecision(2)}K`;
  if (av >= 1) return `${+v.toPrecision(2)}`;
  if (av >= 0.001) return `${+v.toPrecision(2)}`;
  return v.toExponential(0);
}

function fmtMult(v) {
  if (!Number.isFinite(v)) return "";
  return `${fmtShort(v)}×`;
}

/**
 * Compute equal-decade log domains [xMin, xMax] and [yMin, yMax] so that
 * log10(xMax/xMin) === log10(yMax/yMin). Combined with innerW === innerH,
 * equal multiplicative changes produce identical pixel displacements.
 */
function squareLogDomains(xs, ys, { minDecades = 0.55, fixedDomain = null } = {}) {
  if (fixedDomain) {
    const [lo, hi] = fixedDomain;
    return {
      xDomain: [lo, hi],
      yDomain: [lo, hi],
      decades: Math.log10(hi / lo),
    };
  }
  const lxMin = Math.log10(Math.min(...xs));
  const lxMax = Math.log10(Math.max(...xs));
  const lyMin = Math.log10(Math.min(...ys));
  const lyMax = Math.log10(Math.max(...ys));
  const dx = lxMax - lxMin;
  const dy = lyMax - lyMin;
  const padXLo = Math.max(0.05, dx * 0.04);
  const padXHi = Math.max(0.09, dx * 0.07);
  const padYLo = Math.max(0.05, dy * 0.04);
  const padYHi = Math.max(0.09, dy * 0.07);
  const span = Math.max(minDecades, dx + padXLo + padXHi, dy + padYLo + padYHi);

  const x0 = lxMin - padXLo;
  const y0 = lyMin - padYLo;
  return {
    xDomain: [10 ** x0, 10 ** (x0 + span)],
    yDomain: [10 ** y0, 10 ** (y0 + span)],
    decades: span,
  };
}

/** Clean, collision-free tick values across arbitrary log10 spans (0.4 to 11+ decades). */
function niceLogTicks(domain, maxTicks = 5) {
  const [lo, hi] = domain;
  const l0 = Math.log10(lo);
  const l1 = Math.log10(hi);
  const span = l1 - l0;
  const eMin = Math.floor(l0);
  const eMax = Math.ceil(l1);

  let mults;
  let expStep = 1;
  if (span <= 1.25) {
    mults = [1, 1.5, 2, 3, 5, 7];
  } else if (span <= 2.3) {
    mults = maxTicks >= 5 ? [1, 2, 5] : [1, 3];
  } else if (span <= 4.5) {
    mults = [1];
  } else if (span <= 8.5) {
    mults = [1];
    expStep = 2;
  } else {
    mults = [1];
    expStep = 3;
  }

  const ticks = [];
  const startExp = expStep > 1 ? Math.ceil(eMin / expStep) * expStep : eMin;
  for (let e = startExp; e <= eMax; e += expStep) {
    for (const m of mults) {
      const val = m * 10 ** e;
      if (val >= lo * 0.999 && val <= hi * 1.001) ticks.push(val);
    }
  }
  if (ticks.length <= maxTicks + 2) return ticks;
  // Thin evenly while keeping first and last
  const stride = Math.ceil(ticks.length / maxTicks);
  return ticks.filter((_, idx) => idx % stride === 0);
}

/**
 * Build constant-β reference rays anchored at (x0, y0) and clipped exactly to
 * the log-log plot domain [xDomain, yDomain]. Only labels rays that traverse at
 * least 18% of the box span so labels never pile up near the origin.
 */
function buildBetaRays(x0, y0, xDomain, yDomain, betas = [0.25, 0.5, 1, 2, 4, 8], { topLabelFrac = null } = {}) {
  const segs = [];
  const labels = [];
  const lx0 = Math.log10(x0);
  const ly0 = Math.log10(y0);
  const lxMax = Math.log10(xDomain[1]);
  const lyMax = Math.log10(yDomain[1]);
  const boxSpan = Math.max(0.1, lxMax - Math.log10(xDomain[0]));
  const dxMax = Math.max(0.01, lxMax - lx0);
  const dyMax = Math.max(0.01, lyMax - ly0);

  for (const b of betas) {
    const slope = 1 / b; // d(log10 y) / d(log10 x)
    const dx = Math.min(dxMax, dyMax / slope);
    const dy = slope * dx;
    const len = Math.hypot(dx, dy);
    if (len < boxSpan * 0.14) continue;
    const xe = 10 ** (lx0 + dx);
    const ye = 10 ** (ly0 + dy);
    segs.push({ beta: b, x1: x0, y1: y0, x2: xe, y2: ye, isUnit: b === 1 });
    if (len >= boxSpan * 0.28 || b === 1) {
      const frac = topLabelFrac !== null && b <= 1 ? topLabelFrac : b === 1 ? 0.84 : 0.9;
      const lblText = b === 0.25 ? "β=¼" : b === 0.5 ? "β=½" : b === 1 ? "β=1 (45°)" : `β=${b}`;
      labels.push({
        beta: b,
        x: 10 ** (lx0 + dx * frac),
        y: 10 ** (ly0 + dy * frac),
        text: lblText,
        isUnit: b === 1,
      });
    }
  }
  return { segs, labels };
}

/** Symmetrically dodge right-edge labels in log10-y space so labels stay near their lines and never collide. */
function dodgeLogLabels(items, yDomain, minGapFrac = 0.052) {
  if (!items.length) return [];
  const lyMin = Math.log10(yDomain[0]);
  const lyMax = Math.log10(yDomain[1]);
  const span = Math.max(0.4, lyMax - lyMin);
  const minGap = span * minGapFrac;
  const arr = [...items]
    .sort((a, b) => a.y - b.y)
    .map((d) => ({ ...d, ly: Math.log10(Math.max(yDomain[0], Math.min(yDomain[1], d.y))) }));

  for (let iter = 0; iter < 18; iter++) {
    let moved = false;
    for (let i = 1; i < arr.length; i++) {
      const diff = arr[i].ly - arr[i - 1].ly;
      if (diff < minGap) {
        const push = (minGap - diff) / 2;
        arr[i - 1].ly -= push;
        arr[i].ly += push;
        moved = true;
      }
    }
    if (!moved) break;
  }
  // Keep inside vertical bounds cleanly
  const topCap = lyMax - span * 0.02;
  const botCap = lyMin + span * 0.02;
  if (arr[arr.length - 1].ly > topCap) {
    const shift = arr[arr.length - 1].ly - topCap;
    for (const d of arr) d.ly -= shift;
  }
  if (arr[0].ly < botCap) {
    const shift = botCap - arr[0].ly;
    for (const d of arr) d.ly += shift;
  }
  return arr.map((d) => ({ ...d, yLbl: 10 ** d.ly }));
}

/** Find where a sequence first crosses outside [xMax, yMax] for clean zoomed-in outlier callouts. */
function findBoxExit(pts, xDomain, yDomain) {
  const xHi = xDomain[1];
  const yHi = yDomain[1];
  for (let i = 1; i < pts.length; i++) {
    const p0 = pts[i - 1];
    const p1 = pts[i];
    if (p1.x > xHi || p1.y > yHi) {
      const lx0 = Math.log10(p0.x);
      const ly0 = Math.log10(p0.y);
      const lx1 = Math.log10(p1.x);
      const ly1 = Math.log10(p1.y);
      let t = 1;
      if (p1.x > xHi && lx1 > lx0) t = Math.min(t, (Math.log10(xHi) - lx0) / (lx1 - lx0));
      if (p1.y > yHi && ly1 > ly0) t = Math.min(t, (Math.log10(yHi) - ly0) / (ly1 - ly0));
      t = Math.max(0, Math.min(1, t));
      const xExit = 10 ** (lx0 + t * (lx1 - lx0));
      const yExit = 10 ** (ly0 + t * (ly1 - ly0));
      return { xExit, yExit, hitTop: yExit >= yHi * 0.96, hitRight: xExit >= xHi * 0.96 };
    }
  }
  return null;
}

/* ==========================================================================
   TAB 1: OVERVIEW (SQUARE 1:1 FACET VIEW)
   ========================================================================== */
async function renderLawTab(panelKey, container, params = {}) {
  const isBloom = panelKey === "bloom";
  const tabId = isBloom ? "investment" : "experience";
  const tabLabel = isBloom ? "Investment (Jones)" : "Experience (Wright)";

  // Deep-link into single-series zoom or all-9 overlay within the same tab
  if (params.series || params.view === "overlay") {
    return renderExplorer(container, { ...params, panel: panelKey });
  }

  const { meta, bloom, wright, summary } = await loadRndData();
  let mode = params.mode === "time" || params.view === "time" ? "time" : "loglog";
  let scaleMode = params.scale === "shared" ? "shared" : "series";

  const seriesMap = new Map();
  if (isBloom) {
    for (const r of bloom) {
      if (!seriesMap.has(r.domain)) seriesMap.set(r.domain, []);
      seriesMap.get(r.domain).push(r);
    }
  } else {
    for (const r of wright) {
      if (!seriesMap.has(r.technology)) seriesMap.set(r.technology, []);
      seriesMap.get(r.technology).push(r);
    }
  }
  const sumByKey = new Map(summary.map((s) => [`${s.panel}|${s.series}`, s]));

  const order = isBloom
    ? summary
        .filter((s) => s.panel === "bloom")
        .sort((a, b) => (a.beta || 99) - (b.beta || 99))
        .map((s) => s.series)
    : summary
        .filter((s) => s.panel === "wright")
        .sort((a, b) => (b.learning_rate || 0) - (a.learning_rate || 0))
        .map((s) => s.series);

  const host = el("div");
  const scaleHost = el("span", { style: { display: mode === "loglog" ? "inline-flex" : "none" } });

  const makeFacetPlot = ({ idxSeq, decades, labels, color, startYear, isSharedZoom, sharedHi, width }) => {
    const theme = getPlotTheme();
    if (mode === "time") {
      const pts = [
        ...idxSeq.map((r) => ({ year: r.year, val: r.yIdx, kind: "Outcome" })),
        ...idxSeq.map((r) => ({ year: r.year, val: r.xIdx, kind: "Input" })),
      ];
      const allVals = pts.map((p) => p.val);
      const yDom = [Math.min(0.9, Math.min(...allVals) * 0.92), Math.max(...allVals) * 1.2];
      return Plot.plot({
        width,
        height: 205,
        marginLeft: 50,
        marginRight: 18,
        marginTop: 10,
        marginBottom: 36,
        style: plotStyle(true),
        x: { label: "Year", labelAnchor: "center", tickFormat: (d) => String(d), ticks: 4 },
        y: {
          type: "log",
          domain: yDom,
          label: `Multiple (${startYear} = 1)`,
          labelAnchor: "center",
          ticks: niceLogTicks(yDom, 4),
          tickFormat: fmtMult,
          grid: true,
        },
        marks: [
          Plot.line(pts.filter((p) => p.kind === "Input"), {
            x: "year",
            y: "val",
            stroke: theme.muted,
            strokeDasharray: "3,2",
            strokeWidth: 1.5,
          }),
          Plot.line(pts.filter((p) => p.kind === "Outcome"), {
            x: "year",
            y: "val",
            stroke: color,
            strokeWidth: 2.1,
          }),
          inputDots(idxSeq.filter((r) => !r.input_interpolated), { r: idxSeq.length > 30 ? 1.1 : 1.9 }),
          // One dot per outcome data row
          Plot.dot(idxSeq, {
            x: "year",
            y: "yIdx",
            fill: color,
            r: idxSeq.length > 30 ? 1.6 : 2.4,
          }),
          Plot.dot(idxSeq, Plot.pointerX({ x: "year", y: "yIdx", r: 4, fill: theme.panel, stroke: color, strokeWidth: 1.8 })),
          Plot.tip(
            idxSeq,
            Plot.pointerX({
              x: "year",
              y: "yIdx",
              title: (d) =>
                `${d.series || labels.yShort} (${Math.round(d.year)})\n${labels.yShort}: ${fmtMult(d.yIdx)} (vs ${startYear})\n${labels.xShort}: ${fmtMult(d.xIdx)}`,
            })
          ),
        ],
      });
    }

    // Exact 1:1 equal-magnitude square log-log plot
    const mL = 54;
    const mR = 14;
    const mT = 10;
    const mB = 42;
    const boxSize = Math.min(235, Math.max(178, width - mL - mR));
    const xs = idxSeq.map((r) => r.xIdx);
    const ys = idxSeq.map((r) => r.yIdx);
    const { xDomain, yDomain } = squareLogDomains(xs, ys, {
      minDecades: 0.65,
      fixedDomain: isSharedZoom ? [0.9, sharedHi] : null,
    });
    const { segs } = buildBetaRays(1, 1, xDomain, yDomain, [0.5, 1, 2, 4, 8]);
    const unitSegs = segs.filter((s) => s.isUnit);
    const otherSegs = segs.filter((s) => !s.isUnit);
    const xTicks = niceLogTicks(xDomain, 4);
    const yTicks = niceLogTicks(yDomain, 4);

    const maxX = Math.max(...xs);
    const maxY = Math.max(...ys);
    const clippedNote =
      isSharedZoom && (maxX > sharedHi || maxY > sharedHi)
        ? `↗ extends to ${fmtMult(maxX)} in · ${fmtMult(maxY)} out`
        : null;

    const visibleSeq = isSharedZoom
      ? idxSeq.filter((r) => r.xIdx <= sharedHi && r.yIdx <= sharedHi)
      : idxSeq;

    return Plot.plot({
      width: boxSize + mL + mR,
      height: boxSize + mT + mB,
      marginLeft: mL,
      marginRight: mR,
      marginTop: mT,
      marginBottom: mB,
      style: plotStyle(true),
      x: {
        type: "log",
        domain: xDomain,
        label: `${labels.xShort} (${startYear}=1)`,
        labelAnchor: "center",
        ticks: xTicks,
        tickFormat: fmtMult,
        grid: true,
      },
      y: {
        type: "log",
        domain: yDomain,
        label: labels.yShort.includes("= 1") ? labels.yShort : `${labels.yShort} (${startYear}=1)`,
        labelAnchor: "center",
        ticks: yTicks,
        tickFormat: fmtMult,
        grid: true,
      },
      marks: [
        Plot.frame({ stroke: theme.lineSoft }),
        Plot.link(otherSegs, {
          x1: "x1",
          y1: "y1",
          x2: "x2",
          y2: "y2",
          stroke: theme.line,
          strokeWidth: 0.75,
          strokeOpacity: 0.65,
          strokeDasharray: "2,2",
        }),
        Plot.link(unitSegs, {
          x1: "x1",
          y1: "y1",
          x2: "x2",
          y2: "y2",
          stroke: theme.ink,
          strokeWidth: 1.15,
          strokeOpacity: 0.55,
        }),
        Plot.line(idxSeq, { x: "xIdx", y: "yIdx", stroke: color, strokeWidth: 2.2, clip: true }),
        Plot.dot(decades, { x: "xIdx", y: "yIdx", fill: color, r: 2.4, clip: true }),
        Plot.dot(visibleSeq, Plot.pointer({ x: "xIdx", y: "yIdx", r: 4.2, fill: theme.panel, stroke: color, strokeWidth: 1.8 })),
        Plot.tip(
          visibleSeq,
          Plot.pointer({
            x: "xIdx",
            y: "yIdx",
            title: (d) =>
              `${d.series || labels.yShort} · ${Math.round(d.year)}\n${labels.xShort}: ${fmtMult(d.xIdx)}\n${labels.yShort}: ${fmtMult(d.yIdx)}`,
          })
        ),
        clippedNote
          ? Plot.text([clippedNote], {
              frameAnchor: "top-right",
              dx: -5,
              dy: 7,
              fontSize: 9,
              fontWeight: 600,
              fill: color,
              stroke: theme.panel,
              strokeWidth: 3,
              paintOrder: "stroke",
            })
          : null,
      ].filter(Boolean),
    });
  };

  const renderFacets = () => {
    host.innerHTML = "";
    const isSharedZoom = scaleMode === "shared";
    const modernCategory = isBloom ? "Modern R&D" : "Modern Wright";
    const modernNames = order.filter((name) => sumByKey.get(`${panelKey}|${name}`)?.category === modernCategory);
    const histNames = order.filter((name) => sumByKey.get(`${panelKey}|${name}`)?.category !== modernCategory);

    const buildCard = (name) => {
      const seq = seriesMap.get(name) || [];
      const sm = sumByKey.get(`${panelKey}|${name}`);
      const x0 = isBloom ? seq[0]?.cum_input || 1 : seq[0]?.cum_production || 1;
      const y0 = isBloom ? seq[0]?.progress || 1 : seq[0]?.inv_cost || 1;
      const startYear = Math.round(seq[0]?.year);
      const endYear = Math.round(seq[seq.length - 1]?.year);
      const labels = getMeasureLabels(seq[0], isBloom);
      const idxSeq = seq.map((r) => ({
        ...r,
        series: name,
        xIdx: (isBloom ? r.cum_input : r.cum_production) / x0,
        yIdx: (isBloom ? r.progress : r.inv_cost) / y0,
      }));
      const decades = idxSeq.filter((r) => Math.round(r.year) % 10 === 0);
      const maxX = Math.max(...idxSeq.map((r) => r.xIdx));
      const maxY = Math.max(...idxSeq.map((r) => r.yIdx));

      return renderFacetCard({
        title: name,
        subtitle:
          mode === "time"
            ? `${startYear}–${endYear} · Solid: ${labels.yShort} · Dashed: ${labels.xShort}`
            : isBloom
              ? `${startYear}–${endYear} · Input ${fmtMult(maxX)} → Outcome ${fmtMult(maxY)}`
              : `${startYear}–${endYear} · ${sm ? `−${sm.learning_rate.toFixed(0)}%/2×` : ""} · ${fmtMult(maxX)} → ${fmtMult(maxY)}`,
        badge: sm && Number.isFinite(sm.beta) ? `β ≈ ${sm.beta.toFixed(1)}` : "—",
        badgeTone: isBloom ? (sm && sm.beta < 1 ? "live" : "") : sm && sm.learning_rate >= 30 ? "live" : "",
        footerLeft: sm
          ? isBloom
            ? `1/β=${sm.elasticity.toFixed(2)} · R²=${sm.r2.toFixed(2)}`
            : `b=${sm.elasticity.toFixed(2)} · R²=${sm.r2.toFixed(2)}`
          : "",
        footerRight: "Zoom →",
        onClick: () =>
          navigate("r-and-d", tabId, {
            series: name,
            ...(mode === "time" ? { view: "time" } : {}),
          }),
        renderPlot: (width) =>
          makeFacetPlot({
            idxSeq,
            decades,
            labels,
            color: isBloom ? BLOOM_COLOR : WRIGHT_COLOR,
            startYear,
            isSharedZoom,
            sharedHi: isBloom ? 85 : 90000,
            width,
          }),
      });
    };

    const scaleExplain =
      mode === "loglog"
        ? isSharedZoom
          ? isBloom
            ? "shared 1:1 square (1×–85× non-outlier box; 45° = β=1)"
            : "shared 1:1 square (1×–90K× box; 45° = β=1)"
          : "1:1 equal-magnitude square (1 decade X = 1 decade Y; 45° = β=1)"
        : "time series indexed to start year = 1 (Outcome solid, Input dashed · one dot per data point, none where the input is interpolated)";

    if (modernNames.length) {
      host.append(
        renderFacetGroup({
          title: isBloom
            ? "Modern Hardware, Biotech & Software Extensions (2001–2026)"
            : "Modern Energy & Storage Experience Curves (1975–2025)",
          subtitle: isBloom
            ? `SEC 10-K R&D, PubMed & Git commits vs Epoch AI, NHGRI & Stockfish Elo · ${scaleExplain}`
            : `OWID / IRENA (2025–2026) & Way (2026) global cumulative deployment vs real unit cost · ${scaleExplain}`,
          gridClass: "facet-grid-3",
          items: modernNames.map(buildCard),
        })
      );
    }

    host.append(
      renderFacetGroup({
        title: isBloom
          ? "Bloom, Jones, Van Reenen & Webb (2020) Historical Baseline (1967–2015)"
          : "Santa Fe Performance Curve Database Historical Baseline (1910–2007)",
        subtitle: scaleExplain,
        gridClass: "facet-grid-3",
        items: histNames.map(buildCard),
      })
    );
  };

  scaleHost.appendChild(
    segmentedControl(
      "Square scale",
      [
        { value: "series", label: "1:1 per series" },
        { value: "shared", label: "Shared 1:1 (zoomed)" },
      ],
      scaleMode,
      (v) => {
        scaleMode = v;
        replaceParams({ view: mode === "loglog" ? "" : mode, scale: v === "series" ? "" : v });
        renderFacets();
      }
    )
  );

  const controlsBar = el(
    "div",
    { class: "zoom-chrome", style: { marginBottom: "10px" } },
    el(
      "div",
      { class: "zoom-chrome-left" },
      segmentedControl(
        "View",
        [
          { value: "loglog", label: "Inputs vs Outputs (1:1)" },
          { value: "time", label: "Time series" },
        ],
        mode,
        (v) => {
          mode = v;
          scaleHost.style.display = v === "loglog" ? "inline-flex" : "none";
          replaceParams({ view: v === "loglog" ? "" : v, scale: scaleMode === "series" ? "" : scaleMode });
          renderFacets();
        }
      ),
      scaleHost,
      el(
        "button",
        {
          type: "button",
          class: "action-btn",
          onclick: () => navigate("r-and-d", tabId, { view: "overlay" }),
        },
        `All-${order.length} Overlay (${tabLabel}) →`
      )
    )
  );

  container.append(controlsBar, host, renderLineageDrawer(meta, DATASET_ID));
  renderFacets();
}

/* ==========================================================================
   ZOOMED SINGLE-SERIES & ALL-9 OVERLAY EXPLORER (SCOPED TO ACTIVE LAW TAB)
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
    zoomPreset: params.zoom || "non-outlier",
    showRays: params.rays !== "0",
  };

  const tabId = state.panel === "wright" ? "experience" : "investment";
  const tabLabel = state.panel === "wright" ? "Experience (Wright)" : "Investment (Jones)";

  const syncUrl = () => {
    replaceParams({
      view: state.view === "loglog" ? "" : state.view,
      series: state.view === "overlay" ? "" : state.series,
      stock: state.panel === "bloom" && state.stockMode !== "default" ? state.stockMode : "",
      zoom: state.view === "overlay" && state.zoomPreset !== "non-outlier" ? state.zoomPreset : "",
      rays: state.showRays ? "" : "0",
    });
  };

  let zoomHandle = null;
  const seriesSelectHost = el("span", { style: { display: "inline-flex" } });
  const stockSelectHost = el("span", { style: { display: state.panel === "bloom" ? "inline-flex" : "none" } });
  const zoomPresetHost = el("span", { style: { display: state.view === "overlay" ? "inline-flex" : "none" } });

  const rebuildDynamicControls = () => {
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

    zoomPresetHost.innerHTML = "";
    zoomPresetHost.style.display = state.view === "overlay" ? "inline-flex" : "none";
    const zOpts =
      state.panel === "bloom"
        ? [
            { value: "non-outlier", label: "Excl. super-linear outliers (1×–80×)" },
            { value: "tight", label: "Core zoom (1×–12×)" },
          ]
        : [
            { value: "non-outlier", label: "Excl. extreme outliers (1×–100K×)" },
            { value: "tight", label: "Industrial zoom (1×–1,000×)" },
          ];
    if (!zOpts.some((o) => o.value === state.zoomPreset)) state.zoomPreset = "non-outlier";
    zoomPresetHost.appendChild(
      selectControl("Zoom inset", zOpts, state.zoomPreset, (v) => {
        state.zoomPreset = v;
        syncUrl();
        if (zoomHandle) zoomHandle.redraw();
      })
    );
  };
  rebuildDynamicControls();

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

    /* ----------------------------------------------------------------------
       VIEW A: ALL-9 OVERLAY — SIDE-BY-SIDE FULL 1:1 SQUARE + ZOOMED 1:1 SQUARE
       ---------------------------------------------------------------------- */
    if (state.view === "overlay") {
      const names = isBloom ? bloomDomains : wrightTechs;
      const allPts = [];
      const seriesStats = [];
      names.forEach((name, i) => {
        const color = OVERLAY_PALETTE[i % OVERLAY_PALETTE.length];
        const seq = isBloom
          ? recomputeBloomStock(bloom.filter((r) => r.domain === name), state.stockMode)
          : wright.filter((r) => r.technology === name).sort((a, b) => a.year - b.year);
        if (!seq.length) return;
        const labels = getMeasureLabels(seq[0], isBloom);
        const x0 = isBloom ? seq[0].cum_input : seq[0].cum_production;
        const y0 = isBloom ? seq[0].progress : seq[0].inv_cost;
        const pts = seq.map((r) => ({
          name,
          color,
          year: r.year,
          x: (isBloom ? r.cum_input : r.cum_production) / x0,
          y: (isBloom ? r.progress : r.inv_cost) / y0,
          xDesc: labels.xShort,
          yDesc: labels.yShort,
        }));
        allPts.push(...pts);
        const last = pts[pts.length - 1];
        const { beta } = olsBeta(pts.map((p) => p.x), pts.map((p) => p.y), isBloom);
        seriesStats.push({
          name,
          color,
          pts,
          last,
          beta,
          label: `${name} (β≈${Number.isFinite(beta) ? beta.toFixed(1) : "—"})`,
        });
      });

      const fullSq = squareLogDomains(
        allPts.map((p) => p.x),
        allPts.map((p) => p.y),
        { minDecades: 2 }
      );
      const zoomHi = isBloom
        ? state.zoomPreset === "tight"
          ? 12
          : 80
        : state.zoomPreset === "tight"
        ? 1000
        : 100000;
      const zoomSq = squareLogDomains([], [], { fixedDomain: [0.85, zoomHi] });

      // Compute common inner square size so both left (full) & right (zoomed + direct labels) align cleanly
      const mL = 56;
      const mT = 26;
      const mB = 48;
      const mRLeft = 22;
      const mRRight = 188;
      const gap = 18;
      const sideBySide = width >= 940;
      const boxSize = sideBySide
        ? Math.min(395, Math.max(280, Math.floor((width - gap - (mL + mRLeft) - (mL + mRRight)) / 2)))
        : Math.min(420, Math.max(260, width - mL - mRRight));

      const xAxisTitle = isBloom
        ? "Cum. R&D effort (researcher-yrs / papers / commits, start = 1)"
        : "Cum. production / capacity (domain units, start = 1)";
      const yAxisTitle = isBloom
        ? "Outcome progress (OP/s·W / 1/cost / Elo / density / yields / TFP, start = 1)"
        : "Inverse unit cost 1 / price (start = 1)";

      // --- Left Panel: Full 1:1 square with dashed zoom box ---
      const fullRays = buildBetaRays(1, 1, fullSq.xDomain, fullSq.yDomain, [0.25, 0.5, 1, 2, 4, 8]);
      const fullOutliers = dodgeLogLabels(
        seriesStats
          .filter((s) => s.last.x > zoomHi || s.last.y > zoomHi)
          .map((s) => ({
            x: s.last.x,
            y: s.last.y,
            color: s.color,
            text: s.label,
            isRightEdge: Math.log10(s.last.x) > Math.log10(fullSq.xDomain[0]) + fullSq.decades * 0.52,
          })),
        fullSq.yDomain,
        0.058
      );

      const leftSvg = Plot.plot({
        width: boxSize + mL + mRLeft,
        height: boxSize + mT + mB,
        marginLeft: mL,
        marginRight: mRLeft,
        marginTop: mT,
        marginBottom: mB,
        style: plotStyle(),
        x: {
          type: "log",
          domain: fullSq.xDomain,
          label: xAxisTitle,
          labelAnchor: "center",
          ticks: niceLogTicks(fullSq.xDomain, 5),
          tickFormat: fmtMult,
          grid: true,
        },
        y: {
          type: "log",
          domain: fullSq.yDomain,
          label: yAxisTitle,
          labelAnchor: "center",
          ticks: niceLogTicks(fullSq.yDomain, 5),
          tickFormat: fmtMult,
          grid: true,
        },
        marks: [
          Plot.frame({ stroke: theme.lineSoft }),
          // Dashed zoom region highlight
          Plot.rect([{ x1: zoomSq.xDomain[0], x2: zoomSq.xDomain[1], y1: zoomSq.yDomain[0], y2: zoomSq.yDomain[1] }], {
            x1: "x1",
            x2: "x2",
            y1: "y1",
            y2: "y2",
            fill: theme.accent,
            fillOpacity: 0.06,
            stroke: theme.accent,
            strokeWidth: 1.3,
            strokeDasharray: "4,3",
          }),
          Plot.text([{ x: zoomSq.xDomain[0], y: zoomSq.yDomain[1], text: "Zoomed →" }], {
            x: "x",
            y: "y",
            text: "text",
            dx: 4,
            dy: -6,
            textAnchor: "start",
            fontSize: 9.5,
            fontWeight: 600,
            fill: theme.accent,
            stroke: theme.panel,
            strokeWidth: 3,
            paintOrder: "stroke",
          }),
          state.showRays
            ? Plot.link(
                fullRays.segs.filter((s) => !s.isUnit),
                { x1: "x1", y1: "y1", x2: "x2", y2: "y2", stroke: theme.line, strokeWidth: 0.85, strokeDasharray: "3,3" }
              )
            : null,
          state.showRays
            ? Plot.link(
                fullRays.segs.filter((s) => s.isUnit),
                { x1: "x1", y1: "y1", x2: "x2", y2: "y2", stroke: theme.ink, strokeWidth: 1.4, strokeOpacity: 0.7 }
              )
            : null,
          state.showRays
            ? Plot.text(fullRays.labels, {
                x: "x",
                y: "y",
                text: "text",
                fontSize: 9.5,
                fill: theme.muted,
                dy: -6,
                stroke: theme.panel,
                strokeWidth: 2.5,
                paintOrder: "stroke",
              })
            : null,
          Plot.line(allPts, { x: "x", y: "y", z: "name", stroke: "color", strokeWidth: 2.0 }),
          Plot.dot(allPts, {
            x: "x",
            y: "y",
            fill: "color",
            r: 2.2,
            tip: true,
            title: (d) => `${d.name} (${Math.round(d.year)})\n${d.xDesc}: ${fmtMult(d.x)}\n${d.yDesc}: ${fmtMult(d.y)}`,
          }),
          Plot.text(fullOutliers, {
            x: "x",
            y: "yLbl",
            text: "text",
            dx: 6,
            dy: -2,
            textAnchor: "start",
            filter: (d) => !d.isRightEdge,
            fontSize: 9.5,
            fontWeight: 600,
            fill: "color",
            stroke: theme.panel,
            strokeWidth: 3,
            paintOrder: "stroke",
          }),
          Plot.text(fullOutliers, {
            x: "x",
            y: "yLbl",
            text: "text",
            dx: -7,
            dy: -2,
            textAnchor: "end",
            filter: (d) => d.isRightEdge,
            fontSize: 9.5,
            fontWeight: 600,
            fill: "color",
            stroke: theme.panel,
            strokeWidth: 3,
            paintOrder: "stroke",
          }),
        ].filter(Boolean),
      });

      // --- Right Panel: Zoomed 1:1 square excluding outliers + direct right-edge labels ---
      const inBoxEndpoints = [];
      const exitCallouts = [];

      for (const s of seriesStats) {
        const inside = s.last.x <= zoomHi && s.last.y <= zoomHi;
        if (inside) {
          inBoxEndpoints.push({
            x: s.last.x,
            y: s.last.y,
            color: s.color,
            label: s.label,
          });
        } else {
          const ex = findBoxExit(s.pts, zoomSq.xDomain, zoomSq.yDomain);
          if (ex) {
            exitCallouts.push({
              x: ex.xExit,
              y: ex.yExit,
              color: s.color,
              hitTop: ex.hitTop,
              label: `${ex.hitTop ? "↑" : "↗"} ${s.name} (to ${fmtMult(Math.max(s.last.x, s.last.y))})`,
            });
          }
        }
      }

      const dodgedInBox = dodgeLogLabels(inBoxEndpoints, zoomSq.yDomain, 0.055);
      const labelAnchorX = zoomSq.xDomain[1];
      const topExits = exitCallouts.filter((c) => c.hitTop).sort((a, b) => a.x - b.x);
      const rightExits = exitCallouts.filter((c) => !c.hitTop).sort((a, b) => b.y - a.y);
      const zoomRays = buildBetaRays(1, 1, zoomSq.xDomain, zoomSq.yDomain, [0.25, 0.5, 1, 2, 4, 8], {
        topLabelFrac: topExits.length ? 0.52 : null,
      });

      const rightSvg = Plot.plot({
        width: boxSize + mL + mRRight,
        height: boxSize + mT + mB,
        marginLeft: mL,
        marginRight: mRRight,
        marginTop: mT,
        marginBottom: mB,
        style: plotStyle(),
        x: {
          type: "log",
          domain: zoomSq.xDomain,
          label: xAxisTitle,
          labelAnchor: "center",
          ticks: niceLogTicks(zoomSq.xDomain, 5),
          tickFormat: fmtMult,
          grid: true,
        },
        y: {
          type: "log",
          domain: zoomSq.yDomain,
          label: yAxisTitle,
          labelAnchor: "center",
          ticks: niceLogTicks(zoomSq.yDomain, 5),
          tickFormat: fmtMult,
          grid: true,
        },
        marks: [
          Plot.frame({ stroke: theme.accent, strokeOpacity: 0.55 }),
          state.showRays
            ? Plot.link(
                zoomRays.segs.filter((s) => !s.isUnit),
                { x1: "x1", y1: "y1", x2: "x2", y2: "y2", stroke: theme.line, strokeWidth: 0.85, strokeDasharray: "3,3" }
              )
            : null,
          state.showRays
            ? Plot.link(
                zoomRays.segs.filter((s) => s.isUnit),
                { x1: "x1", y1: "y1", x2: "x2", y2: "y2", stroke: theme.ink, strokeWidth: 1.4, strokeOpacity: 0.7 }
              )
            : null,
          state.showRays
            ? Plot.text(zoomRays.labels, {
                x: "x",
                y: "y",
                text: "text",
                fontSize: 9.5,
                fill: theme.muted,
                dy: -6,
                stroke: theme.panel,
                strokeWidth: 2.5,
                paintOrder: "stroke",
              })
            : null,
          Plot.line(allPts, { x: "x", y: "y", z: "name", stroke: "color", strokeWidth: 2.1, clip: true }),
          Plot.dot(
            allPts.filter((p) => p.x <= zoomHi && p.y <= zoomHi),
            {
              x: "x",
              y: "y",
              fill: "color",
              r: 2.5,
              tip: true,
              title: (d) => `${d.name} (${Math.round(d.year)})\n${d.xDesc}: ${fmtMult(d.x)}\n${d.yDesc}: ${fmtMult(d.y)}`,
            }
          ),
          // Right-edge leader lines & direct labels (positioned cleanly in the right margin)
          Plot.link(dodgedInBox, {
            x1: "x",
            y1: "y",
            x2: () => labelAnchorX,
            y2: "yLbl",
            stroke: "color",
            strokeOpacity: 0.35,
            strokeWidth: 1,
            strokeDasharray: "2,2",
          }),
          Plot.text(dodgedInBox, {
            x: () => labelAnchorX,
            y: "yLbl",
            text: "label",
            dx: 6,
            textAnchor: "start",
            fontSize: 10.5,
            fontWeight: 600,
            fill: "color",
            stroke: theme.panel,
            strokeWidth: 3,
            paintOrder: "stroke",
          }),
          // Top-edge / right-edge callouts for clipped outlier series exiting the zoomed box
          ...topExits.map((c, idx) => {
            const onRightHalf = Math.log10(c.x) > Math.log10(zoomSq.xDomain[0]) + zoomSq.decades * 0.55;
            return Plot.text([c], {
              x: "x",
              y: "y",
              text: "label",
              dx: onRightHalf ? -6 : 6,
              dy: 11 + idx * 13,
              textAnchor: onRightHalf ? "end" : "start",
              fontSize: 9.5,
              fontWeight: 600,
              fill: "color",
              stroke: theme.panel,
              strokeWidth: 3,
              paintOrder: "stroke",
            });
          }),
          ...rightExits.map((c, idx) =>
            Plot.text([c], {
              x: "x",
              y: "y",
              text: "label",
              dx: -6,
              dy: -9 - idx * 13,
              textAnchor: "end",
              fontSize: 9.5,
              fontWeight: 600,
              fill: "color",
              stroke: theme.panel,
              strokeWidth: 3,
              paintOrder: "stroke",
            })
          ),
        ].filter(Boolean),
      });

      return el(
        "div",
        { class: "rnd-dual-wrap" },
        el(
          "div",
          { class: "rnd-pane" },
          el(
            "div",
            { class: "rnd-pane-title" },
            `Full 1:1 square — all ${names.length} ${isBloom ? "Jones-law" : "Wright's Law"} series (${fullSq.decades.toFixed(1)}×${fullSq.decades.toFixed(1)} decades)`
          ),
          leftSvg
        ),
        el(
          "div",
          { class: "rnd-pane" },
          el(
            "div",
            { class: "rnd-pane-title" },
            `Zoomed 1:1 square — 1× to ${fmtMult(zoomHi)} (${zoomSq.decades.toFixed(1)}×${zoomSq.decades.toFixed(1)} decades · 45° = β=1)`
          ),
          rightSvg
        )
      );
    }

    /* ----------------------------------------------------------------------
       SINGLE SERIES: BLOOM OR WRIGHT
       ---------------------------------------------------------------------- */
    const seq = isBloom
      ? recomputeBloomStock(bloom.filter((r) => r.domain === state.series), state.stockMode)
      : wright.filter((r) => r.technology === state.series).sort((a, b) => a.year - b.year);
    if (!seq.length) return el("div", {}, "No observations.");

    const color = isBloom ? BLOOM_COLOR : WRIGHT_COLOR;
    const labels = getMeasureLabels(seq[0], isBloom);
    const xRaw = (r) => (isBloom ? r.cum_input : r.cum_production);
    const yRaw = (r) => (isBloom ? r.progress : r.inv_cost);
    const xs = seq.map(xRaw);
    const ys = seq.map(yRaw);
    const { beta, r2 } = olsBeta(xs, ys, isBloom);
    const x0 = xs[0];
    const y0 = ys[0];
    const startYear = Math.round(seq[0].year);
    const endYear = Math.round(seq[seq.length - 1].year);

    /* ----------------------------------------------------------------------
       VIEW B: TIME-SERIES (with explicit direct end-of-line measure labels)
       ---------------------------------------------------------------------- */
    if (state.view === "time") {
      const tPts = [
        ...seq.map((r) => ({ year: r.year, val: yRaw(r) / y0, kind: "Outcome", label: labels.outputMeasure })),
        ...seq.map((r) => ({ year: r.year, val: xRaw(r) / x0, kind: "Input", label: labels.inputMeasure, interpolated: r.input_interpolated })),
      ];
      const lastOut = tPts.filter((p) => p.kind === "Outcome").slice(-1)[0];
      const lastIn = tPts.filter((p) => p.kind === "Input").slice(-1)[0];
      const allVals = tPts.map((p) => p.val);
      const yDom = [Math.min(0.88, Math.min(...allVals) * 0.9), Math.max(...allVals) * 1.35];
      const endLabels = dodgeLogLabels(
        [
          { x: lastOut.year, y: lastOut.val, color, label: `${labels.yShort} (${fmtMult(lastOut.val)})` },
          { x: lastIn.year, y: lastIn.val, color: theme.muted, label: `${labels.xShort} (${fmtMult(lastIn.val)})` },
        ],
        yDom,
        0.075
      );

      return Plot.plot({
        width,
        height: 430,
        marginLeft: 62,
        marginRight: 235,
        marginTop: 22,
        marginBottom: 42,
        style: plotStyle(),
        x: {
          domain: [startYear, endYear + Math.max(1, (endYear - startYear) * 0.04)],
          label: "Year",
          labelAnchor: "center",
          tickFormat: (d) => String(Math.round(d)),
          grid: true,
        },
        y: {
          type: "log",
          domain: yDom,
          label: `Multiple relative to ${startYear} (log scale)`,
          labelAnchor: "center",
          ticks: niceLogTicks(yDom, 6),
          tickFormat: fmtMult,
          grid: true,
        },
        marks: [
          Plot.line(tPts.filter((p) => p.kind === "Input"), {
            x: "year",
            y: "val",
            stroke: theme.muted,
            strokeDasharray: "4,3",
            strokeWidth: 2,
          }),
          Plot.line(tPts.filter((p) => p.kind === "Outcome"), {
            x: "year",
            y: "val",
            stroke: color,
            strokeWidth: 2.6,
          }),
          inputDots(tPts.filter((p) => p.kind === "Input" && !p.interpolated), {
            y: "val",
            r: 3.1,
            tip: true,
            title: (d) => `${state.series} (${Math.round(d.year)})\n${d.label}: ${fmtMult(d.val)} (${startYear}=1)`,
          }),
          Plot.dot(tPts.filter((p) => p.kind === "Outcome"), {
            x: "year",
            y: "val",
            fill: color,
            r: 3.5,
            tip: true,
            title: (d) => `${state.series} (${Math.round(d.year)})\n${d.label}: ${fmtMult(d.val)} (${startYear}=1)`,
          }),
          Plot.link(endLabels, {
            x1: "x",
            y1: "y",
            x2: () => endYear + Math.max(0.8, (endYear - startYear) * 0.03),
            y2: "yLbl",
            stroke: "color",
            strokeOpacity: 0.45,
            strokeWidth: 1,
            strokeDasharray: "2,2",
          }),
          Plot.text(endLabels, {
            x: () => endYear + Math.max(0.8, (endYear - startYear) * 0.03),
            y: "yLbl",
            text: "label",
            dx: 6,
            textAnchor: "start",
            fontSize: 10.5,
            fontWeight: 600,
            fill: "color",
            stroke: theme.panel,
            strokeWidth: 3,
            paintOrder: "stroke",
          }),
        ],
      });
    }

    /* ----------------------------------------------------------------------
       VIEW C: SINGLE-SERIES LOG-LOG — TRUE 1:1 SQUARE + SPECS & TIGHT-BOUNDS DETAIL
       ---------------------------------------------------------------------- */
    const sq = squareLogDomains(xs, ys, { minDecades: 0.55 });
    const dxDec = Math.log10(Math.max(...xs) / Math.min(...xs));
    const dyDec = Math.log10(Math.max(...ys) / Math.min(...ys));
    const aspectRatio = Math.max(dxDec, dyDec) / Math.max(0.05, Math.min(dxDec, dyDec));
    const decades = seq.filter((r) => Math.round(r.year) % 10 === 0);

    const mL = 64;
    const mR = 24;
    const mT = 20;
    const mB = 48;
    const hasSidePanel = width >= 880;
    const boxSize = hasSidePanel
      ? Math.min(440, Math.max(320, Math.floor(width * 0.46) - mL - mR))
      : Math.min(460, Math.max(260, width - mL - mR));

    const { segs, labels: rayLabels } = buildBetaRays(x0, y0, sq.xDomain, sq.yDomain, [0.25, 0.5, 1, 2, 4, 8, 16]);
    const unitSegs = segs.filter((s) => s.isUnit);
    const otherSegs = segs.filter((s) => !s.isUnit);

    const sqPlot = Plot.plot({
      width: boxSize + mL + mR,
      height: boxSize + mT + mB,
      marginLeft: mL,
      marginRight: mR,
      marginTop: mT,
      marginBottom: mB,
      style: plotStyle(),
      x: {
        type: "log",
        domain: sq.xDomain,
        label: `${labels.xFull} (log)`,
        labelAnchor: "center",
        ticks: niceLogTicks(sq.xDomain, 5),
        tickFormat: fmtShort,
        grid: true,
      },
      y: {
        type: "log",
        domain: sq.yDomain,
        label: `${labels.yFull} (log)`,
        labelAnchor: "center",
        ticks: niceLogTicks(sq.yDomain, 5),
        tickFormat: fmtShort,
        grid: true,
      },
      marks: [
        Plot.frame({ stroke: theme.lineSoft }),
        state.showRays
          ? Plot.link(otherSegs, {
              x1: "x1",
              y1: "y1",
              x2: "x2",
              y2: "y2",
              stroke: theme.line,
              strokeWidth: 0.9,
              strokeDasharray: "3,3",
            })
          : null,
        state.showRays
          ? Plot.link(unitSegs, {
              x1: "x1",
              y1: "y1",
              x2: "x2",
              y2: "y2",
              stroke: theme.ink,
              strokeWidth: 1.5,
              strokeOpacity: 0.72,
            })
          : null,
        state.showRays
          ? Plot.text(
              rayLabels.filter((l) => !l.isUnit),
              {
                x: "x",
                y: "y",
                text: "text",
                fontSize: 10,
                fill: theme.muted,
                dy: -6,
                stroke: theme.panel,
                strokeWidth: 2.5,
                paintOrder: "stroke",
              }
            )
          : null,
        state.showRays
          ? Plot.text(
              rayLabels.filter((l) => l.isUnit),
              {
                x: "x",
                y: "y",
                text: "text",
                fontSize: 10.5,
                fontWeight: 600,
                fill: theme.ink,
                dy: -7,
                stroke: theme.panel,
                strokeWidth: 3,
                paintOrder: "stroke",
              }
            )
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
              ? `${r.domain} (${r.year})\n${labels.inputMeasure}: ${fmtShort(r.cum_input)} (${fmtMult(r.cum_input / x0)})\nAnnual flow: ${fmtShort(r.input_flow)}\n${labels.outputMeasure}: ${fmtShort(r.progress)} (${fmtMult(r.progress / y0)})`
              : `${r.technology} (${Math.round(r.year)})\n${labels.inputMeasure}: ${fmtShort(r.cum_production)} (${fmtMult(r.cum_production / x0)})\nUnit cost: ${fmtShort(r.unit_cost)} (${r.output_unit})\n1/cost: ${fmtShort(r.inv_cost)} (${fmtMult(r.inv_cost / y0)})`,
        }),
        Plot.text(decades, {
          x: xRaw,
          y: yRaw,
          text: (r) => String(Math.round(r.year)),
          dx: 8,
          dy: 3,
          textAnchor: "start",
          fontSize: 10,
          fill: theme.ink,
          stroke: theme.panel,
          strokeWidth: 3,
          paintOrder: "stroke",
        }),
      ].filter(Boolean),
    });

    // Build companion specs box + tight-bounds (zoomed-to-curve) inset so extreme-slope curves are also readable in detail
    const inMult = Math.max(...xs) / Math.min(...xs);
    const outMult = Math.max(...ys) / Math.min(...ys);
    const invBeta = Number.isFinite(beta) && beta !== 0 ? 1 / beta : NaN;
    const lrPct = !isBloom && Number.isFinite(invBeta) ? (1 - 2 ** -invBeta) * 100 : null;

    const specsCard = el(
      "div",
      { class: "rnd-specs-card" },
      el("div", { class: "rnd-specs-title" }, `${state.series} (${startYear}–${endYear}, n=${seq.length})`),
      el(
        "dl",
        { class: "rnd-specs-dl" },
        el("dt", {}, isBloom ? "R&D measure (X)" : "Input measure (X)"),
        el("dd", {}, labels.inputMeasure),
        el("dt", {}, "Outcome measure (Y)"),
        el("dd", {}, labels.outputMeasure),
        el("dt", {}, "Log span (X → Y)"),
        el("dd", { class: "mono" }, `${fmtMult(inMult)} (${dxDec.toFixed(2)} dec) → ${fmtMult(outMult)} (${dyDec.toFixed(2)} dec)`),
        el("dt", {}, isBloom ? "OLS fit (ln X ~ β ln Y)" : "OLS fit (ln Y ~ b ln X)"),
        el(
          "dd",
          { class: "mono" },
          `β = ${Number.isFinite(beta) ? beta.toFixed(2) : "—"} · 1/β = ${Number.isFinite(invBeta) ? invBeta.toFixed(2) : "—"} · R² = ${
            Number.isFinite(r2) ? r2.toFixed(3) : "—"
          }${lrPct !== null ? ` · −${lrPct.toFixed(1)}%/2×` : ""}`
        )
      )
    );

    const detailW = hasSidePanel ? Math.max(300, width - (boxSize + mL + mR) - 24) : Math.min(540, width);
    const xTight = [Math.min(...xs) * 0.9, Math.max(...xs) * 1.15];
    const yTight = [Math.min(...ys) * 0.9, Math.max(...ys) * 1.15];

    const tightDetailSvg = Plot.plot({
      width: detailW,
      height: 245,
      marginLeft: 58,
      marginRight: 20,
      marginTop: 14,
      marginBottom: 42,
      style: plotStyle(true),
      x: {
        type: "log",
        domain: xTight,
        label: labels.xShort,
        labelAnchor: "center",
        ticks: niceLogTicks(xTight, 4),
        tickFormat: fmtShort,
        grid: true,
      },
      y: {
        type: "log",
        domain: yTight,
        label: labels.yShort,
        labelAnchor: "center",
        ticks: niceLogTicks(yTight, 4),
        tickFormat: fmtShort,
        grid: true,
      },
      marks: [
        Plot.frame({ stroke: theme.lineSoft }),
        Plot.line(seq, { x: xRaw, y: yRaw, stroke: color, strokeWidth: 2.3 }),
        Plot.dot(seq, {
          x: xRaw,
          y: yRaw,
          fill: color,
          r: 3,
          tip: true,
          title: (r) => `${Math.round(r.year)}: X=${fmtShort(xRaw(r))}, Y=${fmtShort(yRaw(r))}`,
        }),
        Plot.text(decades, {
          x: xRaw,
          y: yRaw,
          text: (r) => String(Math.round(r.year)),
          dx: -6,
          dy: -8,
          textAnchor: "end",
          fontSize: 9.5,
          fill: theme.ink,
          stroke: theme.panel,
          strokeWidth: 2.5,
          paintOrder: "stroke",
        }),
      ],
    });

    const sideCol = el(
      "div",
      { class: "rnd-side-col" },
      specsCard,
      el(
        "div",
        { class: "rnd-detail-box" },
        el(
          "div",
          { class: "rnd-pane-title" },
          aspectRatio > 1.7
            ? `Zoomed-to-curve detail (non-square · aspect ${aspectRatio.toFixed(1)}:1 stretched to show curvature)`
            : `Zoomed-to-curve detail (tight data bounds)`
        ),
        tightDetailSvg
      )
    );

    return el(
      "div",
      { class: "rnd-single-wrap" },
      el(
        "div",
        { class: "rnd-pane" },
        el(
          "div",
          { class: "rnd-pane-title" },
          `1:1 Equal-Magnitude Square (${sq.decades.toFixed(2)}×${sq.decades.toFixed(2)} decades · 45° = β=1)`
        ),
        sqPlot
      ),
      sideCol
    );
  };

  const isBloomTab = state.panel === "bloom";
  const panelCount = isBloomTab ? bloomDomains.length : wrightTechs.length;

  const controls = [
    segmentedControl(
      "View",
      [
        { value: "loglog", label: "Inputs vs Outputs (1:1)" },
        { value: "time", label: "Time series" },
        { value: "overlay", label: `All-${panelCount} overlay` },
      ],
      state.view,
      (v) => {
        state.view = v;
        rebuildDynamicControls();
        syncUrl();
        if (zoomHandle) zoomHandle.redraw();
      }
    ),
    seriesSelectHost,
    zoomPresetHost,
    stockSelectHost,
    checkboxControl("Constant-β rays", state.showRays, (c) => {
      state.showRays = c;
      syncUrl();
      if (zoomHandle) zoomHandle.redraw();
    }),
  ];

  zoomHandle = renderZoomFrame({
    title: isBloomTab
      ? "Investment (Jones): Cumulative R&D Effort vs Technological Progress"
      : "Experience (Wright): Cumulative Production vs Inverse Unit Cost",
    subtitle: isBloomTab
      ? "Jones-law scaling across 9 Bloom et al. (2020) historical domains and 3 modern hardware/biotech/software extensions. Log-log plots use exact 1:1 equal-decade squares (45° = β=1)."
      : "Wright's Law learning curves across 9 Santa Fe PCDB historical technologies and 3 modern global energy/storage curves. Log-log plots use exact 1:1 equal-decade squares (45° = β=1).",
    datasetId: DATASET_ID,
    primaryFile: isBloomTab ? "bloom_panel.csv" : "wright_panel.csv",
    meta,
    series: () => (state.view === "overlay" ? "" : state.series),
    provenance: () => state.view === "overlay"
      ? { choices: (isBloomTab ? bloomDomains : wrightTechs).map(label => ({ label, ...researchInputs(label) })) }
      : researchInputs(state.series),
    controls,
    renderPlot,
    backAction: { label: tabLabel, onClick: () => navigate("r-and-d", tabId) },
  });

  // Lookup exact input/output measures per series for the summary table
  const measureMap = new Map();
  for (const r of bloom) {
    if (!measureMap.has(`bloom|${r.domain}`)) measureMap.set(`bloom|${r.domain}`, getMeasureLabels(r, true));
  }
  for (const r of wright) {
    if (!measureMap.has(`wright|${r.technology}`)) measureMap.set(`wright|${r.technology}`, getMeasureLabels(r, false));
  }

  const panelSummary = summary.filter((s) => s.panel === state.panel);

  // Summary table of all series in this law tab with explicit input/output measures
  const sumTable = el(
    "div",
    { style: { marginTop: "14px" } },
    el(
      "div",
      { class: "pers-subhead" },
      isBloomTab
        ? `Investment (Jones) — R&D measures and diminishing-returns β across all ${panelSummary.length} domains (summary.csv)`
        : `Experience (Wright) — production measures, β, and learning rates across all ${panelSummary.length} technologies (summary.csv)`
    ),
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
            el("th", {}, isBloomTab ? "Domain" : "Technology"),
            el("th", {}, isBloomTab ? "R&D Input Measure" : "Experience Input Measure"),
            el("th", {}, "Outcome Measure"),
            el("th", {}, "Span"),
            el("th", { class: "num" }, "β"),
            el("th", { class: "num" }, "1/β"),
            !isBloomTab ? el("th", { class: "num" }, "Learning Rate") : null,
            el("th", { class: "num" }, "R²")
          )
        ),
        el(
          "tbody",
          {},
          panelSummary.map((s) => {
            const m = measureMap.get(`${s.panel}|${s.series}`);
            return el(
              "tr",
              {
                style: { cursor: "pointer" },
                onclick: () => {
                  state.series = s.series;
                  if (state.view === "overlay") state.view = "loglog";
                  rebuildDynamicControls();
                  syncUrl();
                  if (zoomHandle) zoomHandle.redraw();
                  window.scrollTo({ top: 0, behavior: "smooth" });
                },
              },
              el("td", {}, el("strong", {}, s.series)),
              el("td", { style: { fontSize: "11.5px", color: "var(--muted)" } }, m ? m.xShort : "—"),
              el("td", { style: { fontSize: "11.5px", color: "var(--muted)" } }, m ? m.yShort : "—"),
              el("td", { class: "mono" }, `${s.year_start}–${s.year_end}`),
              el("td", { class: "num" }, s.beta !== null ? s.beta.toFixed(2) : "—"),
              el("td", { class: "num" }, s.elasticity !== null ? s.elasticity.toFixed(2) : "—"),
              !isBloomTab ? el("td", { class: "num" }, s.learning_rate !== null ? `−${s.learning_rate.toFixed(0)}%/2×` : "—") : null,
              el("td", { class: "num" }, s.r2 !== null ? s.r2.toFixed(2) : "—")
            );
          })
        )
      )
    )
  );

  const lineage = zoomHandle.element.querySelector(".lineage-drawer");
  if (lineage) zoomHandle.element.insertBefore(sumTable, lineage);
  else zoomHandle.element.appendChild(sumTable);

  container.appendChild(zoomHandle.element);
}

/* ==========================================================================
   AI TAB (#r-and-d/ai): JONES AI R&D, WRIGHT AI EXPERIENCE & LITERATURE r=λ/β
   ========================================================================== */

function shortAiLabels(row, isJones) {
  if (!row) return { xShort: "Cumulative input", yShort: "AI progress" };
  const iu = row.input_unit || "";
  const ou = row.output_unit || "";
  const xShort = iu
    .replace("Anthropic R&D spend ($B, S-1/A)", "Anthropic R&D ($B)")
    .replace("Anthropic technical FTE-years (S-1/A)", "Anthropic tech FTE-yrs")
    .replace("OpenAI R&D compute (10^25 FLOP, Epoch AI)", "OpenAI R&D (10^25 FLOP)")
    .replace("OpenAlex NLP + DL papers", "NLP+DL papers")
    .replace("OpenAlex CV + DL papers", "CV+DL papers")
    .replace("NVIDIA+AMD+Intel R&D (researcher-years)", "NVDA+AMD+INTC R&D")
    .replace("Cum. AI accelerators shipped (M H100-eq., Epoch AI)", "Cum. AI GPUs (M H100e)")
    .replace("Cum. notable-model training compute (10^24 FLOP)", "Cum. training (10^24 FLOP)")
    .replace("Cum. NVIDIA Data Center & AI revenue ($B, OWID)", "Cum. NVIDIA DC rev ($B)")
    .replace("Cum. OpenAI + Anthropic revenue ($B, integrated ARR)", "Cum. OAI+ANT rev ($B)")
    .replace("Cum. Google tokens processed (quadrillions, proxy)", "Cum. Google tokens (Q)");
  const yShort = ou
    .replace("AECI capability mult. (2^((AECI-120)/5))", "AECI mult. (2^(Δ/5))")
    .replace("METR 50% task horizon (minutes)", "METR 50% horizon (min)")
    .replace("LLM compute-efficiency mult. (2014 = 1)", "LLM efficiency (2014=1)")
    .replace("ImageNet compute-efficiency mult. (2013 = 1)", "CV efficiency (2013=1)")
    .replace("Frontier ML OP/s per Watt (Epoch AI)", "Frontier ML OP/s per W")
    .replace("1 / ($ per 1M tokens at GPT-4 MMLU ≥ 86%)", "1 / ($/MTok, GPT-4 MMLU)")
    .replace("1 / ($ per 1M tokens at GPT-3 MMLU ≥ 43.9%)", "1 / ($/MTok, GPT-3 MMLU)");
  return {
    xShort: isJones ? `Cum. ${xShort.replace(/^Cum\.\s+/i, "")}` : xShort,
    yShort,
    xFull: iu,
    yFull: ou,
  };
}

function fmtAiDateSpan(d0, d1) {
  if (!d0 || !d1) return "";
  const y0 = d0.slice(0, 4);
  const y1 = d1.slice(0, 4);
  // Show YYYY-MM for sub-5-year modern series, YYYY for multi-decade/annual series
  if (Number(y1) - Number(y0) <= 4 && !d0.endsWith("-07-01")) {
    return `${d0.slice(0, 7)}–${d1.slice(0, 7)}`;
  }
  return `${y0}–${y1}`;
}

function buildLiteratureForestPlot(litRows, width) {
  const theme = getPlotTheme();
  const shortPaper = (p) =>
    p
      .replace("Besiroglu, Erdil & Ho (2024)", "Besiroglu et al. (2024)")
      .replace("Besiroglu et al. (2024) / Bloom et al. (2020)", "Bloom et al. / Besiroglu (2024)");
  const shortDomain = (d) =>
    d
      .replace("Language models (w/ compute bottleneck, s_K=0.67)", "Language models (compute bottleneck, s_K=0.67)")
      .replace("AI R&D uplift feedback (observed / threshold)", "AI R&D uplift feedback (obs./thresh.)")
      .replace("US TFP (Bloom et al. macro benchmark)", "US TFP (macro benchmark)");

  const rRows = litRows
    .filter((r) => r.metric_type === "r_lambda_over_beta" && Number.isFinite(r.r_central))
    .map((r, i) => ({
      ...r,
      idx: i,
      label: `${shortDomain(r.domain)} — ${shortPaper(r.paper)}`,
      hasCi: Number.isFinite(r.r_lo) && Number.isFinite(r.r_hi),
      isHist: r.group === "Historical non-AI",
      valText:
        Number.isFinite(r.r_lo) && Number.isFinite(r.r_hi)
          ? `${r.r_central.toFixed(2)} [${r.r_lo.toFixed(2)}, ${r.r_hi.toFixed(2)}]`
          : `${r.r_central.toFixed(2)} (point)`,
    }));

  const groupColors = {
    "AI software R&D": BLOOM_COLOR,
    "Frontier RSI & lab data": "#7c3aed",
    "Software benchmarks": "#0f766e",
    "Historical non-AI": "#64748b",
  };

  const domainLabels = rRows.map((r) => r.label);
  const rowH = 26;
  const mL = Math.min(430, Math.max(280, Math.round(width * 0.36)));
  const mR = 138;
  const mT = 28;
  const mB = 42;

  return Plot.plot({
    width,
    height: rRows.length * rowH + mT + mB,
    marginLeft: mL,
    marginRight: mR,
    marginTop: mT,
    marginBottom: mB,
    style: plotStyle(true),
    x: {
      type: "log",
      domain: [0.12, 10.5],
      ticks: [0.15, 0.25, 0.5, 1, 2, 5, 10],
      tickFormat: (d) => `${d}`,
      label: "Returns to R&D parameter r = λ / β  (log scale · r > 1 = explosive / SIE regime)",
      labelAnchor: "center",
      grid: true,
    },
    y: {
      domain: domainLabels,
      label: null,
      tickSize: 0,
    },
    marks: [
      Plot.ruleX([1], { stroke: "#dc2626", strokeWidth: 1.5, strokeDasharray: "4,3", strokeOpacity: 0.85 }),
      Plot.text([{ x: 1, label: "r = 1 (explosion threshold)" }], {
        x: "x",
        text: "label",
        frameAnchor: "top",
        dy: -11,
        dx: 5,
        textAnchor: "start",
        fontSize: 10,
        fontWeight: 600,
        fill: "#dc2626",
      }),
      Plot.link(
        rRows.filter((r) => r.hasCi),
        {
          x1: "r_lo",
          x2: "r_hi",
          y1: "label",
          y2: "label",
          stroke: (d) => groupColors[d.group] || theme.ink,
          strokeWidth: 2,
          strokeOpacity: 0.72,
        }
      ),
      Plot.dot(
        rRows.filter((r) => !r.isHist),
        {
          x: "r_central",
          y: "label",
          r: 4.5,
          fill: (d) => groupColors[d.group] || theme.ink,
          stroke: theme.panel,
          strokeWidth: 1,
          tip: true,
          title: (d) =>
            `${d.paper_full}\n${d.domain} (${d.period})\nr = ${d.valText} (${d.ci_level})\n${d.beta !== null ? `β = ${d.beta.toFixed(2)}, λ = ${d.lambda !== null ? d.lambda.toFixed(2) : "—"} · ` : ""}${d.explosive_assessment}\nSource: ${d.source_location}`,
        }
      ),
      Plot.dot(
        rRows.filter((r) => r.isHist),
        {
          x: "r_central",
          y: "label",
          r: 4.5,
          fill: theme.panel,
          stroke: "#64748b",
          strokeWidth: 2,
          tip: true,
          title: (d) =>
            `${d.paper_full}\n${d.domain} (${d.period})\nr = ${d.valText} (${d.ci_level})\n${d.explosive_assessment}\nSource: ${d.source_location}`,
        }
      ),
      Plot.text(rRows, {
        x: 10.5,
        y: "label",
        text: "valText",
        dx: 8,
        textAnchor: "start",
        fontSize: 10.5,
        fontFamily: "var(--mono)",
        fill: theme.ink,
      }),
    ],
  });
}

async function renderAiExplorer(container, params) {
  const { meta, jones, wright, summary, inputPoints } = await loadAiRndData();
  const jonesNames = Array.from(new Set(jones.map((r) => r.domain)));
  const wrightNames = Array.from(new Set(wright.map((r) => r.technology)));
  const allNames = [...jonesNames, ...wrightNames];

  const state = {
    series: allNames.includes(params.series) ? params.series : jonesNames[0],
    view: params.view === "time" ? "time" : "loglog",
    stockMode: params.stock === "none" ? "none" : "default",
    showRays: params.rays !== "0",
  };

  const syncUrl = () => {
    replaceParams({
      series: state.series,
      view: state.view === "loglog" ? "" : state.view,
      stock: jonesNames.includes(state.series) && state.stockMode !== "default" ? state.stockMode : "",
      rays: state.showRays ? "" : "0",
    });
  };

  let zoomHandle = null;
  const stockHost = el("span", { style: { display: jonesNames.includes(state.series) ? "inline-flex" : "none" } });

  stockHost.appendChild(
    selectControl(
      "Pre-sample stock",
      [
        { value: "default", label: "Baseline pre-sample stock" },
        { value: "none", label: "0 (in-sample cumulative only)" },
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
    const isJones = jonesNames.includes(state.series);
    const color = isJones ? BLOOM_COLOR : WRIGHT_COLOR;

    let seq = isJones
      ? jones
          .filter((r) => r.domain === state.series)
          .sort((a, b) => a.year - b.year)
          .map((r) => ({
            ...r,
            xVal: state.stockMode === "none" ? Math.max(1e-6, r.cum_input - r.init_stock) : r.cum_input,
            yVal: r.progress,
          }))
      : wright
          .filter((r) => r.technology === state.series)
          .sort((a, b) => a.year - b.year)
          .map((r) => ({
            ...r,
            xVal: r.cum_experience,
            yVal: r.progress,
          }));

    const labels = shortAiLabels(seq[0], isJones);
    const { beta, r2 } = olsBeta(
      seq.map((r) => r.xVal),
      seq.map((r) => r.yVal),
      isJones
    );
    const elast = Number.isFinite(beta) && Math.abs(beta) > 1e-9 ? 1 / beta : NaN;
    const isInvCost = !isJones && seq[0]?.is_inverse_cost;
    const lr = isInvCost && Number.isFinite(elast) ? (1 - 2 ** -elast) * 100 : null;
    const x0 = seq[0]?.xVal || 1;
    const y0 = seq[0]?.yVal || 1;
    const xMult = seq[seq.length - 1].xVal / x0;
    const yMult = seq[seq.length - 1].yVal / y0;

    if (state.view === "time") {
      const idxPts = seq.map((r) => ({ ...r, xIdx: r.xVal / x0, yIdx: r.yVal / y0 }));
      const inputPts = indexInputPoints(inputPoints.get(state.series), seq, x0, isJones && state.stockMode === "none");
      const inputLine = [...idxPts, ...inputPts].sort((a, b) => a.year - b.year);
      const allV = [...idxPts.map((r) => r.xIdx), ...idxPts.map((r) => r.yIdx)];
      const yDom = [Math.min(0.85, Math.min(...allV) * 0.9), Math.max(...allV) * 1.25];
      const startLabel = seq[0].date.endsWith("-07-01") ? seq[0].date.slice(0, 4) : seq[0].date.slice(0, 7);
      return Plot.plot({
        width,
        height: 410,
        marginLeft: 64,
        marginRight: 28,
        marginTop: 22,
        marginBottom: 46,
        style: plotStyle(true),
        x: { label: "Date (Year)", labelAnchor: "center", tickFormat: (d) => String(d) },
        y: {
          type: "log",
          domain: yDom,
          label: `Multiple vs ${startLabel} = 1 (solid: ${labels.yShort} · dashed: ${labels.xShort})`,
          labelAnchor: "center",
          ticks: niceLogTicks(yDom, 6),
          tickFormat: fmtMult,
          grid: true,
        },
        marks: [
          Plot.frame({ stroke: theme.lineSoft }),
          Plot.line(inputLine, {
            x: "year",
            y: "xIdx",
            stroke: theme.muted,
            strokeDasharray: "4,3",
            strokeWidth: 2,
          }),
          Plot.line(idxPts, { x: "year", y: "yIdx", stroke: color, strokeWidth: 2.5 }),
          inputDots(inputPts, {
            r: 3.1,
            tip: true,
            title: (r) =>
              `${state.series} · ${r.date}\n${r.raw_input}${r.estimated ? " · estimate" : ""}\nInput (${labels.xShort}): ${fmtMult(r.xIdx)} vs ${startLabel}`,
          }),
          Plot.dot(idxPts, {
            x: "year",
            y: "yIdx",
            fill: color,
            r: 3.5,
            tip: true,
            title: (r) =>
              `${state.series} · ${r.date}\n${r.raw_metric}\nOutcome: ${fmtMult(r.yIdx)} · Input: ${fmtMult(r.xIdx)}`,
          }),
        ],
      });
    }

    // 1:1 Equal-magnitude square log-log plot + side specs + tight-bounds detail
    const xs = seq.map((r) => r.xVal);
    const ys = seq.map((r) => r.yVal);
    const sq = squareLogDomains(xs, ys, { minDecades: 0.7 });
    const { segs, labels: rayLabels } = buildBetaRays(x0, y0, sq.xDomain, sq.yDomain, [0.25, 0.5, 1, 2, 4]);
    const unitSegs = segs.filter((s) => s.isUnit);
    const otherSegs = segs.filter((s) => !s.isUnit);

    const mL = 62;
    const mR = 18;
    const mT = 18;
    const mB = 46;
    const boxSize = Math.min(440, Math.max(260, Math.round(width * 0.52) - mL - mR));

    const sqPlot = Plot.plot({
      width: boxSize + mL + mR,
      height: boxSize + mT + mB,
      marginLeft: mL,
      marginRight: mR,
      marginTop: mT,
      marginBottom: mB,
      style: plotStyle(true),
      x: {
        type: "log",
        domain: sq.xDomain,
        label: labels.xFull,
        labelAnchor: "center",
        ticks: niceLogTicks(sq.xDomain, 5),
        tickFormat: fmtShort,
        grid: true,
      },
      y: {
        type: "log",
        domain: sq.yDomain,
        label: labels.yFull,
        labelAnchor: "center",
        ticks: niceLogTicks(sq.yDomain, 5),
        tickFormat: fmtShort,
        grid: true,
      },
      marks: [
        Plot.frame({ stroke: theme.lineSoft }),
        ...(state.showRays
          ? [
              Plot.link(otherSegs, {
                x1: "x1",
                y1: "y1",
                x2: "x2",
                y2: "y2",
                stroke: theme.line,
                strokeWidth: 0.9,
                strokeDasharray: "3,2",
              }),
              Plot.link(unitSegs, {
                x1: "x1",
                y1: "y1",
                x2: "x2",
                y2: "y2",
                stroke: theme.ink,
                strokeWidth: 1.3,
                strokeOpacity: 0.6,
              }),
              Plot.text(rayLabels, {
                x: "x",
                y: "y",
                text: "text",
                fontSize: 9.5,
                fill: theme.muted,
                stroke: theme.panel,
                strokeWidth: 2.5,
                paintOrder: "stroke",
              }),
            ]
          : []),
        Plot.line(seq, { x: "xVal", y: "yVal", stroke: color, strokeWidth: 2.5 }),
        Plot.dot(seq, {
          x: "xVal",
          y: "yVal",
          fill: color,
          r: 3.6,
          tip: true,
          title: (r) =>
            `${state.series} · ${r.date}\n${r.raw_metric}\nX (${labels.xShort}): ${fmtShort(r.xVal)}\nY (${labels.yShort}): ${fmtShort(r.yVal)}`,
        }),
      ],
    });

    const specsCard = el(
      "div",
      { class: "rnd-specs-card" },
      el("div", { class: "rnd-pane-title" }, "Series specifications & OLS fit"),
      el(
        "dl",
        { class: "rnd-spec-list" },
        el("dt", {}, "Framework"),
        el("dd", {}, isJones ? `Jones-law AI R&D (${seq[0].category})` : `Wright's-law AI experience (${seq[0].category})`),
        el("dt", {}, "X-axis (Input)"),
        el("dd", {}, labels.xFull),
        el("dt", {}, "Y-axis (Outcome)"),
        el("dd", {}, labels.yFull),
        el("dt", {}, "Span"),
        el("dd", { class: "mono" }, `${seq[0].date} → ${seq[seq.length - 1].date} (n = ${seq.length})`),
        el("dt", {}, "Total growth"),
        el("dd", { class: "mono" }, `Input ${fmtMult(xMult)} · Outcome ${fmtMult(yMult)}`),
        el("dt", {}, "Fitted β / 1/β"),
        el(
          "dd",
          { class: "mono" },
          `β = ${Number.isFinite(beta) ? beta.toFixed(3) : "—"} · 1/β = ${Number.isFinite(elast) ? elast.toFixed(3) : "—"} · R² = ${Number.isFinite(r2) ? r2.toFixed(3) : "—"}`
        ),
        lr !== null ? el("dt", {}, "Learning rate") : null,
        lr !== null ? el("dd", { class: "mono" }, `−${lr.toFixed(1)}% per 2× cumulative H100e`) : null,
        el("dt", {}, "Source"),
        el("dd", {}, seq[0].source_short),
        el("dt", {}, "Note"),
        el("dd", {}, seq[0].note)
      )
    );

    const xTight = [Math.min(...xs) * 0.88, Math.max(...xs) * 1.15];
    const yTight = [Math.min(...ys) * 0.88, Math.max(...ys) * 1.15];
    const detailW = Math.max(260, Math.min(430, width - (boxSize + mL + mR) - 36));
    const detailSvg = Plot.plot({
      width: detailW,
      height: 220,
      marginLeft: 56,
      marginRight: 18,
      marginTop: 12,
      marginBottom: 42,
      style: plotStyle(true),
      x: {
        type: "log",
        domain: xTight,
        label: labels.xShort,
        labelAnchor: "center",
        ticks: niceLogTicks(xTight, 4),
        tickFormat: fmtShort,
        grid: true,
      },
      y: {
        type: "log",
        domain: yTight,
        label: labels.yShort,
        labelAnchor: "center",
        ticks: niceLogTicks(yTight, 4),
        tickFormat: fmtShort,
        grid: true,
      },
      marks: [
        Plot.frame({ stroke: theme.lineSoft }),
        Plot.line(seq, { x: "xVal", y: "yVal", stroke: color, strokeWidth: 2.2 }),
        Plot.dot(seq, {
          x: "xVal",
          y: "yVal",
          fill: color,
          r: 3.2,
          tip: true,
          title: (r) => `${r.date}: ${r.raw_metric}\nX=${fmtShort(r.xVal)}, Y=${fmtShort(r.yVal)}`,
        }),
      ],
    });

    return el(
      "div",
      { class: "rnd-single-wrap" },
      el(
        "div",
        { class: "rnd-pane" },
        el(
          "div",
          { class: "rnd-pane-title" },
          `1:1 Equal-Magnitude Square (${sq.decades.toFixed(2)}×${sq.decades.toFixed(2)} decades · 45° = β=1)`
        ),
        sqPlot
      ),
      el(
        "div",
        { class: "rnd-side-col" },
        specsCard,
        el(
          "div",
          { class: "rnd-detail-box" },
          el("div", { class: "rnd-pane-title" }, "Zoomed-to-curve detail (tight data bounds)"),
          detailSvg
        )
      )
    );
  };

  const controls = [
    segmentedControl(
      "View",
      [
        { value: "loglog", label: "Inputs vs Outputs (1:1)" },
        { value: "time", label: "Time series" },
      ],
      state.view,
      (v) => {
        state.view = v;
        syncUrl();
        if (zoomHandle) zoomHandle.redraw();
      }
    ),
    selectControl("Series", allNames, state.series, (v) => {
      state.series = v;
      stockHost.style.display = jonesNames.includes(v) ? "inline-flex" : "none";
      syncUrl();
      if (zoomHandle) zoomHandle.redraw();
    }),
    stockHost,
    checkboxControl("Constant-β rays", state.showRays, (c) => {
      state.showRays = c;
      syncUrl();
      if (zoomHandle) zoomHandle.redraw();
    }),
  ];

  zoomHandle = renderZoomFrame({
    title: `AI R&D & Experience Scaling: ${state.series}`,
    subtitle:
      "1:1 equal-decade log-log geometry (45° = β=1) and indexed time-series view across AI R&D and Wright-style experience curves.",
    datasetId: AI_DATASET_ID,
    primaryFile: () => jonesNames.includes(state.series) ? "ai_jones_panel.csv" : "ai_wright_panel.csv",
    meta,
    series: () => state.series,
    provenance: () => aiResearchInputs(state.series),
    controls,
    renderPlot,
    backAction: { label: "AI", onClick: () => navigate("r-and-d", "ai") },
  });

  container.appendChild(zoomHandle.element);
}

async function renderAiRndTab(container, params) {
  if (params.series) {
    return renderAiExplorer(container, params);
  }

  const { meta, jones, wright, summary, literature, inputPoints } = await loadAiRndData();

  let mode = params.view === "time" ? "time" : "loglog";
  let scaleMode = params.scale === "shared" ? "shared" : "series";

  const jonesMap = new Map();
  for (const r of jones) {
    if (!jonesMap.has(r.domain)) jonesMap.set(r.domain, []);
    jonesMap.get(r.domain).push(r);
  }
  const wrightMap = new Map();
  for (const r of wright) {
    if (!wrightMap.has(r.technology)) wrightMap.set(r.technology, []);
    wrightMap.get(r.technology).push(r);
  }
  const sumByKey = new Map(summary.map((s) => [`${s.panel}|${s.series}`, s]));

  const jonesOrder = summary.filter((s) => s.panel === "ai_jones").map((s) => s.series);
  const wrightOrder = summary.filter((s) => s.panel === "ai_wright").map((s) => s.series);

  const host = el("div");
  const scaleHost = el("span", { style: { display: mode === "loglog" ? "inline-flex" : "none" } });

  const makeAiFacetPlot = ({ idxSeq, inputPts, labels, color, startLabel, isSharedZoom, sharedHi, width }) => {
    const theme = getPlotTheme();
    if (mode === "time") {
      const pts = [
        ...idxSeq.map((r) => ({ year: r.year, val: r.yIdx, kind: "Outcome" })),
        ...[...idxSeq, ...inputPts]
          .sort((a, b) => a.year - b.year)
          .map((r) => ({ year: r.year, val: r.xIdx, kind: "Input" })),
      ];
      const allVals = pts.map((p) => p.val);
      const yDom = [Math.min(0.9, Math.min(...allVals) * 0.92), Math.max(...allVals) * 1.2];
      return Plot.plot({
        width,
        height: 205,
        marginLeft: 50,
        marginRight: 16,
        marginTop: 10,
        marginBottom: 36,
        style: plotStyle(true),
        x: { label: "Year", labelAnchor: "center", tickFormat: (d) => String(d), ticks: 4 },
        y: {
          type: "log",
          domain: yDom,
          label: `Multiple (${startLabel} = 1)`,
          labelAnchor: "center",
          ticks: niceLogTicks(yDom, 4),
          tickFormat: fmtMult,
          grid: true,
        },
        marks: [
          Plot.line(pts.filter((p) => p.kind === "Input"), {
            x: "year",
            y: "val",
            stroke: theme.muted,
            strokeDasharray: "3,2",
            strokeWidth: 1.5,
          }),
          Plot.line(pts.filter((p) => p.kind === "Outcome"), {
            x: "year",
            y: "val",
            stroke: color,
            strokeWidth: 2.1,
          }),
          inputDots(inputPts),
          // One dot per outcome data row
          Plot.dot(idxSeq, {
            x: "year",
            y: "yIdx",
            fill: color,
            r: idxSeq.length > 30 ? 1.6 : 2.4,
          }),
          Plot.dot(idxSeq, Plot.pointerX({ x: "year", y: "yIdx", r: 4, fill: theme.panel, stroke: color, strokeWidth: 1.8 })),
          Plot.tip(
            idxSeq,
            Plot.pointerX({
              x: "year",
              y: "yIdx",
              title: (d) =>
                `${d.series} · ${d.date}\n${d.raw_metric}\nOutcome: ${fmtMult(d.yIdx)} · Input: ${fmtMult(d.xIdx)}`,
            })
          ),
        ],
      });
    }

    // Exact 1:1 equal-magnitude square log-log plot
    const mL = 54;
    const mR = 14;
    const mT = 10;
    const mB = 42;
    const boxSize = Math.min(235, Math.max(178, width - mL - mR));
    const xs = idxSeq.map((r) => r.xIdx);
    const ys = idxSeq.map((r) => r.yIdx);
    const { xDomain, yDomain } = squareLogDomains(xs, ys, {
      minDecades: 0.65,
      fixedDomain: isSharedZoom ? [0.9, sharedHi] : null,
    });
    const { segs } = buildBetaRays(1, 1, xDomain, yDomain, [0.5, 1, 2, 4]);
    const unitSegs = segs.filter((s) => s.isUnit);
    const otherSegs = segs.filter((s) => !s.isUnit);
    const maxX = Math.max(...xs);
    const maxY = Math.max(...ys);
    const clippedNote =
      isSharedZoom && (maxX > sharedHi || maxY > sharedHi)
        ? `↗ extends to ${fmtMult(maxX)} in · ${fmtMult(maxY)} out`
        : null;
    const visibleSeq = isSharedZoom ? idxSeq.filter((r) => r.xIdx <= sharedHi && r.yIdx <= sharedHi) : idxSeq;

    return Plot.plot({
      width: boxSize + mL + mR,
      height: boxSize + mT + mB,
      marginLeft: mL,
      marginRight: mR,
      marginTop: mT,
      marginBottom: mB,
      style: plotStyle(true),
      x: {
        type: "log",
        domain: xDomain,
        label: `${labels.xShort} (${startLabel}=1)`,
        labelAnchor: "center",
        ticks: niceLogTicks(xDomain, 4),
        tickFormat: fmtMult,
        grid: true,
      },
      y: {
        type: "log",
        domain: yDomain,
        label: labels.yShort.includes("=1") ? labels.yShort : `${labels.yShort} (${startLabel}=1)`,
        labelAnchor: "center",
        ticks: niceLogTicks(yDomain, 4),
        tickFormat: fmtMult,
        grid: true,
      },
      marks: [
        Plot.frame({ stroke: theme.lineSoft }),
        Plot.link(otherSegs, {
          x1: "x1",
          y1: "y1",
          x2: "x2",
          y2: "y2",
          stroke: theme.line,
          strokeWidth: 0.75,
          strokeOpacity: 0.65,
          strokeDasharray: "2,2",
        }),
        Plot.link(unitSegs, {
          x1: "x1",
          y1: "y1",
          x2: "x2",
          y2: "y2",
          stroke: theme.ink,
          strokeWidth: 1.15,
          strokeOpacity: 0.55,
        }),
        Plot.line(idxSeq, { x: "xIdx", y: "yIdx", stroke: color, strokeWidth: 2.2, clip: true }),
        Plot.dot(idxSeq, { x: "xIdx", y: "yIdx", fill: color, r: 2.2, clip: true }),
        Plot.dot(visibleSeq, Plot.pointer({ x: "xIdx", y: "yIdx", r: 4.2, fill: theme.panel, stroke: color, strokeWidth: 1.8 })),
        Plot.tip(
          visibleSeq,
          Plot.pointer({
            x: "xIdx",
            y: "yIdx",
            title: (d) =>
              `${d.series} · ${d.date}\n${d.raw_metric}\n${labels.xShort}: ${fmtMult(d.xIdx)}\n${labels.yShort}: ${fmtMult(d.yIdx)}`,
          })
        ),
        clippedNote
          ? Plot.text([clippedNote], {
              frameAnchor: "top-right",
              dx: -5,
              dy: 7,
              fontSize: 9,
              fontWeight: 600,
              fill: color,
              stroke: theme.panel,
              strokeWidth: 3,
              paintOrder: "stroke",
            })
          : null,
      ].filter(Boolean),
    });
  };

  const renderFacets = () => {
    host.innerHTML = "";
    const isSharedZoom = scaleMode === "shared";

    const buildCard = (name, isJones) => {
      const seq = (isJones ? jonesMap.get(name) : wrightMap.get(name)) || [];
      const sm = sumByKey.get(`${isJones ? "ai_jones" : "ai_wright"}|${name}`);
      const x0 = isJones ? seq[0]?.cum_input || 1 : seq[0]?.cum_experience || 1;
      const y0 = seq[0]?.progress || 1;
      const span = fmtAiDateSpan(seq[0]?.date, seq[seq.length - 1]?.date);
      const startLabel = seq[0]?.date.endsWith("-07-01") ? seq[0].date.slice(0, 4) : seq[0]?.date.slice(0, 7);
      const labels = shortAiLabels(seq[0], isJones);
      const idxSeq = seq.map((r) => ({
        ...r,
        series: name,
        xIdx: (isJones ? r.cum_input : r.cum_experience) / x0,
        yIdx: r.progress / y0,
      }));
      const inputPts = indexInputPoints(inputPoints.get(name), seq, x0);
      const maxX = Math.max(...idxSeq.map((r) => r.xIdx));
      const maxY = Math.max(...idxSeq.map((r) => r.yIdx));
      const isInvCost = !isJones && seq[0]?.is_inverse_cost;

      return renderFacetCard({
        title: name,
        subtitle:
          mode === "time"
            ? `${span} · Solid: ${labels.yShort} · Dashed: ${labels.xShort}`
            : isInvCost && sm?.learning_rate
            ? `${span} · −${sm.learning_rate.toFixed(0)}%/2× · ${fmtMult(maxX)} → ${fmtMult(maxY)}`
            : `${span} · Input ${fmtMult(maxX)} → Outcome ${fmtMult(maxY)}`,
        badge: isInvCost && sm?.learning_rate ? `−${sm.learning_rate.toFixed(0)}%/2×` : sm?.beta !== null ? `β ≈ ${sm.beta.toFixed(2)}` : "—",
        badgeTone: isInvCost ? "live" : sm && sm.beta !== null && sm.beta < 1 ? "live" : "",
        footerLeft: sm
          ? isInvCost
            ? `β=${sm.beta.toFixed(2)} · b=${sm.elasticity.toFixed(2)} · R²=${sm.r2.toFixed(2)}`
            : `1/β=${sm.elasticity.toFixed(2)} · R²=${sm.r2.toFixed(2)}`
          : "",
        footerRight: "Zoom →",
        onClick: () =>
          navigate("r-and-d", "ai", {
            series: name,
            ...(mode === "time" ? { view: "time" } : {}),
          }),
        renderPlot: (width) =>
          makeAiFacetPlot({
            idxSeq,
            inputPts,
            labels,
            color: isJones ? BLOOM_COLOR : WRIGHT_COLOR,
            startLabel,
            isSharedZoom,
            sharedHi: 10000,
            width,
          }),
      });
    };

    const scaleExplain =
      mode === "loglog"
        ? isSharedZoom
          ? "shared 1:1 square (1×–10K× box; 45° = β=1)"
          : "1:1 equal-magnitude square (1 decade X = 1 decade Y; 45° = β=1)"
        : "time series indexed to start = 1 (Outcome solid, Input dashed · one dot per source figure, hollow = estimate or projection)";

    host.append(
      renderFacetGroup({
        title: "Jones-Law AI R&D Scaling (Cumulative R&D Effort vs AI Progress)",
        subtitle: `Anthropic S-1/A R&D & technical staff (Jones et al. 2026; Garicano & Imas 2026), OpenAI R&D compute (Ho & Whitfill 2025), OpenAlex NLP/CV papers (Besiroglu et al. 2024), and GPU hardware · ${scaleExplain}`,
        gridClass: "facet-grid-3",
        items: jonesOrder.map((n) => buildCard(n, true)),
      }),
      renderFacetGroup({
        title: "Wright's-Law AI Experience Curves (Cumulative GPUs, Compute, Revenue & Tokens)",
        subtitle: `Epoch AI H100e chip shipments vs fixed-quality $/MTok inference prices, notable-model training FLOPs, NVIDIA DC revenue, OpenAI+Anthropic ARR, and Google token proxy · ${scaleExplain}${mode === "time" ? " · training compute sums hundreds of models, so its input has no dots" : ""}`,
        gridClass: "facet-grid-3",
        items: wrightOrder.map((n) => buildCard(n, false)),
      })
    );

    // Section 3: Published Literature Returns-to-AI-R&D Forest Plot + Table
    const litPlotMount = el("div", { style: { width: "100%", overflowX: "auto" } });
    const renderLitPlot = () => {
      const w = Math.max(660, litPlotMount.clientWidth || 980);
      litPlotMount.innerHTML = "";
      litPlotMount.appendChild(buildLiteratureForestPlot(literature, w));
    };

    const litTable = el(
      "div",
      { class: "pers-table-wrap", style: { marginTop: "12px" } },
      el(
        "table",
        { class: "pers-table" },
        el(
          "thead",
          {},
          el(
            "tr",
            {},
            el("th", {}, "Study"),
            el("th", {}, "Domain / Specification"),
            el("th", {}, "Period"),
            el("th", { class: "num" }, "Parameter"),
            el("th", {}, "Interval / Threshold"),
            el("th", {}, "Input & Output Measures"),
            el("th", {}, "Implication")
          )
        ),
        el(
          "tbody",
          {},
          literature.map((r) => {
            let paramStr = "—";
            let ciStr = "—";
            if (r.metric_type === "r_lambda_over_beta" && r.r_central !== null) {
              paramStr = `r = ${r.r_central.toFixed(2)}`;
              ciStr =
                r.r_lo !== null && r.r_hi !== null
                  ? `[${r.r_lo.toFixed(2)}, ${r.r_hi.toFixed(2)}] (${r.ci_level})`
                  : r.ci_level;
            } else if (r.metric_type === "phi_diminishing" && r.phi !== null) {
              paramStr = `φ = ${r.phi.toFixed(2)}`;
              ciStr =
                r.phi_lo !== null && r.phi_hi !== null
                  ? `[${r.phi_lo.toFixed(2)}, ${r.phi_hi.toFixed(2)}] (β=${r.beta?.toFixed(2)})`
                  : "—";
            } else if (r.metric_type === "feedback_threshold") {
              paramStr = `λ* < ${r.lambda?.toFixed(2)}`;
              ciStr = "69% hit AECI 300 by 2028";
            }
            return el(
              "tr",
              {},
              el(
                "td",
                {},
                el(
                  "a",
                  { href: r.source_url, target: "_blank", rel: "noopener", style: { fontWeight: "600" } },
                  r.paper
                )
              ),
              el("td", {}, r.domain),
              el("td", { class: "mono" }, r.period),
              el("td", { class: "num mono" }, paramStr),
              el("td", { class: "mono", style: { fontSize: "11px" } }, ciStr),
              el(
                "td",
                { style: { fontSize: "11.5px", color: "var(--muted)" } },
                `${r.input_measure} → ${r.output_measure}`
              ),
              el("td", { style: { fontSize: "11.5px" } }, r.explosive_assessment)
            );
          })
        )
      )
    );

    const litSection = el(
      "section",
      { class: "facet-group", style: { marginTop: "14px" } },
      el(
        "div",
        { class: "facet-group-head" },
        el("h3", { class: "facet-group-title" }, "Published Literature Estimates of Returns to AI Research"),
        el(
          "p",
          { class: "facet-group-sub" },
          "Forest plot compares commensurable r = λ/β estimates (filled: AI/software; hollow: Bloom et al. US TFP; dashed line: r = 1 singularity threshold). Garicano & Imas (2026, φ = 1 − β) and Jones et al. (2026, Anthropic WP 2026-04 feedback threshold λ* < 0.35) use different parameterizations and are reported alongside in the table below."
        )
      ),
      litPlotMount,
      litTable
    );

    host.appendChild(litSection);
    requestAnimationFrame(renderLitPlot);
  };

  scaleHost.appendChild(
    segmentedControl(
      "Square scale",
      [
        { value: "series", label: "1:1 per series" },
        { value: "shared", label: "Shared 1:1 (1×–10K×)" },
      ],
      scaleMode,
      (v) => {
        scaleMode = v;
        replaceParams({ view: mode === "loglog" ? "" : mode, scale: v === "series" ? "" : v });
        renderFacets();
      }
    )
  );

  const controlsBar = el(
    "div",
    { class: "zoom-chrome", style: { marginBottom: "10px" } },
    el(
      "div",
      { class: "zoom-chrome-left" },
      segmentedControl(
        "View",
        [
          { value: "loglog", label: "Inputs vs Outputs (1:1)" },
          { value: "time", label: "Time series" },
        ],
        mode,
        (v) => {
          mode = v;
          scaleHost.style.display = v === "loglog" ? "inline-flex" : "none";
          replaceParams({ view: v === "loglog" ? "" : v, scale: scaleMode === "series" ? "" : scaleMode });
          renderFacets();
        }
      ),
      scaleHost
    )
  );

  container.append(controlsBar, host, renderLineageDrawer(meta, AI_DATASET_ID));
  renderFacets();
}

export const rndDashboard = {
  id: "r-and-d",
  label: "R&D",
  description: "Investment (Jones), Experience (Wright), and AI R&D scaling laws: cumulative inputs vs outputs and literature returns.",
  defaultTab: "investment",
  tabs: [
    { id: "investment", label: "Investment (Jones)", kind: "facet", render: (c, p) => renderLawTab("bloom", c, p) },
    { id: "experience", label: "Experience (Wright)", kind: "facet", render: (c, p) => renderLawTab("wright", c, p) },
    { id: "ai", label: "AI", kind: "facet", render: (c, p) => renderAiRndTab(c, p) },
    { id: "ideas", label: "AI ideas (Garicano & Imas)", kind: "facet", render: (c, p) => renderIdeasTab(c, p) },
  ],
};
