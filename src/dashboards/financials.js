/**
 * Financials Dashboard (#financials/overview).
 * Frontier lab ARR, hyperscaler capex, AI topline investment vs revenue,
 * post-money valuations, and benchmark inference cost frontier.
 * Zero hardcoded observations: loads /datasets/ai-financials/, /datasets/benchmark-run-costs/ & /datasets/eci-frontier/.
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
import { getLabColor, getPlotTheme, normalizeLab, plotStyle } from "../theme.js";

const DATASET_ID = "ai-financials";
// The inference cost index is read straight from the dataset that fits it from Epoch AI's benchmark files.
const COST_DATASET_ID = "benchmark-run-costs";

const SERIES_COLORS = Object.freeze({
  OpenAI: "#10a37f",
  Anthropic: "#d96b27",
  xAI: "#111827",
  "OpenAI + Anthropic": "#2563eb",
  "OpenAI + Anthropic revenue run rate": "#2563eb",
  "Anthropic booked revenue x4": "#f59e0b",
  "Enterprise gen-AI spend (Menlo)": "#7c3aed",
  Amazon: "#f59e0b",
  Alphabet: "#2563eb",
  Microsoft: "#0284c7",
  Meta: "#0891b2",
  Oracle: "#dc2626",
  "Big-4 capex": "#1d4ed8",
  "Nvidia data-center revenue": "#16a34a",
  "US data-center construction": "#7c3aed",
});

function seriesColor(name) {
  return SERIES_COLORS[name] || getLabColor(name);
}

const parseTs = (r) => ({
  date: new Date(r.date + "T00:00:00Z"),
  dateStr: r.date,
  series: r.series,
  val: Number(r.value_usd_b),
  period: r.period,
  est: r.is_estimate === "true",
  note: r.note,
});

function canonModel(name) {
  return String(name || "")
    .toLowerCase()
    .replace(/^claude\s+/, "")
    .replace(/[^a-z0-9.]+/g, " ")
    .trim();
}

let cachedFin = null;
async function loadFinData() {
  if (cachedFin) return cachedFin;
  const [meta, revenue, capex, valuations, topline, costMeta, rawCosts, fitRows, eciModels] = await Promise.all([
    getMeta(DATASET_ID),
    loadCsv(DATASET_ID, "revenue.csv", parseTs),
    loadCsv(DATASET_ID, "capex.csv", parseTs),
    loadCsv(DATASET_ID, "valuations.csv", parseTs),
    loadCsv(DATASET_ID, "topline.csv", parseTs),
    getMeta(COST_DATASET_ID),
    loadCsv(COST_DATASET_ID, "cost_index.csv", (r) => ({
      model: r.model,
      lab: normalizeLab(r.lab),
      date: new Date(r.date + "T00:00:00Z"),
      dateStr: r.date,
      cost: Number(r.cost_index),
      nBench: Number(r.benchmarks || 1),
    })),
    loadCsv(COST_DATASET_ID, "cost_index_fit.csv"),
    loadCsv("eci-frontier", "models.csv", (r) => ({
      model: r.model,
      eci: Number(r.eci),
    })),
  ]);

  const eciMap = new Map(eciModels.map((m) => [canonModel(m.model), m.eci]));
  const costs = rawCosts.map((c) => {
    const k = canonModel(c.model);
    return { ...c, eci: eciMap.has(k) ? eciMap.get(k) : null };
  });

  const costFit = Object.fromEntries(fitRows.map((r) => [r.stat, Number(r.value)]));
  cachedFin = { meta, revenue, capex, valuations, topline, costs, costMeta, costFit };
  return cachedFin;
}

function fmtUsdB(v) {
  if (!Number.isFinite(v)) return "—";
  if (v >= 1000) return `$${(v / 1000).toFixed(2)}T`;
  if (v >= 100) return `$${Math.round(v)}B`;
  if (v >= 10) return `$${Number(v.toFixed(1))}B`;
  return `$${Number(v.toFixed(2))}B`;
}

/* ==========================================================================
   TAB 1: OVERVIEW (FACET VIEW)
   ========================================================================== */
async function renderOverview(container) {
  const { meta, revenue, capex, valuations, topline, costs, costFit } = await loadFinData();

  const revMain = revenue.filter((r) => ["OpenAI", "Anthropic", "OpenAI + Anthropic"].includes(r.series));
  const latestRev = [...revMain].filter((r) => r.series === "OpenAI + Anthropic").pop();

  const latestCapexDate = capex.length ? capex[capex.length - 1].dateStr : "";
  const latestQSum = capex
    .filter((r) => r.dateStr === latestCapexDate)
    .reduce((s, r) => s + r.val, 0);

  const latestVal = [...valuations].sort((a, b) => b.val - a.val)[0];

  const cards = [
    renderFacetCard({
      title: "Frontier lab annualized revenue (ARR)",
      subtitle: "OpenAI, Anthropic & combined revenue run-rate ($B, log)",
      badge: latestRev ? `combined ${fmtUsdB(latestRev.val)}` : "live",
      badgeTone: "live",
      footerLeft: "revenue.csv",
      footerRight: "Zoom →",
      onClick: () => navigate("financials", "revenue"),
      renderPlot: (width) => {
        const theme = getPlotTheme();
        return Plot.plot({
          width,
          height: 165,
          marginLeft: 44,
          marginRight: 10,
          marginTop: 10,
          marginBottom: 26,
          style: plotStyle(true),
          x: { type: "utc", label: null, ticks: 4 },
          y: { type: "log", label: null, tickFormat: (d) => `$${d}B`, ticks: [1, 10, 100], grid: true },
          marks: [
            Plot.line(revMain, { x: "date", y: "val", z: "series", stroke: (d) => seriesColor(d.series), strokeWidth: 2 }),
            Plot.dot(revMain, {
              x: "date",
              y: "val",
              fill: (d) => seriesColor(d.series),
              r: 2.8,
              tip: true,
              title: (d) => `${d.series}\nDate: ${d.dateStr}\nARR: ${fmtUsdB(d.val)}${d.note ? `\n${d.note}` : ""}`,
            }),
          ],
        });
      },
    }),

    renderFacetCard({
      title: "Hyperscaler quarterly capex",
      subtitle: "Amazon, Alphabet, Microsoft, Meta, Oracle ($B/quarter)",
      badge: latestQSum ? `${fmtUsdB(latestQSum)}/qtr` : "live",
      badgeTone: "live",
      footerLeft: "capex.csv",
      footerRight: "Zoom →",
      onClick: () => navigate("financials", "capex"),
      renderPlot: (width) => {
        const theme = getPlotTheme();
        return Plot.plot({
          width,
          height: 165,
          marginLeft: 44,
          marginRight: 10,
          marginTop: 10,
          marginBottom: 26,
          style: plotStyle(true),
          x: { type: "utc", label: null, ticks: 4 },
          y: { label: null, tickFormat: (d) => `$${d}B`, ticks: 4, grid: true },
          marks: [
            Plot.line(capex, { x: "date", y: "val", z: "series", stroke: (d) => seriesColor(d.series), strokeWidth: 1.8 }),
            Plot.dot(capex, Plot.pointer({ x: "date", y: "val", r: 4, fill: (d) => seriesColor(d.series), stroke: theme.panel, strokeWidth: 1.2 })),
            Plot.tip(capex, Plot.pointer({
              x: "date",
              y: "val",
              title: (d) => `${d.series}\nDate: ${d.dateStr}\nQuarterly capex: ${fmtUsdB(d.val)}`,
            })),
          ],
        });
      },
    }),

    renderFacetCard({
      title: "AI investment vs AI revenue (topline)",
      subtitle: "Big-4 capex, Nvidia DC revenue, US DC construction vs lab ARR",
      badge: "4 macro series",
      badgeTone: "live",
      footerLeft: "topline.csv",
      footerRight: "Zoom →",
      onClick: () => navigate("financials", "capex", { view: "topline" }),
      renderPlot: (width) => {
        const theme = getPlotTheme();
        return Plot.plot({
          width,
          height: 165,
          marginLeft: 44,
          marginRight: 10,
          marginTop: 10,
          marginBottom: 26,
          style: plotStyle(true),
          x: { type: "utc", label: null, ticks: 4 },
          y: { type: "log", label: null, tickFormat: (d) => `$${d}B`, ticks: [1, 10, 100, 300], grid: true },
          marks: [
            Plot.line(topline, { x: "date", y: "val", z: "series", stroke: (d) => seriesColor(d.series), strokeWidth: 1.9 }),
            Plot.dot(topline, Plot.pointer({ x: "date", y: "val", r: 4, fill: (d) => seriesColor(d.series), stroke: theme.panel, strokeWidth: 1.2 })),
            Plot.tip(topline, Plot.pointer({
              x: "date",
              y: "val",
              title: (d) => `${d.series}\nDate: ${d.dateStr}\nAnnualized: ${fmtUsdB(d.val)}`,
            })),
          ],
        });
      },
    }),

    renderFacetCard({
      title: "Frontier lab valuations",
      subtitle: "Post-money valuations for OpenAI, Anthropic, xAI ($B, log)",
      badge: latestVal ? `top ${fmtUsdB(latestVal.val)}` : "live",
      badgeTone: "live",
      footerLeft: "valuations.csv",
      footerRight: "Zoom →",
      onClick: () => navigate("financials", "valuations"),
      renderPlot: (width) =>
        Plot.plot({
          width,
          height: 165,
          marginLeft: 44,
          marginRight: 10,
          marginTop: 10,
          marginBottom: 26,
          style: plotStyle(true),
          x: { type: "utc", label: null, ticks: 4 },
          y: { type: "log", label: null, tickFormat: (d) => `$${d}B`, ticks: [1, 10, 100, 1000], grid: true },
          marks: [
            Plot.line(valuations, { x: "date", y: "val", z: "series", stroke: (d) => seriesColor(d.series), strokeWidth: 2 }),
            Plot.dot(valuations, {
              x: "date",
              y: "val",
              fill: (d) => seriesColor(d.series),
              r: 2.8,
              tip: true,
              title: (d) => `${d.series}\nDate: ${d.dateStr}\nPost-money valuation: ${fmtUsdB(d.val)}${d.note ? `\n${d.note}` : ""}`,
            }),
          ],
        }),
    }),

    renderFacetCard({
      title: "Inference cost frontier (benchmark index)",
      subtitle: `Relative benchmark-run cost across ${costs.length} models (log)`,
      badge: `R²=${costFit.r2.toFixed(2)} (${costFit.benchmarks} benches)`,
      badgeTone: "live",
      footerLeft: "benchmark-run-costs/cost_index.csv",
      footerRight: "Zoom →",
      onClick: () => navigate("financials", "inference-costs"),
      renderPlot: (width) => {
        const sub = costs.filter((c) => c.eci !== null && c.cost > 0);
        return Plot.plot({
          width,
          height: 165,
          marginLeft: 44,
          marginRight: 10,
          marginTop: 10,
          marginBottom: 26,
          style: plotStyle(true),
          x: { label: null, ticks: 4 },
          y: { type: "log", label: null, ticks: 4, grid: true },
          marks: [
            Plot.dot(sub, {
              x: "eci",
              y: "cost",
              fill: (d) => getLabColor(d.lab),
              r: 2.6,
              fillOpacity: 0.78,
              tip: true,
              title: (d) => `${d.model} (${d.lab})\nDate: ${d.dateStr || "—"}\nECI: ${d.eci.toFixed(1)} · Cost index: ${d.cost.toFixed(2)}`,
            }),
          ],
        });
      },
    }),
  ];

  container.append(renderFacetGrid(cards), renderLineageDrawer(meta, DATASET_ID));
}

/* ==========================================================================
   TAB 2: LAB REVENUE
   ========================================================================== */
async function renderRevenueTab(container, params) {
  const { meta, revenue } = await loadFinData();
  const state = {
    scale: params.scale === "linear" ? "linear" : "log",
    showCombined: params.comb !== "0",
  };

  let redraw = () => {};
  const legend = el(
    "div",
    { class: "pers-legend" },
    ...["OpenAI", "Anthropic", "OpenAI + Anthropic", "Enterprise gen-AI spend (Menlo)"].map((s) =>
      el("span", { class: "pers-legend-item" }, el("span", { class: "pers-swatch", style: { background: seriesColor(s) } }), s)
    )
  );

  const zoom = renderZoomFrame({
    title: "Frontier Lab Annualized Revenue Run-Rate (ARR, USD Billions)",
    subtitle: "Reported and disclosed annualized revenue trajectories for OpenAI, Anthropic, combined OpenAI+Anthropic, and Menlo enterprise generative AI spend.",
    datasetId: DATASET_ID,
    primaryFile: "revenue.csv",
    provenance: { files: ["revenue.json"] },
    meta,
    legendNode: legend,
    backAction: { label: "Overview", onClick: () => navigate("financials", "overview") },
    controls: [
      segmentedControl(
        "Y-scale",
        [
          { value: "log", label: "Log ($B)" },
          { value: "linear", label: "Linear ($B)" },
        ],
        state.scale,
        (v) => {
          state.scale = v;
          replaceParams({ scale: v === "log" ? "" : v, comb: state.showCombined ? "" : "0" });
          redraw();
        }
      ),
      checkboxControl("Show combined & Menlo", state.showCombined, (c) => {
        state.showCombined = c;
        replaceParams({ scale: state.scale === "log" ? "" : state.scale, comb: c ? "" : "0" });
        redraw();
      }),
    ],
    renderPlot: (width) => {
      const theme = getPlotTheme();
      const rows = revenue.filter(
        (r) => state.showCombined || r.series === "OpenAI" || r.series === "Anthropic"
      );
      const isLog = state.scale === "log";
      return Plot.plot({
        width,
        height: 440,
        marginLeft: 72,
        marginRight: 30,
        marginTop: 18,
        marginBottom: 52,
        style: plotStyle(),
        x: { type: "utc", label: "Date", labelAnchor: "center", grid: true },
        y: isLog
          ? { type: "log", domain: [0.5, Math.max(150, ...rows.map((r) => r.val)) * 1.4], ticks: [1, 3, 10, 30, 100, 300], tickFormat: (d) => `$${d}B`, label: "Annualized revenue ($B, log)", labelAnchor: "center", grid: true }
          : { domain: [0, Math.max(...rows.map((r) => r.val)) * 1.1], tickFormat: (d) => `$${d}B`, label: "Annualized revenue ($B)", labelAnchor: "center", grid: true },
        marks: [
          ...(() => {
            const isDashed = (r) => r.series.includes("Menlo") || r.series.includes("booked");
            const isCombined = (r) => r.series === "OpenAI + Anthropic";
            const dashedRows = rows.filter(isDashed);
            const combinedRows = rows.filter((r) => !isDashed(r) && isCombined(r));
            const solidRows = rows.filter((r) => !isDashed(r) && !isCombined(r));
            return [
              solidRows.length
                ? Plot.line(solidRows, { x: "date", y: "val", z: "series", stroke: (d) => seriesColor(d.series), strokeWidth: 2.1 })
                : null,
              combinedRows.length
                ? Plot.line(combinedRows, { x: "date", y: "val", z: "series", stroke: (d) => seriesColor(d.series), strokeWidth: 2.6 })
                : null,
              dashedRows.length
                ? Plot.line(dashedRows, { x: "date", y: "val", z: "series", stroke: (d) => seriesColor(d.series), strokeWidth: 2.1, strokeDasharray: "4,3" })
                : null,
            ].filter(Boolean);
          })(),
          Plot.dot(rows, {
            x: "date",
            y: "val",
            r: 4.5,
            fill: (d) => (d.est ? theme.panel : seriesColor(d.series)),
            stroke: (d) => (d.est ? seriesColor(d.series) : theme.panel),
            strokeWidth: 1.6,
            tip: true,
            title: (d) => `${d.series} (${d.dateStr})\n${fmtUsdB(d.val)}${d.period ? ` · ${d.period}` : ""}${d.note ? `\n${d.note}` : ""}`,
          }),
        ],
      });
    },
  });

  redraw = zoom.redraw;
  container.appendChild(zoom.element);
}

/* ==========================================================================
   TAB 3: HYPERSCALER CAPEX & TOPLINE
   ========================================================================== */
async function renderCapexTab(container, params) {
  const { meta, capex, topline } = await loadFinData();
  const state = {
    view: params.view === "topline" ? "topline" : "capex",
    mode: params.mode === "ttm" ? "ttm" : "quarterly",
    chart: params.chart === "stack" ? "stack" : "line",
  };

  let redraw = () => {};
  const legendHost = el("div");
  const rebuildLegend = () => {
    legendHost.innerHTML = "";
    const list =
      state.view === "topline"
        ? ["Big-4 capex", "Nvidia data-center revenue", "US data-center construction", "OpenAI + Anthropic revenue run rate"]
        : ["Amazon", "Alphabet", "Microsoft", "Meta", "Oracle"];
    legendHost.appendChild(
      el(
        "div",
        { class: "pers-legend" },
        list.map((s) => el("span", { class: "pers-legend-item" }, el("span", { class: "pers-swatch", style: { background: seriesColor(s) } }), s))
      )
    );
  };
  rebuildLegend();

  const zoom = renderZoomFrame({
    title: "Hyperscaler Capital Expenditure & Macro AI Investment vs Revenue",
    subtitle: "Quarterly (or trailing-4-quarter TTM) capital expenditure across Amazon, Alphabet, Microsoft, Meta, and Oracle, plus topline comparison against Nvidia data-center revenue, US data-center construction, and OpenAI+Anthropic ARR.",
    datasetId: DATASET_ID,
    primaryFile: () => state.view === "topline" ? "topline.csv" : "capex.csv",
    provenance: () => ({ files: [state.view === "topline" ? "ai-topline.json" : "capex.json"] }),
    meta,
    legendNode: legendHost,
    backAction: { label: "Overview", onClick: () => navigate("financials", "overview") },
    controls: [
      segmentedControl(
        "Series",
        [
          { value: "capex", label: "By hyperscaler" },
          { value: "topline", label: "Investment vs AI revenue" },
        ],
        state.view,
        (v) => {
          state.view = v;
          rebuildLegend();
          replaceParams({ view: v === "capex" ? "" : v });
          redraw();
        }
      ),
      segmentedControl(
        "Window",
        [
          { value: "quarterly", label: "Quarterly" },
          { value: "ttm", label: "TTM (4-qtr sum)" },
        ],
        state.mode,
        (v) => {
          state.mode = v;
          redraw();
        }
      ),
      segmentedControl(
        "Style",
        [
          { value: "line", label: "Lines" },
          { value: "stack", label: "Stacked area" },
        ],
        state.chart,
        (v) => {
          state.chart = v;
          redraw();
        }
      ),
    ],
    renderPlot: (width) => {
      if (state.view === "topline") {
        return Plot.plot({
          width,
          height: 440,
          marginLeft: 66,
          marginRight: 30,
          marginTop: 18,
          marginBottom: 52,
          style: plotStyle(),
          x: { type: "utc", label: "Date", labelAnchor: "center", grid: true },
          y: { type: "log", ticks: [1, 3, 10, 30, 100, 300, 600], tickFormat: (d) => `$${d}B`, label: "Annualized rate ($B, log)", labelAnchor: "center", grid: true },
          marks: [
            Plot.line(topline, { x: "date", y: "val", z: "series", stroke: (d) => seriesColor(d.series), strokeWidth: 2.2 }),
            Plot.dot(topline, {
              x: "date",
              y: "val",
              r: 3.2,
              fill: (d) => seriesColor(d.series),
              tip: true,
              title: (d) => `${d.series} (${d.dateStr})\n${fmtUsdB(d.val)}${d.note ? `\n${d.note}` : ""}`,
            }),
          ],
        });
      }

      // Compute quarterly or TTM per company
      let rows = capex;
      if (state.mode === "ttm") {
        const byCo = new Map();
        for (const r of capex) {
          if (!byCo.has(r.series)) byCo.set(r.series, []);
          byCo.get(r.series).push(r);
        }
        rows = [];
        for (const seq of byCo.values()) {
          const sorted = [...seq].sort((a, b) => a.date - b.date);
          for (let i = 3; i < sorted.length; i++) {
            const sum = sorted[i].val + sorted[i - 1].val + sorted[i - 2].val + sorted[i - 3].val;
            rows.push({ ...sorted[i], val: sum });
          }
        }
      }

      const yLabel = state.mode === "ttm" ? "Trailing-4-quarter capex ($B)" : "Quarterly capex ($B)";
      const marks =
        state.chart === "stack"
          ? [
              Plot.areaY(
                rows,
                Plot.stackY({
                  x: "date",
                  y: "val",
                  fill: (d) => seriesColor(d.series),
                  fillOpacity: 0.78,
                  stroke: "var(--panel)",
                  strokeWidth: 0.6,
                  title: (d) => `${d.series} (${d.dateStr}): ${fmtUsdB(d.val)}`,
                  tip: true,
                })
              ),
            ]
          : [
              Plot.line(rows, { x: "date", y: "val", z: "series", stroke: (d) => seriesColor(d.series), strokeWidth: 2.2 }),
              Plot.dot(rows, {
                x: "date",
                y: "val",
                r: 3.2,
                fill: (d) => seriesColor(d.series),
                tip: true,
                title: (d) => `${d.series} (${d.dateStr}): ${fmtUsdB(d.val)}`,
              }),
            ];

      return Plot.plot({
        width,
        height: 440,
        marginLeft: 66,
        marginRight: 28,
        marginTop: 18,
        marginBottom: 52,
        style: plotStyle(),
        x: { type: "utc", label: "Quarter end", labelAnchor: "center", grid: true },
        y: { tickFormat: (d) => `$${d}B`, label: yLabel, labelAnchor: "center", grid: true },
        marks,
      });
    },
  });

  redraw = zoom.redraw;
  container.appendChild(zoom.element);
}

/* ==========================================================================
   TAB 4: VALUATIONS
   ========================================================================== */
async function renderValuationsTab(container, params) {
  const { meta, valuations } = await loadFinData();
  const state = { scale: params.scale === "linear" ? "linear" : "log" };
  let redraw = () => {};

  const legend = el(
    "div",
    { class: "pers-legend" },
    ...["OpenAI", "Anthropic", "xAI"].map((s) =>
      el("span", { class: "pers-legend-item" }, el("span", { class: "pers-swatch", style: { background: seriesColor(s) } }), s)
    )
  );

  const zoom = renderZoomFrame({
    title: "Frontier AI Lab Post-Money Valuations (USD Billions)",
    subtitle: "Disclosed primary and secondary post-money valuations for OpenAI, Anthropic, and xAI.",
    datasetId: DATASET_ID,
    primaryFile: "valuations.csv",
    provenance: { files: ["valuations.json"] },
    meta,
    legendNode: legend,
    backAction: { label: "Overview", onClick: () => navigate("financials", "overview") },
    controls: [
      segmentedControl(
        "Y-scale",
        [
          { value: "log", label: "Log ($B)" },
          { value: "linear", label: "Linear ($B)" },
        ],
        state.scale,
        (v) => {
          state.scale = v;
          replaceParams({ scale: v === "log" ? "" : v });
          redraw();
        }
      ),
    ],
    renderPlot: (width) => {
      const theme = getPlotTheme();
      const isLog = state.scale === "log";
      return Plot.plot({
        width,
        height: 440,
        marginLeft: 80,
        marginRight: 28,
        marginTop: 18,
        marginBottom: 52,
        style: plotStyle(),
        x: { type: "utc", label: "Round / disclosure date", labelAnchor: "center", grid: true },
        y: isLog
          ? { type: "log", domain: [0.5, Math.max(1000, ...valuations.map((r) => r.val)) * 1.5], ticks: [1, 3, 10, 30, 100, 300, 1000], tickFormat: (d) => `$${d}B`, label: "Post-money valuation ($B, log)", labelAnchor: "center", grid: true }
          : { domain: [0, Math.max(...valuations.map((r) => r.val)) * 1.1], tickFormat: (d) => `$${d}B`, label: "Post-money valuation ($B)", labelAnchor: "center", grid: true },
        marks: [
          Plot.line(valuations, { x: "date", y: "val", z: "series", stroke: (d) => seriesColor(d.series), strokeWidth: 2.3 }),
          Plot.dot(valuations, {
            x: "date",
            y: "val",
            r: 5,
            fill: (d) => (d.est ? theme.panel : seriesColor(d.series)),
            stroke: (d) => (d.est ? seriesColor(d.series) : theme.panel),
            strokeWidth: 1.7,
            tip: true,
            title: (d) => `${d.series} (${d.dateStr})\n${fmtUsdB(d.val)}${d.period ? ` · ${d.period}` : ""}${d.note ? `\n${d.note}` : ""}`,
          }),
          Plot.text(valuations, {
            x: "date",
            y: "val",
            text: (d) => fmtUsdB(d.val),
            dx: 7,
            dy: -5,
            textAnchor: "start",
            fontSize: 10,
            fill: (d) => seriesColor(d.series),
            stroke: theme.panel,
            strokeWidth: 3,
            paintOrder: "stroke",
          }),
        ],
      });
    },
  });

  redraw = zoom.redraw;
  container.appendChild(zoom.element);
}

/* ==========================================================================
   TAB 5: INFERENCE COSTS
   ========================================================================== */
async function renderInferenceCostsTab(container, params) {
  const { costMeta, costs, costFit } = await loadFinData();
  const state = {
    xMode: params.x === "time" ? "time" : "eci",
    minEci: ["0", "125", "135", "145"].includes(params.eci) ? Number(params.eci) : 135,
  };
  let redraw = () => {};

  const legend = el(
    "div",
    { class: "pers-legend" },
    ...["Anthropic", "OpenAI", "Google DeepMind", "DeepSeek", "Alibaba", "xAI"].map((lab) =>
      el("span", { class: "pers-legend-item" }, el("span", { class: "pers-swatch", style: { background: getLabColor(lab) } }), lab)
    )
  );

  const zoom = renderZoomFrame({
    title: "Benchmark Inference Cost Index vs Capability (ECI) and Time",
    subtitle:
      `Log-linear benchmark-run cost index fitted from the cost columns of Epoch AI's benchmark files across ${costFit.pairs} model-benchmark pairs (${costFit.benchmarks} benchmarks, R² = ${costFit.r2}; includes reasoning token overhead). Switch to Release Date to track the declining cost floor for models above a fixed ECI capability threshold.`,
    datasetId: COST_DATASET_ID,
    primaryFile: "cost_index.csv",
    provenance: { costIndex: true },
    meta: costMeta,
    legendNode: legend,
    backAction: { label: "Overview", onClick: () => navigate("financials", "overview") },
    controls: [
      segmentedControl(
        "X-axis",
        [
          { value: "eci", label: "Capability (ECI)" },
          { value: "time", label: "Release date (fixed ECI floor)" },
        ],
        state.xMode,
        (v) => {
          state.xMode = v;
          replaceParams({ x: v === "eci" ? "" : v });
          redraw();
        }
      ),
      selectControl(
        "Min ECI filter",
        [
          { value: "0", label: "All models" },
          { value: "125", label: "ECI ≥ 125" },
          { value: "135", label: "ECI ≥ 135" },
          { value: "145", label: "ECI ≥ 145" },
        ],
        String(state.minEci),
        (v) => {
          state.minEci = Number(v);
          redraw();
        }
      ),
    ],
    renderPlot: (width) => {
      const theme = getPlotTheme();
      const rows = costs.filter((c) => c.cost > 0 && (state.minEci === 0 || (c.eci !== null && c.eci >= state.minEci)));
      const plotted = state.xMode === "eci" ? rows.filter((c) => c.eci !== null) : rows;
      if (!plotted.length) return el("div", { style: { padding: "32px", textAlign: "center" } }, "No models match this ECI filter.");

      const marks = [
        Plot.gridY({ stroke: theme.grid, strokeOpacity: 0.7 }),
        Plot.gridX({ stroke: theme.grid, strokeOpacity: 0.45 }),
      ];

      if (state.xMode === "time") {
        // Running minimum (cheapest model meeting minEci threshold over time)
        const floor = [];
        let best = Infinity;
        for (const r of [...plotted].sort((a, b) => a.date - b.date)) {
          if (r.cost < best) {
            best = r.cost;
            floor.push(r);
          }
        }
        marks.push(
          Plot.line(floor, { x: "date", y: "cost", stroke: theme.ink, strokeWidth: 2, curve: "step-after" })
        );
      }

      marks.push(
        Plot.dot(plotted, {
          x: state.xMode === "eci" ? "eci" : "date",
          y: "cost",
          r: 4.2,
          fill: (d) => getLabColor(d.lab),
          stroke: theme.panel,
          strokeWidth: 0.9,
          fillOpacity: 0.85,
          tip: true,
          title: (d) =>
            `${d.model} (${d.lab})\nDate: ${d.dateStr}${d.eci !== null ? `\nECI: ${d.eci.toFixed(1)}` : ""}\nRelative benchmark cost: ${d.cost.toFixed(3)}× (${d.nBench} benches)`,
        })
      );

      return Plot.plot({
        width,
        height: 440,
        marginLeft: 64,
        marginRight: 28,
        marginTop: 18,
        marginBottom: 52,
        style: plotStyle(),
        x: state.xMode === "eci" ? { label: "Epoch ECI score", labelAnchor: "center" } : { type: "utc", label: "Model release date", labelAnchor: "center" },
        y: { type: "log", label: "Relative benchmark-run cost index (log scale)", labelAnchor: "center" },
        marks,
      });
    },
  });

  redraw = zoom.redraw;
  container.appendChild(zoom.element);
}

export const financialsDashboard = {
  id: "financials",
  label: "Financials",
  description: "AI lab revenue, hyperscaler capex, private valuations, and inference cost trajectories.",
  defaultTab: "overview",
  tabs: [
    { id: "overview", label: "Overview", kind: "facet", render: renderOverview },
    { id: "revenue", label: "Lab Revenue", kind: "zoom", render: renderRevenueTab },
    { id: "capex", label: "Capex", kind: "zoom", render: renderCapexTab },
    { id: "valuations", label: "Valuations", kind: "zoom", render: renderValuationsTab },
    { id: "inference-costs", label: "Inference Costs", kind: "zoom", render: renderInferenceCostsTab },
  ],
};
