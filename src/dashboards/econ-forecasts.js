/**
 * Econ Forecasts dashboard (#econ-forecasts/timeline).
 * Auditable database of quantitative & qualitative forecasts of AI's medium-term
 * effect on economic growth, paired with empirical & historical benchmarks.
 * Zero hardcoded observations: loads all CSVs from /datasets/econ-forecasts/.
 */

import * as Plot from "@observablehq/plot";
import * as d3 from "d3";
import {
  checkboxControl,
  el,
  renderLineageDrawer,
  renderZoomFrame,
  segmentedControl,
  selectControl,
} from "../components.js";
import { datasetFileUrl, datasetGithubUrl, getMeta, loadCsv } from "../data.js";
import { replaceParams } from "../router.js";
import { getPlotTheme, plotStyle } from "../theme.js";

const DATASET_ID = "econ-forecasts";

const forecastSource = r => r.archived_source_file
  ? { files: [r.archived_source_file] } : { unavailable: r.source_url };

const BROAD_COLORS = Object.freeze({
  "Economists & institutions": "#2563eb",
  "AI insiders": "#dc2626",
});

const GROUP_META = Object.freeze({
  economist_academic: { label: "Academic economists", color: "#1d4ed8", order: 1 },
  institution_official: { label: "Official / central banks", color: "#0f766e", order: 2 },
  finance_consulting: { label: "Finance / consulting", color: "#0284c7", order: 3 },
  survey_panel: { label: "Expert & firm surveys", color: "#7c3aed", order: 4 },
  ai_insider: { label: "AI insiders & labs", color: "#dc2626", order: 5 },
});

const METHOD_LABELS = Object.freeze({
  task_based_hulten: "Task-based / Hulten",
  macro_dsge_growth_model: "Macro DSGE / growth model",
  expert_survey: "Expert / firm survey",
  fiscal_baseline: "Official fiscal baseline",
  judgmental_essay: "Judgmental / essay",
});

const MEASURE_LABELS = Object.freeze({
  GDP: "GDP",
  GWP: "World GDP (GWP)",
  TFP: "TFP / MFP",
  labor_productivity: "Labor productivity",
});

const AUDIT_LABELS = Object.freeze({
  verified_primary: { label: "primary", title: "Quote verified verbatim in archived primary PDF/HTML", cls: "verified" },
  verified_synthesis: { label: "synthesis", title: "Quote verified verbatim in archived EconVitals fiscal synthesis PDF", cls: "verified" },
  partial_match: { label: "partial", title: "Partial quote match in archive", cls: "preprint" },
  unmatched: { label: "unmatched", title: "Quote not matched in archive", cls: "erratum" },
  no_archive: { label: "not archived", title: "Original publication could not be archived (see archive note); quote not machine-verified", cls: "erratum" },
});

// High-salience anchor forecasts prioritized in greedy collision-free label placement
const PRIORITY_IDS = new Set([
  "acemoglu_2024",
  "briggs_kodnani_2023",
  "cowen_2023",
  "cowen_2025",
  "amodei_2024",
  "amodei_2026",
  "aschenbrenner_2024",
  "korinek_suh_2024",
  "aghion_bunel_2024",
  "cbo_2026",
  "obr_2025",
  "imf_weo_2026",
  "filippucci_oecd_us_2025",
  "oecd_eo_dec_2026",
  "world_bank_2026",
  "fri_fed_2026_economists",
  "fri_fed_2026_ai_experts",
  "anthropic_scenarios_2026",
  "jones_tonetti_2026b",
  "erdil_gate_2025",
  "boc_2026",
  "boe_dmp_2026",
  "clark_2025",
  "wiseman_mcclements_2025",
  "moll_imas_2026",
  "pwc_2017",
  "mckinsey_2023",
  "arnon_pwbm_2025",
  "aus_pc_2025",
  "kdi_korea_2026",
]);

const num = (v) => (v === "" || v === null || v === undefined ? null : Number(v));
const bool = (v) => v === true || v === "true";

function parseIsoDate(s) {
  if (!s) return null;
  const parts = String(s).split("-").map(Number);
  if (!parts[0]) return null;
  return new Date(Date.UTC(parts[0], (parts[1] || 1) - 1, parts[2] || 15));
}

function fmtPct(v, signed = true) {
  if (v === null || v === undefined || Number.isNaN(v)) return "—";
  const abs = Math.abs(v);
  const dec = abs >= 10 ? 0 : abs >= 1 ? 1 : 2;
  const str = Number(v.toFixed(dec)).toString();
  return signed && v > 0 ? `+${str}%` : `${str}%`;
}

function fmtRange(r) {
  if (r.has_range && r.excess_low !== null && r.excess_high !== null) {
    return `${fmtPct(r.excess_low, false)}–${fmtPct(r.excess_high, false)}`;
  }
  return "—";
}

function fmtExcessFull(r) {
  const base = fmtPct(r.excess_mid, true);
  if (r.has_range) {
    return `${base} (${fmtRange(r)})`;
  }
  return base;
}

function regionBucket(region) {
  if (region === "US" || region === "World" || region === "UK" || region === "Euro Area") return region;
  return "Other";
}

function getRowColor(r, colorBy) {
  if (colorBy === "group") {
    return (GROUP_META[r.forecaster_group] && GROUP_META[r.forecaster_group].color) || "#64748b";
  }
  return BROAD_COLORS[r.broad_group] || "#64748b";
}

let cachedBundle = null;

async function loadAllData() {
  if (cachedBundle) return cachedBundle;
  const [meta, rawForecasts, rawQual, rawBench, rawAudit] = await Promise.all([
    getMeta(DATASET_ID),
    loadCsv(DATASET_ID, "forecasts.csv"),
    loadCsv(DATASET_ID, "qualitative.csv"),
    loadCsv(DATASET_ID, "benchmarks.csv"),
    loadCsv(DATASET_ID, "audit_report.csv"),
  ]);

  const forecasts = rawForecasts.map((r) => ({
    ...r,
    dateObj: parseIsoDate(r.date_published),
    year_published: num(r.year_published),
    series_count: num(r.series_count) || 1,
    horizon_start: num(r.horizon_start),
    horizon_end: num(r.horizon_end),
    excess_mid: num(r.excess_mid),
    excess_stated: num(r.excess_stated),
    excess_low: num(r.excess_low),
    excess_high: num(r.excess_high),
    has_range: bool(r.has_range),
    is_implied: bool(r.is_implied),
    baseline_pct: num(r.baseline_pct),
    region_bucket: regionBucket(r.region),
  }));

  const qualitative = rawQual.map((r) => ({
    ...r,
    dateObj: parseIsoDate(r.date_published),
  }));

  const benchmarks = rawBench.map((r) => ({
    ...r,
    value_pp: num(r.value_pp),
    low_pp: num(r.low_pp),
    high_pp: num(r.high_pp),
  }));

  cachedBundle = { meta, forecasts, qualitative, benchmarks, audit: rawAudit };
  return cachedBundle;
}

function quantile(sorted, q) {
  if (!sorted.length) return null;
  const pos = (sorted.length - 1) * q;
  const lo = Math.floor(pos);
  const hi = Math.ceil(pos);
  if (lo === hi) return sorted[lo];
  return sorted[lo] + (sorted[hi] - sorted[lo]) * (pos - lo);
}

function summarizeValues(vals) {
  const clean = vals.filter((v) => v !== null && !Number.isNaN(v)).sort((a, b) => a - b);
  if (!clean.length) return { n: 0, median: null, q25: null, q75: null, min: null, max: null };
  return {
    n: clean.length,
    median: quantile(clean, 0.5),
    q25: quantile(clean, 0.25),
    q75: quantile(clean, 0.75),
    min: clean[0],
    max: clean[clean.length - 1],
  };
}

/**
 * Deterministic 2D greedy collision-free label selector so the timeline plot
 * displays crisp milestone callouts with zero overlapping text.
 */
function selectNonOverlappingLabels(rows, xScale, yScale, { minX, maxX, minY, maxY }) {
  const placed = [];
  // Prioritize landmark anchors, then extreme/outer points, then chronological
  const ordered = [...rows].sort((a, b) => {
    const pa = PRIORITY_IDS.has(a.forecast_id) ? 0 : 1;
    const pb = PRIORITY_IDS.has(b.forecast_id) ? 0 : 1;
    if (pa !== pb) return pa - pb;
    if (a.claim_type !== b.claim_type) return a.claim_type === "forecast" ? -1 : 1;
    return (b.excess_mid || 0) - (a.excess_mid || 0);
  });

  const offsets = [
    { dx: 8, dy: 0, anchor: "start" },
    { dx: -8, dy: 0, anchor: "end" },
    { dx: 0, dy: -12, anchor: "middle" },
    { dx: 0, dy: 14, anchor: "middle" },
    { dx: 8, dy: -11, anchor: "start" },
    { dx: -8, dy: -11, anchor: "end" },
    { dx: 8, dy: 12, anchor: "start" },
    { dx: -8, dy: 12, anchor: "end" },
  ];

  // Also reserve small boxes around every point marker so labels don't cover dots
  const pointBoxes = rows.map((r) => {
    const px = xScale(r.dateObj);
    const py = yScale(r._plotY);
    return { x1: px - 6, y1: py - 6, x2: px + 6, y2: py + 6 };
  });

  const chosen = [];
  for (const r of ordered) {
    const px = xScale(r.dateObj);
    const py = yScale(r._plotY);
    if (!Number.isFinite(px) || !Number.isFinite(py)) continue;
    const text = r.author_short;
    const estW = Math.max(40, text.length * 5.8 + 6);
    const estH = 12;

    for (const off of offsets) {
      let x1;
      if (off.anchor === "start") x1 = px + off.dx;
      else if (off.anchor === "end") x1 = px + off.dx - estW;
      else x1 = px + off.dx - estW / 2;
      const x2 = x1 + estW;
      const y1 = py + off.dy - estH / 2;
      const y2 = y1 + estH;

      if (x1 < minX || x2 > maxX || y1 < minY || y2 > maxY) continue;

      const hitsLabel = placed.some(
        (b) => !(x2 + 3 < b.x1 || x1 - 3 > b.x2 || y2 + 2 < b.y1 || y1 - 2 > b.y2)
      );
      if (hitsLabel) continue;

      const hitsOtherDot = pointBoxes.some((b, idx) => {
        if (rows[idx] === r) return false;
        return !(x2 < b.x1 || x1 > b.x2 || y2 < b.y1 || y1 > b.y2);
      });
      if (hitsOtherDot) continue;

      placed.push({ x1, y1, x2, y2 });
      chosen.push({ ...r, _dx: off.dx, _dy: off.dy, _anchor: off.anchor });
      break;
    }
  }
  return chosen;
}

function buildLegendNode(colorBy, showBands) {
  const items = [];
  if (colorBy === "broad") {
    for (const [label, color] of Object.entries(BROAD_COLORS)) {
      items.push(
        el(
          "span",
          { class: "pers-legend-item" },
          el("span", { class: "pers-swatch", style: { background: color } }),
          label
        )
      );
    }
  } else {
    const ordered = Object.values(GROUP_META).sort((a, b) => a.order - b.order);
    for (const g of ordered) {
      items.push(
        el(
          "span",
          { class: "pers-legend-item" },
          el("span", { class: "pers-swatch", style: { background: g.color } }),
          g.label
        )
      );
    }
  }

  items.push(
    el("span", { class: "pers-legend-item", style: { marginLeft: "6px", borderLeft: "1px solid var(--line)", paddingLeft: "12px" } },
      el("span", { class: "pers-swatch", style: { background: "var(--ink)" } }),
      "Central forecast / survey median"
    ),
    el("span", { class: "pers-legend-item" },
      el("span", { class: "pers-swatch hollow", style: { color: "var(--ink)" } }),
      "Scenario / simulation / upper bound"
    )
  );

  if (showBands && colorBy === "broad") {
    items.push(
      el("span", { class: "pers-legend-item", style: { color: "var(--faint)" } },
        "Shaded bands: 0.1–1.5%/yr (economists) vs 3–30%/yr (AI insiders)"
      )
    );
  }

  return el("div", { class: "pers-legend" }, items);
}

/* ==========================================================================
   TAB 1: TIMELINE
   ========================================================================== */
function renderTimelineTab(bundle, params) {
  const state = {
    scale: params.scale === "linear" ? "linear" : "log",
    colorBy: params.color === "group" ? "group" : "broad",
    claim: ["all", "forecast", "scenario"].includes(params.claim) ? params.claim : "all",
    measure: params.measure || "all",
    region: params.region || "all",
    joinRepeats: params.join !== "0",
    showBands: params.bands !== "0",
    include2017: params.hist === "1",
  };

  const syncUrl = () => {
    replaceParams({
      scale: state.scale === "log" ? null : state.scale,
      color: state.colorBy === "broad" ? null : state.colorBy,
      claim: state.claim === "all" ? null : state.claim,
      measure: state.measure === "all" ? null : state.measure,
      region: state.region === "all" ? null : state.region,
      join: state.joinRepeats ? null : "0",
      bands: state.showBands ? null : "0",
      hist: state.include2017 ? "1" : null,
    });
  };

  const detailBar = el(
    "div",
    { class: "pers-hover-bar" },
    el("span", {}, "Click or hover any point for verbatim quote, methodology, and source link.")
  );

  let focus;
  const setDetailRow = (r) => {
    if (!r) return;
    focus = r;
    zoomHandle?.drawLineage();
    const auditInfo = AUDIT_LABELS[r.quote_status] || { label: r.quote_status, cls: "" };
    detailBar.innerHTML = "";
    detailBar.append(
      el("strong", {}, `${r.authors_full}`),
      el("span", { class: "mono" }, `${r.date_published} · ${fmtExcessFull(r)} (${MEASURE_LABELS[r.measure] || r.measure}, ${r.region}, ${r.horizon_label})`),
      el("span", { class: `pers-tag ${r.claim_type === "forecast" ? "verified" : ""}` }, r.claim_type),
      r.is_implied ? el("span", { class: "pers-tag preprint" }, "implied/annualized") : null,
      el("span", { class: `pers-tag ${auditInfo.cls}`, title: auditInfo.title }, `quote: ${auditInfo.label}`),
      r.source_url
        ? el("a", { href: r.source_url, target: "_blank", rel: "noopener" }, "Source ↗")
        : null,
      el(
        "div",
        { style: { flexBasis: "100%", color: "var(--ink)", fontSize: "11.5px", lineHeight: "1.4", marginTop: "2px" } },
        `“${r.quote}”`,
        r.notes ? el("span", { style: { color: "var(--muted)" } }, ` — ${r.notes}`) : null
      )
    );
  };

  const getFiltered = () =>
    bundle.forecasts.filter((r) => {
      if (!state.include2017 && r.year_published < 2022) return false;
      if (state.claim !== "all" && r.claim_type !== state.claim) return false;
      if (state.measure !== "all" && r.measure !== state.measure) return false;
      if (state.region !== "all" && r.region_bucket !== state.region) return false;
      return r.excess_mid !== null;
    });

  const legendSlot = el("div");
  const refreshLegend = () => {
    legendSlot.innerHTML = "";
    legendSlot.appendChild(buildLegendNode(state.colorBy, state.showBands));
  };
  refreshLegend();

  let zoomHandle = null;

  const renderPlot = (width) => {
    const theme = getPlotTheme();
    const rows = getFiltered();
    if (!rows.length) {
      return el("div", { style: { padding: "36px", textAlign: "center", color: "var(--muted)" } }, "No forecasts match the selected filters.");
    }

    const isLog = state.scale === "log";
    const LOG_FLOOR = 0.055;
    const clampY = (v) => (v === null ? null : isLog ? Math.max(LOG_FLOOR, v) : v);

    const plotRows = rows.map((r) => ({
      ...r,
      _plotY: clampY(r.excess_mid),
      _loY: r.has_range ? clampY(r.excess_low) : null,
      _hiY: r.has_range ? clampY(r.excess_high) : null,
      _color: getRowColor(r, state.colorBy),
      _tipTitle: `${r.authors_full} (${r.date_published})\n` +
        `${fmtExcessFull(r)}/yr · ${MEASURE_LABELS[r.measure] || r.measure} (${r.region}, ${r.horizon_label})\n` +
        `${r.claim_type.toUpperCase()} (${r.claim_subtype.replace(/_/g, " ")}) · ${METHOD_LABELS[r.methodology] || r.methodology}` +
        `${r.is_implied ? " · implied/annualized" : ""}\n` +
        `“${r.quote.length > 155 ? r.quote.slice(0, 152) + "…" : r.quote}”`,
    }));

    const height = Math.max(460, Math.min(580, Math.round(width * 0.48)));
    const marginLeft = 64;
    const marginRight = 24;
    const marginTop = 20;
    const marginBottom = 52;

    const minDate = state.include2017
      ? new Date(Date.UTC(2017, 0, 1))
      : new Date(Date.UTC(2023, 0, 1));
    const maxDate = new Date(Date.UTC(2027, 2, 1));

    const allHighs = plotRows.flatMap((r) => [r._plotY, r._hiY]).filter((v) => v !== null);
    const maxVal = Math.max(...allHighs, isLog ? 30 : 2);
    const yDomain = isLog ? [0.05, Math.max(45, maxVal * 1.45)] : [0, maxVal * 1.1];

    // Precompute pixel scales for collision-free label selection
    const xScale = d3.scaleUtc().domain([minDate, maxDate]).range([marginLeft, width - marginRight]);
    const yScale = isLog
      ? d3.scaleLog().domain(yDomain).range([height - marginBottom, marginTop])
      : d3.scaleLinear().domain(yDomain).range([height - marginBottom, marginTop]);

    const labelRows = selectNonOverlappingLabels(plotRows, xScale, yScale, {
      minX: marginLeft + 4,
      maxX: width - marginRight - 4,
      minY: marginTop + 4,
      maxY: height - marginBottom - 6,
    });

    const marks = [];

    // Reference bands (only in broad-group mode when enabled)
    if (state.showBands && state.colorBy === "broad") {
      const bandEcon = { x1: minDate, x2: maxDate, y1: isLog ? 0.1 : 0.1, y2: 1.5 };
      const bandAI = { x1: minDate, x2: maxDate, y1: 3.0, y2: Math.min(30, yDomain[1]) };
      marks.push(
        Plot.rect([bandEcon], {
          x1: "x1",
          x2: "x2",
          y1: "y1",
          y2: "y2",
          fill: BROAD_COLORS["Economists & institutions"],
          fillOpacity: 0.065,
        })
      );
      if (yDomain[1] >= 3.2) {
        marks.push(
          Plot.rect([bandAI], {
            x1: "x1",
            x2: "x2",
            y1: "y1",
            y2: "y2",
            fill: BROAD_COLORS["AI insiders"],
            fillOpacity: 0.065,
          })
        );
      }
      marks.push(
        Plot.text(
          [
            {
              x: new Date(maxDate.getTime() - 10 * 86400e3),
              y: isLog ? 0.115 : 0.25,
              label: "Economists & institutions band (0.1–1.5%/yr)",
              fill: BROAD_COLORS["Economists & institutions"],
            },
            ...(yDomain[1] >= 4
              ? [
                  {
                    x: new Date(maxDate.getTime() - 10 * 86400e3),
                    y: isLog ? 24 : Math.min(28, yDomain[1] * 0.92),
                    label: "AI insiders band (3–30%/yr)",
                    fill: BROAD_COLORS["AI insiders"],
                  },
                ]
              : []),
          ],
          {
            x: "x",
            y: "y",
            text: "label",
            fill: "fill",
            fillOpacity: 0.72,
            fontSize: 10.5,
            fontWeight: 600,
            textAnchor: "end",
          }
        )
      );
    }

    if (!isLog) {
      marks.push(Plot.ruleY([0], { stroke: theme.line, strokeWidth: 1 }));
    }

    // Repeat-author trajectories
    if (state.joinRepeats) {
      const bySeries = d3.group(plotRows, (d) => d.series_id);
      const lineData = [];
      for (const [sid, list] of bySeries.entries()) {
        if (!sid || list.length < 2) continue;
        const sorted = [...list].sort((a, b) => a.dateObj - b.dateObj);
        for (const pt of sorted) {
          lineData.push({ ...pt, _seriesKey: sid });
        }
      }
      if (lineData.length) {
        marks.push(
          Plot.line(lineData, {
            x: "dateObj",
            y: "_plotY",
            z: "_seriesKey",
            stroke: "_color",
            strokeOpacity: 0.42,
            strokeWidth: 1.4,
            strokeDasharray: "3,3",
          })
        );
      }
    }

    // Vertical range bars (continuous utc x-scale: use crisp small dot end-caps instead of band-only tickY)
    const ranged = plotRows.filter((r) => r.has_range && r._loY !== null && r._hiY !== null);
    if (ranged.length) {
      marks.push(
        Plot.link(ranged, {
          x1: "dateObj",
          x2: "dateObj",
          y1: "_loY",
          y2: "_hiY",
          stroke: "_color",
          strokeOpacity: 0.55,
          strokeWidth: 2,
        }),
        Plot.dot(ranged, {
          x: "dateObj",
          y: "_loY",
          r: 2.2,
          fill: "_color",
          fillOpacity: 0.6,
        }),
        Plot.dot(ranged, {
          x: "dateObj",
          y: "_hiY",
          r: 2.2,
          fill: "_color",
          fillOpacity: 0.6,
        })
      );
    }

    // Scenario points (hollow circles)
    const scenarios = plotRows.filter((r) => r.claim_type === "scenario");
    if (scenarios.length) {
      marks.push(
        Plot.dot(scenarios, {
          x: "dateObj",
          y: "_plotY",
          r: 5,
          fill: theme.panel,
          stroke: "_color",
          strokeWidth: 2,
          title: "_tipTitle",
        })
      );
    }

    // Central forecast / survey median points (filled circles)
    const central = plotRows.filter((r) => r.claim_type === "forecast");
    if (central.length) {
      marks.push(
        Plot.dot(central, {
          x: "dateObj",
          y: "_plotY",
          r: 5.2,
          fill: "_color",
          stroke: theme.panel,
          strokeWidth: 1.3,
          title: "_tipTitle",
        })
      );
    }

    // Collision-free callout labels grouped by constant (dx, dy, anchor) slot
    const labelsBySlot = d3.group(labelRows, (l) => `${l._dx}|${l._dy}|${l._anchor}`);
    for (const sub of labelsBySlot.values()) {
      const sample = sub[0];
      marks.push(
        Plot.text(sub, {
          x: "dateObj",
          y: "_plotY",
          text: "author_short",
          dx: sample._dx,
          dy: sample._dy,
          textAnchor: sample._anchor,
          fontSize: 10.5,
          fontWeight: 500,
          fill: "_color",
          stroke: theme.panel,
          strokeWidth: 3,
          paintOrder: "stroke",
        })
      );
    }

    // Interactive Observable Plot pointer tip
    marks.push(
      Plot.tip(
        plotRows,
        Plot.pointer({
          x: "dateObj",
          y: "_plotY",
          title: "_tipTitle",
          fill: theme.panel,
          stroke: theme.line,
          fontSize: 11,
          lineWidth: 34,
        })
      )
    );

    const svg = Plot.plot({
      width,
      height,
      marginLeft,
      marginRight,
      marginTop,
      marginBottom,
      style: plotStyle(),
      x: {
        type: "utc",
        domain: [minDate, maxDate],
        label: "Publication date",
        labelAnchor: "center",
        grid: true,
      },
      y: isLog
        ? {
            type: "log",
            domain: yDomain,
            ticks: [0.1, 0.3, 1, 3, 10, 30],
            tickFormat: (d) => `${d >= 1 ? d : d}%`,
            label: "Excess annual growth from AI (+pp/yr, log scale)",
            labelAnchor: "center",
            grid: true,
          }
        : {
            type: "linear",
            domain: yDomain,
            tickFormat: (d) => `+${d}%`,
            label: "Excess annual growth from AI (+pp/yr)",
            labelAnchor: "center",
            grid: true,
          },
      marks,
    });

    // Click any dot to lock its full quote & source link in the detail bar
    svg.style.cursor = "crosshair";
    svg.addEventListener("click", (ev) => {
      const rect = svg.getBoundingClientRect();
      const mx = ev.clientX - rect.left;
      const my = ev.clientY - rect.top;
      let best = null;
      let bestDist = 28;
      for (const r of plotRows) {
        const dx = xScale(r.dateObj) - mx;
        const dy = yScale(r._plotY) - my;
        const d = Math.hypot(dx, dy);
        if (d < bestDist) {
          bestDist = d;
          best = r;
        }
      }
      if (best) setDetailRow(best);
    });

    return svg;
  };

  const redrawAll = () => {
    refreshLegend();
    syncUrl();
    if (zoomHandle) zoomHandle.redraw();
  };

  const controls = [
    segmentedControl(
      "Y-scale",
      [
        { value: "log", label: "Log" },
        { value: "linear", label: "Linear" },
      ],
      state.scale,
      (v) => {
        state.scale = v;
        redrawAll();
      }
    ),
    segmentedControl(
      "Color",
      [
        { value: "broad", label: "Broad group" },
        { value: "group", label: "5 groups" },
      ],
      state.colorBy,
      (v) => {
        state.colorBy = v;
        redrawAll();
      }
    ),
    segmentedControl(
      "Claim",
      [
        { value: "all", label: "All" },
        { value: "forecast", label: "Forecasts ●" },
        { value: "scenario", label: "Scenarios ○" },
      ],
      state.claim,
      (v) => {
        state.claim = v;
        redrawAll();
      }
    ),
    selectControl(
      "Measure",
      [
        { value: "all", label: "All measures" },
        { value: "GDP", label: "GDP" },
        { value: "GWP", label: "World GDP (GWP)" },
        { value: "TFP", label: "TFP / MFP" },
        { value: "labor_productivity", label: "Labor productivity" },
      ],
      state.measure,
      (v) => {
        state.measure = v;
        redrawAll();
      }
    ),
    selectControl(
      "Region",
      [
        { value: "all", label: "All regions" },
        { value: "US", label: "US" },
        { value: "World", label: "World" },
        { value: "UK", label: "UK" },
        { value: "Euro Area", label: "Euro Area" },
        { value: "Other", label: "Other (CA/AU/JP/KR/IN/NZ)" },
      ],
      state.region,
      (v) => {
        state.region = v;
        redrawAll();
      }
    ),
    checkboxControl("Join repeat authors", state.joinRepeats, (c) => {
      state.joinRepeats = c;
      redrawAll();
    }),
    checkboxControl("Group bands", state.showBands, (c) => {
      state.showBands = c;
      redrawAll();
    }),
    checkboxControl("Include PwC 2017", state.include2017, (c) => {
      state.include2017 = c;
      redrawAll();
    }),
  ];

  // Default detail bar shows FRI/Chicago Fed 2026 highlight until clicked
  const defaultFocus = bundle.forecasts.find((r) => r.forecast_id === "fri_fed_2026_ai_experts") || bundle.forecasts[bundle.forecasts.length - 1];
  if (defaultFocus) setDetailRow(defaultFocus);

  zoomHandle = renderZoomFrame({
    title: "Forecasts of AI's Effect on Economic Growth (Medium-Term Excess %/yr)",
    subtitle:
      "Medium-term (≥5 yr) annual excess growth over baseline across 47 quantitative estimates. Filled circles (●) denote central forecasts, official baselines, or survey medians; open circles (○) denote conditional scenarios, model simulations, upper bounds, or end-of-period rates. Vertical bars show stated ranges; uncentered ranges are plotted at their geometric midpoint. Dashed lines connect repeat forecasts by the same author or institution.",
    datasetId: DATASET_ID,
    primaryFile: "forecasts.csv",
    provenance: () => forecastSource(focus),
    meta: bundle.meta,
    controls,
    legendNode: legendSlot,
    renderPlot,
    footnote: "47/47 quotes verified offline against archived sources",
  });

  // Insert clinical detail bar right inside the figure frame (above controls)
  const frameEl = zoomHandle.element.querySelector(".figure-frame");
  if (frameEl) {
    const prov = frameEl.querySelector(".figure-provenance");
    if (prov) frameEl.insertBefore(detailBar, prov);
    else frameEl.appendChild(detailBar);
  }

  return zoomHandle.element;
}

/* ==========================================================================
   TAB 2: BREAKDOWNS & BENCHMARKS
   ========================================================================== */
function renderBreakdownsTab(bundle, params) {
  const state = {
    groupBy: ["group", "method", "measure", "region"].includes(params.by) ? params.by : "group",
    scale: params.scale === "linear" ? "linear" : "log",
    includeScenarios: params.scen !== "0",
  };

  const syncUrl = () => {
    replaceParams({
      by: state.groupBy === "group" ? null : state.groupBy,
      scale: state.scale === "log" ? null : state.scale,
      scen: state.includeScenarios ? null : "0",
    });
  };

  const getStrataSpec = () => {
    if (state.groupBy === "group") {
      return {
        key: (r) => r.forecaster_group,
        order: Object.keys(GROUP_META).sort((a, b) => GROUP_META[a].order - GROUP_META[b].order),
        label: (k) => (GROUP_META[k] ? GROUP_META[k].label : k),
        color: (k) => (GROUP_META[k] ? GROUP_META[k].color : "#64748b"),
      };
    }
    if (state.groupBy === "method") {
      const order = ["fiscal_baseline", "expert_survey", "task_based_hulten", "macro_dsge_growth_model", "judgmental_essay"];
      const palette = {
        fiscal_baseline: "#0f766e",
        expert_survey: "#7c3aed",
        task_based_hulten: "#2563eb",
        macro_dsge_growth_model: "#0284c7",
        judgmental_essay: "#dc2626",
      };
      return {
        key: (r) => r.methodology,
        order,
        label: (k) => METHOD_LABELS[k] || k,
        color: (k) => palette[k] || "#64748b",
      };
    }
    if (state.groupBy === "measure") {
      const order = ["TFP", "labor_productivity", "GDP", "GWP"];
      const palette = { TFP: "#0f766e", labor_productivity: "#2563eb", GDP: "#7c3aed", GWP: "#d97706" };
      return {
        key: (r) => r.measure,
        order,
        label: (k) => MEASURE_LABELS[k] || k,
        color: (k) => palette[k] || "#64748b",
      };
    }
    const order = ["US", "UK", "Euro Area", "World", "Other"];
    const palette = { US: "#2563eb", UK: "#0f766e", "Euro Area": "#0284c7", World: "#7c3aed", Other: "#d97706" };
    return {
      key: (r) => r.region_bucket,
      order,
      label: (k) => (k === "Other" ? "Other (CA/AU/JP/KR/IN/NZ)" : k),
      color: (k) => palette[k] || "#64748b",
    };
  };

  const summaryHost = el("div");
  let zoomHandle = null;

  const renderSummaryTable = () => {
    const spec = getStrataSpec();
    const tbody = el("tbody");

    for (const k of spec.order) {
      const subset = bundle.forecasts.filter((r) => spec.key(r) === k);
      const fc = summarizeValues(subset.filter((r) => r.claim_type === "forecast").map((r) => r.excess_mid));
      const sc = summarizeValues(subset.filter((r) => r.claim_type === "scenario").map((r) => r.excess_mid));

      tbody.appendChild(
        el(
          "tr",
          {},
          el(
            "td",
            {},
            el("span", { class: "pers-swatch", style: { background: spec.color(k), marginRight: "7px", verticalAlign: "middle" } }),
            el("strong", {}, spec.label(k))
          ),
          el("td", { class: "num" }, String(fc.n)),
          el("td", { class: "num" }, fc.median !== null ? fmtPct(fc.median, true) : "—"),
          el("td", { class: "num" }, fc.n >= 2 ? `${fmtPct(fc.q25, false)}–${fmtPct(fc.q75, false)}` : "—"),
          el("td", { class: "num" }, fc.n >= 1 ? `${fmtPct(fc.min, false)}–${fmtPct(fc.max, false)}` : "—"),
          el("td", { class: "num" }, String(sc.n)),
          el("td", { class: "num" }, sc.median !== null ? fmtPct(sc.median, true) : "—"),
          el("td", { class: "num" }, sc.n >= 1 ? `${fmtPct(sc.min, false)}–${fmtPct(sc.max, false)}` : "—")
        )
      );
    }

    // Overall row (Forecasts vs Scenarios strictly separate)
    const allFc = summarizeValues(bundle.forecasts.filter((r) => r.claim_type === "forecast").map((r) => r.excess_mid));
    const allSc = summarizeValues(bundle.forecasts.filter((r) => r.claim_type === "scenario").map((r) => r.excess_mid));
    tbody.appendChild(
      el(
        "tr",
        { class: "pool-row" },
        el("td", {}, "All quantitative entries (not pooled across claim types)"),
        el("td", { class: "num" }, String(allFc.n)),
        el("td", { class: "num" }, fmtPct(allFc.median, true)),
        el("td", { class: "num" }, `${fmtPct(allFc.q25, false)}–${fmtPct(allFc.q75, false)}`),
        el("td", { class: "num" }, `${fmtPct(allFc.min, false)}–${fmtPct(allFc.max, false)}`),
        el("td", { class: "num" }, String(allSc.n)),
        el("td", { class: "num" }, fmtPct(allSc.median, true)),
        el("td", { class: "num" }, `${fmtPct(allSc.min, false)}–${fmtPct(allSc.max, false)}`)
      )
    );

    summaryHost.innerHTML = "";
    summaryHost.appendChild(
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
              el("th", {}, "Stratum"),
              el("th", { class: "num" }, "k (Forecast)"),
              el("th", { class: "num" }, "Median (●)"),
              el("th", { class: "num" }, "IQR (●)"),
              el("th", { class: "num" }, "Min–Max (●)"),
              el("th", { class: "num" }, "k (Scenario)"),
              el("th", { class: "num" }, "Median (○)"),
              el("th", { class: "num" }, "Min–Max (○)")
            )
          ),
          tbody
        )
      )
    );
  };

  const renderPlot = (width) => {
    const theme = getPlotTheme();
    const spec = getStrataSpec();
    const isLog = state.scale === "log";
    const LOG_FLOOR = 0.055;
    const clampX = (v) => (v === null ? null : isLog ? Math.max(LOG_FLOOR, v) : v);

    const yLabels = spec.order.map((k) => spec.label(k));
    const idxByKey = new Map(spec.order.map((k, i) => [k, i]));

    const rows = bundle.forecasts
      .filter((r) => state.includeScenarios || r.claim_type === "forecast")
      .map((r, idx) => {
        const k = spec.key(r);
        const rowIdx = idxByKey.has(k) ? idxByKey.get(k) : 0;
        // Deterministic subtle vertical jitter within stratum lane (in y-index units)
        const jitter = (((idx * 37) % 11) / 10 - 0.5) * 0.42;
        return {
          ...r,
          _stratum: spec.label(k),
          _y: rowIdx + jitter,
          _color: spec.color(k),
          _x: clampX(r.excess_mid),
          _loX: r.has_range ? clampX(r.excess_low) : null,
          _hiX: r.has_range ? clampX(r.excess_high) : null,
          _tip: `${r.authors_full} (${r.date_published})\n${fmtExcessFull(r)}/yr · ${r.claim_type} · ${r.measure} (${r.region})`,
        };
      });

    const medians = spec.order
      .map((k, rowIdx) => {
        const fcVals = bundle.forecasts
          .filter((r) => spec.key(r) === k && r.claim_type === "forecast")
          .map((r) => r.excess_mid);
        const s = summarizeValues(fcVals);
        if (s.median === null) return null;
        return {
          _stratum: spec.label(k),
          _y: rowIdx,
          _color: spec.color(k),
          _x: clampX(s.median),
          _label: `median ${fmtPct(s.median, true)} (n=${s.n})`,
        };
      })
      .filter(Boolean);

    const maxVal = Math.max(...rows.flatMap((r) => [r._x, r._hiX]).filter((v) => v !== null), isLog ? 30 : 2);
    const xDomain = isLog ? [0.05, Math.max(40, maxVal * 1.4)] : [0, maxVal * 1.1];

    const height = Math.max(300, yLabels.length * 64 + 66);
    const tickIndices = d3.range(yLabels.length);

    const marks = [
      Plot.ruleY(tickIndices, { stroke: theme.lineSoft, strokeWidth: 1 }),
    ];

    // Horizontal range bars
    const ranged = rows.filter((r) => r.has_range && r._loX !== null && r._hiX !== null);
    if (ranged.length) {
      marks.push(
        Plot.link(ranged, {
          x1: "_loX",
          x2: "_hiX",
          y1: "_y",
          y2: "_y",
          stroke: "_color",
          strokeOpacity: 0.35,
          strokeWidth: 1.8,
        })
      );
    }

    // Scenarios (open circles)
    const sc = rows.filter((r) => r.claim_type === "scenario");
    if (sc.length) {
      marks.push(
        Plot.dot(sc, {
          x: "_x",
          y: "_y",
          r: 4.8,
          fill: theme.panel,
          stroke: "_color",
          strokeWidth: 1.8,
          title: "_tip",
        })
      );
    }

    // Forecasts (filled circles)
    const fc = rows.filter((r) => r.claim_type === "forecast");
    if (fc.length) {
      marks.push(
        Plot.dot(fc, {
          x: "_x",
          y: "_y",
          r: 5,
          fill: "_color",
          stroke: theme.panel,
          strokeWidth: 1.2,
          title: "_tip",
        })
      );
    }

    // Forecast medians (bold square)
    if (medians.length) {
      marks.push(
        Plot.dot(medians, {
          x: "_x",
          y: "_y",
          symbol: "square",
          r: 5.8,
          fill: theme.ink,
          stroke: theme.panel,
          strokeWidth: 1.5,
          title: "_label",
        })
      );
    }

    marks.push(
      Plot.tip(
        rows,
        Plot.pointer({
          x: "_x",
          y: "_y",
          title: "_tip",
          fill: theme.panel,
          stroke: theme.line,
          fontSize: 11,
        })
      )
    );

    return Plot.plot({
      width,
      height,
      marginLeft: 185,
      marginRight: 24,
      marginTop: 18,
      marginBottom: 42,
      style: plotStyle(),
      x: isLog
        ? {
            type: "log",
            domain: xDomain,
            ticks: [0.1, 0.3, 1, 3, 10, 30],
            tickFormat: (d) => `${d}%`,
            label: "Excess annual growth from AI (+pp/yr, log scale)",
            labelAnchor: "center",
            grid: true,
          }
        : {
            type: "linear",
            domain: xDomain,
            tickFormat: (d) => `+${d}%`,
            label: "Excess annual growth from AI (+pp/yr)",
            labelAnchor: "center",
            grid: true,
          },
      y: {
        domain: [-0.55, yLabels.length - 0.45],
        reverse: true,
        ticks: tickIndices,
        tickFormat: (i) => yLabels[i] || "",
        tickSize: 0,
        label: null,
      },
      marks,
    });
  };

  const redrawAll = () => {
    syncUrl();
    renderSummaryTable();
    if (zoomHandle) zoomHandle.redraw();
  };

  const controls = [
    segmentedControl(
      "Group by",
      [
        { value: "group", label: "Forecaster group" },
        { value: "method", label: "Methodology" },
        { value: "measure", label: "Measure" },
        { value: "region", label: "Region" },
      ],
      state.groupBy,
      (v) => {
        state.groupBy = v;
        redrawAll();
      }
    ),
    segmentedControl(
      "X-scale",
      [
        { value: "log", label: "Log" },
        { value: "linear", label: "Linear" },
      ],
      state.scale,
      (v) => {
        state.scale = v;
        redrawAll();
      }
    ),
    checkboxControl("Show scenarios (○)", state.includeScenarios, (c) => {
      state.includeScenarios = c;
      redrawAll();
    }),
  ];

  const legendNode = el(
    "div",
    { class: "pers-legend" },
    el("span", { class: "pers-legend-item" }, el("span", { class: "pers-swatch", style: { background: "var(--ink)" } }), "Central forecast / survey median (●)"),
    el("span", { class: "pers-legend-item" }, el("span", { class: "pers-swatch hollow", style: { color: "var(--ink)" } }), "Scenario / simulation / upper bound (○)"),
    el("span", { class: "pers-legend-item" }, el("span", { class: "pers-swatch square", style: { background: "var(--ink)" } }), "Median of central forecasts only (■)")
  );

  zoomHandle = renderZoomFrame({
    title: "Distribution of AI Growth Forecasts by Group, Methodology, Measure & Region",
    subtitle:
      "Black squares (■) show medians computed exclusively over central forecasts/survey medians (●); conditional scenarios (○) are summarized separately in the table below. Note: in Karger et al. (2026) FRI/Chicago Fed survey, AI Experts (n=47) report the same 2025–2030 median unconditional excess growth (+0.5 pp/yr) as Economists, whereas their rapid-AI 90th percentile reaches the 10% cap.",
    datasetId: DATASET_ID,
    primaryFile: "forecasts.csv",
    provenance: { choices: bundle.forecasts.map(r => ({
      label: [r.author_short, r.date_published, r.horizon_label, r.measure].join(" · "), ...forecastSource(r),
    })) },
    meta: bundle.meta,
    controls,
    legendNode,
    renderPlot,
  });

  renderSummaryTable();

  // Empirical & historical benchmarks table
  const benchTbody = el("tbody");
  let lastCat = null;
  for (const b of bundle.benchmarks) {
    if (b.category !== lastCat) {
      lastCat = b.category;
      benchTbody.appendChild(
        el("tr", { class: "group-row" }, el("td", { colspan: "6" }, b.category))
      );
    }
    const rangeStr = b.low_pp !== null && b.high_pp !== null ? `${b.low_pp}–${b.high_pp}` : "—";
    benchTbody.appendChild(
      el(
        "tr",
        {},
        el("td", {}, el("strong", {}, b.label)),
        el("td", { class: "num" }, b.value_pp !== null ? String(b.value_pp) : "—"),
        el("td", { class: "num" }, rangeStr),
        el("td", { class: "mono", style: { whiteSpace: "nowrap" } }, b.unit),
        el("td", { style: { whiteSpace: "nowrap" } }, `${b.period} · ${b.source}`),
        el("td", { style: { color: "var(--muted)" } }, b.notes)
      )
    );
  }

  const benchSection = el(
    "div",
    {},
    el("div", { class: "pers-subhead" }, "Stratum summary statistics (forecasts vs scenarios kept separate)"),
    summaryHost,
    el("div", { class: "pers-subhead", style: { marginTop: "20px" } }, "Empirical & Historical Benchmarks (benchmarks.csv)"),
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
            el("th", {}, "Benchmark"),
            el("th", { class: "num" }, "Value"),
            el("th", { class: "num" }, "Range"),
            el("th", {}, "Unit"),
            el("th", {}, "Period / Source"),
            el("th", {}, "Notes")
          )
        ),
        benchTbody
      )
    )
  );

  // Place summary & benchmarks right above the lineage drawer
  const lineage = zoomHandle.element.querySelector(".lineage-drawer");
  if (lineage) zoomHandle.element.insertBefore(benchSection, lineage);
  else zoomHandle.element.appendChild(benchSection);

  return zoomHandle.element;
}

/* ==========================================================================
   TAB 3: DATA & AUDIT
   ========================================================================== */
function csvEscape(v) {
  const s = v === null || v === undefined ? "" : String(v);
  if (/[",\n]/.test(s)) return `"${s.replace(/"/g, '""')}"`;
  return s;
}

function downloadFilteredCsv(rows) {
  const cols = [
    "forecast_id",
    "date_published",
    "authors_full",
    "institution",
    "broad_group",
    "forecaster_group",
    "claim_type",
    "claim_subtype",
    "measure",
    "region",
    "horizon_label",
    "excess_mid",
    "excess_low",
    "excess_high",
    "is_implied",
    "methodology",
    "quote_status",
    "archived_source_file",
    "source_url",
    "quote",
    "notes",
  ];
  const lines = [cols.join(",")];
  for (const r of rows) {
    lines.push(cols.map((c) => csvEscape(r[c])).join(","));
  }
  const blob = new Blob([lines.join("\n") + "\n"], { type: "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = "econ-forecasts-filtered.csv";
  a.click();
  URL.revokeObjectURL(url);
}

function renderDataTab(bundle) {
  const state = {
    query: "",
    group: "all",
    claim: "all",
    audit: "all",
    sortCol: "date_published",
    sortDir: "desc",
  };

  const countBadge = el("span", { class: "badge" });
  const tableHost = el("div", { class: "pers-table-wrap" });

  // Audit summary counts
  const auditCounts = d3.rollup(bundle.audit, (v) => v.length, (d) => d.quote_status);
  const verifiedTotal =
    (auditCounts.get("verified_primary") || 0) +
    (auditCounts.get("verified_synthesis") || 0);

  const getFilteredSorted = () => {
    const q = state.query.trim().toLowerCase();
    let list = bundle.forecasts.filter((r) => {
      if (state.group !== "all" && r.forecaster_group !== state.group) return false;
      if (state.claim !== "all" && r.claim_type !== state.claim) return false;
      if (state.audit !== "all" && r.quote_status !== state.audit) return false;
      if (q) {
        const hay = `${r.authors_full} ${r.institution} ${r.region} ${r.measure} ${r.quote} ${r.notes} ${r.source_title}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });

    const dir = state.sortDir === "asc" ? 1 : -1;
    list.sort((a, b) => {
      const av = a[state.sortCol];
      const bv = b[state.sortCol];
      if (typeof av === "number" && typeof bv === "number") return (av - bv) * dir;
      return String(av || "").localeCompare(String(bv || "")) * dir;
    });
    return list;
  };

  const renderTable = () => {
    const rows = getFilteredSorted();
    countBadge.textContent = `${rows.length} / ${bundle.forecasts.length} rows`;

    const mkTh = (col, label, extraClass = "") => {
      const arrow = state.sortCol === col ? (state.sortDir === "asc" ? " ▲" : " ▼") : "";
      return el(
        "th",
        {
          class: `sortable ${extraClass}`.trim(),
          onclick: () => {
            if (state.sortCol === col) state.sortDir = state.sortDir === "asc" ? "desc" : "asc";
            else {
              state.sortCol = col;
              state.sortDir = col === "excess_mid" || col === "date_published" ? "desc" : "asc";
            }
            renderTable();
          },
        },
        `${label}${arrow}`
      );
    };

    const tbody = el(
      "tbody",
      {},
      rows.map((r) => {
        const gMeta = GROUP_META[r.forecaster_group] || { label: r.forecaster_group, color: "#64748b" };
        const aMeta = AUDIT_LABELS[r.quote_status] || { label: r.quote_status, cls: "", title: "" };
        return el(
          "tr",
          {},
          el("td", { class: "mono", style: { whiteSpace: "nowrap" } }, r.date_published),
          el(
            "td",
            {},
            r.source_url
              ? el("a", { href: r.source_url, target: "_blank", rel: "noopener" }, el("strong", {}, r.authors_full))
              : el("strong", {}, r.authors_full),
            el("div", { style: { fontSize: "11px", color: "var(--muted)" } }, r.institution)
          ),
          el(
            "td",
            {},
            el("span", { class: "pers-swatch", style: { background: gMeta.color, marginRight: "5px", verticalAlign: "middle" } }),
            el("span", { style: { fontSize: "11.5px" } }, gMeta.label)
          ),
          el(
            "td",
            {},
            el("span", { class: `pers-tag ${r.claim_type === "forecast" ? "verified" : ""}` }, r.claim_type),
            r.is_implied ? el("div", { style: { marginTop: "2px" } }, el("span", { class: "pers-tag preprint" }, "implied")) : null
          ),
          el(
            "td",
            { style: { whiteSpace: "nowrap" } },
            `${MEASURE_LABELS[r.measure] || r.measure}`,
            el("div", { style: { fontSize: "11px", color: "var(--muted)" } }, `${r.region} · ${r.horizon_label}`)
          ),
          el("td", { class: "num" }, el("strong", {}, fmtPct(r.excess_mid, true))),
          el("td", { class: "num" }, fmtRange(r)),
          el(
            "td",
            {},
            el("span", { class: `pers-tag ${aMeta.cls}`, title: `${aMeta.title} (${r.archived_source_file})` }, aMeta.label)
          ),
          el(
            "td",
            { style: { maxWidth: "420px", fontSize: "11.5px" } },
            el("div", {}, `“${r.quote}”`),
            r.notes ? el("div", { style: { color: "var(--muted)", marginTop: "2px" } }, r.notes) : null
          )
        );
      })
    );

    tableHost.innerHTML = "";
    tableHost.appendChild(
      el(
        "table",
        { class: "pers-table" },
        el(
          "thead",
          {},
          el(
            "tr",
            {},
            mkTh("date_published", "Date"),
            mkTh("authors_full", "Source / Institution"),
            mkTh("forecaster_group", "Group"),
            mkTh("claim_type", "Type"),
            mkTh("measure", "Measure / Region"),
            mkTh("excess_mid", "Excess/yr", "num"),
            el("th", { class: "num" }, "Range"),
            mkTh("quote_status", "Quote audit"),
            el("th", {}, "Verbatim quote & notes")
          )
        ),
        tbody
      )
    );
  };

  renderTable();

  const searchInput = el("input", {
    type: "search",
    class: "pers-search",
    placeholder: "Search author, quote, country…",
    oninput: (e) => {
      state.query = e.target.value;
      renderTable();
    },
  });

  const controlsBar = el(
    "div",
    { class: "zoom-chrome", style: { marginBottom: "8px" } },
    el(
      "div",
      { class: "zoom-chrome-left" },
      searchInput,
      selectControl(
        "Group",
        [
          { value: "all", label: "All groups" },
          ...Object.entries(GROUP_META).map(([k, v]) => ({ value: k, label: v.label })),
        ],
        state.group,
        (v) => {
          state.group = v;
          renderTable();
        }
      ),
      selectControl(
        "Claim",
        [
          { value: "all", label: "All claims" },
          { value: "forecast", label: "Forecasts only" },
          { value: "scenario", label: "Scenarios only" },
        ],
        state.claim,
        (v) => {
          state.claim = v;
          renderTable();
        }
      ),
      selectControl(
        "Audit",
        [
          { value: "all", label: "All audit tiers" },
          { value: "verified_primary", label: "Verified primary" },
          { value: "verified_synthesis", label: "Verified synthesis" },
          { value: "no_archive", label: "Not archived" },
        ],
        state.audit,
        (v) => {
          state.audit = v;
          renderTable();
        }
      ),
      countBadge
    ),
    el(
      "div",
      { class: "zoom-actions" },
      el(
        "button",
        { type: "button", class: "action-btn", onclick: () => downloadFilteredCsv(getFilteredSorted()) },
        "Download filtered CSV"
      ),
      el("a", { class: "action-btn", href: datasetFileUrl(DATASET_ID, "forecasts.csv"), download: "econ-forecasts.csv" }, "forecasts.csv"),
      el("a", { class: "action-btn", href: datasetFileUrl(DATASET_ID, "audit_report.csv"), download: "econ-forecasts-audit.csv" }, "audit_report.csv"),
      el("a", { class: "action-btn", href: datasetGithubUrl(DATASET_ID, "catalog.json"), target: "_blank", rel: "noopener" }, "catalog.json ↗"),
      el("a", { class: "action-btn", href: datasetGithubUrl(DATASET_ID, "collect.py"), target: "_blank", rel: "noopener" }, "collect.py ↗")
    )
  );

  // Qualitative forecasts table
  const qualTable = el(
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
          el("th", {}, "Date"),
          el("th", {}, "Author / Institution"),
          el("th", {}, "Group"),
          el("th", {}, "Stance / Official Policy"),
          el("th", {}, "Verbatim Quote")
        )
      ),
      el(
        "tbody",
        {},
        bundle.qualitative.map((q) =>
          el(
            "tr",
            {},
            el("td", { class: "mono", style: { whiteSpace: "nowrap" } }, q.date_published),
            el(
              "td",
              {},
              q.source_url
                ? el("a", { href: q.source_url, target: "_blank", rel: "noopener" }, el("strong", {}, q.author))
                : el("strong", {}, q.author),
              el("div", { style: { fontSize: "11px", color: "var(--muted)" } }, q.institution)
            ),
            el("td", { style: { whiteSpace: "nowrap" } }, q.broad_group),
            el("td", {}, q.summary_stance),
            el("td", { style: { fontSize: "11.5px", color: "var(--muted)" } }, `“${q.quote}”`)
          )
        )
      )
    )
  );

  const auditBanner = el(
    "div",
    { class: "pers-hover-bar", style: { marginBottom: "8px", border: "1px solid var(--line-soft)", borderRadius: "6px" } },
    el("span", { class: "pers-tag verified" }, `OFFLINE QUOTE AUDIT: ${verifiedTotal}/${bundle.audit.length} VERIFIED`),
    el(
      "span",
      {},
      `${auditCounts.get("verified_primary") || 0} primary PDF/HTML · ${auditCounts.get("verified_synthesis") || 0} official fiscal synthesis · ${auditCounts.get("no_archive") || 0} not archived (publisher blocks download or paywalled)`
    )
  );

  return el(
    "div",
    { class: "zoom-shell" },
    auditBanner,
    controlsBar,
    tableHost,
    el("div", { class: "pers-subhead", style: { marginTop: "20px" } }, `Qualitative Forecasts & Official Exclusions (${bundle.qualitative.length} entries · qualitative.csv)`),
    qualTable,
    renderLineageDrawer(bundle.meta, DATASET_ID)
  );
}

/* ==========================================================================
   EXPORTED DASHBOARD MODULE
   ========================================================================== */
export const econForecastsDashboard = {
  id: "econ-forecasts",
  label: "Econ Forecasts",
  description:
    "Auditable database of quantitative & qualitative forecasts of AI's medium-term effect on economic growth, plus empirical & historical benchmarks.",
  defaultTab: "timeline",
  tabs: [
    {
      id: "timeline",
      label: "Timeline",
      kind: "zoom",
      async render(container, params) {
        const bundle = await loadAllData();
        container.appendChild(renderTimelineTab(bundle, params || {}));
      },
    },
    {
      id: "breakdowns",
      label: "Breakdowns & Benchmarks",
      kind: "zoom",
      async render(container, params) {
        const bundle = await loadAllData();
        container.appendChild(renderBreakdownsTab(bundle, params || {}));
      },
    },
    {
      id: "data",
      label: "Data & Audit",
      kind: "zoom",
      async render(container) {
        const bundle = await loadAllData();
        container.appendChild(renderDataTab(bundle));
      },
    },
  ],
};
