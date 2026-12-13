import * as Plot from "@observablehq/plot";
import {
  checkboxControl,
  el,
  renderFacetCard,
  renderFacetGrid,
  renderPlaceholderZoom,
  renderZoomFrame,
  segmentedControl,
  selectControl,
} from "../components.js";
import { getMeta, loadCsv } from "../data.js";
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
const logitToEci = (z) => ECI_MID + z / ECI_MEDIAN_SLOPE;

const INDEX_META = Object.freeze({
  ECI:  { label: "ECI (Epoch)",      color: "#1d2433", darkColor: "#f3f4f6", nativeUnit: "ECI pts" },
  AECI: { label: "AECI (Anthropic)", color: "#d96b27", darkColor: "#f59e0b", nativeUnit: "AECI pts" },
  OCI:  { label: "OCI (OpenAI)",     color: "#10a37f", darkColor: "#34d399", nativeUnit: "OECI pts" },
  GCI:  { label: "GCI v2 (Google)",  color: "#2563eb", darkColor: "#60a5fa", nativeUnit: "GCI v2 pts" },
  MCI:  { label: "MCI (METR)",       color: "#7c3aed", darkColor: "#a78bfa", nativeUnit: "MCI pts" },
});
const MAIN_INDICES = ["ECI", "AECI", "OCI", "GCI", "MCI"];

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
      scale: state.singleOnly && state.scale !== "logodds" ? state.scale : "",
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

  const scaleWrap = el("span", { style: { display: state.singleOnly ? "inline-flex" : "none" } });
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
          scaleWrap.style.display = "none";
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
      scaleWrap.style.display = state.singleOnly ? "inline-flex" : "none";
      syncUrl();
      redrawFn();
    }),
    scaleWrap,
  ];

  const zoom = renderZoomFrame({
    title: "ECI & Individual Benchmarks (Log-Odds)",
    subtitle:
      "Individual benchmark lines across frontier record-setting models plotted on a percentage-labeled log-odds axis (left), alongside the bold slope-matched aggregate ECI frontier (right, 0.117 logits/ECI pt). Click a domain pill to isolate an area; select a benchmark to highlight.",
    datasetId: "eci-frontier",
    primaryFile: "models.csv",
    meta,
    controls,
    legendNode: legendWrap,
    footnote: "Slope-matched: 10 ECI pts = 1.17 logits",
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
            ? { label: `${state.bench} — accuracy (log-odds)`, ticks: logitTicks(false, yMin, yMax), tickFormat: fmtLogitPct }
            : { label: `${state.bench} — accuracy (%)`, domain: [0, 100], tickFormat: (v) => `${v}%` };

        return Plot.plot({
          width,
          height: 440,
          marginLeft: 54,
          marginRight: 20,
          marginTop: 14,
          marginBottom: 34,
          style: plotStyle(),
          x: { type: "utc", label: "Model release date" },
          y: yAxis,
          marks: [
            Plot.gridY({ stroke: theme.grid, strokeOpacity: 0.7 }),
            Plot.gridX({ stroke: theme.grid, strokeOpacity: 0.4 }),
            state.scale === "logodds" ? Plot.ruleY([0], { stroke: theme.muted, strokeDasharray: "3,3", strokeOpacity: 0.5 }) : null,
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
      const poolModels = models.filter((m) => m.date >= minDate && (state.lab === "All" || m.lab === state.lab));
      const frontier = computeFrontier(poolModels, "eci");
      const globalFrontier = state.lab !== "All" ? computeFrontier(models.filter((m) => m.date >= minDate), "eci") : null;
      const frontierNames = new Set(frontier.map((m) => m.model));

      const benchPts = scores
        .filter((s) => frontierNames.has(s.model) && state.activeAreas.has(s.area))
        .map((s) => ({
          ...s,
          yLogit: logit(s.score, 0.01),
          isHL: state.bench && s.benchmark === state.bench,
        }))
        .sort((a, b) => a.date - b.date);

      const bgPts = state.bench ? benchPts.filter((d) => !d.isHL) : benchPts;
      const hlPts = state.bench ? benchPts.filter((d) => d.isHL) : [];

      const yDomain = [-4.8, 5.0];
      const eciTicks = [100, 110, 120, 130, 140, 150, 160, 170, 175];
      const eciColor = state.lab === "All" ? theme.ink : getLabColor(state.lab);

      const marks = [
        Plot.gridY({ stroke: theme.grid, strokeOpacity: 0.65, ticks: logitTicks(false, -4.7, 4.7) }),
        Plot.gridX({ stroke: theme.grid, strokeOpacity: 0.4 }),
        Plot.ruleY([0], { stroke: theme.muted, strokeDasharray: "2,3", strokeOpacity: 0.45 }),
        Plot.axisY({
          anchor: "left",
          ticks: logitTicks(false, -4.7, 4.7),
          tickFormat: fmtLogitPct,
          label: "Benchmark score (log-odds scale)",
        }),
        Plot.axisY({
          anchor: "right",
          ticks: eciTicks.map(eciToLogit),
          tickFormat: (z) => String(Math.round(logitToEci(z))),
          label: "Aggregate ECI",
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
            y: (d) => eciToLogit(d.eci),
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
            y1: (d) => eciToLogit(d.eci_lo),
            y2: (d) => eciToLogit(d.eci_hi),
            fill: eciColor,
            fillOpacity: 0.11,
          })
        );
      }

      // Bold aggregate ECI frontier line & model dots
      marks.push(
        Plot.line(frontier, {
          x: "date",
          y: (d) => eciToLogit(d.eci),
          stroke: eciColor,
          strokeWidth: 3.3,
        }),
        Plot.dot(frontier, {
          x: "date",
          y: (d) => eciToLogit(d.eci),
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
        marginLeft: 56,
        marginRight: 52,
        marginTop: 14,
        marginBottom: 34,
        style: plotStyle(),
        x: { type: "utc", label: "Model release date" },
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
    const key = canonicalModelKey(r.model);
    if (eciMap.has(key)) pairs.push([r.score, eciMap.get(key)]);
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
  };

  const alignScore = (r, forceOls = false) => {
    if (r.index === "GCI" || r.index === "MCI" || forceOls) {
      const f = olsFits[r.index] || { a: 0, b: 1 };
      return f.a + f.b * r.score;
    }
    return r.score; // ECI, AECI, OCI share Epoch's 130/150 anchor scale
  };

  // Pre-index canonical rows by (index, key) for fast pairwise joins
  const byIndexKey = new Map();
  for (const idx of MAIN_INDICES) {
    const m = new Map();
    for (const r of allRows) {
      if (r.index !== idx) continue;
      const k = canonicalModelKey(r.model);
      // Prefer non-internal if duplicate key exists
      if (!m.has(k) || (!r.is_internal && m.get(k).is_internal)) {
        m.set(k, r);
      }
    }
    byIndexKey.set(idx, m);
  }

  const state = {
    scale: ["aligned", "eci-native"].includes(params.scale) ? params.scale : "aligned",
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
  const rebuildLegend = () => {
    legendWrap.innerHTML = "";
    const visibleList = state.scale === "eci-native" ? ["ECI", "AECI", "OCI"] : MAIN_INDICES;
    legendWrap.appendChild(
      el(
        "div",
        { class: "legend-row" },
        visibleList.map((idx) => {
          const on = state.active.has(idx);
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
            el("span", { class: "swatch", style: { background: getIndexColor(idx) } }),
            INDEX_META[idx].label
          );
        })
      )
    );
  };
  rebuildLegend();

  const zoom = renderZoomFrame({
    title: "Composite Capability Indices: ECI · AECI · OCI · GCI · MCI",
    subtitle: `Epoch ECI, Anthropic AECI, OpenAI OCI (OECI), Google DeepMind GCI v2 (OLS-aligned via ${olsFits.GCI.n} shared Gemini models), and METR MCI (OLS-aligned via ${olsFits.MCI.n} shared models). Scroll below for pairwise index scatters, acceleration comparison (Q1), own-lab level bias (Q2), and own-lab acceleration drift (Q3).`,
    datasetId: "capability-indices",
    primaryFile: "data.csv",
    meta,
    legendNode: legendWrap,
    footnote: "Hollow diamonds = unreleased internal models",
    controls: [
      segmentedControl(
        "Scale",
        [
          { value: "aligned", label: "ECI-aligned (all 5)" },
          { value: "eci-native", label: "Native ECI-scale (ECI/AECI/OCI)" },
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
          yPlot: state.scale === "aligned" ? alignScore(r) : r.score,
        }));

      const marks = [
        Plot.gridY({ stroke: theme.grid, strokeOpacity: 0.7 }),
        Plot.gridX({ stroke: theme.grid, strokeOpacity: 0.45 }),
      ];

      if (state.showPiecewise) {
        const splitDate = new Date(Date.UTC(Math.floor(state.splitYear), Math.round((state.splitYear % 1) * 12), 1));
        marks.push(
          Plot.ruleX([splitDate], { stroke: theme.muted, strokeDasharray: "4,4", strokeOpacity: 0.65 })
        );
      }

      const endLabels = [];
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
        const pub = subset.filter((r) => !r.is_internal);
        const intl = subset.filter((r) => r.is_internal);
        const fr = computeFrontier(state.includeInternal ? subset : pub, "yPlot");
        const pts = state.frontierOnly ? fr : pub;

        marks.push(
          Plot.line(fr, {
            x: "date",
            y: "yPlot",
            stroke: color,
            strokeWidth: idx === "ECI" ? 2.8 : 2.1,
            strokeOpacity: state.showPiecewise ? 0.35 : 0.9,
          }),
          Plot.dot(pts, {
            x: "date",
            y: "yPlot",
            fill: color,
            stroke: theme.bg,
            strokeWidth: 0.9,
            r: idx === "ECI" ? 4.0 : 3.6,
            tip: true,
            title: (d) =>
              `${INDEX_META[d.index].label} — ${d.model} (${d.lab})\nDate: ${d.dateStr}\nNative score: ${d.score.toFixed(2)}${
                d.index === "GCI" || d.index === "MCI" ? `\nECI-aligned: ${d.yPlot.toFixed(1)}` : ""
              }\nSource: ${d.source}`,
          })
        );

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
          const text =
            state.showPiecewise && postSlopeVal !== null
              ? `${INDEX_META[idx].label} (${postSlopeVal.toFixed(1)}/yr)`
              : INDEX_META[idx].label;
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
              symbol: "diamond",
              fill: theme.bg,
              stroke: color,
              strokeWidth: 1.8,
              r: 5,
              tip: true,
              title: (d) =>
                `${INDEX_META[d.index].label} (INTERNAL) — ${d.model}\nDate: ${d.dateStr}\nScore: ${d.score.toFixed(1)}\nSource: ${d.source}`,
            })
          );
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

      return Plot.plot({
        width,
        height: 410,
        marginLeft: 52,
        marginRight: state.showPiecewise ? 188 : 148,
        marginTop: 18,
        marginBottom: 40,
        style: plotStyle(),
        x: { type: "utc", domain: [minDate, new Date(maxDateMs + 42 * 86400e3)], label: "Model release / evaluation date" },
        y: {
          label: state.scale === "aligned" ? "Capability score (ECI-aligned scale)" : "Capability score (native ECI scale)",
        },
        marks,
      });
    },
  });

  redrawMain = zoom.redraw;
  container.appendChild(zoom.element);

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
          x: { domain: [lo, hi], label: "Epoch ECI score", grid: true, ticks: 5 },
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
        marginLeft: 56,
        marginRight: 28,
        marginTop: 18,
        marginBottom: 42,
        style: plotStyle(),
        x: { domain: [lo, hi], label: `${INDEX_META[state.scatterX].label} (ECI-aligned)`, grid: true },
        y: { domain: [lo, hi], label: `${INDEX_META[state.scatterY].label} (ECI-aligned)`, grid: true },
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
          x: { domain: [0, Math.ceil(q1Max / 5) * 5 + 4], label: "Frontier pace (ECI-aligned pts/yr)", grid: true },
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
          x: { domain: [-q2Abs, q2Abs], label: `Mean (Index − ECI) in ECI pts (${useOls ? "OLS-aligned" : "native ECI-anchor"})`, grid: true },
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
          marginBottom: 42,
          style: plotStyle(),
          fx: { domain: q3Indices.map((i) => q3PanelNames[i]), label: null, padding: 0.08 },
          x: { type: "utc", label: "Model release date", grid: true, ticks: 4 },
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
        if (idx === "GCI" || idx === "MCI") state.scale = "aligned";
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
              r: 2.5,
              fillOpacity: 0.8,
            }),
          ],
        });
      },
    });
  });

  container.appendChild(el("div", { class: "facet-section-title" }, "Individual indices on native scales"));
  container.appendChild(renderFacetGrid(nativeCards));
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

  const renderGrid = () => {
    gridHost.innerHTML = "";
    const filtered = allBenchEntries
      .filter(([, rows]) => selectedArea === "All" || rows[0].area === selectedArea)
      .slice(0, 18);

    const cards = filtered.map(([bname, rows]) => {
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
                r: 2.3,
                fillOpacity: 0.65,
              }),
            ].filter(Boolean),
          });
        },
      });
    });

    gridHost.appendChild(renderFacetGrid(cards));
  };

  const controlsBar = el(
    "div",
    { class: "zoom-chrome", style: { marginBottom: "10px" } },
    el(
      "div",
      { class: "zoom-chrome-left" },
      selectControl("Domain", areas, selectedArea, (val) => {
        selectedArea = val;
        syncFacetParams();
        renderGrid();
      }),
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
      `Showing top 18 of ${allBenchEntries.length} benchmarks from /datasets/eci-frontier/scores.csv. Click any card to zoom.`
    )
  );
  renderGrid();
}

function fmtMinutes(m) {
  if (!Number.isFinite(m) || m <= 0) return "—";
  if (m < 1) return `${Math.round(m * 60)}s`;
  if (m < 60) return `${m >= 10 ? Math.round(m) : Number(m.toFixed(1))}m`;
  const h = m / 60;
  return `${h >= 10 ? Math.round(h) : Number(h.toFixed(1))}h`;
}

async function renderTimeHorizonTab(container, params) {
  const [meta, rawRows] = await Promise.all([
    getMeta("metr-time-horizon"),
    loadCsv("metr-time-horizon", "data.csv", (r) => ({
      model_id: r.model_id,
      model: r.model,
      lab: normalizeLab(r.lab),
      date: new Date(r.date + "T00:00:00Z"),
      dateStr: r.date,
      is_sota: r.is_sota === "true",
      p50: r.p50_min ? Number(r.p50_min) : NaN,
      p50_lo: r.p50_lo ? Number(r.p50_lo) : NaN,
      p50_hi: r.p50_hi ? Number(r.p50_hi) : NaN,
      p80: r.p80_min ? Number(r.p80_min) : NaN,
      p80_lo: r.p80_lo ? Number(r.p80_lo) : NaN,
      p80_hi: r.p80_hi ? Number(r.p80_hi) : NaN,
      avg: r.average_score ? Number(r.average_score) : NaN,
    })),
  ]);

  const state = {
    thresh: params.thresh === "p80" ? "p80" : "p50",
    scale: params.scale === "linear" ? "linear" : "log",
    fitFrom: ["2019", "2023", "2024"].includes(params.from) ? params.from : "2023",
    lab: ["All", "Anthropic", "OpenAI", "Google DeepMind"].includes(params.lab) ? params.lab : "All",
    showCi: params.ci !== "0",
    sotaOnly: params.sota === "1",
  };

  let redrawFn = () => {};
  const syncUrl = () => {
    replaceParams({
      thresh: state.thresh === "p50" ? "" : state.thresh,
      scale: state.scale === "log" ? "" : state.scale,
      from: state.fitFrom === "2023" ? "" : state.fitFrom,
      lab: state.lab === "All" ? "" : state.lab,
      ci: state.showCi ? "" : "0",
      sota: state.sotaOnly ? "1" : "",
    });
  };

  const legendNode = el(
    "div",
    { class: "pers-legend" },
    ...["Anthropic", "OpenAI", "Google DeepMind"].map((lab) =>
      el("span", { class: "pers-legend-item" }, el("span", { class: "pers-swatch", style: { background: getLabColor(lab) } }), lab)
    ),
    el("span", { class: "pers-legend-item", style: { borderLeft: "1px solid var(--line)", paddingLeft: "12px" } }, "Filled = SOTA frontier · Hollow = non-SOTA · Dashed = exponential doubling-time OLS fit")
  );

  const zoom = renderZoomFrame({
    title: "METR Task-Completion Time Horizon (METR-Horizon-v1.1)",
    subtitle:
      "Length of software/reasoning tasks frontier models complete at 50% (p50) or 80% (p80) reliability, plotted against release date with 95% bootstrap confidence intervals. Doubling-time OLS fit follows METR's convention (SOTA points in selected window, excluding central p50 > 16h).",
    datasetId: "metr-time-horizon",
    primaryFile: "data.csv",
    meta,
    legendNode,
    controls: [
      segmentedControl(
        "Threshold",
        [
          { value: "p50", label: "50% (p50)" },
          { value: "p80", label: "80% (p80)" },
        ],
        state.thresh,
        (v) => {
          state.thresh = v;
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
      segmentedControl(
        "Window / Fit",
        [
          { value: "2023", label: "2023+" },
          { value: "2024", label: "2024+" },
          { value: "2019", label: "All (2019+)" },
        ],
        state.fitFrom,
        (v) => {
          state.fitFrom = v;
          syncUrl();
          redrawFn();
        }
      ),
      selectControl("Lab", ["All", "Anthropic", "OpenAI", "Google DeepMind"], state.lab, (v) => {
        state.lab = v;
        syncUrl();
        redrawFn();
      }),
      checkboxControl("95% CI bars", state.showCi, (c) => {
        state.showCi = c;
        syncUrl();
        redrawFn();
      }),
      checkboxControl("SOTA only", state.sotaOnly, (c) => {
        state.sotaOnly = c;
        syncUrl();
        redrawFn();
      }),
    ],
    renderPlot: (width) => {
      const theme = getPlotTheme();
      const isP50 = state.thresh === "p50";
      const isLog = state.scale === "log";
      const minDate = new Date(`${state.fitFrom}-01-01T00:00:00Z`);

      const rows = rawRows
        .map((r) => ({
          ...r,
          y: isP50 ? r.p50 : r.p80,
          lo: isP50 ? r.p50_lo : r.p80_lo,
          hi: isP50 ? r.p50_hi : r.p80_hi,
        }))
        .filter(
          (r) =>
            Number.isFinite(r.y) &&
            r.y > 0 &&
            r.date >= minDate &&
            (state.lab === "All" || r.lab === state.lab) &&
            (!state.sotaOnly || r.is_sota)
        );

      const sotaRows = rows.filter((r) => r.is_sota);
      const nonSotaRows = rows.filter((r) => !r.is_sota);

      // Exponential fit: log2(y) = a + b * year => doubling time in days = 365.25 / b
      const fitSource = sotaRows.filter((r) => (!isP50 || r.y <= 960));
      const fit = olsLinear(fitSource.map((r) => [dateToYear(r.date), Math.log2(r.y)]));
      const dblDays = fit && fit.b > 0 ? 365.25 / fit.b : null;
      const dblMonths = dblDays ? dblDays / 30.4375 : null;

      const fitCurve = [];
      if (fit && fitSource.length >= 3) {
        const t0 = dateToYear(fitSource[0].date);
        const t1 = dateToYear(rows[rows.length - 1].date) + 0.08;
        for (let i = 0; i <= 40; i++) {
          const t = t0 + ((t1 - t0) * i) / 40;
          const d = new Date(Date.UTC(Math.floor(t), 0, 1) + (t - Math.floor(t)) * 365.25 * 86400e3);
          fitCurve.push({ date: d, y: 2 ** (fit.a + fit.b * t) });
        }
      }

      const maxHi = Math.max(...rows.map((r) => (state.showCi && Number.isFinite(r.hi) ? r.hi : r.y)), 60);
      const minLo = Math.min(...rows.map((r) => (state.showCi && Number.isFinite(r.lo) && r.lo > 0 ? r.lo : r.y)), 0.5);
      const logTicks = [0.05, 0.25, 1, 5, 15, 60, 240, 960, 2880].filter((t) => t >= minLo * 0.5 && t <= maxHi * 1.6);

      const marks = [
        Plot.gridY({ stroke: theme.grid, strokeOpacity: 0.7 }),
        Plot.gridX({ stroke: theme.grid, strokeOpacity: 0.45 }),
      ];

      if (fitCurve.length) {
        marks.push(
          Plot.line(fitCurve, {
            x: "date",
            y: "y",
            stroke: theme.ink,
            strokeDasharray: "5,4",
            strokeWidth: 1.6,
            strokeOpacity: 0.65,
          })
        );
        if (dblDays) {
          marks.push(
            Plot.text([`Doubling time ≈ ${Math.round(dblDays)}d (${dblMonths.toFixed(1)} mo)`], {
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
      }

      if (state.showCi) {
        const ciRows = rows.filter((r) => Number.isFinite(r.lo) && Number.isFinite(r.hi) && r.lo > 0);
        marks.push(
          Plot.link(ciRows, {
            x1: "date",
            x2: "date",
            y1: "lo",
            y2: "hi",
            stroke: (d) => getLabColor(d.lab),
            strokeOpacity: (d) => (d.is_sota ? 0.55 : 0.3),
            strokeWidth: 1.6,
          })
        );
      }

      if (nonSotaRows.length) {
        marks.push(
          Plot.dot(nonSotaRows, {
            x: "date",
            y: "y",
            r: 4.2,
            fill: theme.panel,
            stroke: (d) => getLabColor(d.lab),
            strokeWidth: 1.7,
            tip: true,
            title: (d) =>
              `${d.model} (${d.lab})\nDate: ${d.dateStr}\n${state.thresh} horizon: ${fmtMinutes(d.y)}${
                Number.isFinite(d.lo) ? ` (95% CI: ${fmtMinutes(d.lo)}–${fmtMinutes(d.hi)})` : ""
              }\nAvg score: ${Number.isFinite(d.avg) ? (d.avg * 100).toFixed(1) + "%" : "—"}`,
          })
        );
      }

      if (sotaRows.length) {
        marks.push(
          Plot.dot(sotaRows, {
            x: "date",
            y: "y",
            r: 5.2,
            fill: (d) => getLabColor(d.lab),
            stroke: theme.panel,
            strokeWidth: 1.3,
            tip: true,
            title: (d) =>
              `${d.model} (${d.lab}) · SOTA\nDate: ${d.dateStr}\n${state.thresh} horizon: ${fmtMinutes(d.y)}${
                Number.isFinite(d.lo) ? ` (95% CI: ${fmtMinutes(d.lo)}–${fmtMinutes(d.hi)})` : ""
              }\nAvg score: ${Number.isFinite(d.avg) ? (d.avg * 100).toFixed(1) + "%" : "—"}`,
          }),
          Plot.text(sotaRows, {
            x: "date",
            y: "y",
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
            filter: (_, i) => sotaRows.length <= 14 || i % 2 === 0 || i === sotaRows.length - 1,
          })
        );
      }

      return Plot.plot({
        width,
        height: 450,
        marginLeft: 56,
        marginRight: 175,
        marginTop: 18,
        marginBottom: 40,
        style: plotStyle(),
        x: { type: "utc", label: "Model release date" },
        y: isLog
          ? {
              type: "log",
              domain: [Math.max(0.02, minLo * 0.7), maxHi * 1.4],
              ticks: logTicks,
              tickFormat: fmtMinutes,
              label: `${state.thresh.toUpperCase()} task-completion horizon (log scale)`,
            }
          : {
              domain: [0, maxHi * 1.08],
              tickFormat: fmtMinutes,
              label: `${state.thresh.toUpperCase()} task-completion horizon`,
            },
        marks,
      });
    },
  });

  redrawFn = zoom.redraw;
  container.appendChild(zoom.element);
}

async function renderPerplexityTab(container, params) {
  const [meta, rawPpl, eciModels, thRows] = await Promise.all([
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
    loadCsv("eci-frontier", "models.csv", parseModelRow),
    loadCsv("metr-time-horizon", "data.csv", (r) => ({
      model: r.model,
      p50: r.p50_min ? Number(r.p50_min) : NaN,
    })),
  ]);

  // Build canonical lookup maps to join Perplexity against ECI and METR p50 Time Horizon
  const eciByKey = new Map(eciModels.map((m) => [canonicalModelKey(m.model), m.eci]));
  const thByKey = new Map(thRows.filter((r) => Number.isFinite(r.p50)).map((r) => [canonicalModelKey(r.model), r.p50]));

  const rowsAll = rawPpl.map((r) => {
    const k = canonicalModelKey(r.model.split("/")[0].trim());
    return {
      ...r,
      eci: eciByKey.has(k) ? eciByKey.get(k) : null,
      p50: thByKey.has(k) ? thByKey.get(k) : null,
    };
  });

  const state = {
    xAxis: ["date", "eci", "p50"].includes(params.x) ? params.x : "date",
    invertY: params.inv === "1",
    showAnpi: params.anpi === "1",
    showTu: params.tu === "1",
    showInternal: params.internal !== "0",
  };

  let redrawFn = () => {};
  const syncUrl = () => {
    replaceParams({
      x: state.xAxis === "date" ? "" : state.xAxis,
      inv: state.invertY ? "1" : "",
      anpi: state.showAnpi ? "1" : "",
      tu: state.showTu ? "1" : "",
      internal: state.showInternal ? "" : "0",
    });
  };

  const legendNode = el(
    "div",
    { class: "pers-legend" },
    ...["OpenAI", "Microsoft", "Anthropic", "Google DeepMind", "Meta AI", "xAI"].map((lab) =>
      el("span", { class: "pers-legend-item" }, el("span", { class: "pers-swatch", style: { background: getLabColor(lab) } }), lab)
    ),
    el("span", { class: "pers-legend-item", style: { borderLeft: "1px solid var(--line)", paddingLeft: "12px" } }, "Filled ● = direct OpenAI code eval · Hollow ◇ = unreleased internal · Small ○ = optional third-party proxy")
  );

  const zoom = renderZoomFrame({
    title: "Pretraining Log-Perplexity vs Release Date, ECI, and METR Time Horizon",
    subtitle:
      "Base-model log-perplexity on OpenAI's fixed internal code evaluation (lower is better; Microsoft MAI-1/MAI-2 evaluated on the same set & tokenizer). Notice the ~8× faster drop in 2026 (−0.16/yr vs −0.02/yr in 2022–2025). Switch X-axis to ECI or METR p50 to examine cross-sectional scaling against downstream capability.",
    datasetId: "perplexity-metrics",
    primaryFile: "data.csv",
    meta,
    legendNode,
    controls: [
      segmentedControl(
        "X-axis",
        [
          { value: "date", label: "Release date" },
          { value: "eci", label: "Epoch ECI" },
          { value: "p50", label: "METR p50 (log min)" },
        ],
        state.xAxis,
        (v) => {
          state.xAxis = v;
          if (v !== "date") state.showAnpi = true; // expose cross-lab matched points automatically
          syncUrl();
          redrawFn();
        }
      ),
      checkboxControl("Invert Y (up = lower loss)", state.invertY, (c) => {
        state.invertY = c;
        syncUrl();
        redrawFn();
      }),
      checkboxControl("ANPI proxy overlay", state.showAnpi, (c) => {
        state.showAnpi = c;
        syncUrl();
        redrawFn();
      }),
      checkboxControl("Tu open-weight overlay", state.showTu, (c) => {
        state.showTu = c;
        syncUrl();
        redrawFn();
      }),
      checkboxControl("Unreleased internal", state.showInternal, (c) => {
        state.showInternal = c;
        syncUrl();
        redrawFn();
      }),
    ],
    renderPlot: (width) => {
      const theme = getPlotTheme();
      const vis = rowsAll.filter((r) => {
        if (!state.showInternal && r.is_internal) return false;
        if (r.method === "anpi_proxy" && !state.showAnpi) return false;
        if (r.method === "tu_open_weight" && !state.showTu) return false;
        if (state.xAxis === "eci" && r.eci === null) return false;
        if (state.xAxis === "p50" && r.p50 === null) return false;
        return true;
      });

      if (!vis.length) {
        return el("div", { style: { padding: "36px", textAlign: "center", color: "var(--muted)" } }, "Enable ANPI/Tu overlays or switch X-axis to display matched models.");
      }

      const xAcc = state.xAxis === "date" ? "date" : state.xAxis === "eci" ? "eci" : "p50";
      const directPub = vis.filter((r) => !r.is_estimate && !r.is_internal);
      const directIntl = vis.filter((r) => !r.is_estimate && r.is_internal);
      const estPts = vis.filter((r) => r.is_estimate);

      const marks = [
        Plot.gridY({ stroke: theme.grid, strokeOpacity: 0.7 }),
        Plot.gridX({ stroke: theme.grid, strokeOpacity: 0.45 }),
      ];

      if (state.xAxis === "date") {
        // Connect OpenAI direct series
        const oai = vis.filter((r) => r.series === "OpenAI" && !r.is_internal).sort((a, b) => a.date - b.date);
        if (oai.length >= 2) {
          marks.push(
            Plot.line(oai, { x: "date", y: "ppl", stroke: getLabColor("OpenAI"), strokeWidth: 2.2 })
          );
        }
        // Connect Microsoft direct series
        const ms = vis.filter((r) => r.series === "Microsoft").sort((a, b) => a.date - b.date);
        if (ms.length >= 2) {
          marks.push(
            Plot.line(ms, { x: "date", y: "ppl", stroke: getLabColor("Microsoft"), strokeWidth: 1.8, strokeDasharray: "4,3" })
          );
        }
      } else {
        // OLS trend line in cross-sectional ECI / log(p50) mode
        const fitPts = vis.map((r) => [state.xAxis === "p50" ? Math.log10(r.p50) : r.eci, r.ppl]);
        const fit = olsLinear(fitPts);
        if (fit && fitPts.length >= 3) {
          const xs = fitPts.map((p) => p[0]);
          const x0 = Math.min(...xs);
          const x1 = Math.max(...xs);
          const linePts = [
            { x: state.xAxis === "p50" ? 10 ** x0 : x0, y: fit.a + fit.b * x0 },
            { x: state.xAxis === "p50" ? 10 ** x1 : x1, y: fit.a + fit.b * x1 },
          ];
          marks.push(
            Plot.line(linePts, { x: "x", y: "y", stroke: theme.ink, strokeDasharray: "4,3", strokeWidth: 1.5, strokeOpacity: 0.65 })
          );
        }
      }

      if (estPts.length) {
        marks.push(
          Plot.dot(estPts, {
            x: xAcc,
            y: "ppl",
            r: 4,
            fill: theme.panel,
            stroke: (d) => getLabColor(d.lab),
            strokeWidth: 1.7,
            tip: true,
            title: (d) =>
              `${d.model} (${d.lab} · ${d.series})\nDate: ${d.dateStr}\nLog-perplexity: ${d.ppl.toFixed(3)} (proxy estimate)${
                d.eci !== null ? `\nECI: ${d.eci.toFixed(1)}` : ""
              }${d.p50 !== null ? `\nMETR p50: ${fmtMinutes(d.p50)}` : ""}${d.note ? `\nNote: ${d.note}` : ""}`,
          })
        );
      }

      if (directPub.length) {
        marks.push(
          Plot.dot(directPub, {
            x: xAcc,
            y: "ppl",
            r: 5.2,
            fill: (d) => getLabColor(d.lab),
            stroke: theme.panel,
            strokeWidth: 1.3,
            tip: true,
            title: (d) =>
              `${d.model} (${d.lab})\nDate: ${d.dateStr}\nLog-perplexity: ${d.ppl.toFixed(3)} (direct OpenAI code eval)${
                d.eci !== null ? `\nECI: ${d.eci.toFixed(1)}` : ""
              }${d.p50 !== null ? `\nMETR p50: ${fmtMinutes(d.p50)}` : ""}${d.note ? `\nNote: ${d.note}` : ""}`,
          })
        );
      }

      if (directIntl.length) {
        marks.push(
          Plot.dot(directIntl, {
            x: xAcc,
            y: "ppl",
            symbol: "diamond",
            r: 5.8,
            fill: theme.panel,
            stroke: (d) => getLabColor(d.lab),
            strokeWidth: 2,
            tip: true,
            title: (d) => `${d.model} (${d.lab} · UNRELEASED)\nDate: ${d.dateStr}\nLog-perplexity: ${d.ppl.toFixed(3)}\n${d.note}`,
          })
        );
      }

      // Label key points cleanly
      const labelPts = [...directPub, ...directIntl, ...(state.xAxis !== "date" ? estPts : [])];
      marks.push(
        Plot.text(labelPts, {
          x: xAcc,
          y: "ppl",
          text: "model",
          dx: 8,
          dy: -2,
          textAnchor: "start",
          fontSize: 10,
          fontWeight: 500,
          fill: (d) => getLabColor(d.lab),
          stroke: theme.panel,
          strokeWidth: 3,
          paintOrder: "stroke",
          filter: (_, i) => labelPts.length <= 18 || i % 2 === 0 || i === labelPts.length - 1,
        })
      );

      const xCfg =
        state.xAxis === "date"
          ? { type: "utc", label: "Release / evaluation date" }
          : state.xAxis === "eci"
          ? { label: "Epoch ECI score" }
          : { type: "log", label: "METR p50 task horizon (log scale)", tickFormat: fmtMinutes };

      return Plot.plot({
        width,
        height: 440,
        marginLeft: 56,
        marginRight: 95,
        marginTop: 18,
        marginBottom: 40,
        style: plotStyle(),
        x: xCfg,
        y: {
          domain: [0.7, 1.01],
          reverse: state.invertY,
          label: state.invertY ? "Base-model log-perplexity (inverted: up = better)" : "Base-model log-perplexity (lower = better)",
        },
        marks,
      });
    },
  });

  redrawFn = zoom.redraw;
  container.appendChild(zoom.element);
}

export const benchmarksDashboard = {
  id: "benchmarks",
  label: "Benchmarks",
  description: "Aggregate and benchmark-level model capability series (ECI log-odds, composite indices, time horizon, facets, perplexity).",
  defaultTab: "eci",
  tabs: [
    { id: "eci", label: "ECI Log-Odds", kind: "zoom", render: renderEciTab },
    { id: "indices", label: "Composite Indices", kind: "zoom", render: renderIndicesTab },
    { id: "time-horizon", label: "Time Horizon", kind: "zoom", render: renderTimeHorizonTab },
    { id: "facets", label: "All Benchmarks", kind: "facet", render: renderBenchmarkFacets },
    { id: "perplexity", label: "Perplexity", kind: "zoom", render: renderPerplexityTab },
  ],
};
