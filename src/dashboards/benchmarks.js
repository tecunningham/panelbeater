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
 * Compute linear OLS mapping y_eci ≈ a + b * x_idx across models shared with Epoch ECI,
 * so indices on different native scales (GCI v2, MCI) can be compared directly on the ECI scale.
 */
function canonicalModelKey(name) {
  return String(name || "")
    .toLowerCase()
    .replace(/\(old\)|\(oct 2024\)/g, "")
    .replace(/^claude\s+/, "")
    .replace(/[^a-z0-9.]+/g, " ")
    .trim();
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
    if (eciMap.has(key)) {
      pairs.push([r.score, eciMap.get(key)]);
    }
  }
  if (pairs.length < 2) return { a: 0, b: 1, n: pairs.length };
  const mx = pairs.reduce((s, p) => s + p[0], 0) / pairs.length;
  const my = pairs.reduce((s, p) => s + p[1], 0) / pairs.length;
  let num = 0;
  let den = 0;
  for (const [x, y] of pairs) {
    num += (x - mx) * (y - my);
    den += (x - mx) ** 2;
  }
  const b = den > 1e-9 ? num / den : 1;
  const a = my - b * mx;
  return { a, b, n: pairs.length };
}

/**
 * Composite Indices Comparison Tab: ECI, AECI, GCI, OCI (OECI), MCI
 */
async function renderIndicesTab(container, params) {
  const [meta, allRows] = await Promise.all([
    getMeta("capability-indices"),
    loadCsv("capability-indices", "data.csv", parseIndexRow),
  ]);

  // Fit OLS alignments for non-ECI-anchored indices (GCI v2 and MCI)
  const gciFit = fitLinearToEci(allRows, "GCI");
  const mciFit = fitLinearToEci(allRows, "MCI");

  const alignScore = (r) => {
    if (r.index === "GCI") return gciFit.a + gciFit.b * r.score;
    if (r.index === "MCI") return mciFit.a + mciFit.b * r.score;
    return r.score; // ECI, AECI, OCI share Epoch's 130/150 scale
  };

  const state = {
    scale: ["aligned", "eci-native"].includes(params.scale) ? params.scale : "aligned",
    lab: ["All", "Anthropic", "OpenAI", "Google DeepMind"].includes(params.lab) ? params.lab : "All",
    includeInternal: params.internal !== "0",
    frontierOnly: params.frontier !== "0",
    active: new Set(
      params.indices
        ? params.indices.split(",").filter((k) => MAIN_INDICES.includes(k))
        : MAIN_INDICES
    ),
  };
  if (state.active.size === 0) MAIN_INDICES.forEach((k) => state.active.add(k));

  let redrawFn = () => {};
  const syncUrl = () => {
    replaceParams({
      scale: state.scale === "aligned" ? "" : state.scale,
      lab: state.lab === "All" ? "" : state.lab,
      internal: state.includeInternal ? "" : "0",
      frontier: state.frontierOnly ? "" : "0",
      indices: state.active.size === MAIN_INDICES.length ? "" : Array.from(state.active).join(","),
    });
  };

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
                redrawFn();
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
    subtitle: `Direct comparison of Epoch ECI, Anthropic AECI, OpenAI OCI (OECI), Google DeepMind GCI v2 (OLS-aligned via ${gciFit.n} shared Gemini models), and METR MCI (OLS-aligned via ${mciFit.n} shared models). Toggle individual indices above or inspect native-scale panels below.`,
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
          redrawFn();
        }
      ),
      selectControl("Lab filter", ["All", "Anthropic", "OpenAI", "Google DeepMind"], state.lab, (v) => {
        state.lab = v;
        syncUrl();
        redrawFn();
      }),
      checkboxControl("Frontier lines", state.frontierOnly, (v) => {
        state.frontierOnly = v;
        syncUrl();
        redrawFn();
      }),
      checkboxControl("Internal models", state.includeInternal, (v) => {
        state.includeInternal = v;
        syncUrl();
        redrawFn();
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

      for (const idx of MAIN_INDICES) {
        if (!allowed.has(idx) || !state.active.has(idx)) continue;
        const subset = base.filter((r) => r.index === idx);
        if (!subset.length) continue;
        const color = getIndexColor(idx);
        const pub = subset.filter((r) => !r.is_internal);
        const intl = subset.filter((r) => r.is_internal);
        const fr = computeFrontier(pub, "yPlot");
        const pts = state.frontierOnly ? fr : pub;

        marks.push(
          Plot.line(fr, {
            x: "date",
            y: "yPlot",
            stroke: color,
            strokeWidth: idx === "ECI" ? 2.8 : 2.1,
            strokeOpacity: 0.9,
          }),
          Plot.dot(pts, {
            x: "date",
            y: "yPlot",
            fill: color,
            stroke: theme.bg,
            strokeWidth: 0.9,
            r: idx === "ECI" ? 4.2 : 3.8,
            tip: true,
            title: (d) =>
              `${INDEX_META[d.index].label} — ${d.model} (${d.lab})\nDate: ${d.dateStr}\nNative score: ${d.score.toFixed(2)}${
                d.index === "GCI" || d.index === "MCI" ? `\nECI-aligned: ${d.yPlot.toFixed(1)}` : ""
              }\nSource: ${d.source}`,
          })
        );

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

      return Plot.plot({
        width,
        height: 440,
        marginLeft: 52,
        marginRight: 20,
        marginTop: 14,
        marginBottom: 34,
        style: plotStyle(),
        x: { type: "utc", label: "Model release / evaluation date" },
        y: {
          label: state.scale === "aligned" ? "Capability score (ECI-aligned scale)" : "Capability score (native ECI scale)",
        },
        marks,
      });
    },
  });

  redrawFn = zoom.redraw;
  container.appendChild(zoom.element);

  // Native-scale facet cards for each of the 5 indices directly below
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
        redrawFn();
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

function renderTimeHorizonTab(container) {
  container.appendChild(
    renderPlaceholderZoom({
      title: "METR Task-Completion Time Horizon",
      subtitle: "Length of software / reasoning tasks frontier models complete at 50% (or 80%) reliability over release date, on a log time axis with exponential doubling-time fit.",
      plannedChart: "Log-scale time-series of 50% / 80% human-equivalent task duration (minutes to hours) with 95% confidence intervals, fixed lab hex colors, and fitted doubling-time trend line.",
      targetDatasetId: "metr-time-horizon",
      sourceHint: "METR task-length evaluations / metr.github.io/tom-dashboard",
      plannedControls: ["Threshold (50% / 80%)", "Log / linear Y-axis", "Show 95% CI bars", "Lab filter pills", "Fit doubling-time window"],
      notes: "Will also be reusable inside the Labs dashboard per-lab subtabs once /datasets/metr-time-horizon/ is vendored.",
    })
  );
}

function renderPerplexityTab(container) {
  container.appendChild(
    renderPlaceholderZoom({
      title: "Perplexity vs Downstream Metrics",
      subtitle: "Cross-sectional and longitudinal comparison of language-model perplexity (bits/byte or log-loss) against ECI, benchmark accuracy, and training compute.",
      plannedChart: "Interactive scatter / dual-axis comparison with selectable X/Y metrics (perplexity, ECI, compute FLOPs, release date) and lab color encoding.",
      targetDatasetId: "perplexity-metrics",
      sourceHint: "Epoch AI / Anthropic Dec 2026 pacing blog / OpenAI pretraining loss",
      plannedControls: ["X metric selector", "Y metric selector", "Log / linear axes", "Lab filter pills", "Fit regression line"],
      notes: "Stage 2 migration target. Will join with /datasets/eci-frontier/models.csv on canonical model IDs.",
    })
  );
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
