import { horizonInputs } from "../series-sources.js";
import { renderProvenance } from "../provenance.js";
import * as Plot from "@observablehq/plot";
import {
  checkboxControl,
  el,
  renderFacetCard,
  renderFacetGrid,
  renderFacetGroup,
  renderLineageDrawer,
  renderPlaceholderZoom,
  renderZoomFrame,
  segmentedControl,
  selectControl,
} from "../components.js";
import { renderCostTab } from "./benchmark-costs.js";
import { renderInferenceScalingTab } from "./inference-scaling.js";
import { renderSwarmScalingTab } from "./inference-swarm.js";
import { getMeta, loadAnnotations, loadCsv } from "../data.js";
import { navigate, replaceParams } from "../router.js";
import {
  AREA_COLORS,
  PRIMARY_LABS,
  fmtLogitPct,
  fmtPct,
  getLabColor,
  getPlotTheme,
  logit,
  logitTicks,
  normalizeLab,
  plotStyle,
} from "../theme.js";

const ECI_MEDIAN_SLOPE = 0.116811; // logits per ECI point (from Epoch AI ECI fit)
const ECI_MID = 135; // ECI value aligned with 50% (0 logits)
const eciToLogit = (e) => (e - ECI_MID) * ECI_MEDIAN_SLOPE;

const INDEX_META = Object.freeze({
  ECI:  { label: "ECI (Epoch)",      color: "#1d2433", darkColor: "#f3f4f6", nativeUnit: "ECI pts" },
  AECI: { label: "AECI (Anthropic)", color: "#d96b27", darkColor: "#f59e0b", nativeUnit: "AECI pts" },
  OCI:  { label: "OCI (OpenAI)",     color: "#10a37f", darkColor: "#34d399", nativeUnit: "OECI pts" },
  GCI:  { label: "GCI v2 (Google)",  color: "#2563eb", darkColor: "#60a5fa", nativeUnit: "GCI v2 pts" },
  MCI:  { label: "MCI (METR)",       color: "#7c3aed", darkColor: "#a78bfa", nativeUnit: "MCI pts" },
  AAPI: { label: "AAPI (Artificial Analysis)", color: "#0891b2", darkColor: "#22d3ee", nativeUnit: "Progress Index pts" },
});
const MAIN_INDICES = ["ECI", "AECI", "OCI", "GCI", "MCI", "AAPI"];
// Indices published in their own units, which this site maps onto ECI by regression.
const OLS_INDICES = ["GCI", "MCI", "AAPI"];
// The two reference models Epoch fixes to set the ECI scale.
const ECI_ANCHORS = [
  { score: 130, model: "Claude 3.5 Sonnet" },
  { score: 150, model: "GPT-5" },
];

function getIndexColor(idx) {
  const dark = getPlotTheme().bg.toLowerCase() !== "#ffffff";
  const m = INDEX_META[idx];
  if (!m) return "#6b7280";
  return dark ? m.darkColor : m.color;
}

function parseModelRow(r) {
  return {
    model: r.model,
    lab: normalizeLab(r.lab),
    date: new Date(r.date + "T00:00:00Z"),
    dateStr: r.date,
    eci: Number(r.eci),
    eci_lo: Number(r.eci_lo),
    eci_hi: Number(r.eci_hi),
  };
}

function parseScoreRow(r) {
  return {
    benchmark: r.benchmark,
    area: r.area,
    release_date: r.release_date,
    model: r.model,
    lab: normalizeLab(r.lab),
    date: new Date(r.date + "T00:00:00Z"),
    dateStr: r.date,
    eci: Number(r.eci),
    score: Number(r.score),
  };
}

function parseIndexRow(r) {
  return {
    index: r.index,
    model: r.model,
    lab: normalizeLab(r.lab),
    date: new Date(r.date + "T00:00:00Z"),
    dateStr: r.date,
    score: Number(r.score),
    ci_low: r.ci_low ? Number(r.ci_low) : NaN,
    ci_high: r.ci_high ? Number(r.ci_high) : NaN,
    is_internal: r.is_internal === "true",
    source: r.source,
    // Key used to pair a row with the same model on another index. Artificial Analysis names
    // models with their reasoning setting, so its rows pair only through the hand-made
    // eci_model crosswalk in the data, never by name.
    matchKey: r.index === "AAPI" ? (r.eci_model ? canonicalModelKey(r.eci_model) : null) : canonicalModelKey(r.model),
  };
}

function computeFrontier(rows, yKey = "eci") {
  const byDay = new Map();
  for (const r of rows) {
    const prev = byDay.get(r.dateStr);
    if (!prev || r[yKey] > prev[yKey]) byDay.set(r.dateStr, r);
  }
  const out = [];
  let best = -Infinity;
  for (const r of Array.from(byDay.values()).sort((a, b) => a.date - b.date)) {
    if (r[yKey] > best) {
      best = r[yKey];
      out.push(r);
    }
  }
  return out;
}

/**
 * Default Benchmarks tab: ECI Log-Odds Overlay
 * Shows individual benchmark frontier lines (colored by domain area) on a percentage-labeled log-odds Y-axis,
 * overlaid with the bold aggregate ECI frontier line (slope-matched, right Y-axis in ECI points).
 */
async function renderEciTab(container, params) {
  const [meta, models, scores] = await Promise.all([
    getMeta("eci-frontier"),
    loadCsv("eci-frontier", "models.csv", parseModelRow),
    loadCsv("eci-frontier", "scores.csv", parseScoreRow),
  ]);

  const allLabs = Array.from(new Set(models.map((m) => m.lab))).sort((a, b) => {
    const ia = PRIMARY_LABS.indexOf(a);
    const ib = PRIMARY_LABS.indexOf(b);
    if (ia !== -1 && ib !== -1) return ia - ib;
    if (ia !== -1) return -1;
    if (ib !== -1) return 1;
    return a.localeCompare(b);
  });

  const allAreas = Array.from(new Set(scores.map((s) => s.area))).sort();
  const benchmarkNames = Array.from(new Set(scores.map((s) => s.benchmark))).sort();

  const state = {
    lab: params.lab && allLabs.includes(normalizeLab(params.lab)) ? normalizeLab(params.lab) : "All",
    bench: benchmarkNames.includes(params.bench) ? params.bench : "",
    singleOnly: params.mode === "benchmark" && benchmarkNames.includes(params.bench),
    scale: params.scale === "pct" ? "pct" : "logodds",
    from: ["2023", "2024", "2025"].includes(params.from) ? params.from : "2023",
    showBand: params.ci !== "0",
    activeAreas: new Set(
      params.areas
        ? params.areas.split(",").filter((a) => allAreas.includes(a))
        : allAreas
    ),
  };
  if (state.activeAreas.size === 0) allAreas.forEach((a) => state.activeAreas.add(a));

  const syncUrl = () => {
    const areasParam = state.activeAreas.size === allAreas.length ? "" : Array.from(state.activeAreas).join(",");
    replaceParams({
      lab: state.lab === "All" ? "" : state.lab,
      bench: state.bench || "",
      mode: state.singleOnly ? "benchmark" : "",
      scale: state.scale !== "logodds" ? state.scale : "",
      from: state.from === "2023" ? "" : state.from,
      ci: state.showBand ? "" : "0",
      areas: areasParam,
    });
  };

  let redrawFn = () => {};

  const legendWrap = el("div", {});
  const rebuildLegend = () => {
    legendWrap.innerHTML = "";
    legendWrap.appendChild(
      el(
        "div",
        { class: "legend-row" },
        el(
          "span",
          { class: "legend-pill is-static", style: { fontWeight: 600 } },
          el("span", { class: "swatch", style: { background: "var(--ink)", width: "14px", height: "3px", borderRadius: "2px" } }),
          "Aggregate ECI (bold)"
        ),
        ...allAreas.map((area) => {
          const active = state.activeAreas.has(area);
          return el(
            "button",
            {
              type: "button",
              class: "legend-pill",
              "aria-pressed": String(active),
              onclick: () => {
                if (state.activeAreas.size === allAreas.length) {
                  // First click isolates that area for fast inspection
                  state.activeAreas = new Set([area]);
                } else if (state.activeAreas.has(area) && state.activeAreas.size === 1) {
                  state.activeAreas = new Set(allAreas);
                } else if (state.activeAreas.has(area)) {
                  state.activeAreas.delete(area);
                } else {
                  state.activeAreas.add(area);
                }
                rebuildLegend();
                syncUrl();
                redrawFn();
              },
            },
            el("span", { class: "swatch", style: { background: AREA_COLORS[area] || "#6b7280" } }),
            area
          );
        })
      )
    );
  };
  rebuildLegend();

  const scaleWrap = el("span", { style: { display: "inline-flex" } });
  scaleWrap.appendChild(
    segmentedControl(
      "Y-axis",
      [
        { value: "logodds", label: "Log-odds (%)" },
        { value: "pct", label: "Linear %" },
      ],
      state.scale,
      (v) => {
        state.scale = v;
        syncUrl();
        redrawFn();
      }
    )
  );

  const controls = [
    selectControl("Lab", ["All", ...allLabs], state.lab, (v) => {
      state.lab = v;
      syncUrl();
      redrawFn();
    }),
    selectControl(
      "Highlight benchmark",
      [{ value: "", label: "All benchmarks" }, ...benchmarkNames.map((b) => ({ value: b, label: b }))],
      state.bench,
      (v) => {
        state.bench = v;
        if (!v) {
          state.singleOnly = false;
        }
        syncUrl();
        redrawFn();
      }
    ),
    segmentedControl(
      "From",
      [
        { value: "2023", label: "2023+" },
        { value: "2024", label: "2024+" },
        { value: "2025", label: "2025+" },
      ],
      state.from,
      (v) => {
        state.from = v;
        syncUrl();
        redrawFn();
      }
    ),
    checkboxControl("90% ECI band", state.showBand, (v) => {
      state.showBand = v;
      syncUrl();
      redrawFn();
    }),
    checkboxControl("Isolate single benchmark", state.singleOnly, (v) => {
      state.singleOnly = v && Boolean(state.bench);
      syncUrl();
      redrawFn();
    }),
    scaleWrap,
  ];

  const zoom = renderZoomFrame({
    title: "ECI & Individual Benchmarks",
    subtitle:
      "Individual benchmark lines across frontier record-setting models plotted on a percentage-labeled log-odds axis (left), alongside the bold slope-matched aggregate ECI frontier (right, 0.117 logits/ECI pt). Switch Y-axis to “Linear %” for raw percentages; the ECI line then uses its own linear right-hand axis, no longer slope-matched to the scores. Click a domain pill to isolate an area; select a benchmark to highlight.",
    datasetId: "eci-frontier",
    primaryFile: "models.csv",
    provenance: { all: true, outputs: ["models.csv", "scores.csv"] },
    meta,
    controls,
    legendNode: legendWrap,
    footnote: "Log-odds view is slope-matched: 10 ECI pts = 1.17 logits",
    renderPlot: (width) => {
      const theme = getPlotTheme();
      const minDate = state.from === "2023" ? new Date("2023-03-01T00:00:00Z") : new Date(`${state.from}-01-01T00:00:00Z`);

      // Optional single-benchmark isolation mode (when clicking in from All Benchmarks)
      if (state.singleOnly && state.bench) {
        const bRows = scores
          .filter((s) => s.benchmark === state.bench && s.date >= minDate && (state.lab === "All" || s.lab === state.lab))
          .map((s) => ({ ...s, yVal: state.scale === "logodds" ? logit(s.score, 0.01) : s.score * 100 }));
        const bFront = computeFrontier(bRows, "yVal");
        const yMin = bRows.length ? Math.min(...bRows.map((d) => d.yVal)) : logit(0.01);
        const yMax = bRows.length ? Math.max(...bRows.map((d) => d.yVal)) : logit(0.99);
        const yAxis =
          state.scale === "logodds"
            ? { label: `${state.bench} — accuracy (log-odds)`, labelAnchor: "center", ticks: logitTicks(false, yMin, yMax), tickFormat: fmtLogitPct }
            : { label: `${state.bench} — accuracy (%)`, labelAnchor: "center", domain: [0, 100], tickFormat: (v) => `${v}%` };

        return Plot.plot({
          width,
          height: 440,
          marginLeft: 60,
          marginRight: 20,
          marginTop: 14,
          marginBottom: 52,
          style: plotStyle(),
          x: { type: "utc", label: "Model release date", labelAnchor: "center" },
          y: yAxis,
          marks: [
            Plot.gridY({ stroke: theme.grid, strokeOpacity: 0.7 }),
            Plot.gridX({ stroke: theme.grid, strokeOpacity: 0.4 }),
            state.scale === "logodds"
              ? Plot.ruleY([0], { stroke: theme.muted, strokeDasharray: "3,3", strokeOpacity: 0.5 })
              : Plot.ruleY([0], { stroke: theme.ink, strokeOpacity: 0.6, strokeWidth: 1.1 }),
            Plot.line(bFront, { x: "date", y: "yVal", stroke: theme.ink, strokeWidth: 2, curve: "step-after" }),
            Plot.dot(bRows, {
              x: "date",
              y: "yVal",
              fill: (d) => getLabColor(d.lab),
              stroke: theme.bg,
              strokeWidth: 0.8,
              r: 4,
              tip: true,
              title: (d) => `${d.model} (${d.lab})\n${d.benchmark} · ${d.dateStr}\nAccuracy: ${fmtPct(d.score, 1)} | ECI: ${d.eci.toFixed(1)}`,
            }),
          ].filter(Boolean),
        });
      }

      // Default ECI Log-Odds Overlay: individual benchmark lines + bold aggregate ECI
      const linear = state.scale === "pct";
      const poolModels = models.filter((m) => m.date >= minDate && (state.lab === "All" || m.lab === state.lab));
      const frontier = computeFrontier(poolModels, "eci");
      const globalFrontier = state.lab !== "All" ? computeFrontier(models.filter((m) => m.date >= minDate), "eci") : null;
      const frontierNames = new Set(frontier.map((m) => m.model));

      const benchPts = scores
        .filter((s) => frontierNames.has(s.model) && state.activeAreas.has(s.area))
        .map((s) => ({
          ...s,
          yLogit: linear ? s.score * 100 : logit(s.score, 0.01),
          isHL: state.bench && s.benchmark === state.bench,
        }))
        .sort((a, b) => a.date - b.date);

      const bgPts = state.bench ? benchPts.filter((d) => !d.isHL) : benchPts;
      const hlPts = state.bench ? benchPts.filter((d) => d.isHL) : [];

      const eciTicks = [100, 110, 120, 130, 140, 150, 160, 170, 175];
      const eciColor = state.lab === "All" ? theme.ink : getLabColor(state.lab);

      // Log-odds view: ECI is slope-matched to the benchmark logits. Linear view: benchmarks are raw
      // percentages on 0-100 and ECI gets its own linear right-hand axis spanning the plotted range.
      const shownEci = [...frontier, ...(globalFrontier || [])];
      // a few models have no interval (blank eci_lo / eci_hi parse as 0): fall back to the point value
      const eLo = Math.floor(Math.min(...shownEci.map((d) => (d.eci_lo > 0 ? d.eci_lo : d.eci)), 160) / 10) * 10;
      const eHi = Math.max(eLo + 20, Math.ceil(Math.max(...shownEci.map((d) => (d.eci_hi > 0 ? d.eci_hi : d.eci))) / 10) * 10);
      const eciY = linear ? (e) => ((e - eLo) / (eHi - eLo)) * 100 : eciToLogit;
      const yDomain = linear ? [0, 100] : [-4.8, 5.0];
      const leftTicks = linear ? [0, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100] : logitTicks(false, -4.7, 4.7);
      const rightTicks = linear ? eciTicks.filter((e) => e >= eLo && e <= eHi) : eciTicks;

      const marks = [
        Plot.gridY({ stroke: theme.grid, strokeOpacity: 0.65, ticks: leftTicks }),
        Plot.gridX({ stroke: theme.grid, strokeOpacity: 0.4 }),
        linear
          ? Plot.ruleY([0], { stroke: theme.ink, strokeOpacity: 0.6, strokeWidth: 1.1 })
          : Plot.ruleY([0], { stroke: theme.muted, strokeDasharray: "2,3", strokeOpacity: 0.45 }),
        Plot.axisY({
          anchor: "left",
          ticks: leftTicks,
          tickFormat: linear ? (v) => `${v}%` : fmtLogitPct,
          label: linear ? "Benchmark score (%)" : "Benchmark score (log-odds scale)",
          labelAnchor: "center",
        }),
        Plot.axisY({
          anchor: "right",
          ticks: rightTicks.map(eciY),
          tickFormat: (_, i) => String(rightTicks[i]),
          label: linear ? "Aggregate ECI (own linear axis)" : "Aggregate ECI",
          labelAnchor: "center",
        }),
      ];

      // Individual benchmark frontier lines
      marks.push(
        Plot.line(bgPts, {
          x: "date",
          y: "yLogit",
          z: "benchmark",
          stroke: (d) => AREA_COLORS[d.area] || "#6b7280",
          strokeWidth: state.bench ? 1.0 : 1.35,
          strokeOpacity: state.bench ? 0.16 : 0.48,
        }),
        Plot.dot(bgPts, {
          x: "date",
          y: "yLogit",
          fill: (d) => AREA_COLORS[d.area] || "#6b7280",
          r: state.bench ? 1.8 : 2.2,
          fillOpacity: state.bench ? 0.16 : 0.55,
          tip: !state.bench,
          title: (d) => `${d.benchmark} (${d.area})\n${d.model} (${d.lab}) · ${d.dateStr}\nScore: ${fmtPct(d.score, 1)} | ECI: ${d.eci.toFixed(1)}`,
        })
      );

      // Highlighted benchmark (if selected)
      if (hlPts.length) {
        marks.push(
          Plot.line(hlPts, {
            x: "date",
            y: "yLogit",
            stroke: AREA_COLORS[hlPts[0].area] || theme.accent,
            strokeWidth: 2.8,
          }),
          Plot.dot(hlPts, {
            x: "date",
            y: "yLogit",
            fill: AREA_COLORS[hlPts[0].area] || theme.accent,
            stroke: theme.bg,
            strokeWidth: 1,
            r: 4.5,
            tip: true,
            title: (d) => `${d.benchmark} (${d.area})\n${d.model} (${d.lab}) · ${d.dateStr}\nScore: ${fmtPct(d.score, 1)} | ECI: ${d.eci.toFixed(1)}`,
          })
        );
      }

      // Overall frontier reference when filtered to a single lab
      if (globalFrontier) {
        marks.push(
          Plot.line(globalFrontier, {
            x: "date",
            y: (d) => eciY(d.eci),
            stroke: theme.muted,
            strokeDasharray: "4,4",
            strokeWidth: 1.6,
          })
        );
      }

      // 90% ECI uncertainty ribbon
      if (state.showBand && frontier.length) {
        marks.push(
          Plot.areaY(frontier, {
            x: "date",
            y1: (d) => eciY(d.eci_lo),
            y2: (d) => eciY(d.eci_hi),
            fill: eciColor,
            fillOpacity: 0.11,
          })
        );
      }

      // Bold aggregate ECI frontier line & model dots
      marks.push(
        Plot.line(frontier, {
          x: "date",
          y: (d) => eciY(d.eci),
          stroke: eciColor,
          strokeWidth: 3.3,
        }),
        Plot.dot(frontier, {
          x: "date",
          y: (d) => eciY(d.eci),
          fill: (d) => getLabColor(d.lab),
          stroke: theme.bg,
          strokeWidth: 1.3,
          r: 5,
          tip: true,
          title: (d) =>
            `FRONTIER: ${d.model} (${d.lab})\nDate: ${d.dateStr}\nAggregate ECI: ${d.eci.toFixed(1)} (90% CI ${d.eci_lo.toFixed(1)}–${d.eci_hi.toFixed(1)})`,
        })
      );

      return Plot.plot({
        width,
        height: 460,
        marginLeft: 62,
        marginRight: 62,
        marginTop: 14,
        marginBottom: 52,
        style: plotStyle(),
        x: { type: "utc", label: "Model release date", labelAnchor: "center" },
        y: { domain: yDomain, axis: null },
        marks,
      });
    },
  });

  redrawFn = zoom.redraw;
  container.appendChild(zoom.element);
}

/**
 * Canonical model-name matcher across ECI, AECI, OCI, GCI, and MCI.
 * Normalizes Anthropic shorthand ("3.6 Sonnet" -> "3.5 sonnet new", "Opus 4.5" -> "opus 4.5"),
 * strips parenthetical date/revision qualifiers consistently, and preserves old/new splits.
 */
function canonicalModelKey(name) {
  let s = String(name || "").toLowerCase().trim();
  s = s.replace(/\(oct 2024\)|\(new\)/g, " new");
  s = s.replace(/\(old\)/g, " old");
  s = s.replace(/\(early\)/g, "");
  s = s.replace(/^claude\s+/, "");
  s = s.replace(/[^a-z0-9.]+/g, " ").trim();
  if (s === "3.6 sonnet") s = "3.5 sonnet new";
  if (s === "3.5 sonnet") s = "3.5 sonnet old";
  return s;
}

const INDEX_HOME_LAB = Object.freeze({
  ECI: null,
  AECI: "Anthropic",
  OCI: "OpenAI",
  GCI: "Google DeepMind",
  MCI: null,
  AAPI: null,
});

function dateToYear(d) {
  return d.getUTCFullYear() + (d - Date.UTC(d.getUTCFullYear(), 0, 1)) / (365.25 * 86400e3);
}

function olsLinear(pts) {
  if (!pts || pts.length < 2) return null;
  const n = pts.length;
  const mx = pts.reduce((s, p) => s + p[0], 0) / n;
  const my = pts.reduce((s, p) => s + p[1], 0) / n;
  let num = 0;
  let den = 0;
  for (const [x, y] of pts) {
    num += (x - mx) * (y - my);
    den += (x - mx) ** 2;
  }
  if (den < 1e-12) return null;
  const b = num / den;
  const a = my - b * mx;
  // Standard error of slope
  let sse = 0;
  for (const [x, y] of pts) {
    const r = y - (a + b * x);
    sse += r * r;
  }
  const seB = n > 2 ? Math.sqrt(sse / (n - 2) / den) : NaN;
  const sst = pts.reduce((s, p) => s + (p[1] - my) ** 2, 0);
  const r2 = sst > 1e-12 ? 1 - sse / sst : NaN;
  return { a, b, seB, r2, n };
}

/** Fit quadratic y = c0 + c1*(t - t0) + c2*(t - t0)^2; returns acceleration 2*c2 (pts/yr^2). */
function olsQuadraticAccel(pts) {
  if (!pts || pts.length < 5) return null;
  const n = pts.length;
  const t0 = pts.reduce((s, p) => s + p[0], 0) / n;
  const xs = pts.map((p) => p[0] - t0);
  const ys = pts.map((p) => p[1]);
  // Normal equations for 3x3 system [1, x, x^2]
  let s0 = n, s1 = 0, s2 = 0, s3 = 0, s4 = 0;
  let sy0 = 0, sy1 = 0, sy2 = 0;
  for (let i = 0; i < n; i++) {
    const x = xs[i], x2 = x * x;
    s1 += x; s2 += x2; s3 += x2 * x; s4 += x2 * x2;
    sy0 += ys[i]; sy1 += x * ys[i]; sy2 += x2 * ys[i];
  }
  const M = [
    [s0, s1, s2, sy0],
    [s1, s2, s3, sy1],
    [s2, s3, s4, sy2],
  ];
  for (let col = 0; col < 3; col++) {
    let piv = col;
    for (let r = col + 1; r < 3; r++) {
      if (Math.abs(M[r][col]) > Math.abs(M[piv][col])) piv = r;
    }
    if (Math.abs(M[piv][col]) < 1e-12) return null;
    [M[col], M[piv]] = [M[piv], M[col]];
    const div = M[col][col];
    for (let j = col; j < 4; j++) M[col][j] /= div;
    for (let r = 0; r < 3; r++) {
      if (r === col) continue;
      const f = M[r][col];
      for (let j = col; j < 4; j++) M[r][j] -= f * M[col][j];
    }
  }
  const c2 = M[2][3];
  return 2 * c2; // d^2 y / dt^2 in pts/yr^2
}

function fitLinearToEci(rows, targetIndex) {
  const eciMap = new Map();
  for (const r of rows) {
    if (r.index === "ECI") eciMap.set(canonicalModelKey(r.model), r.score);
  }
  const pairs = [];
  for (const r of rows) {
    if (r.index !== targetIndex) continue;
    const key = r.matchKey;
    if (key && eciMap.has(key)) pairs.push([r.score, eciMap.get(key)]);
  }
  const fit = olsLinear(pairs);
  if (!fit) return { a: 0, b: 1, n: pairs.length, r2: NaN };
  return fit;
}

/**
 * Composite Indices Comparison Tab: ECI, AECI, GCI, OCI (OECI), MCI
 * Visually answers:
 *  (1) Is acceleration different across indices?
 *  (2) Do labs' own indices favor their own models?
 *  (3) Do labs' indices estimate higher acceleration for their own models?
 */
async function renderIndicesTab(container, params) {
  const [meta, allRows] = await Promise.all([
    getMeta("capability-indices"),
    loadCsv("capability-indices", "data.csv", parseIndexRow),
  ]);

  // Fit OLS alignments for non-ECI-anchored indices (GCI v2 and MCI), and also compute OLS fits for AECI/OCI for residual sensitivity
  const olsFits = {
    ECI: { a: 0, b: 1, n: 257, r2: 1 },
    AECI: fitLinearToEci(allRows, "AECI"),
    OCI: fitLinearToEci(allRows, "OCI"),
    GCI: fitLinearToEci(allRows, "GCI"),
    MCI: fitLinearToEci(allRows, "MCI"),
    AAPI: fitLinearToEci(allRows, "AAPI"),
  };

  const alignScore = (r, forceOls = false) => {
    if (OLS_INDICES.includes(r.index) || forceOls) {
      const f = olsFits[r.index] || { a: 0, b: 1 };
      return f.a + f.b * r.score;
    }
    return r.score; // ECI, AECI, OCI are published in ECI-style points (a shared anchor is assumed, not documented)
  };

  // Pre-index canonical rows by (index, key) for fast pairwise joins
  const byIndexKey = new Map();
  for (const idx of MAIN_INDICES) {
    const m = new Map();
    for (const r of allRows) {
      if (r.index !== idx) continue;
      const k = r.matchKey;
      if (!k) continue;
      // Prefer non-internal if duplicate key exists
      if (!m.has(k) || (!r.is_internal && m.get(k).is_internal)) {
        m.set(k, r);
      }
    }
    byIndexKey.set(idx, m);
  }

  const state = {
    scale: ["aligned", "all-ols", "eci-native"].includes(params.scale) ? params.scale : "aligned",
    lab: ["All", "Anthropic", "OpenAI", "Google DeepMind"].includes(params.lab) ? params.lab : "All",
    includeInternal: params.internal !== "0",
    frontierOnly: params.frontier !== "0",
    showPiecewise: params.fit === "1",
    splitYear: ["2025.0", "2025.5", "2026.0"].includes(params.split) ? Number(params.split) : 2026.0,
    scatterMode: params.smode === "pair" ? "pair" : "all-vs-eci",
    scatterX: MAIN_INDICES.includes(params.sx) ? params.sx : "ECI",
    scatterY: MAIN_INDICES.includes(params.sy) ? params.sy : "OCI",
    biasScale: params.bscale === "ols" ? "ols" : "anchored",
    active: new Set(
      params.indices
        ? params.indices.split(",").filter((k) => MAIN_INDICES.includes(k))
        : MAIN_INDICES
    ),
  };
  if (state.active.size === 0) MAIN_INDICES.forEach((k) => state.active.add(k));

  const isOlsMapped = (idx) => {
    if (state.scale === "all-ols") return idx !== "ECI";
    if (state.scale === "aligned") return OLS_INDICES.includes(idx);
    return false;
  };
  const fmtOlsEq = (idx) => {
    const f = olsFits[idx];
    if (!f || !Number.isFinite(f.a) || !Number.isFinite(f.b)) return `${idx}→ECI`;
    const sign = f.b >= 0 ? "+" : "−";
    const bStr = Math.abs(f.b) < 0.1 ? Math.abs(f.b).toFixed(3) : Math.abs(f.b).toFixed(2);
    const r2Str = Number.isFinite(f.r2) ? `, R²=${f.r2.toFixed(2)}` : "";
    return `${idx}: ${f.a.toFixed(1)}${sign}${bStr}·x (n=${f.n}${r2Str})`;
  };

  let redrawMain = () => {};
  let redrawScatter = () => {};
  let redrawDiag = () => {};

  const syncUrl = () => {
    replaceParams({
      scale: state.scale === "aligned" ? "" : state.scale,
      lab: state.lab === "All" ? "" : state.lab,
      internal: state.includeInternal ? "" : "0",
      frontier: state.frontierOnly ? "" : "0",
      fit: state.showPiecewise ? "1" : "",
      split: state.splitYear === 2026.0 ? "" : state.splitYear.toFixed(1),
      smode: state.scatterMode === "all-vs-eci" ? "" : state.scatterMode,
      sx: state.scatterMode === "pair" && state.scatterX !== "ECI" ? state.scatterX : "",
      sy: state.scatterMode === "pair" && state.scatterY !== "OCI" ? state.scatterY : "",
      bscale: state.biasScale === "anchored" ? "" : state.biasScale,
      indices: state.active.size === MAIN_INDICES.length ? "" : Array.from(state.active).join(","),
    });
  };

  /* ------------------------------------------------------------------------
     SECTION 1: TIMELINE OVERLAY (ECI · AECI · OCI · GCI · MCI)
     ------------------------------------------------------------------------ */
  const legendWrap = el("div", {});
  const makeIndexPill = (idx, dashed) => {
    const on = state.active.has(idx);
    const col = getIndexColor(idx);
    const swatch = dashed
      ? el("span", {
          style: {
            display: "inline-block",
            width: "14px",
            height: "0px",
            borderTop: `2.2px dashed ${col}`,
            verticalAlign: "middle",
          },
        })
      : el("span", { class: "swatch", style: { background: col } });
    return el(
      "button",
      {
        type: "button",
        class: "legend-pill",
        "aria-pressed": String(on),
        onclick: () => {
          if (state.active.has(idx) && state.active.size > 1) state.active.delete(idx);
          else state.active.add(idx);
          rebuildLegend();
          syncUrl();
          redrawMain();
        },
      },
      swatch,
      INDEX_META[idx].label
    );
  };
  const groupTag = (txt) =>
    el("span", { style: { fontSize: "11px", color: "var(--muted)", fontWeight: 600, marginRight: "2px", whiteSpace: "nowrap" } }, txt);

  const rebuildLegend = () => {
    legendWrap.innerHTML = "";
    const visibleList = state.scale === "eci-native" ? ["ECI", "AECI", "OCI"] : MAIN_INDICES;
    const nativeList = visibleList.filter((idx) => !isOlsMapped(idx));
    const olsList = visibleList.filter((idx) => isOlsMapped(idx));
    const items = [];
    if (nativeList.length) {
      items.push(groupTag(state.scale === "all-ols" ? "Reference (solid):" : "Native ECI scale (solid):"));
      nativeList.forEach((idx) => items.push(makeIndexPill(idx, false)));
    }
    if (olsList.length) {
      items.push(el("span", { style: { color: "var(--line)", margin: "0 4px" } }, "|"));
      items.push(groupTag("OLS-mapped to ECI (dashed):"));
      olsList.forEach((idx) => items.push(makeIndexPill(idx, true)));
    }
    legendWrap.appendChild(el("div", { class: "legend-row", style: { alignItems: "center" } }, items));
  };
  rebuildLegend();

  const zoom = renderZoomFrame({
    title: "Composite Capability Indices: ECI · AECI · OCI · GCI · MCI · AAPI",
    subtitle: `How the Y-axis is aligned: ECI (Epoch), AECI (Anthropic's internal version of ECI) and OCI (OpenAI's internal version, which OpenAI calls OECI) are published in ECI-style points and plotted untransformed (solid lines). Epoch pins its scale at Claude 3.5 Sonnet = 130 and GPT-5 = 150 (dotted lines); neither lab says how its own index is pinned, so a shared scale is an assumption (see the anchor table below). GCI v2 (Google, native ~78–135), MCI (METR, native ~−84–859) and AAPI (the Artificial Analysis Progress Index, native ~95–368, shown only for each lab's successive leading models) use different native units and are linearly mapped onto ECI by this site, via an ordinary least squares (OLS) fit on overlapping models (dashed lines): ${fmtOlsEq("GCI")}; ${fmtOlsEq("MCI")}; ${fmtOlsEq("AAPI")}. Use "All OLS→ECI" to also OLS-realign AECI/OCI, or "Native ECI only" to hide rescaled indices. Scroll below for pairwise scatters and Q1–Q3 diagnostics.`,
    datasetId: "capability-indices",
    provenance: { choices: indexInputs },
    primaryFile: "data.csv",
    meta,
    legendNode: legendWrap,
    footnote: `Solid = native ECI scale (untransformed) · Dotted lines = Epoch's anchors (130, 150) · Dashed = OLS-mapped to ECI (${fmtOlsEq("GCI")}; ${fmtOlsEq("MCI")}; ${fmtOlsEq("AAPI")}) · AAPI data: Artificial Analysis (artificialanalysis.ai) · Unfilled circles = unreleased internal models`,
    controls: [
      segmentedControl(
        "Scale",
        [
          { value: "aligned", label: "Native ECI + OLS (all 6)" },
          { value: "all-ols", label: "All OLS→ECI (6)" },
          { value: "eci-native", label: "Native ECI only (3)" },
        ],
        state.scale,
        (v) => {
          state.scale = v;
          rebuildLegend();
          syncUrl();
          redrawMain();
        }
      ),
      selectControl("Lab filter", ["All", "Anthropic", "OpenAI", "Google DeepMind"], state.lab, (v) => {
        state.lab = v;
        syncUrl();
        redrawMain();
      }),
      checkboxControl("Frontier lines", state.frontierOnly, (v) => {
        state.frontierOnly = v;
        syncUrl();
        redrawMain();
      }),
      checkboxControl("Internal models", state.includeInternal, (v) => {
        state.includeInternal = v;
        syncUrl();
        redrawMain();
        redrawDiag();
      }),
      checkboxControl("Piecewise fits", state.showPiecewise, (v) => {
        state.showPiecewise = v;
        syncUrl();
        redrawMain();
      }),
    ],
    renderPlot: (width) => {
      const theme = getPlotTheme();
      const minDate = new Date("2023-03-01T00:00:00Z");
      const allowed = state.scale === "eci-native" ? new Set(["ECI", "AECI", "OCI"]) : new Set(MAIN_INDICES);

      const base = allRows
        .filter(
          (r) =>
            allowed.has(r.index) &&
            state.active.has(r.index) &&
            r.date >= minDate &&
            (state.lab === "All" || r.lab === state.lab) &&
            (state.includeInternal || !r.is_internal)
        )
        .map((r) => ({
          ...r,
          olsMapped: isOlsMapped(r.index),
          yPlot: state.scale === "all-ols" ? alignScore(r, r.index !== "ECI") : state.scale === "aligned" ? alignScore(r, false) : r.score,
        }));

      const marks = [
        Plot.gridY({ stroke: theme.grid, strokeOpacity: 0.7 }),
        Plot.gridX({ stroke: theme.grid, strokeOpacity: 0.45 }),
      ];

      // Epoch's two scale anchors, drawn under the series.
      marks.push(
        Plot.ruleY(ECI_ANCHORS, { y: "score", stroke: theme.muted, strokeDasharray: "1,4", strokeOpacity: 0.9 }),
        Plot.text(ECI_ANCHORS, {
          y: "score",
          frameAnchor: "left",
          dx: 6,
          dy: -7,
          textAnchor: "start",
          text: (d) => `Epoch anchor: ${d.model} = ${d.score}`,
          fontSize: 10,
          fill: theme.muted,
          stroke: theme.panel,
          strokeWidth: 3,
          paintOrder: "stroke",
        })
      );

      if (state.showPiecewise) {
        const splitDate = new Date(Date.UTC(Math.floor(state.splitYear), Math.round((state.splitYear % 1) * 12), 1));
        marks.push(
          Plot.ruleX([splitDate], { stroke: theme.muted, strokeDasharray: "4,4", strokeOpacity: 0.65 })
        );
      }

      const endLabels = [];
      // Every hoverable point goes in one list, so a single pointer picks the
      // nearest point across all indices and only one tooltip shows at a time.
      const hoverPts = [];
      const hoverTitle = (d) =>
        d.is_internal
          ? `${INDEX_META[d.index].label} (INTERNAL) — ${d.model}\nDate: ${d.dateStr}\n${
              d.olsMapped
                ? `Native ${d.index}: ${d.score.toFixed(1)} → ECI-aligned: ${d.yPlot.toFixed(1)} (OLS)`
                : `Native ECI score: ${d.score.toFixed(1)} (untransformed)`
            }\nSource: ${d.source}`
          : `${INDEX_META[d.index].label} — ${d.model} (${d.lab})\nDate: ${d.dateStr}\n${
              d.olsMapped
                ? `Native ${d.index}: ${d.score.toFixed(2)} → ECI-aligned: ${d.yPlot.toFixed(1)} (OLS: ${fmtOlsEq(d.index)})`
                : `Native ECI score: ${d.score.toFixed(2)} (untransformed)`
            }\nSource: ${d.source}`;
      let maxDateMs = minDate.getTime();
      for (const r of base) {
        if (r.date.getTime() > maxDateMs) maxDateMs = r.date.getTime();
      }
      const labelDate = new Date(maxDateMs + 28 * 86400e3);

      for (const idx of MAIN_INDICES) {
        if (!allowed.has(idx) || !state.active.has(idx)) continue;
        const subset = base.filter((r) => r.index === idx);
        if (!subset.length) continue;
        const color = getIndexColor(idx);
        const mapped = isOlsMapped(idx);
        const pub = subset.filter((r) => !r.is_internal);
        const intl = subset.filter((r) => r.is_internal);
        const fr = computeFrontier(state.includeInternal ? subset : pub, "yPlot");
        const pts = state.frontierOnly ? fr.filter((r) => !r.is_internal) : pub;

        marks.push(
          Plot.line(fr, {
            x: "date",
            y: "yPlot",
            stroke: color,
            strokeWidth: idx === "ECI" ? 2.8 : 2.1,
            strokeDasharray: mapped ? "6,3" : null,
            strokeOpacity: state.showPiecewise ? 0.35 : 0.9,
          }),
          Plot.dot(pts, {
            x: "date",
            y: "yPlot",
            fill: color,
            stroke: theme.bg,
            strokeWidth: 0.9,
            r: idx === "ECI" ? 4.0 : 3.6,
          })
        );
        for (const d of pts) hoverPts.push({ ...d, hoverColor: color });

        let postSlopeVal = null;
        if (state.showPiecewise) {
          const pre = fr.filter((d) => dateToYear(d.date) >= 2023.8 && dateToYear(d.date) < state.splitYear);
          const post = fr.filter((d) => dateToYear(d.date) >= state.splitYear);
          for (const seg of [pre, post]) {
            if (seg.length < 3) continue;
            const fit = olsLinear(seg.map((d) => [dateToYear(d.date), d.yPlot]));
            if (!fit) continue;
            if (seg === post) postSlopeVal = fit.b;
            const tMin = dateToYear(seg[0].date);
            const tMax = dateToYear(seg[seg.length - 1].date);
            marks.push(
              Plot.line(
                [
                  { date: seg[0].date, y: fit.a + fit.b * tMin },
                  { date: seg[seg.length - 1].date, y: fit.a + fit.b * tMax },
                ],
                { x: "date", y: "y", stroke: color, strokeWidth: 2.5, strokeDasharray: seg === pre ? "5,3" : null }
              )
            );
          }
        }

        if (fr.length) {
          const last = fr[fr.length - 1];
          const baseLbl = mapped ? `${INDEX_META[idx].label} (OLS)` : INDEX_META[idx].label;
          const text =
            state.showPiecewise && postSlopeVal !== null
              ? `${baseLbl} (${postSlopeVal.toFixed(1)}/yr)`
              : baseLbl;
          endLabels.push({
            idx,
            color,
            x: last.date,
            y: last.yPlot,
            yLbl: last.yPlot,
            text,
          });
        }

        if (intl.length) {
          marks.push(
            Plot.dot(intl, {
              x: "date",
              y: "yPlot",
              fill: theme.bg,
              stroke: color,
              strokeWidth: 2,
              r: 4.5,
            })
          );
          for (const d of intl) hoverPts.push({ ...d, hoverColor: color });
        }
      }

      // Symmetric vertical relaxation for right-edge end-of-line labels so leaders stay flat and never collide
      if (endLabels.length) {
        const yVals = base.map((r) => r.yPlot);
        const yMinVal = Math.min(...yVals);
        const yMaxVal = Math.max(...yVals);
        const ySpan = Math.max(40, yMaxVal - yMinVal);
        const minGap = ySpan * 0.048;
        endLabels.sort((a, b) => a.y - b.y);
        for (let iter = 0; iter < 16; iter++) {
          let moved = false;
          for (let i = 1; i < endLabels.length; i++) {
            const diff = endLabels[i].yLbl - endLabels[i - 1].yLbl;
            if (diff < minGap) {
              const push = (minGap - diff) / 2;
              endLabels[i - 1].yLbl -= push;
              endLabels[i].yLbl += push;
              moved = true;
            }
          }
          if (!moved) break;
        }
        // Keep labels inside a comfortable y band so top/bottom labels stay near the data
        const topCap = yMaxVal + ySpan * 0.06;
        if (endLabels[endLabels.length - 1].yLbl > topCap) {
          const shift = endLabels[endLabels.length - 1].yLbl - topCap;
          for (const l of endLabels) l.yLbl -= shift;
        }
        marks.push(
          Plot.link(endLabels, {
            x1: "x",
            y1: "y",
            x2: () => labelDate,
            y2: "yLbl",
            stroke: "color",
            strokeOpacity: 0.45,
            strokeWidth: 1.1,
            strokeDasharray: "2,2",
          }),
          Plot.text(endLabels, {
            x: () => labelDate,
            y: "yLbl",
            text: "text",
            dx: 5,
            textAnchor: "start",
            fontSize: 11,
            fontWeight: 600,
            fill: "color",
            stroke: theme.panel,
            strokeWidth: 3,
            paintOrder: "stroke",
          })
        );
      }

      if (hoverPts.length) {
        const marginRight = state.showPiecewise ? 216 : 178;
        marks.push(
          Plot.dot(
            hoverPts,
            Plot.pointer({
              x: "date",
              y: "yPlot",
              maxRadius: 24,
              r: 6.5,
              fill: "none",
              stroke: "hoverColor",
              strokeWidth: 2,
            })
          ),
          Plot.tip(
            hoverPts,
            Plot.pointer({
              x: "date",
              y: "yPlot",
              maxRadius: 24,
              title: hoverTitle,
              lineWidth: 26,
              // Tell the tip the frame ends where the end-of-line labels start,
              // so it opens to the left of late points instead of covering them.
              render: (index, scales, values, dimensions, context, next) =>
                next(index, scales, values, { ...dimensions, width: dimensions.width - marginRight }, context),
            })
          )
        );
      }

      const yAxisLabel =
        state.scale === "eci-native"
          ? "Native ECI points (untransformed)"
          : state.scale === "all-ols"
          ? "ECI points (all non-ECI indices OLS-mapped to ECI)"
          : "ECI points (solid: native ECI · dashed: OLS-mapped)";

      return Plot.plot({
        width,
        height: 410,
        marginLeft: 60,
        marginRight: state.showPiecewise ? 216 : 178,
        marginTop: 18,
        marginBottom: 52,
        style: plotStyle(),
        x: { type: "utc", domain: [minDate, new Date(maxDateMs + 42 * 86400e3)], label: "Model release / evaluation date", labelAnchor: "center" },
        y: {
          label: yAxisLabel,
          labelAnchor: "center",
        },
        marks,
      });
    },
  });

  redrawMain = zoom.redraw;
  container.appendChild(zoom.element);

  /* Anchor table: what pins each index's scale, and what is documented versus assumed. */
  const scoreOf = (idx, key) => {
    const r = byIndexKey.get(idx)?.get(key);
    return r ? r.score.toFixed(1) : "not published";
  };
  const srcLink = (name) => {
    const src = (meta?.sources || []).find((x) => x.name.startsWith(name));
    return src ? el("a", { href: src.url, target: "_blank", rel: "noopener" }, src.name) : name;
  };
  const pink = (txt) => el("span", { class: "fe-fail" }, txt);
  const anchorRows = [
    {
      idx: "ECI",
      src: srcLink("Epoch AI"),
      pinned: "Claude 3.5 Sonnet (June 2024) = 130 and GPT-5 = 150. Both are exact in Epoch's data.",
      same: `${scoreOf("ECI", "3.5 sonnet old")} / ${scoreOf("ECI", "gpt 5")}`,
      chart: "As published (solid).",
    },
    {
      idx: "AECI",
      src: srcLink("Anthropic"),
      pinned: ["Anthropic calls it its internal version of ECI. ", pink("Anchors not stated."), " Claude 3.5 Sonnet sits at exactly 130, but GPT-5 is not at 150, so only the lower anchor visibly matches Epoch's."],
      same: `${scoreOf("AECI", "3.5 sonnet old")} / ${scoreOf("AECI", "gpt 5")}`,
      chart: "As published (solid). Claude models carry Anthropic's internal dates and settings.",
    },
    {
      idx: "OCI",
      src: srcLink("OpenAI"),
      pinned: ["OpenAI calls its method very similar to Epoch's, with internal benchmarks added. ", pink("Anchors not stated."), " The series starts in August 2025, so the lower anchor cannot be checked."],
      same: `${scoreOf("OCI", "3.5 sonnet old")} / ${scoreOf("OCI", "gpt 5")}`,
      chart: "As published (solid).",
    },
    {
      idx: "GCI",
      src: srcLink("Google DeepMind"),
      pinned: ["Own scale, with no relation to 130 or 150. Google said of GCI v1 that its scores are not comparable to ECI scores, and v2 changed the score scaling without saying how. ", pink("Anchors not stated.")],
      same: "own units",
      chart: `Rescaled by this site: ${fmtOlsEq("GCI")}. Not Google's own scaling.`,
    },
    {
      idx: "MCI",
      src: srcLink("METR"),
      pinned: "Own scale: GPT-4o = 0 and Claude Opus 4.6 = 633, flagged as scale anchors in METR's published data.",
      same: "own units",
      chart: `Rescaled by this site: ${fmtOlsEq("MCI")}. Not METR's own scaling.`,
    },
    {
      idx: "AAPI",
      src: srcLink("Artificial Analysis"),
      pinned: "Own scale: o3-mini (high) = 220 and GPT-5.5 (xhigh) = 320, stated in Artificial Analysis's methodology. An item response theory fit over Artificial Analysis's own evaluations only, with each release scored at its best reasoning setting.",
      same: `${scoreOf("AAPI", "3.5 sonnet old")} / ${scoreOf("AAPI", "gpt 5")} (own units)`,
      chart: `Rescaled by this site: ${fmtOlsEq("AAPI")}. Not Artificial Analysis's own scaling. Models are paired with Epoch's by a hand-made name list. Only each lab's successive leading models are shown, as on Artificial Analysis's chart.`,
    },
  ];
  container.appendChild(
    el(
      "section",
      { class: "figure-frame", style: { marginBottom: "14px" } },
      el(
        "div",
        { class: "figure-head" },
        el("h2", {}, "How each index's scale is anchored"),
        el(
          "span",
          { class: "figure-subtitle" },
          "These indices come from item response theory (IRT) fits, which fix a model ranking but not a unit. Each publisher pins its scale by giving two reference models fixed scores. Indices pinned on the same two models agree at those points by construction and are free to differ everywhere else, most of all above the upper anchor, where every 2026 frontier model sits."
        )
      ),
      el(
        "div",
        { class: "pers-table-wrap", style: { margin: "0 10px 10px" } },
        el(
          "table",
          { class: "pers-table" },
          el(
            "thead",
            {},
            el(
              "tr",
              {},
              el("th", {}, "Index"),
              el("th", {}, "Source"),
              el("th", {}, "What pins the scale"),
              el("th", { class: "num" }, "Claude 3.5 Sonnet / GPT-5 score"),
              el("th", {}, "On this chart")
            )
          ),
          el(
            "tbody",
            {},
            anchorRows.map((r) =>
              el(
                "tr",
                {},
                el("td", { style: { color: getIndexColor(r.idx), fontWeight: 600, whiteSpace: "nowrap" } }, INDEX_META[r.idx].label),
                el("td", {}, r.src),
                el("td", { style: { whiteSpace: "normal" } }, r.pinned),
                el("td", { class: "num", style: { whiteSpace: "nowrap" } }, r.same),
                el("td", { style: { whiteSpace: "normal" } }, r.chart)
              )
            )
          )
        )
      )
    )
  );

  /* ------------------------------------------------------------------------
     SECTION 2: PAIRWISE SCATTER PLOT OF INDICES (ECI / AECI / OCI / MCI / GCI)
     ------------------------------------------------------------------------ */
  const scatterLegend = el(
    "div",
    { class: "pers-legend" },
    ...["Anthropic", "OpenAI", "Google DeepMind", "xAI", "Alibaba"].map((lab) =>
      el(
        "span",
        { class: "pers-legend-item" },
        el("span", { class: "pers-swatch", style: { background: getLabColor(lab) } }),
        lab
      )
    ),
    el(
      "span",
      { class: "pers-legend-item", style: { borderLeft: "1px solid var(--line)", paddingLeft: "12px", marginLeft: "4px" } },
      "Dashed line = y = x identity (points above = Y-index rates model higher than X-index)"
    )
  );

  const pairSelectWrap = el("span", { style: { display: state.scatterMode === "pair" ? "inline-flex" : "none", gap: "8px", alignItems: "center" } });
  pairSelectWrap.append(
    selectControl("X index", MAIN_INDICES, state.scatterX, (v) => {
      state.scatterX = v;
      syncUrl();
      redrawScatter();
    }),
    selectControl("Y index", MAIN_INDICES, state.scatterY, (v) => {
      state.scatterY = v;
      syncUrl();
      redrawScatter();
    })
  );

  const buildMatchedPairs = (idxX, idxY, useOls) => {
    const mapX = byIndexKey.get(idxX);
    const mapY = byIndexKey.get(idxY);
    const pairs = [];
    for (const [key, rx] of mapX.entries()) {
      if (!mapY.has(key)) continue;
      const ry = mapY.get(key);
      const xVal = alignScore(rx, useOls);
      const yVal = alignScore(ry, useOls);
      pairs.push({
        key,
        model: ry.model,
        lab: rx.lab,
        date: rx.date,
        dateStr: rx.dateStr,
        xIdx: idxX,
        yIdx: idxY,
        xNative: rx.score,
        yNative: ry.score,
        xVal,
        yVal,
        diff: yVal - xVal,
        isOwnLab: INDEX_HOME_LAB[idxY] === rx.lab,
      });
    }
    return pairs;
  };

  const scatterZoom = renderZoomFrame({
    title: "Pairwise Index Scatter: Same Models Scored Across Indices (Color = Model Lab)",
    subtitle:
      "Each dot is the exact same model evaluated on two indices (ECI-aligned scale). Points above the dashed 45° line mean the Y-index rates that model higher than the X-index. Compare each lab's own color relative to competitors on AECI (Anthropic), OCI (OpenAI), MCI (METR neutral), and GCI (Google DeepMind).",
    datasetId: "capability-indices",
    provenance: { choices: indexInputs },
    primaryFile: "data.csv",
    meta,
    legendNode: scatterLegend,
    controls: [
      segmentedControl(
        "View",
        [
          { value: "all-vs-eci", label: "All 4 vs ECI" },
          { value: "pair", label: "Custom X vs Y pair" },
        ],
        state.scatterMode,
        (v) => {
          state.scatterMode = v;
          pairSelectWrap.style.display = v === "pair" ? "inline-flex" : "none";
          syncUrl();
          redrawScatter();
        }
      ),
      pairSelectWrap,
      segmentedControl(
        "Alignment",
        [
          { value: "anchored", label: "Native ECI-anchor (GCI/MCI OLS)" },
          { value: "ols", label: "OLS-aligned (all)" },
        ],
        state.biasScale,
        (v) => {
          state.biasScale = v;
          syncUrl();
          redrawScatter();
          redrawDiag();
        }
      ),
    ],
    renderPlot: (width) => {
      const theme = getPlotTheme();
      const useOls = state.biasScale === "ols";

      if (state.scatterMode === "all-vs-eci") {
        const targets = ["AECI", "OCI", "MCI", "GCI"];
        const panelLabels = {
          AECI: "AECI (Anthropic) vs ECI",
          OCI: "OCI (OpenAI) vs ECI",
          MCI: "MCI (METR, neutral) vs ECI",
          GCI: "GCI v2 (Google) vs ECI",
        };
        const allPts = [];
        const labLines = [];
        for (const t of targets) {
          const pts = buildMatchedPairs("ECI", t, useOls).map((p) => ({
            ...p,
            panel: panelLabels[t],
          }));
          allPts.push(...pts);
          // Per-lab OLS lines where n >= 4
          for (const lab of ["Anthropic", "OpenAI", "Google DeepMind"]) {
            const sub = pts.filter((p) => p.lab === lab).sort((a, b) => a.xVal - b.xVal);
            if (sub.length < 4) continue;
            const fit = olsLinear(sub.map((p) => [p.xVal, p.yVal]));
            if (!fit) continue;
            const x0 = sub[0].xVal;
            const x1 = sub[sub.length - 1].xVal;
            labLines.push(
              { panel: panelLabels[t], lab, xVal: x0, yVal: fit.a + fit.b * x0 },
              { panel: panelLabels[t], lab, xVal: x1, yVal: fit.a + fit.b * x1 }
            );
          }
        }
        const vals = allPts.flatMap((p) => [p.xVal, p.yVal]);
        const lo = Math.floor((Math.min(...vals) - 3) / 5) * 5;
        const hi = Math.ceil((Math.max(...vals) + 3) / 5) * 5;
        const diag = targets.flatMap((t) => [
          { panel: panelLabels[t], x: lo, y: lo },
          { panel: panelLabels[t], x: hi, y: hi },
        ]);

        return Plot.plot({
          width,
          height: 320,
          marginLeft: 56,
          marginRight: 16,
          marginTop: 32,
          marginBottom: 40,
          style: plotStyle(),
          fx: { domain: targets.map((t) => panelLabels[t]), label: null, padding: 0.08 },
          x: { domain: [lo, hi], label: "Epoch ECI score", labelAnchor: "center", grid: true, ticks: 5 },
          y: { domain: [lo, hi], label: "Comparison index (ECI-aligned)", labelAnchor: "center", grid: true, ticks: 5 },
          marks: [
            Plot.frame({ stroke: theme.lineSoft }),
            Plot.line(diag, { fx: "panel", x: "x", y: "y", stroke: theme.muted, strokeDasharray: "4,3", strokeOpacity: 0.65 }),
            Plot.line(labLines, {
              fx: "panel",
              x: "xVal",
              y: "yVal",
              z: (d) => `${d.panel}|${d.lab}`,
              stroke: (d) => getLabColor(d.lab),
              strokeWidth: 1.6,
              strokeOpacity: 0.75,
            }),
            Plot.dot(
              allPts.filter((d) => !d.isOwnLab),
              {
                fx: "panel",
                x: "xVal",
                y: "yVal",
                fill: (d) => getLabColor(d.lab),
                stroke: theme.panel,
                strokeWidth: 0.9,
                r: 3.8,
                tip: true,
                title: (d) =>
                  `${d.model} (${d.lab})\nDate: ${d.dateStr}\nECI: ${d.xVal.toFixed(1)} | ${d.yIdx}: ${d.yVal.toFixed(1)} (native ${d.yNative.toFixed(1)})\nDiff (${d.yIdx} − ECI): ${d.diff >= 0 ? "+" : ""}${d.diff.toFixed(2)} pts`,
              }
            ),
            Plot.dot(
              allPts.filter((d) => d.isOwnLab),
              {
                fx: "panel",
                x: "xVal",
                y: "yVal",
                fill: (d) => getLabColor(d.lab),
                stroke: theme.ink,
                strokeWidth: 1.5,
                r: 4.5,
                tip: true,
                title: (d) =>
                  `${d.model} (${d.lab}) ★ own lab\nDate: ${d.dateStr}\nECI: ${d.xVal.toFixed(1)} | ${d.yIdx}: ${d.yVal.toFixed(1)} (native ${d.yNative.toFixed(1)})\nDiff (${d.yIdx} − ECI): ${d.diff >= 0 ? "+" : ""}${d.diff.toFixed(2)} pts`,
              }
            ),
          ],
        });
      }

      // Custom X vs Y single pair zoomed scatter
      const pts = buildMatchedPairs(state.scatterX, state.scatterY, useOls);
      if (!pts.length) {
        return el(
          "div",
          { style: { padding: "32px", textAlign: "center", color: "var(--muted)" } },
          `No shared models between ${state.scatterX} and ${state.scatterY} (e.g., GCI only scores Google DeepMind models, while AECI only scores Anthropic & OpenAI).`
        );
      }
      const vals = pts.flatMap((p) => [p.xVal, p.yVal]);
      const lo = Math.floor((Math.min(...vals) - 3) / 5) * 5;
      const hi = Math.ceil((Math.max(...vals) + 3) / 5) * 5;

      const labLines = [];
      for (const lab of ["Anthropic", "OpenAI", "Google DeepMind"]) {
        const sub = pts.filter((p) => p.lab === lab).sort((a, b) => a.xVal - b.xVal);
        if (sub.length < 3) continue;
        const fit = olsLinear(sub.map((p) => [p.xVal, p.yVal]));
        if (!fit) continue;
        labLines.push(
          { lab, xVal: sub[0].xVal, yVal: fit.a + fit.b * sub[0].xVal },
          { lab, xVal: sub[sub.length - 1].xVal, yVal: fit.a + fit.b * sub[sub.length - 1].xVal }
        );
      }

      // Show labels only for top/bottom outliers by residual so dense clusters stay readable
      const labeledPts = [...pts]
        .sort((a, b) => Math.abs(b.diff) - Math.abs(a.diff))
        .slice(0, 12);

      return Plot.plot({
        width,
        height: 410,
        marginLeft: 60,
        marginRight: 28,
        marginTop: 18,
        marginBottom: 42,
        style: plotStyle(),
        x: { domain: [lo, hi], label: `${INDEX_META[state.scatterX].label} (ECI-aligned)`, labelAnchor: "center", grid: true },
        y: { domain: [lo, hi], label: `${INDEX_META[state.scatterY].label} (ECI-aligned)`, labelAnchor: "center", grid: true },
        marks: [
          Plot.line(
            [
              { x: lo, y: lo },
              { x: hi, y: hi },
            ],
            { x: "x", y: "y", stroke: theme.muted, strokeDasharray: "4,3", strokeOpacity: 0.7 }
          ),
          Plot.line(labLines, {
            x: "xVal",
            y: "yVal",
            z: "lab",
            stroke: (d) => getLabColor(d.lab),
            strokeWidth: 2,
            strokeOpacity: 0.8,
          }),
          Plot.dot(
            pts.filter((d) => !d.isOwnLab),
            {
              x: "xVal",
              y: "yVal",
              fill: (d) => getLabColor(d.lab),
              stroke: theme.panel,
              strokeWidth: 1,
              r: 4.8,
              tip: true,
              title: (d) =>
                `${d.model} (${d.lab})\nDate: ${d.dateStr}\n${state.scatterX}: ${d.xVal.toFixed(1)} | ${state.scatterY}: ${d.yVal.toFixed(1)}\nDiff (${state.scatterY} − ${state.scatterX}): ${d.diff >= 0 ? "+" : ""}${d.diff.toFixed(2)} pts`,
            }
          ),
          Plot.dot(
            pts.filter((d) => d.isOwnLab),
            {
              x: "xVal",
              y: "yVal",
              fill: (d) => getLabColor(d.lab),
              stroke: theme.ink,
              strokeWidth: 1.8,
              r: 5.5,
              tip: true,
              title: (d) =>
                `${d.model} (${d.lab}) ★ own lab\nDate: ${d.dateStr}\n${state.scatterX}: ${d.xVal.toFixed(1)} | ${state.scatterY}: ${d.yVal.toFixed(1)}\nDiff (${state.scatterY} − ${state.scatterX}): ${d.diff >= 0 ? "+" : ""}${d.diff.toFixed(2)} pts`,
            }
          ),
          Plot.text(labeledPts, {
            x: "xVal",
            y: "yVal",
            text: "model",
            dx: 7,
            dy: -5,
            textAnchor: "start",
            fontSize: 9.5,
            fill: (d) => getLabColor(d.lab),
            stroke: theme.panel,
            strokeWidth: 2.5,
            paintOrder: "stroke",
          }),
        ],
      });
    },
  });

  redrawScatter = scatterZoom.redraw;
  container.appendChild(el("div", { style: { marginTop: "14px" } }, scatterZoom.element));

  /* ------------------------------------------------------------------------
     SECTION 3: DIAGNOSTIC ANSWERS FOR Q1, Q2, AND Q3
     ------------------------------------------------------------------------ */
  const diagHost = el("div", { style: { marginTop: "16px" } });

  const renderDiagnostics = () => {
    diagHost.innerHTML = "";
    const theme = getPlotTheme();
    const useOls = state.biasScale === "ols";
    const splitLabel =
      state.splitYear === 2025.0 ? "Jan 2025" : state.splitYear === 2025.5 ? "Jul 2025" : "Jan 2026";

    // --- Q1: Acceleration by Index (Pre vs Post split frontier slope + quadratic curvature) ---
    const q1Rows = [];
    for (const idx of MAIN_INDICES) {
      const sub = allRows
        .filter((r) => r.index === idx && (state.includeInternal || !r.is_internal) && dateToYear(r.date) >= 2023.8)
        .map((r) => ({ ...r, yPlot: alignScore(r, useOls), t: dateToYear(r.date) }));
      const fr = computeFrontier(sub, "yPlot");
      const prePts = fr.filter((r) => r.t < state.splitYear).map((r) => [r.t, r.yPlot]);
      const postPts = fr.filter((r) => r.t >= state.splitYear).map((r) => [r.t, r.yPlot]);
      const preFit = prePts.length >= 3 ? olsLinear(prePts) : null;
      const postFit = postPts.length >= 3 ? olsLinear(postPts) : null;
      const allFit = fr.length >= 3 ? olsLinear(fr.map((r) => [r.t, r.yPlot])) : null;
      const quadAcc = olsQuadraticAccel(fr.map((r) => [r.t, r.yPlot]));
      q1Rows.push({
        index: idx,
        label: INDEX_META[idx].label,
        color: getIndexColor(idx),
        preSlope: preFit ? preFit.b : null,
        preN: prePts.length,
        postSlope: postFit ? postFit.b : null,
        postN: postPts.length,
        allSlope: allFit ? allFit.b : null,
        delta: preFit && postFit ? postFit.b - preFit.b : null,
        ratio: preFit && postFit && preFit.b > 0 ? postFit.b / preFit.b : null,
        quadAcc,
        span: fr.length ? `${fr[0].dateStr.slice(0, 7)}..${fr[fr.length - 1].dateStr.slice(0, 7)}` : "—",
      });
    }

    // --- Q2: Own-Lab Level Favoritism (Index - ECI by Lab) ---
    const q2Bars = [];
    for (const idx of ["AECI", "OCI", "MCI", "GCI"]) {
      const pts = buildMatchedPairs("ECI", idx, useOls);
      const labs = ["Anthropic", "OpenAI", "Google DeepMind", "xAI"].filter((l) =>
        pts.some((p) => p.lab === l)
      );
      for (const lab of labs) {
        const sub = pts.filter((p) => p.lab === lab);
        if (sub.length < 2) continue;
        const mean = sub.reduce((s, p) => s + p.diff, 0) / sub.length;
        const sd =
          sub.length > 1
            ? Math.sqrt(sub.reduce((s, p) => s + (p.diff - mean) ** 2, 0) / (sub.length - 1))
            : 0;
        const se = sd / Math.sqrt(sub.length);
        const isHome = INDEX_HOME_LAB[idx] === lab;
        q2Bars.push({
          index: idx,
          lab,
          rowLabel: `${idx} · ${lab}${isHome ? " ★" : ""}`,
          mean,
          lo: mean - se,
          hi: mean + se,
          n: sub.length,
          isHome,
          color: getLabColor(lab),
        });
      }
    }

    // --- Q3: Own-Lab Acceleration Drift over Time: d(Index - ECI)/dt & Per-Lab Frontier Slopes ---
    const q3SeriesPts = [];
    const q3TrendLines = [];
    const q3TableRows = [];
    const q3Indices = ["AECI", "OCI", "MCI"];
    const q3PanelNames = {
      AECI: "AECI − ECI (Anthropic's index)",
      OCI: "OCI − ECI (OpenAI's index)",
      MCI: "MCI − ECI (METR neutral index)",
    };

    for (const idx of q3Indices) {
      const pts = buildMatchedPairs("ECI", idx, useOls).map((p) => ({
        ...p,
        t: dateToYear(p.date),
        panel: q3PanelNames[idx],
      }));
      q3SeriesPts.push(...pts);

      for (const lab of ["Anthropic", "OpenAI", "Google DeepMind"]) {
        const sub = pts.filter((p) => p.lab === lab).sort((a, b) => a.date - b.date);
        if (sub.length < 3) continue;
        const dfit = olsLinear(sub.map((p) => [p.t, p.diff]));
        if (dfit) {
          q3TrendLines.push(
            { panel: q3PanelNames[idx], lab, date: sub[0].date, diff: dfit.a + dfit.b * sub[0].t },
            { panel: q3PanelNames[idx], lab, date: sub[sub.length - 1].date, diff: dfit.a + dfit.b * sub[sub.length - 1].t }
          );
        }
        // Also compute per-lab frontier post-split slope on this index vs on ECI
        const labIdxRows = allRows
          .filter((r) => r.index === idx && r.lab === lab && (state.includeInternal || !r.is_internal) && dateToYear(r.date) >= 2023.8)
          .map((r) => ({ ...r, yPlot: alignScore(r, useOls), t: dateToYear(r.date) }));
        const labFr = computeFrontier(labIdxRows, "yPlot");
        const preF = olsLinear(labFr.filter((r) => r.t < state.splitYear).map((r) => [r.t, r.yPlot]));
        const postF = olsLinear(labFr.filter((r) => r.t >= state.splitYear).map((r) => [r.t, r.yPlot]));
        const meanDiff = sub.reduce((s, p) => s + p.diff, 0) / sub.length;
        q3TableRows.push({
          index: idx,
          lab,
          isHome: INDEX_HOME_LAB[idx] === lab,
          nMatched: sub.length,
          meanDiff,
          driftSlope: dfit ? dfit.b : null,
          driftSe: dfit ? dfit.seB : null,
          preSlope: preF ? preF.b : null,
          postSlope: postF ? postF.b : null,
        });
      }
    }

    // Build shared diagnostic controls bar
    const diagControls = el(
      "div",
      { class: "zoom-chrome", style: { marginBottom: "10px" } },
      el(
        "div",
        { class: "zoom-chrome-left" },
        segmentedControl(
          "Acceleration split",
          [
            { value: "2025.0", label: "Jan 2025" },
            { value: "2025.5", label: "Jul 2025" },
            { value: "2026.0", label: "Jan 2026" },
          ],
          state.splitYear.toFixed(1),
          (v) => {
            state.splitYear = Number(v);
            syncUrl();
            redrawMain();
            renderDiagnostics();
          }
        ),
        segmentedControl(
          "Diff scale",
          [
            { value: "anchored", label: "Native ECI-anchor" },
            { value: "ols", label: "OLS-aligned" },
          ],
          state.biasScale,
          (v) => {
            state.biasScale = v;
            syncUrl();
            redrawScatter();
            renderDiagnostics();
          }
        )
      )
    );

    // Panel Q1: Pre vs Post frontier slope dumbbell + table
    const q1PlotHost = el("div", { class: "figure-canvas" });
    const q2PlotHost = el("div", { class: "figure-canvas" });
    const q3PlotHost = el("div", { class: "figure-canvas" });

    const q1Table = el(
      "div",
      { class: "pers-table-wrap", style: { marginTop: "8px" } },
      el(
        "table",
        { class: "pers-table" },
        el(
          "thead",
          {},
          el(
            "tr",
            {},
            el("th", {}, "Index"),
            el("th", {}, "Span"),
            el("th", { class: "num" }, "Pre"),
            el("th", { class: "num" }, "Post"),
            el("th", { class: "num" }, "Δ"),
            el("th", { class: "num" }, "Ratio"),
            el("th", { class: "num" }, "Accel")
          )
        ),
        el(
          "tbody",
          {},
          q1Rows.map((r) =>
            el(
              "tr",
              {},
              el(
                "td",
                { style: { whiteSpace: "nowrap" } },
                el("span", { class: "pers-swatch", style: { background: r.color, marginRight: "6px", verticalAlign: "middle" } }),
                el("strong", {}, r.index)
              ),
              el("td", { class: "mono", style: { fontSize: "11px", whiteSpace: "nowrap" } }, r.span),
              el("td", { class: "num", title: `n=${r.preN}` }, r.preSlope !== null ? r.preSlope.toFixed(1) : "—"),
              el("td", { class: "num", title: `n=${r.postN}` }, r.postSlope !== null ? r.postSlope.toFixed(1) : "—"),
              el("td", { class: "num" }, r.delta !== null ? `${r.delta >= 0 ? "+" : ""}${r.delta.toFixed(1)}` : "—"),
              el("td", { class: "num" }, r.ratio !== null ? `${r.ratio.toFixed(2)}×` : "—"),
              el("td", { class: "num", title: "Quadratic 2nd derivative (pts/yr²)" }, r.quadAcc !== null ? `${r.quadAcc >= 0 ? "+" : ""}${r.quadAcc.toFixed(1)}` : "—")
            )
          )
        )
      )
    );

    const q3Table = el(
      "div",
      { class: "pers-table-wrap", style: { marginTop: "8px" } },
      el(
        "table",
        { class: "pers-table" },
        el(
          "thead",
          {},
          el(
            "tr",
            {},
            el("th", {}, "Index"),
            el("th", {}, "Model lab"),
            el("th", { class: "num" }, "n shared"),
            el("th", { class: "num" }, "Mean (Idx − ECI)"),
            el("th", { class: "num" }, "Drift d(Idx−ECI)/dt"),
            el("th", { class: "num" }, `Pre-${splitLabel} slope`),
            el("th", { class: "num" }, `Post-${splitLabel} slope`)
          )
        ),
        el(
          "tbody",
          {},
          q3TableRows.map((r) =>
            el(
              "tr",
              { class: r.isHome ? "pool-row" : "" },
              el("td", {}, el("strong", {}, r.index)),
              el(
                "td",
                {},
                el("span", { class: "pers-swatch", style: { background: getLabColor(r.lab), marginRight: "6px", verticalAlign: "middle" } }),
                r.lab,
                r.isHome ? el("span", { class: "pers-tag verified", style: { marginLeft: "6px" } }, "own lab") : null
              ),
              el("td", { class: "num" }, String(r.nMatched)),
              el("td", { class: "num" }, `${r.meanDiff >= 0 ? "+" : ""}${r.meanDiff.toFixed(2)}`),
              el(
                "td",
                { class: "num" },
                r.driftSlope !== null
                  ? `${r.driftSlope >= 0 ? "+" : ""}${r.driftSlope.toFixed(2)} ± ${Number.isFinite(r.driftSe) ? r.driftSe.toFixed(2) : "—"}`
                  : "—"
              ),
              el("td", { class: "num" }, r.preSlope !== null ? `${r.preSlope.toFixed(1)}` : "—"),
              el("td", { class: "num" }, r.postSlope !== null ? `${r.postSlope.toFixed(1)}` : "—")
            )
          )
        )
      )
    );

    const gridTwo = el(
      "div",
      { style: { display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(460px, 1fr))", gap: "14px", marginBottom: "14px" } },
      el(
        "section",
        { class: "figure-frame" },
        el(
          "div",
          { class: "figure-head" },
          el("h2", {}, `Q1 · Is Acceleration Different by Index? (Split: ${splitLabel})`),
          el("span", { class: "figure-subtitle" }, "ECI-aligned pts/yr")
        ),
        el(
          "div",
          { class: "pers-legend" },
          el("span", { class: "pers-legend-item" }, el("span", { class: "pers-swatch hollow", style: { color: "var(--ink)" } }), `Pre-${splitLabel} frontier slope`),
          el("span", { class: "pers-legend-item" }, el("span", { class: "pers-swatch", style: { background: "var(--ink)" } }), `Post-${splitLabel} frontier slope`)
        ),
        q1PlotHost,
        el("div", { style: { padding: "0 10px 10px" } }, q1Table)
      ),
      el(
        "section",
        { class: "figure-frame" },
        el(
          "div",
          { class: "figure-head" },
          el("h2", {}, "Q2 · Do Labs' Indices Favor Their Own Models?"),
          el("span", { class: "figure-subtitle" }, "mean (Index − ECI) ± 1 SE")
        ),
        el(
          "div",
          { class: "pers-legend" },
          el("span", { class: "pers-legend-item" }, "★ = lab evaluating its own models · right of 0 = rated higher than Epoch ECI · GCI scores Google only")
        ),
        q2PlotHost
      )
    );

    const q3Card = el(
      "section",
      { class: "figure-frame" },
      el(
        "div",
        { class: "figure-head" },
        el("h2", {}, "Q3 · Do Labs' Indices Estimate Higher Acceleration for Their Own Models?"),
        el("span", { class: "figure-subtitle" }, "(Index − ECI) over release date")
      ),
      el(
        "div",
        { class: "pers-legend" },
        ...["Anthropic", "OpenAI", "Google DeepMind"].map((lab) =>
          el("span", { class: "pers-legend-item" }, el("span", { class: "pers-swatch", style: { background: getLabColor(lab) } }), lab)
        ),
        el(
          "span",
          { class: "pers-legend-item", style: { borderLeft: "1px solid var(--line)", paddingLeft: "10px" } },
          "Upward slope = index pulls away higher than ECI for newer models of that lab; flat at 0 = tracks ECI"
        )
      ),
      q3PlotHost,
      el("div", { style: { padding: "0 10px 10px" } }, q3Table)
    );

    diagHost.append(diagControls, gridTwo, q3Card);

    requestAnimationFrame(() => {
      // Render Q1 dumbbell plot
      const w1 = Math.max(400, Math.floor(q1PlotHost.clientWidth || 560));
      const yOrder1 = q1Rows.map((r) => r.label);
      const q1Links = q1Rows.filter((r) => r.preSlope !== null && r.postSlope !== null);
      const q1Pre = q1Rows.filter((r) => r.preSlope !== null);
      const q1Post = q1Rows.filter((r) => r.postSlope !== null);
      const q1Max = Math.max(
        35,
        ...q1Rows.flatMap((r) => [r.preSlope || 0, r.postSlope || 0])
      );
      q1PlotHost.innerHTML = "";
      q1PlotHost.appendChild(
        Plot.plot({
          width: w1,
          height: 220,
          marginLeft: 138,
          marginRight: 86,
          marginTop: 14,
          marginBottom: 38,
          style: plotStyle(),
          x: { domain: [0, Math.ceil(q1Max / 5) * 5 + 4], label: "Frontier pace (ECI-aligned pts/yr)", labelAnchor: "center", grid: true },
          y: { domain: yOrder1, label: null },
          marks: [
            Plot.ruleY(yOrder1, { stroke: theme.lineSoft }),
            Plot.link(q1Links, {
              x1: "preSlope",
              x2: "postSlope",
              y1: "label",
              y2: "label",
              stroke: "color",
              strokeWidth: 2.5,
              markerEnd: "arrow",
            }),
            Plot.dot(q1Pre, {
              x: "preSlope",
              y: "label",
              r: 5.2,
              fill: theme.panel,
              stroke: "color",
              strokeWidth: 2,
              tip: true,
              title: (d) => `${d.label} pre-${splitLabel}: ${d.preSlope.toFixed(1)} pts/yr (n=${d.preN})`,
            }),
            Plot.dot(q1Post, {
              x: "postSlope",
              y: "label",
              r: 5.5,
              fill: "color",
              stroke: theme.panel,
              strokeWidth: 1.2,
              tip: true,
              title: (d) => `${d.label} post-${splitLabel}: ${d.postSlope.toFixed(1)} pts/yr (n=${d.postN})`,
            }),
            Plot.text(q1Post, {
              x: (d) => Math.max(d.preSlope || 0, d.postSlope || 0),
              y: "label",
              text: (d) => (d.ratio ? `${d.postSlope.toFixed(1)} (${d.ratio.toFixed(2)}×)` : `${d.postSlope.toFixed(1)}`),
              dx: 9,
              textAnchor: "start",
              fontSize: 10,
              fill: "color",
              stroke: theme.panel,
              strokeWidth: 3,
              paintOrder: "stroke",
            }),
          ],
        })
      );

      // Render Q2 level favoritism plot (split own-lab vs other-lab marks so constant r renders all dots!)
      const w2 = Math.max(400, Math.floor(q2PlotHost.clientWidth || 560));
      const yOrder2 = q2Bars.map((b) => b.rowLabel);
      const q2Abs = Math.max(4, ...q2Bars.flatMap((b) => [Math.abs(b.lo), Math.abs(b.hi)])) + 1.8;
      q2PlotHost.innerHTML = "";
      q2PlotHost.appendChild(
        Plot.plot({
          width: w2,
          height: Math.max(300, q2Bars.length * 34 + 64),
          marginLeft: 175,
          marginRight: 28,
          marginTop: 14,
          marginBottom: 38,
          style: plotStyle(),
          x: { domain: [-q2Abs, q2Abs], label: `Mean (Index − ECI) in ECI pts (${useOls ? "OLS-aligned" : "native ECI-anchor"})`, labelAnchor: "center", grid: true },
          y: { domain: yOrder2, label: null },
          marks: [
            Plot.ruleX([0], { stroke: theme.ink, strokeWidth: 1.2, strokeOpacity: 0.7 }),
            Plot.ruleY(yOrder2, { stroke: theme.lineSoft }),
            Plot.link(
              q2Bars.filter((b) => !b.isHome),
              { x1: "lo", x2: "hi", y1: "rowLabel", y2: "rowLabel", stroke: "color", strokeWidth: 2, strokeOpacity: 0.8 }
            ),
            Plot.link(
              q2Bars.filter((b) => b.isHome),
              { x1: "lo", x2: "hi", y1: "rowLabel", y2: "rowLabel", stroke: "color", strokeWidth: 3.2, strokeOpacity: 0.95 }
            ),
            Plot.dot(
              q2Bars.filter((b) => !b.isHome),
              {
                x: "mean",
                y: "rowLabel",
                r: 4.5,
                fill: "color",
                stroke: theme.panel,
                strokeWidth: 1.1,
                tip: true,
                title: (d) =>
                  `${d.rowLabel}\nMean (${d.index} − ECI): ${d.mean >= 0 ? "+" : ""}${d.mean.toFixed(2)} pts (±${(d.hi - d.mean).toFixed(2)} SE, n=${d.n})`,
              }
            ),
            Plot.dot(
              q2Bars.filter((b) => b.isHome),
              {
                x: "mean",
                y: "rowLabel",
                r: 6,
                fill: "color",
                stroke: theme.ink,
                strokeWidth: 2,
                tip: true,
                title: (d) =>
                  `${d.rowLabel}\nMean (${d.index} − ECI): ${d.mean >= 0 ? "+" : ""}${d.mean.toFixed(2)} pts (±${(d.hi - d.mean).toFixed(2)} SE, n=${d.n})`,
              }
            ),
            Plot.text(q2Bars, {
              x: "mean",
              y: "rowLabel",
              text: (d) => `${d.mean >= 0 ? "+" : ""}${d.mean.toFixed(1)} (n=${d.n})`,
              dy: -10,
              textAnchor: "middle",
              fontSize: 9.5,
              fill: "color",
              stroke: theme.panel,
              strokeWidth: 3,
              paintOrder: "stroke",
            }),
          ],
        })
      );

      // Render Q3 residuals over time faceted by index (with direct inline lab + drift labels!)
      const w3 = Math.max(520, Math.floor(q3PlotHost.clientWidth || 1040));
      const yMax3 = Math.max(5, ...q3SeriesPts.map((p) => Math.abs(p.diff))) + 1.8;

      // Compute unobstructed inline label at the start of each lab's trend line per panel
      const q3LineLabels = [];
      for (const idx of q3Indices) {
        const panel = q3PanelNames[idx];
        const panelLabs = q3TableRows
          .filter((r) => r.index === idx && r.driftSlope !== null)
          .map((r) => {
            const seg = q3TrendLines.filter((pt) => pt.panel === panel && pt.lab === r.lab);
            const firstPt = seg[0];
            const shortLab = r.lab === "Google DeepMind" ? "Google" : r.lab;
            const sign = r.driftSlope >= 0 ? "+" : "";
            const startYear = firstPt ? dateToYear(firstPt.date) : 2025;
            // Lines starting after mid-2024 have generous open whitespace to their left (avoids crossing rising lines!)
            let placement = "above";
            if (idx === "MCI" && r.lab === "OpenAI") {
              placement = "below";
            } else if (idx === "OCI" || startYear >= 2024.5) {
              placement = "left";
            } else if (firstPt && firstPt.diff < 0) {
              placement = "below";
            }
            return {
              panel,
              lab: r.lab,
              placement,
              date: firstPt ? firstPt.date : new Date("2025-01-01T00:00:00Z"),
              y: firstPt ? firstPt.diff : 0,
              yLbl: firstPt ? firstPt.diff : 0,
              text: `${shortLab} (${sign}${r.driftSlope.toFixed(1)}/yr)`,
            };
          })
          .sort((a, b) => a.y - b.y);

        // Dodge vertically among labels sharing the same placement group within a panel
        const leftGroup = panelLabs.filter((l) => l.placement === "left");
        const gap = 2.6;
        for (let iter = 0; iter < 10; iter++) {
          for (let i = 1; i < leftGroup.length; i++) {
            const d = leftGroup[i].yLbl - leftGroup[i - 1].yLbl;
            if (d < gap) {
              const push = (gap - d) / 2;
              leftGroup[i - 1].yLbl -= push;
              leftGroup[i].yLbl += push;
            }
          }
        }
        // Keep left-anchored labels clearly off the dashed zero line
        for (const lbl of leftGroup) {
          if (Math.abs(lbl.yLbl) < 0.9) lbl.yLbl += lbl.y >= 0 ? 1.2 : -1.2;
        }
        // Fine-tune per-panel whitespace clearance so no label crosses any dot or zero line
        for (const lbl of panelLabs) {
          if (idx === "AECI" && lbl.lab === "OpenAI") lbl.yLbl = Math.max(lbl.yLbl, 1.9);
          if (idx === "MCI" && lbl.lab === "Anthropic") lbl.yLbl = Math.max(lbl.yLbl, 1.6);
          if (idx === "MCI" && lbl.lab === "OpenAI") lbl.yLbl = -3.0;
        }
        q3LineLabels.push(...panelLabs);
      }

      q3PlotHost.innerHTML = "";
      q3PlotHost.appendChild(
        Plot.plot({
          width: w3,
          height: 300,
          marginLeft: 58,
          marginRight: 18,
          marginTop: 32,
          marginBottom: 52,
          style: plotStyle(),
          fx: { domain: q3Indices.map((i) => q3PanelNames[i]), label: null, padding: 0.08 },
          x: { type: "utc", label: "Model release date", labelAnchor: "center", grid: true, ticks: 4 },
          y: { domain: [-yMax3, yMax3], label: "Score diff: Index − ECI (pts)", labelAnchor: "center", grid: true },
          marks: [
            Plot.frame({ stroke: theme.lineSoft }),
            Plot.ruleY([0], { stroke: theme.ink, strokeDasharray: "3,3", strokeOpacity: 0.55 }),
            Plot.line(q3TrendLines, {
              fx: "panel",
              x: "date",
              y: "diff",
              z: (d) => `${d.panel}|${d.lab}`,
              stroke: (d) => getLabColor(d.lab),
              strokeWidth: 2.3,
              strokeOpacity: 0.9,
            }),
            Plot.dot(
              q3SeriesPts.filter((d) => !d.isOwnLab),
              {
                fx: "panel",
                x: "date",
                y: "diff",
                fill: (d) => getLabColor(d.lab),
                stroke: theme.panel,
                strokeWidth: 0.9,
                r: 3.8,
                tip: true,
                title: (d) =>
                  `${d.model} (${d.lab})\nDate: ${d.dateStr}\n${d.yIdx} − ECI: ${d.diff >= 0 ? "+" : ""}${d.diff.toFixed(2)} pts`,
              }
            ),
            Plot.dot(
              q3SeriesPts.filter((d) => d.isOwnLab),
              {
                fx: "panel",
                x: "date",
                y: "diff",
                fill: (d) => getLabColor(d.lab),
                stroke: theme.ink,
                strokeWidth: 1.5,
                r: 4.5,
                tip: true,
                title: (d) =>
                  `${d.model} (${d.lab}) ★ own lab\nDate: ${d.dateStr}\n${d.yIdx} − ECI: ${d.diff >= 0 ? "+" : ""}${d.diff.toFixed(2)} pts`,
              }
            ),
            Plot.text(
              q3LineLabels.filter((d) => d.placement === "left"),
              {
                fx: "panel",
                x: "date",
                y: "yLbl",
                text: "text",
                dx: -10,
                textAnchor: "end",
                fontSize: 10,
                fontWeight: 600,
                fill: (d) => getLabColor(d.lab),
                stroke: theme.panel,
                strokeWidth: 3,
                paintOrder: "stroke",
              }
            ),
            Plot.text(
              q3LineLabels.filter((d) => d.placement === "above"),
              {
                fx: "panel",
                x: "date",
                y: "yLbl",
                text: "text",
                dx: 4,
                dy: -10,
                textAnchor: "start",
                fontSize: 10,
                fontWeight: 600,
                fill: (d) => getLabColor(d.lab),
                stroke: theme.panel,
                strokeWidth: 3,
                paintOrder: "stroke",
              }
            ),
            Plot.text(
              q3LineLabels.filter((d) => d.placement === "below"),
              {
                fx: "panel",
                x: "date",
                y: "yLbl",
                text: "text",
                dx: 4,
                dy: 13,
                textAnchor: "start",
                fontSize: 10,
                fontWeight: 600,
                fill: (d) => getLabColor(d.lab),
                stroke: theme.panel,
                strokeWidth: 3,
                paintOrder: "stroke",
              }
            ),
          ],
        })
      );
    });
  };

  redrawDiag = renderDiagnostics;
  renderDiagnostics();
  container.appendChild(diagHost);

  /* ------------------------------------------------------------------------
     SECTION 4: NATIVE-SCALE FACET CARDS
     ------------------------------------------------------------------------ */
  const nativeCards = MAIN_INDICES.map((idx) => {
    const subset = allRows.filter((r) => r.index === idx);
    const pub = subset.filter((r) => !r.is_internal);
    const fr = computeFrontier(pub, "score");
    const latest = fr[fr.length - 1];
    const color = getIndexColor(idx);

    return renderFacetCard({
      title: INDEX_META[idx].label,
      subtitle: `${subset.length} models · latest ${latest ? `${latest.model} (${latest.score.toFixed(1)})` : "—"}`,
      badge: INDEX_META[idx].nativeUnit,
      badgeTone: "live",
      footerLeft: idx === "GCI" ? "PDF digitized" : "primary data",
      footerRight: "Isolate ↑",
      onClick: () => {
        state.active = new Set([idx]);
        if (OLS_INDICES.includes(idx)) state.scale = "aligned";
        rebuildLegend();
        syncUrl();
        redrawMain();
        window.scrollTo({ top: 0, behavior: "smooth" });
      },
      renderPlot: (width) => {
        const theme = getPlotTheme();
        return Plot.plot({
          width,
          height: 150,
          marginLeft: 44,
          marginRight: 10,
          marginTop: 10,
          marginBottom: 26,
          style: plotStyle(true),
          x: { type: "utc", label: null, ticks: 4 },
          y: { label: null, ticks: 4 },
          marks: [
            Plot.gridY({ stroke: theme.grid, strokeOpacity: 0.65 }),
            Plot.line(fr, { x: "date", y: "score", stroke: color, strokeWidth: 2 }),
            Plot.dot(subset, {
              x: "date",
              y: "score",
              fill: (d) => (d.is_internal ? theme.bg : getLabColor(d.lab)),
              stroke: (d) => (d.is_internal ? color : "none"),
              strokeWidth: 1.3,
              r: 2.6,
              fillOpacity: 0.82,
              tip: true,
              title: (d) =>
                `${d.model} (${d.lab}${d.is_internal ? " · unreleased" : ""})\nDate: ${d.dateStr}\n${INDEX_META[idx].label}: ${d.score.toFixed(1)}`,
            }),
          ],
        });
      },
    });
  });

  container.appendChild(
    renderFacetGroup({
      title: "Individual indices on native scales",
      subtitle: "Click any card to inspect full model series",
      gridClass: "facet-grid",
      items: nativeCards,
    })
  );
}

async function renderBenchmarkFacets(container, params) {
  const scores = await loadCsv("eci-frontier", "scores.csv", parseScoreRow);
  const areas = ["All", ...Array.from(new Set(scores.map((s) => s.area))).sort()];
  let selectedArea = areas.includes(params.area) ? params.area : "All";
  let useLogOdds = params.scale === "logodds";

  const byBench = new Map();
  for (const s of scores) {
    if (!byBench.has(s.benchmark)) byBench.set(s.benchmark, []);
    byBench.get(s.benchmark).push(s);
  }

  const allBenchEntries = Array.from(byBench.entries()).sort((a, b) => b[1].length - a[1].length);
  const gridHost = el("div", {});

  const syncFacetParams = () => {
    replaceParams({
      area: selectedArea === "All" ? "" : selectedArea,
      scale: useLogOdds ? "logodds" : "",
    });
  };

  let areaSelectEl = null;

  const makeBenchCard = ([bname, rows]) => {
    const area = rows[0].area;
    const latest = [...rows].sort((a, b) => b.score - a.score)[0];
    return renderFacetCard({
      title: bname,
      subtitle: `${area} · ${rows.length} scores`,
      badge: `max ${fmtPct(latest.score, 0)}`,
      badgeTone: "live",
      footerLeft: useLogOdds ? "log-odds" : "linear %",
      footerRight: "Zoom →",
      onClick: () =>
        navigate("benchmarks", "eci", {
          mode: "benchmark",
          bench: bname,
          scale: useLogOdds ? "logodds" : "pct",
        }),
      renderPlot: (width) => {
        const theme = getPlotTheme();
        const mapped = rows.map((r) => ({
          ...r,
          yVal: useLogOdds ? logit(r.score, 0.01) : r.score,
        }));
        const frontier = [];
        let best = -Infinity;
        for (const r of [...mapped].sort((a, b) => a.date - b.date)) {
          if (r.yVal > best) {
            best = r.yVal;
            frontier.push(r);
          }
        }
        const yConfig = useLogOdds
          ? {
              domain: [logit(0.008), logit(0.992)],
              label: null,
              ticks: logitTicks(true),
              tickFormat: fmtLogitPct,
            }
          : {
              domain: [0, 1],
              label: null,
              tickFormat: (v) => `${Math.round(v * 100)}%`,
              ticks: 3,
            };

        return Plot.plot({
          width,
          height: 155,
          marginLeft: 44,
          marginRight: 10,
          marginTop: 10,
          marginBottom: 26,
          style: plotStyle(true),
          x: { type: "utc", label: null, ticks: 4 },
          y: yConfig,
          marks: [
            Plot.gridY({ stroke: theme.grid, strokeOpacity: 0.65 }),
            useLogOdds
              ? Plot.ruleY([0], { stroke: theme.muted, strokeDasharray: "2,3", strokeOpacity: 0.45 })
              : null,
            Plot.line(frontier, {
              x: "date",
              y: "yVal",
              stroke: AREA_COLORS[area] || theme.accent,
              strokeWidth: 1.6,
              curve: "step-after",
            }),
            Plot.dot(mapped, {
              x: "date",
              y: "yVal",
              fill: (d) => getLabColor(d.lab),
              r: 2.5,
              fillOpacity: 0.72,
              tip: true,
              title: (d) => `${d.model} (${d.lab})\nDate: ${d.dateStr}\n${bname}: ${fmtPct(d.score, 1)}`,
            }),
          ].filter(Boolean),
        });
      },
    });
  };

  const renderGrid = () => {
    gridHost.innerHTML = "";
    if (selectedArea === "All") {
      const domainList = areas.filter((a) => a !== "All");
      for (const area of domainList) {
        const domainEntries = allBenchEntries.filter(([, rows]) => rows[0].area === area);
        const topEntries = domainEntries.slice(0, 3);
        const actionBtn =
          domainEntries.length > topEntries.length
            ? el(
                "button",
                {
                  type: "button",
                  class: "cb-domain-link",
                  onclick: () => {
                    selectedArea = area;
                    if (areaSelectEl) areaSelectEl.value = area;
                    syncFacetParams();
                    renderGrid();
                  },
                },
                `Show all ${domainEntries.length} →`
              )
            : null;
        gridHost.appendChild(
          renderFacetGroup({
            title: area,
            subtitle: `${topEntries.length} of ${domainEntries.length} benchmarks`,
            action: actionBtn,
            gridClass: "facet-grid-3",
            items: topEntries.map(makeBenchCard),
          })
        );
      }
    } else {
      const filtered = allBenchEntries.filter(([, rows]) => rows[0].area === selectedArea);
      const backBtn = el(
        "button",
        {
          type: "button",
          class: "cb-domain-link",
          onclick: () => {
            selectedArea = "All";
            if (areaSelectEl) areaSelectEl.value = "All";
            syncFacetParams();
            renderGrid();
          },
        },
        "← All domains"
      );
      gridHost.appendChild(
        renderFacetGroup({
          title: selectedArea,
          subtitle: `${filtered.length} benchmarks`,
          action: backBtn,
          gridClass: "facet-grid-3",
          items: filtered.map(makeBenchCard),
        })
      );
    }
  };

  const domainCtrl = selectControl("Domain", areas, selectedArea, (val) => {
    selectedArea = val;
    syncFacetParams();
    renderGrid();
  });
  areaSelectEl = domainCtrl.querySelector("select");

  const controlsBar = el(
    "div",
    { class: "zoom-chrome", style: { marginBottom: "10px" } },
    el(
      "div",
      { class: "zoom-chrome-left" },
      domainCtrl,
      checkboxControl("Log-odds scale", useLogOdds, (checked) => {
        useLogOdds = checked;
        syncFacetParams();
        renderGrid();
      })
    )
  );

  container.appendChild(controlsBar);
  container.appendChild(gridHost);
  container.appendChild(
    el(
      "p",
      { class: "figure-caption", style: { marginTop: "10px" } },
      `Grouped by domain from ${allBenchEntries.length} benchmarks in /datasets/eci-frontier/scores.csv. Click any card to zoom.`
    )
  );
  renderGrid();
}

function fmtMinutes(m) {
  if (!Number.isFinite(m) || m <= 0) return "—";
  if (m < 1) return `${Math.round(m * 60)}s`;
  if (m < 60) return `${m >= 10 ? Math.round(m) : Number(m.toFixed(1))}m`;
  const h = m / 60;
  if (h < 48) return `${h >= 10 ? Math.round(h) : Number(h.toFixed(1))}h`;
  const d = h / 24;
  return `${d >= 10 ? Math.round(d) : Number(d.toFixed(1))}d`;
}

function horizonLogTicks(minVal, maxVal, maxCount = 5) {
  const candidates = [0.02, 0.0833, 0.25, 1, 4, 15, 60, 240, 960, 2880, 10080, 40320];
  const inside = candidates.filter((t) => t >= minVal * 0.7 && t <= maxVal * 1.4);
  if (inside.length <= maxCount) return inside;
  const stride = Math.ceil(inside.length / maxCount);
  const out = inside.filter((_, i) => i % stride === 0);
  if (out[out.length - 1] !== inside[inside.length - 1]) out.push(inside[inside.length - 1]);
  return out;
}

/**
 * Fit exponential doubling time (months) on a metric's frontier points over the chosen window:
 *   - "12m": trailing 12 months of that metric's frontier (expands to last <=4 frontier pts if <3 fall in 12m)
 *   - "2024": frontier points from 2024-01-01 onward
 *   - "full": all frontier points
 */
function computeDoublingFit(rows, windowMode = "12m") {
  const sorted = [...rows].sort((a, b) => a.date - b.date);
  let fr = sorted.filter((r) => r.is_frontier);
  if (fr.length < 2) fr = sorted;
  if (fr.length < 2) return { doublingMo: null, r2: null, fitPts: [], curve: [], windowLabel: "n/a", spanMo: 0 };

  const lastMs = fr[fr.length - 1].date.getTime();
  let sub = fr;
  let windowLabel = "full";
  if (windowMode === "12m") {
    const cutoff = lastMs - 380 * 86400e3;
    const recent = fr.filter((r) => r.date.getTime() >= cutoff);
    if (recent.length >= 3) {
      sub = recent;
      const spanM = Math.max(1, Math.round((lastMs - sub[0].date.getTime()) / (30.4375 * 86400e3)));
      windowLabel = spanM >= 11 ? "last 12m" : `${spanM}m span`;
    } else {
      sub = fr.slice(-Math.min(fr.length, 4));
      const spanM = Math.max(1, Math.round((lastMs - sub[0].date.getTime()) / (30.4375 * 86400e3)));
      windowLabel = `${spanM}m span`;
    }
  } else if (windowMode === "2024") {
    const c2024 = Date.UTC(2024, 0, 1);
    const post24 = fr.filter((r) => r.date.getTime() >= c2024);
    sub = post24.length >= 3 ? post24 : fr;
    windowLabel = post24.length >= 3 ? "2024+" : "full";
  } else {
    const spanM = Math.max(1, Math.round((lastMs - sub[0].date.getTime()) / (30.4375 * 86400e3)));
    windowLabel = spanM >= 24 ? `${(spanM / 12).toFixed(1)}y` : `${spanM}m`;
  }

  const fit = olsLinear(sub.map((r) => [dateToYear(r.date), Math.log2(r.horizon_min)]));
  if (!fit || !Number.isFinite(fit.b) || fit.b <= 0.01) {
    return { doublingMo: null, r2: null, fitPts: sub, curve: [], windowLabel, spanMo: 0 };
  }
  const doublingMo = 12 / fit.b;
  // R^2 on log2 scale
  const ys = sub.map((r) => Math.log2(r.horizon_min));
  const my = ys.reduce((s, v) => s + v, 0) / ys.length;
  const ssTot = ys.reduce((s, v) => s + (v - my) ** 2, 0);
  const ssRes = sub.reduce((s, r, i) => s + (ys[i] - (fit.a + fit.b * dateToYear(r.date))) ** 2, 0);
  const r2 = ssTot > 1e-9 ? Math.max(0, 1 - ssRes / ssTot) : null;

  const t0 = dateToYear(sub[0].date);
  const t1 = dateToYear(sub[sub.length - 1].date);
  const curve = [];
  for (let i = 0; i <= 24; i++) {
    const t = t0 + ((t1 - t0) * i) / 24;
    const d = new Date(Date.UTC(Math.floor(t), 0, 1) + (t - Math.floor(t)) * 365.25 * 86400e3);
    curve.push({ date: d, y: 2 ** (fit.a + fit.b * t) });
  }
  const spanMo = (t1 - t0) * 12;
  return { doublingMo, r2, fitPts: sub, curve, windowLabel, spanMo };
}

/* Fixed colour per time-horizon metric for the overlaid panel (series identity, not lab). */
const HORIZON_COLORS = Object.freeze({
  metr_pooled_p50: "#2563eb",
  metr_th11_p50: "#7c3aed",
  metr_th11_p80: "#a78bfa",
  metr_th2_verif_p50: "#0891b2",
  mirrorcode_p50: "#ca8a04",
  metr_high_cost_p50: "#ea580c",
  openai_delegated_p50: "#10a37f",
  aisi_cyber_p80: "#b91c1c",
  lyptus_cyber_p50: "#92400e",
  lyptus_cyber_p80: "#c8925a",
  pi_physical_p50: "#4d7c0f",
  swe_bench_verified: "#0f766e",
  livecodebench: "#65a30d",
  hendrycks_math: "#9333ea",
  mock_aime: "#c026d3",
  gpqa_diamond: "#0284c7",
  osworld: "#d97706",
  webarena: "#78716c",
  rlbench: "#475569",
  tesla_fsd: "#e11d48",
});

/**
 * All selected time-horizon metrics on one log axis. Each line joins a metric's frontier points;
 * 80%-reliability series are dashed; series with a caveat (hollow points, dagger in the label)
 * are not measured on a fixed task pool.
 */
function buildHorizonOverlayPlot({ width, height = 470, metrics, xStart = null, caveatIds = new Set() }) {
  const theme = getPlotTheme();
  const series = metrics
    .map((m) => {
      const fr = m.seq.filter((r) => r.is_frontier);
      const pts = (fr.length ? fr : m.seq)
        .filter((r) => !xStart || r.date >= xStart)
        .map((r) => ({ ...r, color: HORIZON_COLORS[m.id] || theme.muted, metric: m.name }));
      return { id: m.id, name: m.name, color: HORIZON_COLORS[m.id] || theme.muted, pts, p80: m.reliability === "80%", caveat: caveatIds.has(m.id) };
    })
    .filter((s) => s.pts.length);
  if (!series.length) return null;

  const all = series.flatMap((s) => s.pts);
  const yMin = Math.min(...all.map((r) => r.horizon_min));
  const yMax = Math.max(...all.map((r) => r.horizon_min));
  const yDom = [Math.max(0.005, yMin * 0.6), yMax * 1.7];
  const xMin = xStart || new Date(Math.min(...all.map((r) => r.date.getTime())));
  const xMax = new Date(Math.max(...all.map((r) => r.date.getTime())) + 45 * 86400e3);

  const marginTop = 14;
  const marginBottom = 52;
  // End-of-line labels in the right margin, relaxed vertically in log space so they never collide.
  const logSpan = Math.log(yDom[1] / yDom[0]);
  const minGap = (logSpan * 13.5) / (height - marginTop - marginBottom);
  const labels = series
    .map((s) => {
      const last = s.pts[s.pts.length - 1];
      return {
        x: last.date,
        y: last.horizon_min,
        ly: Math.log(last.horizon_min),
        color: s.color,
        text: `${s.name} · ${fmtMinutes(last.horizon_min)}${s.caveat ? " †" : ""}`,
      };
    })
    .sort((a, b) => a.ly - b.ly);
  for (let iter = 0; iter < 60; iter++) {
    let moved = false;
    for (let i = 1; i < labels.length; i++) {
      const diff = labels[i].ly - labels[i - 1].ly;
      if (diff < minGap - 1e-9) {
        const push = (minGap - diff) / 2;
        labels[i - 1].ly -= push;
        labels[i].ly += push;
        moved = true;
      }
    }
    if (!moved) break;
  }
  const hiCap = Math.log(yDom[1]) - minGap * 0.4;
  const loCap = Math.log(yDom[0]) + minGap * 0.4;
  if (labels.length && labels[labels.length - 1].ly > hiCap) {
    const shift = labels[labels.length - 1].ly - hiCap;
    for (const l of labels) l.ly -= shift;
  }
  if (labels.length && labels[0].ly < loCap) {
    const shift = loCap - labels[0].ly;
    for (const l of labels) l.ly += shift;
  }
  for (const l of labels) l.yLbl = Math.exp(l.ly);

  const tipTitle = (d) =>
    `${d.metric}\n${d.model} (${d.lab})\nDate: ${d.dateStr}\nHorizon (${d.reliability}): ${fmtMinutes(d.horizon_min)}${
      caveatIds.has(d.metric_id) ? "\n† Task pool not held constant over time" : ""
    }`;

  const yTicks = horizonLogTicks(yDom[0] / 0.7, yDom[1] / 1.4, 8);
  const marks = [Plot.gridY({ ticks: yTicks, stroke: theme.grid, strokeOpacity: 0.7 }), Plot.gridX({ stroke: theme.grid, strokeOpacity: 0.45 })];
  for (const s of series) {
    marks.push(
      Plot.line(s.pts, {
        x: "date",
        y: "horizon_min",
        stroke: s.color,
        strokeWidth: 1.9,
        strokeOpacity: 0.92,
        strokeDasharray: s.p80 ? "6,4" : null,
      }),
      Plot.dot(s.pts, {
        x: "date",
        y: "horizon_min",
        r: 3,
        fill: s.caveat ? theme.panel : s.color,
        stroke: s.caveat ? s.color : theme.panel,
        strokeWidth: s.caveat ? 1.5 : 0.7,
        tip: true,
        title: tipTitle,
      })
    );
  }
  marks.push(
    Plot.link(labels, {
      x1: "x",
      y1: "y",
      x2: () => xMax,
      y2: "yLbl",
      stroke: "color",
      strokeOpacity: 0.4,
      strokeWidth: 1,
      strokeDasharray: "2,2",
    }),
    Plot.text(labels, {
      x: () => xMax,
      y: "yLbl",
      text: "text",
      dx: 5,
      textAnchor: "start",
      fontSize: 10.5,
      fontWeight: 600,
      fill: "color",
      stroke: theme.panel,
      strokeWidth: 3,
      paintOrder: "stroke",
    })
  );

  return Plot.plot({
    width,
    height,
    marginLeft: 66,
    marginRight: 268,
    marginTop,
    marginBottom,
    style: plotStyle(),
    x: { type: "utc", domain: [xMin, xMax], label: "Model release / evaluation date", labelAnchor: "center" },
    y: { type: "log", domain: yDom, axis: null },
    marks: [
      Plot.axisY({ ticks: yTicks, text: fmtMinutes, label: "Human-equivalent task horizon (log scale)", labelAnchor: "center" }),
      ...marks,
    ],
  });
}

/** Key for the overlaid panel: line styles, then each caveat in pink. */
function renderHorizonOverlayKey(caveats) {
  return el(
    "div",
    { class: "pers-legend", style: { flexWrap: "wrap" } },
    el("span", { class: "pers-legend-item" }, "Solid line: 50% reliability · dashed: 80% · each line joins the best result to date on that suite"),
    ...caveats.map((a) =>
      el(
        "span",
        { class: "pers-legend-item", style: { flexBasis: "100%" } },
        el("span", {}, el("span", { class: "fe-fail" }, `† ${a.seriesName}: ${a.label.toLowerCase()}. `), a.note)
      )
    )
  );
}

async function renderTimeHorizonTab(container, params) {
  const [meta, annotations, allRows] = await Promise.all([
    getMeta("metr-time-horizon"),
    loadAnnotations("metr-time-horizon"),
    loadCsv("metr-time-horizon", "horizons.csv", (r) => ({
      metric_id: r.metric_id,
      metric_name: r.metric_name,
      group: r.group,
      reliability: r.reliability,
      domain: r.domain,
      model: r.model,
      lab: normalizeLab(r.lab),
      date: new Date(r.date + "T00:00:00Z"),
      dateStr: r.date,
      horizon_min: Number(r.horizon_min),
      ci_low: r.ci_low_min ? Number(r.ci_low_min) : NaN,
      ci_high: r.ci_high_min ? Number(r.ci_high_min) : NaN,
      is_frontier: r.is_frontier === "true",
      source_name: r.source_name,
      source_url: r.source_url,
      note: r.note,
    })),
  ]);

  // Preserve logical metric order from CSV
  const byMetric = new Map();
  for (const r of allRows) {
    if (!Number.isFinite(r.horizon_min) || r.horizon_min <= 0) continue;
    if (!byMetric.has(r.metric_id)) byMetric.set(r.metric_id, []);
    byMetric.get(r.metric_id).push(r);
  }
  const metricIds = Array.from(byMetric.keys());

  // Series-level caveats (annotations.json), keyed by metric id.
  const caveatByMetric = new Map();
  for (const a of annotations) {
    if (a.scope === "series" && byMetric.has(a.series)) {
      caveatByMetric.set(a.series, { ...a, seriesName: byMetric.get(a.series)[0].metric_name.replace(/ \(p\d+\)$/, "") });
    }
  }
  const caveatIds = new Set(caveatByMetric.keys());
  const overlaySets = {
    frontier: metricIds.filter((id) => byMetric.get(id)[0].group === "frontier"),
    cross_domain: metricIds.filter((id) => byMetric.get(id)[0].group === "cross_domain"),
    all: metricIds,
  };
  const overlayMetrics = (setId) =>
    overlaySets[setId].map((id) => {
      const seq = byMetric.get(id);
      return { id, name: seq[0].metric_name, reliability: seq[0].reliability, seq };
    });
  // One line per distinct caveat: p50 and p80 variants of a suite share a note.
  const overlayCaveats = (setId) => {
    const seen = new Set();
    return overlaySets[setId]
      .filter((id) => caveatIds.has(id))
      .map((id) => caveatByMetric.get(id))
      .filter((a) => !seen.has(`${a.seriesName}|${a.label}`) && seen.add(`${a.seriesName}|${a.label}`));
  };
  const OVERLAY_X = { 2019: null, 2022: new Date("2022-01-01T00:00:00Z"), 2024: new Date("2024-01-01T00:00:00Z") };

  /* ------------------------------------------------------------------------
     ZOOMED OVERLAY VIEW (?metric=overlay): all selected metrics on one axis
     ------------------------------------------------------------------------ */
  if (params.metric === "overlay") {
    const state = {
      set: ["frontier", "cross_domain", "all"].includes(params.ov) ? params.ov : "frontier",
      from: ["2019", "2022", "2024"].includes(params.from) ? params.from : "2022",
    };
    let redrawFn = () => {};
    const keyHost = el("div");
    const drawKey = () => keyHost.replaceChildren(renderHorizonOverlayKey(overlayCaveats(state.set)));
    drawKey();
    const sync = () => {
      replaceParams({ metric: "overlay", ov: state.set === "frontier" ? "" : state.set, from: state.from === "2022" ? "" : state.from });
      drawKey();
      redrawFn();
    };
    const zoom = renderZoomFrame({
      provenance: { choices: metricIds.map(id => ({ label: byMetric.get(id)[0].metric_name, ...horizonInputs(id) })) },
      title: "Time Horizons Overlaid — Prominent Metrics on One Axis",
      subtitle:
        "Each line joins the frontier (best-to-date) points of one time-horizon metric: the human-equivalent task length a model completes at the stated reliability. Suites differ in task mix, reliability level and human baseline, so levels are not strictly commensurable; slopes (doubling times) compare more safely.",
      datasetId: "metr-time-horizon",
      primaryFile: "horizons.csv",
      meta,
      legendNode: keyHost,
      backAction: { label: `All ${metricIds.length} time-horizon metrics`, onClick: () => navigate("benchmarks", "time-horizon", {}) },
      controls: [
        segmentedControl(
          "Series",
          [
            { value: "frontier", label: `Frontier 2024–26 (${overlaySets.frontier.length})` },
            { value: "cross_domain", label: `Cross-Domain (${overlaySets.cross_domain.length})` },
            { value: "all", label: `All ${metricIds.length}` },
          ],
          state.set,
          (v) => {
            state.set = v;
            sync();
          }
        ),
        segmentedControl(
          "From",
          [
            { value: "2019", label: "2019" },
            { value: "2022", label: "2022" },
            { value: "2024", label: "2024" },
          ],
          state.from,
          (v) => {
            state.from = v;
            sync();
          }
        ),
      ],
      renderPlot: (width) =>
        buildHorizonOverlayPlot({
          width,
          height: state.set === "all" ? 560 : 480,
          metrics: overlayMetrics(state.set),
          xStart: OVERLAY_X[state.from],
          caveatIds,
        }),
    });
    redrawFn = zoom.redraw;
    container.appendChild(zoom.element);
    return;
  }

  /* ------------------------------------------------------------------------
     ZOOMED SINGLE-METRIC VIEW (?metric=<metric_id>)
     ------------------------------------------------------------------------ */
  if (params.metric && byMetric.has(params.metric)) {
    const state = {
      metricId: params.metric,
      windowMode: ["12m", "2024", "full"].includes(params.win) ? params.win : "12m",
      scale: params.scale === "linear" ? "linear" : "log",
      showCi: params.ci !== "0",
      frontierOnly: params.fr === "1",
    };
    let redrawFn = () => {};
    const syncUrl = () => {
      replaceParams({
        metric: state.metricId,
        win: state.windowMode === "12m" ? "" : state.windowMode,
        scale: state.scale === "log" ? "" : state.scale,
        ci: state.showCi ? "" : "0",
        fr: state.frontierOnly ? "1" : "",
      });
    };

    const metricOpts = metricIds.map((id) => ({ value: id, label: byMetric.get(id)[0].metric_name }));
    const curRows = () => byMetric.get(state.metricId) || [];

    const zoom = renderZoomFrame({
      provenance: () => horizonInputs(state.metricId),
      title: `${curRows()[0].metric_name} — Time-Horizon Detail`,
      subtitle:
        "Click any point for exact model horizon & 95% CI. Dashed curve shows exponential doubling-time OLS fit over the selected window; top-left callout compares trailing 12-month vs full-span doubling times.",
      datasetId: "metr-time-horizon",
      primaryFile: "horizons.csv",
      // Each metric row carries its own publisher and link.
      meta,
      sources:
        meta?.series_sources?.[state.metricId] ||
        (curRows()[0].source_name ? [{ name: curRows()[0].source_name, url: curRows()[0].source_url }] : null),
      lineage: { label: curRows()[0].metric_name },
      legendNode: caveatByMetric.has(state.metricId)
        ? el(
            "div",
            { class: "pers-legend" },
            el(
              "span",
              { class: "pers-legend-item" },
              el(
                "span",
                {},
                el("span", { class: "fe-fail" }, `${caveatByMetric.get(state.metricId).label}. `),
                caveatByMetric.get(state.metricId).note
              )
            )
          )
        : null,
      backAction: {
        label: `All ${metricIds.length} time-horizon metrics`,
        onClick: () => navigate("benchmarks", "time-horizon", state.windowMode === "12m" ? {} : { win: state.windowMode }),
      },
      controls: [
        selectControl("Metric", metricOpts, state.metricId, (v) => {
          navigate("benchmarks", "time-horizon", { metric: v, win: state.windowMode === "12m" ? "" : state.windowMode });
        }),
        segmentedControl(
          "Doubling fit",
          [
            { value: "12m", label: "Trailing 12 mo" },
            { value: "2024", label: "2024+" },
            { value: "full", label: "Full span" },
          ],
          state.windowMode,
          (v) => {
            state.windowMode = v;
            syncUrl();
            redrawFn();
          }
        ),
        segmentedControl(
          "Y-axis",
          [
            { value: "log", label: "Log time" },
            { value: "linear", label: "Linear" },
          ],
          state.scale,
          (v) => {
            state.scale = v;
            syncUrl();
            redrawFn();
          }
        ),
        checkboxControl("95% CI bars", state.showCi, (c) => {
          state.showCi = c;
          syncUrl();
          redrawFn();
        }),
        checkboxControl("Frontier only", state.frontierOnly, (c) => {
          state.frontierOnly = c;
          syncUrl();
          redrawFn();
        }),
      ],
      renderPlot: (width) => {
        const theme = getPlotTheme();
        const rowsAll = curRows();
        const rows = state.frontierOnly ? rowsAll.filter((r) => r.is_frontier) : rowsAll;
        const frRows = rows.filter((r) => r.is_frontier);
        const nonFrRows = rows.filter((r) => !r.is_frontier);
        const fitCur = computeDoublingFit(rowsAll, state.windowMode);
        const fitFull = computeDoublingFit(rowsAll, "full");
        const isLog = state.scale === "log";

        const maxHi = Math.max(
          ...rows.map((r) => (state.showCi && Number.isFinite(r.ci_high) ? Math.min(r.ci_high, r.horizon_min * 6) : r.horizon_min)),
          1
        );
        const minLo = Math.min(
          ...rows.map((r) => (state.showCi && Number.isFinite(r.ci_low) && r.ci_low > 0 ? r.ci_low : r.horizon_min)),
          1
        );
        const ticks = horizonLogTicks(minLo, maxHi, 6);

        const marks = [
          Plot.gridY({ ticks: isLog ? ticks : undefined, stroke: theme.grid, strokeOpacity: 0.7 }),
          Plot.gridX({ stroke: theme.grid, strokeOpacity: 0.45 }),
        ];

        if (fitCur.curve.length) {
          marks.push(
            Plot.line(fitCur.curve, {
              x: "date",
              y: "y",
              stroke: theme.ink,
              strokeDasharray: "5,4",
              strokeWidth: 1.7,
              strokeOpacity: 0.7,
            })
          );
        }

        if (fitCur.doublingMo) {
          const callout =
            fitFull.doublingMo && state.windowMode !== "full"
              ? `Doubling (${fitCur.windowLabel}): ${fitCur.doublingMo.toFixed(1)} mo (R²=${fitCur.r2 ? fitCur.r2.toFixed(2) : "—"}) · Full span: ${fitFull.doublingMo.toFixed(1)} mo`
              : `Doubling (${fitCur.windowLabel}): ${fitCur.doublingMo.toFixed(1)} mo (R²=${fitCur.r2 ? fitCur.r2.toFixed(2) : "—"})`;
          marks.push(
            Plot.text([callout], {
              frameAnchor: "top-left",
              dx: 12,
              dy: 14,
              textAnchor: "start",
              fontSize: 11,
              fontWeight: 600,
              fill: theme.ink,
              stroke: theme.panel,
              strokeWidth: 3,
              paintOrder: "stroke",
            })
          );
        }

        if (state.showCi) {
          const ciRows = rows
            .filter((r) => Number.isFinite(r.ci_low) && Number.isFinite(r.ci_high) && r.ci_low > 0)
            .map((r) => ({ ...r, hiClip: Math.min(r.ci_high, maxHi * 1.45) }));
          if (ciRows.length) {
            marks.push(
              Plot.link(ciRows, {
                x1: "date",
                x2: "date",
                y1: "ci_low",
                y2: "hiClip",
                stroke: (d) => getLabColor(d.lab),
                strokeOpacity: 0.45,
                strokeWidth: 1.6,
              })
            );
          }
        }

        if (nonFrRows.length) {
          marks.push(
            Plot.dot(nonFrRows, {
              x: "date",
              y: "horizon_min",
              r: 4,
              fill: theme.panel,
              stroke: (d) => getLabColor(d.lab),
              strokeWidth: 1.5,
              tip: true,
              title: (d) =>
                `${d.model} (${d.lab})\nDate: ${d.dateStr}\nHorizon (${d.reliability}): ${fmtMinutes(d.horizon_min)}${
                  Number.isFinite(d.ci_low) ? `\n95% CI: ${fmtMinutes(d.ci_low)}–${fmtMinutes(d.ci_high)}` : ""
                }\nSource: ${d.source_name}${d.note ? `\n${d.note}` : ""}`,
            })
          );
        }

        if (frRows.length) {
          // Keep frontier model labels cleanly spaced (>= 34 days apart in dense clusters, always keeping first & last)
          const spacedFrLabels = [];
          let lastLblMs = -Infinity;
          for (let i = 0; i < frRows.length; i++) {
            const r = frRows[i];
            const ms = r.date.getTime();
            const isEdge = i === 0 || i === frRows.length - 1;
            if (isEdge || ms - lastLblMs >= 34 * 86400e3) {
              if (i === frRows.length - 1 && spacedFrLabels.length > 1 && ms - spacedFrLabels[spacedFrLabels.length - 1].date.getTime() < 28 * 86400e3) {
                spacedFrLabels.pop();
              }
              spacedFrLabels.push(r);
              lastLblMs = ms;
            }
          }
          marks.push(
            Plot.dot(frRows, {
              x: "date",
              y: "horizon_min",
              r: 5.2,
              fill: (d) => getLabColor(d.lab),
              stroke: theme.panel,
              strokeWidth: 1.3,
              tip: true,
              title: (d) =>
                `${d.model} (${d.lab}) · Frontier\nDate: ${d.dateStr}\nHorizon (${d.reliability}): ${fmtMinutes(d.horizon_min)}${
                  Number.isFinite(d.ci_low) ? `\n95% CI: ${fmtMinutes(d.ci_low)}–${fmtMinutes(d.ci_high)}` : ""
                }\nSource: ${d.source_name}${d.note ? `\n${d.note}` : ""}`,
            }),
            Plot.text(spacedFrLabels, {
              x: "date",
              y: "horizon_min",
              text: "model",
              dx: 8,
              dy: 2,
              textAnchor: "start",
              fontSize: 10,
              fontWeight: 500,
              fill: (d) => getLabColor(d.lab),
              stroke: theme.panel,
              strokeWidth: 3,
              paintOrder: "stroke",
            })
          );
        }

        return Plot.plot({
          width,
          height: 440,
          marginLeft: 66,
          marginRight: 165,
          marginTop: 18,
          marginBottom: 52,
          style: plotStyle(),
          x: { type: "utc", label: "Model release / evaluation date", labelAnchor: "center" },
          y: isLog
            ? { type: "log", domain: [Math.max(0.01, minLo * 0.65), maxHi * 1.5], axis: null }
            : {
                domain: [0, maxHi * 1.1],
                tickFormat: fmtMinutes,
                label: `Human-equivalent task horizon (${rowsAll[0].reliability})`,
                labelAnchor: "center",
              },
          // Explicit axis mark on the log scale: a y.tickFormat function leaves some of these ticks unlabelled.
          marks: isLog
            ? [
                Plot.axisY({
                  ticks,
                  text: fmtMinutes,
                  label: `Human-equivalent task horizon (${rowsAll[0].reliability}, log scale)`,
                  labelAnchor: "center",
                }),
                ...marks,
              ]
            : marks,
        });
      },
    });

    redrawFn = zoom.redraw;
    container.appendChild(zoom.element);
    return;
  }

  /* ------------------------------------------------------------------------
     DEFAULT FACET PANEL VIEW: 17 ALTERNATIVE TIME-HORIZON METRICS
     ------------------------------------------------------------------------ */
  let windowMode = ["12m", "2024", "full"].includes(params.win) ? params.win : "12m";
  let groupFilter = ["all", "frontier", "cross_domain"].includes(params.grp) ? params.grp : "all";
  let axesMode = ["shared", "shared_full", "free"].includes(params.axes) ? params.axes : "shared";

  const SHARED_X_2022 = [new Date("2022-01-01T00:00:00Z"), new Date("2027-01-01T00:00:00Z")];
  const SHARED_X_FULL = [new Date("2019-01-01T00:00:00Z"), new Date("2027-01-01T00:00:00Z")];
  const SHARED_Y_DOM = [0.008, 45000];
  const SHARED_Y_TICKS = [1 / 60, 1, 60, 1440, 10080];

  const host = el("div");
  const syncParams = () => {
    replaceParams({
      win: windowMode === "12m" ? "" : windowMode,
      grp: groupFilter === "all" ? "" : groupFilter,
      axes: axesMode === "shared" ? "" : axesMode,
    });
  };

  const renderPanelView = () => {
    host.innerHTML = "";
    const theme = getPlotTheme();

    // Compute doubling stats for all 17 metrics under the selected window
    const metricSummaries = metricIds.map((id) => {
      const seq = byMetric.get(id);
      const fr = seq.filter((r) => r.is_frontier);
      const latest = (fr.length ? fr : seq)[(fr.length ? fr : seq).length - 1];
      const fit = computeDoublingFit(seq, windowMode);
      return {
        id,
        name: seq[0].metric_name,
        group: seq[0].group,
        domain: seq[0].domain,
        reliability: seq[0].reliability,
        source_name: seq[0].source_name,
        n: seq.length,
        startStr: seq[0].dateStr.slice(0, 7),
        endStr: latest.dateStr.slice(0, 7),
        latestMin: latest.horizon_min,
        latestModel: latest.model,
        fit,
        seq,
      };
    });

    const visible = metricSummaries.filter((m) => groupFilter === "all" || m.group === groupFilter);

    // 1. Compact Doubling-Time Comparison Bar Chart across all visible metrics
    const barHost = el("div", { class: "figure-canvas" });
    const barItems = visible
      .filter((m) => Number.isFinite(m.fit.doublingMo))
      .sort((a, b) => a.fit.doublingMo - b.fit.doublingMo)
      .map((m) => ({
        label: m.name,
        id: m.id,
        mo: m.fit.doublingMo,
        win: m.fit.windowLabel,
        group: m.group,
        color: m.group === "frontier" ? "#2563eb" : "#0f766e",
        latest: fmtMinutes(m.latestMin),
        span: `${m.startStr}..${m.endStr}`,
      }));

    const summaryCard = el(
      "section",
      { class: "figure-frame", style: { marginBottom: "14px" } },
      el(
        "div",
        { class: "figure-head" },
        el("h2", {}, "Doubling Time Comparison Across Alternative Time-Horizon Metrics"),
        el(
          "span",
          { class: "figure-subtitle" },
          windowMode === "12m"
            ? "months per 2× (trailing 12 mo of each series; shorter = faster)"
            : windowMode === "2024"
            ? "months per 2× (2024+ frontier; shorter = faster)"
            : "months per 2× (full frontier span; shorter = faster)"
        )
      ),
      el(
        "div",
        { class: "pers-legend" },
        el("span", { class: "pers-legend-item" }, el("span", { class: "pers-swatch", style: { background: "#2563eb" } }), "Frontier Autonomous / R&D / Cyber (2024–2026)"),
        el("span", { class: "pers-legend-item" }, el("span", { class: "pers-swatch", style: { background: "#0f766e" } }), "Cross-Domain Suite (Coding, Math, Science, GUI, Robotics, FSD)")
      ),
      barHost
    );

    const makeCard = (m) => {
      const dtStr = Number.isFinite(m.fit.doublingMo) ? `${m.fit.doublingMo.toFixed(1)} mo doubling` : "n/a";
      const isShared = axesMode !== "free";
      const xDom = axesMode === "shared" ? SHARED_X_2022 : axesMode === "shared_full" ? SHARED_X_FULL : null;
      const preClipCount = xDom ? m.seq.filter((r) => r.date < xDom[0]).length : 0;

      return renderFacetCard({
        title: `${m.name} · ${dtStr}`,
        subtitle: [
          `${m.domain} · ${m.startStr}..${m.endStr} · fit: ${m.fit.windowLabel}${m.fit.r2 !== null ? ` (R²=${m.fit.r2.toFixed(2)})` : ""}`,
          caveatByMetric.has(m.id) ? el("span", { class: "fe-fail" }, ` ${caveatByMetric.get(m.id).label}.`) : "",
        ],
        badge: `→ ${fmtMinutes(m.latestMin)}`,
        badgeTone: m.group === "frontier" ? "live" : "",
        footerLeft: `${m.source_name} (n=${m.n}${preClipCount ? ` · ${preClipCount} pre-2022` : ""})`,
        footerRight: "Zoom →",
        onClick: () => navigate("benchmarks", "time-horizon", { metric: m.id, win: windowMode === "12m" ? "" : windowMode }),
        renderPlot: (width) => {
          const fr = m.seq.filter((r) => r.is_frontier);
          const nonFr = m.seq.filter((r) => !r.is_frontier);
          const frDots = xDom ? (fr.length ? fr : m.seq).filter((r) => r.date >= xDom[0]) : fr.length ? fr : m.seq;
          const nonFrDots = xDom ? nonFr.filter((r) => r.date >= xDom[0]) : nonFr;
          const yMin = Math.min(...m.seq.map((r) => r.horizon_min));
          const yMax = Math.max(...m.seq.map((r) => r.horizon_min));
          const yDom = isShared ? SHARED_Y_DOM : [Math.max(0.01, yMin * 0.65), yMax * 1.55];
          const ticks = isShared ? SHARED_Y_TICKS : horizonLogTicks(yMin, yMax, 4);
          const lineCol = m.group === "frontier" ? "#2563eb" : "#0f766e";

          return Plot.plot({
            width,
            height: 170,
            marginLeft: 44,
            marginRight: 10,
            marginTop: 8,
            marginBottom: 34,
            style: plotStyle(true),
            x: xDom
              ? {
                  type: "utc",
                  domain: xDom,
                  ticks:
                    axesMode === "shared"
                      ? [2022, 2023, 2024, 2025, 2026].map((y) => new Date(Date.UTC(y, 0, 1)))
                      : [2019, 2021, 2023, 2025].map((y) => new Date(Date.UTC(y, 0, 1))),
                  tickFormat: (d) => String(d.getUTCFullYear()),
                  label: null,
                  grid: true,
                }
              : { type: "utc", label: null, ticks: 4, grid: true },
            y: {
              type: "log",
              domain: yDom,
              axis: null,
            },
            marks: [
              Plot.gridY({ ticks }),
              Plot.axisY({ ticks, text: fmtMinutes, label: null }),
              m.fit.curve.length
                ? Plot.line(m.fit.curve, {
                    x: "date",
                    y: "y",
                    stroke: theme.ink,
                    strokeDasharray: "3,3",
                    strokeWidth: 1.2,
                    strokeOpacity: 0.65,
                    clip: true,
                  })
                : null,
              nonFrDots.length
                ? Plot.dot(nonFrDots, {
                    x: "date",
                    y: "horizon_min",
                    r: 2.3,
                    fill: theme.panel,
                    stroke: theme.muted,
                    strokeWidth: 1,
                    strokeOpacity: 0.72,
                    clip: true,
                    tip: true,
                    title: (d) => `${d.model} (${d.lab})\nDate: ${d.dateStr}\n${m.name}: ${fmtMinutes(d.horizon_min)}`,
                  })
                : null,
              Plot.line(fr.length ? fr : m.seq, {
                x: "date",
                y: "horizon_min",
                stroke: lineCol,
                strokeWidth: 1.9,
                clip: true,
              }),
              Plot.dot(frDots, {
                x: "date",
                y: "horizon_min",
                r: 3.1,
                fill: (d) => getLabColor(d.lab),
                stroke: theme.panel,
                strokeWidth: 0.8,
                clip: true,
                tip: true,
                title: (d) => `${d.model} (${d.lab} · frontier)\nDate: ${d.dateStr}\n${m.name}: ${fmtMinutes(d.horizon_min)}`,
              }),
            ].filter(Boolean),
          });
        },
      });
    };

    const frontierList = visible.filter((m) => m.group === "frontier");
    const crossList = visible.filter((m) => m.group === "cross_domain");
    const axisSubNote =
      axesMode === "shared"
        ? "shared axes (2022–2026 · 1s–7d log) for direct slope & level comparison"
        : axesMode === "shared_full"
          ? "shared full axes (2019–2026 · 1s–7d log)"
          : "independent per-panel axes";

    const overlaySet = groupFilter === "cross_domain" ? "cross_domain" : "frontier";
    const overlayHost = el("div", { class: "figure-canvas" });
    const openOverlay = () => navigate("benchmarks", "time-horizon", { metric: "overlay", ov: overlaySet === "frontier" ? "" : overlaySet });
    const overlayCard = el(
      "section",
      { class: "figure-frame", style: { marginBottom: "14px" } },
      el(
        "div",
        { class: "figure-head" },
        el("h2", {}, "Time Horizons Overlaid"),
        el(
          "span",
          { class: "figure-subtitle" },
          `${overlaySets[overlaySet].length} ${overlaySet === "frontier" ? "frontier autonomous, R&D and cyber" : "cross-domain"} metrics on one log axis · `,
          el(
            "a",
            {
              href: "#",
              onclick: (e) => {
                e.preventDefault();
                openOverlay();
              },
            },
            "Zoom →"
          )
        )
      ),
      renderHorizonOverlayKey(overlayCaveats(overlaySet)),
      overlayHost
    );
    host.appendChild(overlayCard);
    requestAnimationFrame(() => {
      const w = Math.max(520, Math.floor(overlayHost.clientWidth || 1080));
      overlayHost.replaceChildren(
        buildHorizonOverlayPlot({
          width: w,
          height: 440,
          metrics: overlayMetrics(overlaySet),
          xStart: axesMode === "shared" ? OVERLAY_X[2022] : null,
          caveatIds,
        }) || ""
      );
    });
    host.appendChild(summaryCard);
    if (frontierList.length) {
      host.appendChild(
        renderFacetGroup({
          title: "Frontier Autonomous, R&D & Cyber Time Horizons (2024–2026)",
          subtitle: `${frontierList.length} suites · ${axisSubNote} · click any panel to zoom`,
          gridClass: "facet-grid",
          items: frontierList.map(makeCard),
        })
      );
    }
    if (crossList.length) {
      host.appendChild(
        renderFacetGroup({
          title: "Cross-Domain Time Horizons (METR Cross-Domain Suite and Other Estimates)",
          subtitle: `${crossList.length} domains · ${axisSubNote}`,
          gridClass: "facet-grid",
          items: crossList.map(makeCard),
        })
      );
    }

    requestAnimationFrame(() => {
      const w = Math.max(520, Math.floor(barHost.clientWidth || 1080));
      const maxMo = Math.max(10, ...barItems.map((b) => b.mo)) * 1.16;
      const yOrder = barItems.map((b) => b.label);
      barHost.innerHTML = "";
      barHost.appendChild(
        Plot.plot({
          width: w,
          height: Math.max(220, barItems.length * 22 + 52),
          marginLeft: 235,
          marginRight: 118,
          marginTop: 10,
          marginBottom: 38,
          style: plotStyle(),
          x: { domain: [0, maxMo], label: "Doubling time (months — shorter = faster progress)", labelAnchor: "center", grid: true },
          y: { domain: yOrder, label: null },
          marks: [
            Plot.barX(barItems, {
              x: "mo",
              y: "label",
              fill: "color",
              fillOpacity: 0.85,
              tip: true,
              title: (d) => `${d.label}\nDoubling time (${d.win}): ${d.mo.toFixed(1)} months\nLatest frontier: ${d.latest} (${d.span})`,
            }),
            Plot.text(barItems, {
              x: "mo",
              y: "label",
              text: (d) => `${d.mo.toFixed(1)} mo (${d.win} · → ${d.latest})`,
              dx: 6,
              textAnchor: "start",
              fontSize: 10,
              fontWeight: 500,
              fill: theme.ink,
            }),
          ],
        })
      );
    });
  };

  const controlsBar = el(
    "div",
    { class: "zoom-chrome", style: { marginBottom: "10px" } },
    el(
      "div",
      { class: "zoom-chrome-left" },
      segmentedControl(
        "Axes",
        [
          { value: "shared", label: "Shared (2022–26)" },
          { value: "shared_full", label: "Shared (2019–26)" },
          { value: "free", label: "Free per panel" },
        ],
        axesMode,
        (v) => {
          axesMode = v;
          syncParams();
          renderPanelView();
        }
      ),
      segmentedControl(
        "Doubling window",
        [
          { value: "12m", label: "Trailing 12 mo" },
          { value: "2024", label: "2024+ frontier" },
          { value: "full", label: "Full span" },
        ],
        windowMode,
        (v) => {
          windowMode = v;
          syncParams();
          renderPanelView();
        }
      ),
      segmentedControl(
        "Suites",
        [
          { value: "all", label: `All ${metricIds.length} metrics` },
          { value: "frontier", label: `Frontier 2024–26 (${overlaySets.frontier.length})` },
          { value: "cross_domain", label: `Cross-Domain (${overlaySets.cross_domain.length})` },
        ],
        groupFilter,
        (v) => {
          groupFilter = v;
          syncParams();
          renderPanelView();
        }
      )
    )
  );

  container.append(controlsBar, host, renderLineageDrawer(meta, "metr-time-horizon"));
  renderPanelView();
}

/* ==========================================================================
   TAB 5: PERPLEXITY (SEPARATE Y-AXES FOR OPENAI, ANTHROPIC, AND OPEN-WEIGHT BPB)
   ========================================================================== */
async function renderPerplexityTab(container, params) {
  const [meta, rawOai, rawAnt, rawUe, eciModels] = await Promise.all([
    getMeta("perplexity-metrics"),
    loadCsv("perplexity-metrics", "data.csv", (r) => ({
      date: new Date(r.date + "T00:00:00Z"),
      dateStr: r.date,
      model: r.model,
      lab: normalizeLab(r.lab),
      series: r.series,
      method: r.measurement_type,
      ppl: Number(r.log_perplexity),
      is_internal: r.is_internal === "true",
      is_estimate: r.is_estimate === "true",
      note: r.note,
    })),
    loadCsv("perplexity-metrics", "anthropic_loss.csv", (r) => ({
      date: new Date(r.date + "T00:00:00Z"),
      dateStr: r.date,
      model: r.model,
      lab: "Anthropic",
      series_group: r.series_group,
      is_frontier: r.is_frontier === "true",
      is_internal: r.is_internal === "true",
      loss: Number(r.pretraining_loss),
      aeci: r.aeci ? Number(r.aeci) : null,
    })),
    loadCsv("perplexity-metrics", "open_weight_bpb.csv", (r) => ({
      date: new Date(r.date + "T00:00:00Z"),
      dateStr: r.date,
      model: r.model,
      hf_id: r.hf_id,
      lab: normalizeLab(r.lab),
      params_b: Number(r.params_b),
      size_tier: r.size_tier,
      bpb_all: Number(r.bpb_all),
      bpb_code: r.bpb_code ? Number(r.bpb_code) : NaN,
      bpb_stem: r.bpb_stem ? Number(r.bpb_stem) : NaN,
      bpb_text: r.bpb_text ? Number(r.bpb_text) : NaN,
      is_frontier_all: r.is_frontier_all === "true",
      is_frontier_7b9b: r.is_frontier_7b9b === "true",
    })),
    loadCsv("eci-frontier", "models.csv", parseModelRow),
  ]);

  const eciByKey = new Map(eciModels.map((m) => [canonicalModelKey(m.model), m.eci]));
  const oaiWithEci = rawOai.map((r) => {
    const k = canonicalModelKey(r.model.split("/")[0].trim());
    return { ...r, eci: eciByKey.has(k) ? eciByKey.get(k) : null };
  });

  const state = {
    invertY: params.inv === "1",
    showInternal: params.internal !== "0",
    showAnpi: params.anpi === "1",
    showTu: params.tu === "1",
    ueDomain: ["bpb_all", "bpb_code", "bpb_stem", "bpb_text"].includes(params.dom) ? params.dom : "bpb_all",
    ueSize: ["all", "7B–9B", "20B–36B"].includes(params.sz) ? params.sz : "all",
  };

  const syncUrl = () => {
    replaceParams({
      inv: state.invertY ? "1" : "",
      internal: state.showInternal ? "" : "0",
      anpi: state.showAnpi ? "1" : "",
      tu: state.showTu ? "1" : "",
      dom: state.ueDomain === "bpb_all" ? "" : state.ueDomain,
      sz: state.ueSize === "all" ? "" : state.ueSize,
    });
  };

  const UE_DOM_LABELS = {
    bpb_all: "All 15 domains avg (BPB)",
    bpb_code: "GitHub Code — 5 langs (BPB)",
    bpb_stem: "arXiv + bioRxiv STEM (BPB)",
    bpb_text: "Wikipedia + BBC News (BPB)",
  };

  const host = el("div");

  const renderAllPanels = () => {
    host.innerHTML = "";
    const theme = getPlotTheme();

    const oaiPlotHost = el("div", { class: "figure-canvas" });
    const antPlotHost = el("div", { class: "figure-canvas" });
    const uePlotHost = el("div", { class: "figure-canvas" });
    const oaiEciHost = el("div", { class: "figure-canvas" });
    const antAeciHost = el("div", { class: "figure-canvas" });

    const PANEL_H = 310;

    // Group 1: Pretraining Loss / Perplexity Over Time (3 equal-size panels in uniform 2-col grid)
    const oaiCard = el(
      "section",
      { class: "figure-frame" },
      el(
        "div",
        { class: "figure-head" },
        el("h2", {}, "OpenAI Pretraining Loss (+ Microsoft MAI)"),
        el("span", { class: "figure-subtitle" }, "nats/token · OpenAI codebase (−0.02/yr → −0.16/yr in 2026)")
      ),
      el(
        "div",
        { class: "pers-legend" },
        el("span", { class: "pers-legend-item" }, el("span", { class: "pers-swatch", style: { background: getLabColor("OpenAI") } }), "OpenAI direct"),
        el("span", { class: "pers-legend-item" }, el("span", { class: "pers-swatch", style: { background: getLabColor("Microsoft") } }), "Microsoft MAI"),
        el("span", { class: "pers-legend-item" }, el("span", { class: "pers-swatch hollow-dashed", style: { color: getLabColor("OpenAI") } }), "Unreleased internal")
      ),
      oaiPlotHost
    );

    const antCard = el(
      "section",
      { class: "figure-frame" },
      el(
        "div",
        { class: "figure-head" },
        el("h2", {}, "Anthropic Pretraining Loss (Dec 4, 2026)"),
        el("span", { class: "figure-subtitle" }, "Anthropic codebase loss (separate scale · −0.017/yr → −0.044/yr)")
      ),
      el(
        "div",
        { class: "pers-legend" },
        el("span", { class: "pers-legend-item" }, el("span", { class: "pers-swatch", style: { background: getLabColor("Anthropic") } }), "Lowest loss (released)"),
        el("span", { class: "pers-legend-item" }, el("span", { class: "pers-swatch hollow", style: { color: getLabColor("Anthropic") } }), "Other released"),
        el("span", { class: "pers-legend-item" }, el("span", { class: "pers-swatch hollow-dashed", style: { color: getLabColor("Anthropic") } }), "Unreleased internal (3)")
      ),
      antPlotHost
    );

    const ueCard = el(
      "section",
      { class: "figure-frame" },
      el(
        "div",
        { class: "figure-head" },
        el("h2", {}, "Open-Weight Compression Loss (UncheatableEval)"),
        el("span", { class: "figure-subtitle" }, "48 base models · Oct 2026 BPB · solid = ≤36B, dashed = 7B–9B")
      ),
      el(
        "div",
        { class: "pers-legend" },
        ...["Alibaba", "Google DeepMind", "Mistral", "Meta AI", "NVIDIA"].map((lab) =>
          el("span", { class: "pers-legend-item" }, el("span", { class: "pers-swatch", style: { background: getLabColor(lab) } }), lab === "Google DeepMind" ? "DeepMind" : lab)
        )
      ),
      uePlotHost
    );

    const ueFooterControls = el(
      "div",
      { class: "facet-group-footer" },
      segmentedControl(
        "Open-weight domain",
        [
          { value: "bpb_all", label: "All 15" },
          { value: "bpb_code", label: "GitHub Code" },
          { value: "bpb_stem", label: "arXiv STEM" },
          { value: "bpb_text", label: "Wiki + BBC" },
        ],
        state.ueDomain,
        (v) => {
          state.ueDomain = v;
          syncUrl();
          renderAllPanels();
        }
      ),
      segmentedControl(
        "Model size",
        [
          { value: "all", label: "All (1B–36B)" },
          { value: "7B–9B", label: "Fixed 7B–9B" },
          { value: "20B–36B", label: "20B–36B" },
        ],
        state.ueSize,
        (v) => {
          state.ueSize = v;
          syncUrl();
          renderAllPanels();
        }
      )
    );

    const timeGroup = renderFacetGroup({
      title: "Pretraining Loss & Perplexity Over Time",
      subtitle: "Separate y-axes per evaluation corpus (not directly comparable across corpora)",
      gridClass: "facet-grid-2",
      items: [oaiCard, antCard, ueCard],
      footer: ueFooterControls,
    });

    // Group 2: Pretraining Loss vs Capability (2 equal-size panels in identical 2-col grid)
    const oaiEciCard = el(
      "section",
      { class: "figure-frame" },
      el(
        "div",
        { class: "figure-head" },
        el("h2", {}, "OpenAI: Pretraining Loss vs Epoch ECI"),
        el("span", { class: "figure-subtitle" }, "o1/o3 RL jumps at flat base loss; 2026 drop lifts both")
      ),
      el(
        "div",
        { class: "pers-legend" },
        el("span", { class: "pers-legend-item" }, el("span", { class: "pers-swatch", style: { background: getLabColor("OpenAI") } }), "OpenAI released models matched to ECI")
      ),
      oaiEciHost
    );

    const antAeciCard = el(
      "section",
      { class: "figure-frame" },
      el(
        "div",
        { class: "figure-head" },
        el("h2", {}, "Anthropic: Pretraining Loss vs AECI"),
        el("span", { class: "figure-subtitle" }, "3.5 → 3.6 → 3.7 Sonnet: +10.5 AECI at identical 0.279 loss")
      ),
      el(
        "div",
        { class: "pers-legend" },
        el("span", { class: "pers-legend-item" }, el("span", { class: "pers-swatch", style: { background: getLabColor("Anthropic") } }), "Lowest loss"),
        el("span", { class: "pers-legend-item" }, el("span", { class: "pers-swatch hollow", style: { color: getLabColor("Anthropic") } }), "Other released"),
        el("span", { class: "pers-legend-item" }, el("span", { class: "pers-swatch hollow-dashed", style: { color: getLabColor("Anthropic") } }), "Unreleased internal")
      ),
      antAeciHost
    );

    const capGroup = renderFacetGroup({
      title: "Pretraining Loss vs Capability Indices",
      subtitle: "Rightward = lower pretraining loss; upward = higher composite benchmark score",
      gridClass: "facet-grid-2",
      items: [oaiEciCard, antAeciCard],
    });

    host.append(timeGroup, capGroup);

    requestAnimationFrame(() => {
      // Uniform panel width from the shared 2-column grid
      const wPanel = Math.max(420, Math.floor(oaiPlotHost.clientWidth || 560));

      // --- 1. OpenAI (+ Microsoft MAI) Panel ---
      const oaiVis = rawOai.filter((r) => {
        if (!state.showInternal && r.is_internal) return false;
        if (r.method === "anpi_proxy" && !state.showAnpi) return false;
        if (r.method === "tu_open_weight" && !state.showTu) return false;
        return true;
      });
      const oaiPub = oaiVis.filter((r) => r.series === "OpenAI" && !r.is_internal).sort((a, b) => a.date - b.date);
      const oaiIntl = oaiVis.filter((r) => r.series === "OpenAI" && r.is_internal);
      const msAll = oaiVis.filter((r) => r.series === "Microsoft").sort((a, b) => a.date - b.date);
      const estAll = oaiVis.filter((r) => r.is_estimate);
      const oaiKeyLabels = new Set(["GPT-3.5", "GPT-4", "GPT-4.5", "GPT-5 / 5.1", "GPT-5.5", "GPT-6 Astra", "GPT-6.2 Astra", "Internal model", "MAI-1 Base", "MAI-2 Base"]);

      oaiPlotHost.innerHTML = "";
      oaiPlotHost.appendChild(
        Plot.plot({
          width: wPanel,
          height: PANEL_H,
          marginLeft: 56,
          marginRight: 88,
          marginTop: 14,
          marginBottom: 52,
          style: plotStyle(),
          x: { type: "utc", domain: [new Date("2022-01-01T00:00:00Z"), new Date("2027-02-01T00:00:00Z")], label: "Release / evaluation date", labelAnchor: "center", grid: true },
          y: {
            domain: [0.7, 1.01],
            reverse: state.invertY,
            label: state.invertY ? "OpenAI code log-perplexity (up = lower)" : "OpenAI code log-perplexity (lower = better)",
            labelAnchor: "center",
            grid: true,
          },
          marks: [
            Plot.line(oaiPub, { x: "date", y: "ppl", stroke: getLabColor("OpenAI"), strokeWidth: 2.3 }),
            msAll.length >= 2
              ? Plot.line(msAll, { x: "date", y: "ppl", stroke: getLabColor("Microsoft"), strokeWidth: 1.7, strokeDasharray: "4,3" })
              : null,
            estAll.length
              ? Plot.dot(estAll, {
                  x: "date",
                  y: "ppl",
                  r: 3.5,
                  fill: theme.panel,
                  stroke: (d) => getLabColor(d.lab),
                  strokeWidth: 1.4,
                  tip: true,
                  title: (d) => `${d.model} (${d.series})\nDate: ${d.dateStr}\nEst. log-perplexity: ${d.ppl.toFixed(3)}\n${d.note}`,
                })
              : null,
            Plot.dot(
              oaiVis.filter((r) => !r.is_estimate && !r.is_internal),
              {
                x: "date",
                y: "ppl",
                r: 4.6,
                fill: (d) => getLabColor(d.lab),
                stroke: theme.panel,
                strokeWidth: 1.1,
                tip: true,
                title: (d) => `${d.model} (${d.lab})\nDate: ${d.dateStr}\nOpenAI-eval log-perplexity: ${d.ppl.toFixed(3)}${d.note ? `\n${d.note}` : ""}`,
              }
            ),
            Plot.dot(
              oaiVis.filter((r) => !r.is_estimate && r.is_internal),
              {
                x: "date",
                y: "ppl",
                r: 5.0,
                fill: theme.panel,
                stroke: (d) => getLabColor(d.lab),
                strokeWidth: 2,
                strokeDasharray: "2.5,1.8",
                tip: true,
                title: (d) => `${d.model} (${d.lab} · UNRELEASED)\nDate: ${d.dateStr}\nLog-perplexity: ${d.ppl.toFixed(3)}`,
              }
            ),
            Plot.text(
              [...oaiPub, ...oaiIntl, ...msAll].filter((d) => oaiKeyLabels.has(d.model)),
              {
                x: "date",
                y: "ppl",
                text: (d) => d.model.replace(" / 5.1", "").replace("Internal model", "Internal"),
                dx: 7,
                dy: -3,
                textAnchor: "start",
                fontSize: 9.5,
                fontWeight: 500,
                fill: (d) => getLabColor(d.lab),
                stroke: theme.panel,
                strokeWidth: 3,
                paintOrder: "stroke",
              }
            ),
          ].filter(Boolean),
        })
      );

      // --- 2. Anthropic Pretraining Loss Panel (separate y-axis 0.22..0.32!) ---
      const antVis = rawAnt.filter((r) => state.showInternal || !r.is_internal);
      const antFr = antVis.filter((r) => r.is_frontier).sort((a, b) => a.date - b.date);
      const antOther = antVis.filter((r) => !r.is_frontier && !r.is_internal);
      const antIntl = antVis.filter((r) => r.is_internal);
      const antKeyLabels = new Set(["Claude 1", "Claude 3 Opus", "3.5 Sonnet", "3.7 Sonnet", "Opus 4", "Opus 4.5", "Mythos Preview", "Fable 5.2", "Internal model Nov 2026"]);
      const antCol = getLabColor("Anthropic");

      antPlotHost.innerHTML = "";
      antPlotHost.appendChild(
        Plot.plot({
          width: wPanel,
          height: PANEL_H,
          marginLeft: 56,
          marginRight: 92,
          marginTop: 14,
          marginBottom: 52,
          style: plotStyle(),
          x: { type: "utc", domain: [new Date("2023-01-01T00:00:00Z"), new Date("2027-02-01T00:00:00Z")], label: "Release / evaluation date", labelAnchor: "center", grid: true },
          y: {
            domain: [0.218, 0.32],
            reverse: state.invertY,
            label: state.invertY ? "Anthropic codebase loss (up = lower)" : "Anthropic codebase loss (lower = better)",
            labelAnchor: "center",
            grid: true,
          },
          marks: [
            Plot.line(antFr, { x: "date", y: "loss", stroke: antCol, strokeWidth: 2.3 }),
            antOther.length
              ? Plot.dot(antOther, {
                  x: "date",
                  y: "loss",
                  r: 3.8,
                  fill: theme.panel,
                  stroke: antCol,
                  strokeWidth: 1.4,
                  strokeOpacity: 0.72,
                  tip: true,
                  title: (d) => `${d.model} (Anthropic · ${d.series_group})\nDate: ${d.dateStr}\nLoss: ${d.loss.toFixed(3)}${d.aeci ? `\nAECI: ${d.aeci.toFixed(1)}` : ""}`,
                })
              : null,
            Plot.dot(antFr, {
              x: "date",
              y: "loss",
              r: 4.7,
              fill: antCol,
              stroke: theme.panel,
              strokeWidth: 1.1,
              tip: true,
              title: (d) => `${d.model} (Anthropic · lowest loss so far)\nDate: ${d.dateStr}\nLoss: ${d.loss.toFixed(3)}${d.aeci ? `\nAECI: ${d.aeci.toFixed(1)}` : ""}`,
            }),
            antIntl.length
              ? Plot.dot(antIntl, {
                  x: "date",
                  y: "loss",
                  r: 5.0,
                  fill: theme.panel,
                  stroke: antCol,
                  strokeWidth: 2,
                  strokeDasharray: "2.5,1.8",
                  tip: true,
                  title: (d) => `${d.model} (UNRELEASED)\nDate: ${d.dateStr}\nLoss: ${d.loss.toFixed(3)}${d.aeci ? `\nAECI: ${d.aeci.toFixed(1)}` : ""}`,
                })
              : null,
            Plot.text(
              [...antFr, ...antIntl].filter((d) => antKeyLabels.has(d.model)),
              {
                x: "date",
                y: "loss",
                text: (d) => d.model.replace("Internal model ", "Internal "),
                dx: 7,
                dy: -3,
                textAnchor: "start",
                fontSize: 9.5,
                fontWeight: 500,
                fill: antCol,
                stroke: theme.panel,
                strokeWidth: 3,
                paintOrder: "stroke",
              }
            ),
          ].filter(Boolean),
        })
      );

      // --- 3. Open-Weight Apples-to-Apples BPB (UncheatableEval 2026-10) ---
      const domKey = state.ueDomain;
      const ueVis = rawUe
        .filter((r) => Number.isFinite(r[domKey]) && (state.ueSize === "all" || r.size_tier === state.ueSize))
        .sort((a, b) => a.date - b.date);

      // Compute dynamic running-min frontier for the selected domain (overall + fixed 7B-9B)
      const calcMinFrontier = (arr) => {
        let best = Infinity;
        const out = [];
        for (const r of arr) {
          if (r[domKey] < best) {
            best = r[domKey];
            out.push(r);
          }
        }
        return out;
      };
      const frOverall = calcMinFrontier(ueVis);
      const fr7b = calcMinFrontier(rawUe.filter((r) => r.size_tier === "7B–9B" && Number.isFinite(r[domKey])).sort((a, b) => a.date - b.date));

      const yVals = ueVis.map((r) => r[domKey]);
      const yMin = Math.min(...yVals) - 0.025;
      const yMax = Math.max(...yVals) + 0.025;
      const maxDateMs = Math.max(...ueVis.map((r) => r.date.getTime()));
      const lblDate = new Date(maxDateMs + 18 * 86400e3);

      // Concise end-of-frontier labels sized for half-width panel
      const ueEndLabels = [];
      if (frOverall.length) {
        const last = frOverall[frOverall.length - 1];
        ueEndLabels.push({
          x: last.date,
          y: last[domKey],
          yLbl: last[domKey],
          color: theme.ink,
          text: state.ueSize === "all" ? `≤36B (${last[domKey].toFixed(3)})` : `${state.ueSize} (${last[domKey].toFixed(3)})`,
        });
      }
      if (state.ueSize === "all" && fr7b.length) {
        const last7 = fr7b[fr7b.length - 1];
        ueEndLabels.push({
          x: last7.date,
          y: last7[domKey],
          yLbl: last7[domKey],
          color: "#0f766e",
          text: `7B–9B (${last7[domKey].toFixed(3)})`,
        });
      }
      if (ueEndLabels.length === 2 && Math.abs(ueEndLabels[0].yLbl - ueEndLabels[1].yLbl) < (yMax - yMin) * 0.11) {
        ueEndLabels[1].yLbl = ueEndLabels[0].yLbl + (yMax - yMin) * 0.11;
      }

      // Thin closely clustered frontier labels (< 150d apart) so adjacent models never collide at uniform width
      const ueFrLabels = [];
      for (const r of frOverall) {
        if (ueFrLabels.length && r.date.getTime() - ueFrLabels[ueFrLabels.length - 1].date.getTime() < 150 * 86400e3) {
          ueFrLabels[ueFrLabels.length - 1] = r;
        } else {
          ueFrLabels.push(r);
        }
      }

      uePlotHost.innerHTML = "";
      uePlotHost.appendChild(
        Plot.plot({
          width: wPanel,
          height: PANEL_H,
          marginLeft: 56,
          marginRight: 108,
          marginTop: 14,
          marginBottom: 52,
          style: plotStyle(),
          x: {
            type: "utc",
            domain: [new Date("2023-06-01T00:00:00Z"), new Date(maxDateMs + 28 * 86400e3)],
            label: "Open-weight base model release date",
            labelAnchor: "center",
            grid: true,
          },
          y: {
            domain: [yMin, yMax],
            reverse: state.invertY,
            label: `${UE_DOM_LABELS[domKey]} (${state.invertY ? "up = lower" : "lower = better"})`,
            labelAnchor: "center",
            grid: true,
          },
          marks: [
            Plot.dot(ueVis, {
              x: "date",
              y: domKey,
              r: 3.6,
              fill: (d) => getLabColor(d.lab),
              fillOpacity: 0.72,
              stroke: theme.panel,
              strokeWidth: 0.9,
              tip: true,
              title: (d) =>
                `${d.model} (${d.lab}, ${d.params_b.toFixed(1)}B · ${d.size_tier})\nRelease: ${d.dateStr}\n${UE_DOM_LABELS[domKey]}: ${d[domKey].toFixed(4)} BPB\nAll-15 avg: ${d.bpb_all.toFixed(4)} · Code: ${d.bpb_code.toFixed(4)} · STEM: ${d.bpb_stem.toFixed(4)}`,
            }),
            state.ueSize === "all" && fr7b.length >= 2
              ? Plot.line(fr7b, { x: "date", y: domKey, stroke: "#0f766e", strokeWidth: 2, strokeDasharray: "5,3" })
              : null,
            frOverall.length >= 2
              ? Plot.line(frOverall, { x: "date", y: domKey, stroke: theme.ink, strokeWidth: 2.3 })
              : null,
            Plot.dot(frOverall, {
              x: "date",
              y: domKey,
              r: 4.6,
              fill: (d) => getLabColor(d.lab),
              stroke: theme.ink,
              strokeWidth: 1.2,
            }),
            Plot.text(ueFrLabels, {
              x: "date",
              y: domKey,
              text: (d) => d.model.replace("-Base", "").replace("-2503", "").replace("-2407", "").replace("-hf", "").replace("-pt", ""),
              dx: 5,
              dy: 11,
              textAnchor: "start",
              fontSize: 9,
              fontWeight: 500,
              fill: theme.ink,
              stroke: theme.panel,
              strokeWidth: 3,
              paintOrder: "stroke",
            }),
            Plot.link(ueEndLabels, {
              x1: "x",
              y1: "y",
              x2: () => lblDate,
              y2: "yLbl",
              stroke: "color",
              strokeOpacity: 0.45,
              strokeWidth: 1.1,
              strokeDasharray: "2,2",
            }),
            Plot.text(ueEndLabels, {
              x: () => lblDate,
              y: "yLbl",
              text: "text",
              dx: 4,
              textAnchor: "start",
              fontSize: 10,
              fontWeight: 600,
              fill: "color",
              stroke: theme.panel,
              strokeWidth: 3,
              paintOrder: "stroke",
            }),
          ].filter(Boolean),
        })
      );

      // --- 4A. OpenAI Loss vs Epoch ECI ---
      const oaiMatched = oaiWithEci.filter((r) => r.series === "OpenAI" && r.eci !== null && !r.is_internal);
      oaiEciHost.innerHTML = "";
      oaiEciHost.appendChild(
        Plot.plot({
          width: wPanel,
          height: PANEL_H,
          marginLeft: 56,
          marginRight: 95,
          marginTop: 14,
          marginBottom: 52,
          style: plotStyle(),
          x: { reverse: true, label: "OpenAI code log-perplexity (right = lower loss)", labelAnchor: "center", grid: true },
          y: { label: "Epoch ECI score", labelAnchor: "center", grid: true },
          marks: [
            Plot.line(oaiMatched, { x: "ppl", y: "eci", stroke: getLabColor("OpenAI"), strokeWidth: 1.6, strokeOpacity: 0.45 }),
            Plot.dot(oaiMatched, {
              x: "ppl",
              y: "eci",
              r: 4.8,
              fill: getLabColor("OpenAI"),
              stroke: theme.panel,
              strokeWidth: 1.1,
              tip: true,
              title: (d) => `${d.model} (${d.dateStr})\nOpenAI log-perplexity: ${d.ppl.toFixed(3)}\nEpoch ECI: ${d.eci.toFixed(1)}`,
            }),
            Plot.text(oaiMatched, {
              x: "ppl",
              y: "eci",
              text: (d) => d.model.replace(" / 5.1", ""),
              dx: 7,
              dy: -2,
              textAnchor: "start",
              fontSize: 9.5,
              fill: getLabColor("OpenAI"),
              stroke: theme.panel,
              strokeWidth: 3,
              paintOrder: "stroke",
            }),
          ],
        })
      );

      // --- 4B. Anthropic Loss vs AECI ---
      const antMatched = antVis.filter((r) => r.aeci !== null);
      const antMFr = antMatched.filter((r) => r.is_frontier);
      const antMOth = antMatched.filter((r) => !r.is_frontier && !r.is_internal);
      const antMIntl = antMatched.filter((r) => r.is_internal);
      const antCapLabels = new Set(["Claude 2", "Claude 3 Opus", "3.5 Sonnet", "3.7 Sonnet", "Opus 4", "Opus 4.5", "Opus 4.6", "Fable 5", "Fable 5.2", "Internal model Nov 2026"]);

      antAeciHost.innerHTML = "";
      antAeciHost.appendChild(
        Plot.plot({
          width: wPanel,
          height: PANEL_H,
          marginLeft: 56,
          marginRight: 112,
          marginTop: 14,
          marginBottom: 52,
          style: plotStyle(),
          x: { reverse: true, label: "Anthropic codebase loss (right = lower loss)", labelAnchor: "center", grid: true },
          y: { label: "Anthropic AECI score", labelAnchor: "center", grid: true },
          marks: [
            Plot.line(antMFr, { x: "loss", y: "aeci", stroke: antCol, strokeWidth: 1.6, strokeOpacity: 0.45 }),
            antMOth.length
              ? Plot.dot(antMOth, {
                  x: "loss",
                  y: "aeci",
                  r: 3.8,
                  fill: theme.panel,
                  stroke: antCol,
                  strokeWidth: 1.4,
                  strokeOpacity: 0.72,
                  tip: true,
                  title: (d) => `${d.model} (${d.dateStr})\nAnthropic loss: ${d.loss.toFixed(3)}\nAECI: ${d.aeci.toFixed(1)}`,
                })
              : null,
            Plot.dot(antMFr, {
              x: "loss",
              y: "aeci",
              r: 4.8,
              fill: antCol,
              stroke: theme.panel,
              strokeWidth: 1.1,
              tip: true,
              title: (d) => `${d.model} (${d.dateStr})\nAnthropic loss: ${d.loss.toFixed(3)}\nAECI: ${d.aeci.toFixed(1)}`,
            }),
            antMIntl.length
              ? Plot.dot(antMIntl, {
                  x: "loss",
                  y: "aeci",
                  r: 5.0,
                  fill: theme.panel,
                  stroke: antCol,
                  strokeWidth: 2,
                  strokeDasharray: "2.5,1.8",
                  tip: true,
                  title: (d) => `${d.model} (UNRELEASED)\nAnthropic loss: ${d.loss.toFixed(3)}\nAECI: ${d.aeci.toFixed(1)}`,
                })
              : null,
            Plot.text(
              antMatched.filter((d) => antCapLabels.has(d.model)),
              {
                x: "loss",
                y: "aeci",
                text: (d) => d.model.replace("Internal model ", "Internal "),
                dx: 7,
                dy: -2,
                textAnchor: "start",
                fontSize: 9.5,
                fill: antCol,
                stroke: theme.panel,
                strokeWidth: 3,
                paintOrder: "stroke",
              }
            ),
          ].filter(Boolean),
        })
      );
    });
  };

  const topControls = el(
    "div",
    { class: "zoom-chrome", style: { marginBottom: "10px" } },
    el(
      "div",
      { class: "zoom-chrome-left" },
      checkboxControl("Invert Y (up = lower loss)", state.invertY, (c) => {
        state.invertY = c;
        syncUrl();
        renderAllPanels();
      }),
      checkboxControl("Unreleased internal models", state.showInternal, (c) => {
        state.showInternal = c;
        syncUrl();
        renderAllPanels();
      }),
      checkboxControl("ANPI proxy (on OpenAI panel)", state.showAnpi, (c) => {
        state.showAnpi = c;
        syncUrl();
        renderAllPanels();
      }),
      checkboxControl("Tu open-weight bridge (on OpenAI panel)", state.showTu, (c) => {
        state.showTu = c;
        syncUrl();
        renderAllPanels();
      })
    )
  );

  container.append(topControls, host,
    renderProvenance({ datasetId: "perplexity-metrics", meta, sources: [], provenance: { choices: [
      { label: "OpenAI", files: ["perplexity.json"], outputs: ["data.csv"] },
      { label: "Anthropic", files: ["anthropic_pacing.html"], outputs: ["anthropic_loss.csv"] },
      { label: "Open weights", files: ["uncheatable_eval_2026_10.json"], outputs: ["open_weight_bpb.csv"] },
    ] } }), renderLineageDrawer(meta, "perplexity-metrics"));
  renderAllPanels();
}

export const benchmarksDashboard = {
  id: "benchmarks",
  label: "Benchmarks",
  description: "Aggregate and benchmark-level model capability series (ECI log-odds, composite indices, time horizons, facets, run costs, inference scaling, swarm scaling, perplexity).",
  defaultTab: "eci",
  tabs: [
    { id: "eci", label: "ECI Log-Odds", kind: "zoom", render: renderEciTab },
    { id: "indices", label: "Composite Indices", kind: "zoom", render: renderIndicesTab },
    { id: "time-horizon", label: "Time Horizon", kind: "facet", render: renderTimeHorizonTab },
    { id: "facets", label: "All Benchmarks", kind: "facet", render: renderBenchmarkFacets },
    { id: "costs", label: "Cost & Tokens", kind: "facet", render: renderCostTab },
    { id: "scaling", label: "Inference Scaling", kind: "facet", render: renderInferenceScalingTab },
    { id: "swarm", label: "Swarm Scaling", kind: "facet", render: renderSwarmScalingTab },
    { id: "perplexity", label: "Perplexity", kind: "facet", render: renderPerplexityTab },
  ],
};

const indexInputs = [
  { label: "ECI", dataset: "eci-frontier", files: ["eci_scores.csv"], intermediate: ["models.csv"] },
  { label: "AECI", files: ["anthropic_pacing.html"] },
  { label: "OCI", files: ["openai_jagged.html"] },
  { label: "GCI v2", files: ["gemini_4_carbon.pdf"] },
  { label: "GCI v1", files: ["gemini_4_argon.pdf"] },
  { label: "MCI", files: ["metr_mci.json"] },
];
