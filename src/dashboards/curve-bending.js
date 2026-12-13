import * as Plot from "@observablehq/plot";
import {
  checkboxControl,
  el,
  renderFacetCard,
  renderFacetGrid,
  renderPlaceholderFacet,
  renderPlaceholderZoom,
  renderZoomFrame,
  segmentedControl,
} from "../components.js";
import { getMeta, loadCsv } from "../data.js";
import { navigate, replaceParams } from "../router.js";
import { SERIES_COLORS, getPlotTheme, parseQuarterToDate, plotStyle } from "../theme.js";

function parseCurlRow(r) {
  return {
    quarter: r.quarter,
    date: parseQuarterToDate(r.quarter),
    total: Number(r.total),
    ai_attributed: Number(r.ai_attributed),
    other_attributed: Number(r.other_attributed),
  };
}

function parseErdosRow(r) {
  return {
    month: r.month,
    date: new Date(r.date + "T00:00:00Z"),
    dateStr: r.date,
    total_problems: Number(r.total_problems),
    total_solved: Number(r.total_solved),
    lean_formalized: Number(r.lean_formalized),
  };
}

function parseNanogptRow(r) {
  return {
    record: Number(r.record),
    kind: r.kind,
    date: new Date(r.date + "T00:00:00Z"),
    dateStr: r.date,
    minutes: Number(r.minutes),
    agent: r.agent || "human",
    ai_system: r.ai_system || "",
    note: r.note || "",
  };
}

function agentColor(agent) {
  if (agent === "ai" || agent === "ai_credited") return SERIES_COLORS.ai;
  if (agent === "ai_assisted") return SERIES_COLORS.aiAssisted;
  return SERIES_COLORS.primary;
}

async function renderOverviewTab(container) {
  const [curlRows, erdosRows, nanoRows] = await Promise.all([
    loadCsv("cyber-curl", "data.csv", parseCurlRow),
    loadCsv("math-erdos", "data.csv", parseErdosRow),
    loadCsv("algorithms-nanogpt", "data.csv", parseNanogptRow),
  ]);

  const curlRecent = curlRows.filter((d) => d.date && d.date.getUTCFullYear() >= 2015);
  const nanoAccepted = nanoRows.filter((d) => d.kind === "record");

  const liveCards = [
    renderFacetCard({
      title: "curl vulnerability disclosures",
      subtitle: "Cyber · quarterly advisories split by AI credit",
      badge: "live · accelerating",
      badgeTone: "live",
      footerLeft: "cyber-curl · 2026-10-14",
      onClick: () => navigate("curve-bending", "cyber"),
      renderPlot: (width) => {
        const theme = getPlotTheme();
        const stacked = curlRecent.flatMap((d) => [
          { date: d.date, quarter: d.quarter, count: d.other_attributed, kind: "Other" },
          { date: d.date, quarter: d.quarter, count: d.ai_attributed, kind: "AI-attributed" },
        ]);
        return Plot.plot({
          width,
          height: 160,
          marginLeft: 38,
          marginRight: 10,
          marginTop: 10,
          marginBottom: 26,
          style: plotStyle(true),
          x: { type: "utc", label: null, ticks: 5 },
          y: { label: null, ticks: 4 },
          color: { domain: ["Other", "AI-attributed"], range: [SERIES_COLORS.human, SERIES_COLORS.ai] },
          marks: [
            Plot.gridY({ stroke: theme.grid, strokeOpacity: 0.65 }),
            Plot.rectY(stacked, {
              x: "date",
              y: "count",
              fill: "kind",
              interval: "3 months",
            }),
          ],
        });
      },
    }),

    renderFacetCard({
      title: "Erdős problems catalogue",
      subtitle: "Math problems · solved & Lean-formalized stocks",
      badge: "live · inconclusive",
      badgeTone: "live",
      footerLeft: "math-erdos · 2026-12-05",
      onClick: () => navigate("curve-bending", "math-problems"),
      renderPlot: (width) => {
        const theme = getPlotTheme();
        const long = erdosRows.flatMap((d) => [
          { date: d.date, value: d.total_solved, series: "Solved" },
          { date: d.date, value: d.lean_formalized, series: "Lean formalized" },
        ]);
        return Plot.plot({
          width,
          height: 160,
          marginLeft: 42,
          marginRight: 10,
          marginTop: 10,
          marginBottom: 26,
          style: plotStyle(true),
          x: { type: "utc", label: null, ticks: 4 },
          y: { label: null, ticks: 4 },
          color: { domain: ["Solved", "Lean formalized"], range: [SERIES_COLORS.primary, SERIES_COLORS.secondary] },
          marks: [
            Plot.gridY({ stroke: theme.grid, strokeOpacity: 0.65 }),
            Plot.line(long, { x: "date", y: "value", stroke: "series", strokeWidth: 1.8 }),
            Plot.dot(long, { x: "date", y: "value", fill: "series", r: 2.2 }),
          ],
        });
      },
    }),

    renderFacetCard({
      title: "modded-nanogpt speedrun",
      subtitle: "Optimization · minutes to val loss <= 3.28 (log)",
      badge: "live · accelerating",
      badgeTone: "live",
      footerLeft: "algorithms-nanogpt · 2026-12-05",
      onClick: () => navigate("curve-bending", "optimization"),
      renderPlot: (width) => {
        const theme = getPlotTheme();
        return Plot.plot({
          width,
          height: 160,
          marginLeft: 40,
          marginRight: 10,
          marginTop: 10,
          marginBottom: 26,
          style: plotStyle(true),
          x: { type: "utc", label: null, ticks: 4 },
          y: { type: "log", label: null, ticks: 4 },
          marks: [
            Plot.gridY({ stroke: theme.grid, strokeOpacity: 0.65 }),
            Plot.line(nanoAccepted, {
              x: "date",
              y: "minutes",
              stroke: theme.muted,
              strokeWidth: 1.4,
              curve: "step-after",
            }),
            Plot.dot(nanoAccepted, {
              x: "date",
              y: "minutes",
              fill: (d) => agentColor(d.agent),
              r: 2.6,
            }),
          ],
        });
      },
    }),
  ];

  const placeholderCards = [
    renderPlaceholderFacet({
      title: "Math bounds & records",
      subtitle: "Sphere packing, autoconvolution, matrix omega, AlphaEvolve records",
      chartType: "step / record frontier",
      targetDatasetId: "math-bounds-*",
      sourceHint: "ai-discovery-data",
      onClick: () => navigate("curve-bending", "math-bounds"),
    }),
    renderPlaceholderFacet({
      title: "Forecast error & economic growth forecasts",
      subtitle: "Forecasting skill over time + economist vs AI insider growth forecasts",
      chartType: "time-series + range scatter",
      targetDatasetId: "forecasts-*",
      sourceHint: "ai-discovery-data + 2025-10-19-forecasts-of-AI-growth",
      onClick: () => navigate("curve-bending", "forecasts"),
    }),
    renderPlaceholderFacet({
      title: "Cyber: NVD, KEV, OpenSSL, OSS-Fuzz",
      subtitle: "Additional vulnerability discovery & exploitation series",
      chartType: "quarterly / monthly time-series",
      targetDatasetId: "cyber-*",
      sourceHint: "ai-discovery-data",
      onClick: () => navigate("curve-bending", "cyber"),
    }),
    renderPlaceholderFacet({
      title: "Other output baselines",
      subtitle: "arXiv submissions, Crossref DOIs, GitHub pushes, integer factorization",
      chartType: "denominator & volume series",
      targetDatasetId: "output-*",
      sourceHint: "ai-discovery-data",
      onClick: () => navigate("curve-bending", "other"),
    }),
  ];

  container.appendChild(el("div", { class: "facet-section-title" }, "Live sample series (click any facet to zoom)"));
  container.appendChild(renderFacetGrid(liveCards));
  container.appendChild(el("div", { class: "facet-section-title" }, "Queued Stage 2 domain series (ai-discovery-data)"));
  container.appendChild(renderFacetGrid(placeholderCards));
}

async function renderCyberTab(container, params) {
  const [meta, rows] = await Promise.all([
    getMeta("cyber-curl"),
    loadCsv("cyber-curl", "data.csv", parseCurlRow),
  ]);

  const state = {
    from: ["2000", "2014", "2022"].includes(params.from) ? params.from : "2014",
    split: params.split !== "0",
  };

  let redrawFn = () => {};
  const sync = () => {
    replaceParams({
      from: state.from === "2014" ? "" : state.from,
      split: state.split ? "" : "0",
    });
    redrawFn();
  };

  const legendNode = el(
    "div",
    { class: "legend-row" },
    el("span", { class: "legend-pill is-static" }, el("span", { class: "swatch", style: { background: SERIES_COLORS.ai } }), "AI-attributed"),
    el("span", { class: "legend-pill is-static" }, el("span", { class: "swatch", style: { background: SERIES_COLORS.human } }), "Other-attributed")
  );

  const zoom = renderZoomFrame({
    title: "curl Vulnerability Disclosures per Quarter",
    subtitle: "Published curl security advisories by disclosure quarter, split by explicit AI finder credit.",
    datasetId: "cyber-curl",
    primaryFile: "data.csv",
    meta,
    legendNode,
    backAction: { label: "Overview", onClick: () => navigate("curve-bending", "overview") },
    controls: [
      segmentedControl(
        "Window",
        [
          { value: "2000", label: "All (2000+)" },
          { value: "2014", label: "2014+" },
          { value: "2022", label: "2022+" },
        ],
        state.from,
        (v) => {
          state.from = v;
          sync();
        }
      ),
      checkboxControl("Split by AI attribution", state.split, (v) => {
        state.split = v;
        sync();
      }),
    ],
    renderPlot: (width) => {
      const theme = getPlotTheme();
      const minYear = Number(state.from);
      const filtered = rows.filter((d) => d.date && d.date.getUTCFullYear() >= minYear);

      if (!state.split) {
        return Plot.plot({
          width,
          height: 390,
          marginLeft: 46,
          marginRight: 18,
          marginTop: 16,
          marginBottom: 36,
          style: plotStyle(),
          x: { type: "utc", label: "Quarter" },
          y: { label: "Vulnerabilities disclosed" },
          marks: [
            Plot.gridY({ stroke: theme.grid, strokeOpacity: 0.7 }),
            Plot.rectY(filtered, {
              x: "date",
              y: "total",
              fill: SERIES_COLORS.primary,
              interval: "3 months",
              tip: true,
              title: (d) => `${d.quarter}\nTotal: ${d.total}\nAI-attributed: ${d.ai_attributed}\nOther: ${d.other_attributed}`,
            }),
          ],
        });
      }

      const stacked = filtered.flatMap((d) => [
        { date: d.date, quarter: d.quarter, count: d.other_attributed, kind: "Other-attributed", total: d.total, ai: d.ai_attributed },
        { date: d.date, quarter: d.quarter, count: d.ai_attributed, kind: "AI-attributed", total: d.total, ai: d.ai_attributed },
      ]);

      return Plot.plot({
        width,
        height: 390,
        marginLeft: 46,
        marginRight: 18,
        marginTop: 16,
        marginBottom: 36,
        style: plotStyle(),
        x: { type: "utc", label: "Quarter" },
        y: { label: "Vulnerabilities disclosed" },
        color: { domain: ["Other-attributed", "AI-attributed"], range: [SERIES_COLORS.human, SERIES_COLORS.ai] },
        marks: [
          Plot.gridY({ stroke: theme.grid, strokeOpacity: 0.7 }),
          Plot.rectY(stacked, {
            x: "date",
            y: "count",
            fill: "kind",
            interval: "3 months",
            tip: true,
            title: (d) => `${d.quarter} (${d.kind})\nCount: ${d.count}\nQuarter total: ${d.total} (AI: ${d.ai})`,
          }),
        ],
      });
    },
  });

  redrawFn = zoom.redraw;
  container.appendChild(zoom.element);
  container.appendChild(el("div", { class: "facet-section-title" }, "Additional cyber series queued from ai-discovery-data"));
  container.appendChild(
    renderFacetGrid([
      renderPlaceholderFacet({ title: "NVD disclosed CVEs", subtitle: "Annual/monthly CVE volume", targetDatasetId: "cyber-nvd-disclosed", sourceHint: "ai-discovery-data" }),
      renderPlaceholderFacet({ title: "CISA KEV exploited", subtitle: "Known exploited vulnerabilities", targetDatasetId: "cyber-kev-exploited", sourceHint: "ai-discovery-data" }),
      renderPlaceholderFacet({ title: "OSS-Fuzz & OpenSSL & Firefox", subtitle: "Fuzzing & major C/C++ project disclosures", targetDatasetId: "cyber-oss-fuzz", sourceHint: "ai-discovery-data" }),
    ])
  );
}

async function renderMathProblemsTab(container, params) {
  const [meta, rows] = await Promise.all([
    getMeta("math-erdos"),
    loadCsv("math-erdos", "data.csv", parseErdosRow),
  ]);

  const state = {
    mode: params.mode === "pct" ? "pct" : "counts",
  };
  let redrawFn = () => {};

  const legendNode = el(
    "div",
    { class: "legend-row" },
    el("span", { class: "legend-pill is-static" }, el("span", { class: "swatch", style: { background: SERIES_COLORS.human } }), "Catalogued"),
    el("span", { class: "legend-pill is-static" }, el("span", { class: "swatch", style: { background: SERIES_COLORS.primary } }), "Marked solved"),
    el("span", { class: "legend-pill is-static" }, el("span", { class: "swatch", style: { background: SERIES_COLORS.secondary } }), "Lean formalized")
  );

  const zoom = renderZoomFrame({
    title: "Erdős Problems Catalogue: Solved & Formalized Stocks",
    subtitle: "Monthly snapshots from teorth/erdosproblems tracking total problems catalogued, statuses marked solved, and statements formalized in Lean.",
    datasetId: "math-erdos",
    primaryFile: "data.csv",
    meta,
    legendNode,
    backAction: { label: "Overview", onClick: () => navigate("curve-bending", "overview") },
    controls: [
      segmentedControl(
        "Display",
        [
          { value: "counts", label: "Problem counts" },
          { value: "pct", label: "% of catalogue" },
        ],
        state.mode,
        (v) => {
          state.mode = v;
          replaceParams({ mode: v === "counts" ? "" : v });
          redrawFn();
        }
      ),
    ],
    renderPlot: (width) => {
      const theme = getPlotTheme();
      const series =
        state.mode === "counts"
          ? rows.flatMap((d) => [
              { date: d.date, dateStr: d.dateStr, value: d.total_problems, series: "Catalogued" },
              { date: d.date, dateStr: d.dateStr, value: d.total_solved, series: "Marked solved" },
              { date: d.date, dateStr: d.dateStr, value: d.lean_formalized, series: "Lean formalized" },
            ])
          : rows.flatMap((d) => [
              { date: d.date, dateStr: d.dateStr, value: (d.total_solved / d.total_problems) * 100, series: "Marked solved" },
              { date: d.date, dateStr: d.dateStr, value: (d.lean_formalized / d.total_problems) * 100, series: "Lean formalized" },
            ]);

      return Plot.plot({
        width,
        height: 390,
        marginLeft: 52,
        marginRight: 20,
        marginTop: 16,
        marginBottom: 36,
        style: plotStyle(),
        x: { type: "utc", label: "Snapshot date" },
        y: {
          label: state.mode === "counts" ? "Problems (cumulative stock)" : "Share of catalogued problems (%)",
          domain: state.mode === "pct" ? [0, 100] : [0, Math.max(...rows.map((r) => r.total_problems)) * 1.06],
        },
        color: {
          domain: ["Catalogued", "Marked solved", "Lean formalized"],
          range: [SERIES_COLORS.human, SERIES_COLORS.primary, SERIES_COLORS.secondary],
        },
        marks: [
          Plot.gridY({ stroke: theme.grid, strokeOpacity: 0.7 }),
          Plot.line(series, { x: "date", y: "value", stroke: "series", strokeWidth: 2 }),
          Plot.dot(series, {
            x: "date",
            y: "value",
            fill: "series",
            r: 3.5,
            tip: true,
            title: (d) =>
              `${d.series}\nDate: ${d.dateStr}\n${state.mode === "counts" ? `${d.value} problems` : `${d.value.toFixed(1)}% of catalogue`}`,
          }),
        ],
      });
    },
  });

  redrawFn = zoom.redraw;
  container.appendChild(zoom.element);
  container.appendChild(el("div", { class: "facet-section-title" }, "Additional math problem lists queued from ai-discovery-data"));
  container.appendChild(
    renderFacetGrid([
      renderPlaceholderFacet({ title: "FrontierMath Open Problems", subtitle: "Epoch AI open research problems resolved", targetDatasetId: "math-frontiermath-open", sourceHint: "ai-discovery-data" }),
      renderPlaceholderFacet({ title: "Prestige lists (Millennium, Hilbert, Smale, Landau)", subtitle: "Long-run resolution ledgers", targetDatasetId: "math-prestige-lists", sourceHint: "ai-discovery-data" }),
    ])
  );
}

function renderMathBoundsTab(container) {
  container.appendChild(
    renderFacetGrid([
      renderPlaceholderFacet({ title: "Sphere packing & kissing numbers", subtitle: "Best known packing densities / bounds", chartType: "record frontier", targetDatasetId: "math-sphere-packing", sourceHint: "ai-discovery-data" }),
      renderPlaceholderFacet({ title: "Autoconvolution & Sidon bounds", subtitle: "Additive combinatorics constant improvements", chartType: "record frontier", targetDatasetId: "math-sums-autoconvolution", sourceHint: "ai-discovery-data" }),
      renderPlaceholderFacet({ title: "Matrix multiplication exponent ω", subtitle: "Asymptotic exponent improvements over time", chartType: "step frontier", targetDatasetId: "matrix-omega", sourceHint: "ai-discovery-data" }),
      renderPlaceholderFacet({ title: "AlphaEvolve records & optimization constants", subtitle: "AI-discovered vs human-discovered mathematical bounds", chartType: "event timeline", targetDatasetId: "math-alphaevolve-records", sourceHint: "ai-discovery-data" }),
    ])
  );
}

async function renderOptimizationTab(container, params) {
  const [meta, rows] = await Promise.all([
    getMeta("algorithms-nanogpt"),
    loadCsv("algorithms-nanogpt", "data.csv", parseNanogptRow),
  ]);

  const state = {
    scale: params.scale === "linear" ? "linear" : "log",
    acceptedOnly: params.all !== "1",
  };
  let redrawFn = () => {};
  const sync = () => {
    replaceParams({
      scale: state.scale === "log" ? "" : state.scale,
      all: state.acceptedOnly ? "" : "1",
    });
    redrawFn();
  };

  const legendNode = el(
    "div",
    { class: "legend-row" },
    el("span", { class: "legend-pill is-static" }, el("span", { class: "swatch", style: { background: SERIES_COLORS.primary } }), "Human"),
    el("span", { class: "legend-pill is-static" }, el("span", { class: "swatch", style: { background: SERIES_COLORS.aiAssisted } }), "AI-assisted"),
    el("span", { class: "legend-pill is-static" }, el("span", { class: "swatch", style: { background: SERIES_COLORS.ai } }), "AI-credited")
  );

  const zoom = renderZoomFrame({
    title: "modded-nanogpt Training Speedrun Records",
    subtitle: "Wall-clock training minutes on 8×H100 to reach fixed validation loss target (<=3.28). Lower is faster.",
    datasetId: "algorithms-nanogpt",
    primaryFile: "data.csv",
    meta,
    legendNode,
    backAction: { label: "Overview", onClick: () => navigate("curve-bending", "overview") },
    controls: [
      segmentedControl(
        "Y-axis",
        [
          { value: "log", label: "Log" },
          { value: "linear", label: "Linear" },
        ],
        state.scale,
        (v) => {
          state.scale = v;
          sync();
        }
      ),
      checkboxControl("Accepted records only", state.acceptedOnly, (v) => {
        state.acceptedOnly = v;
        sync();
      }),
    ],
    renderPlot: (width) => {
      const theme = getPlotTheme();
      const filtered = state.acceptedOnly ? rows.filter((d) => d.kind === "record") : rows;
      const accepted = rows.filter((d) => d.kind === "record").sort((a, b) => a.date - b.date);

      return Plot.plot({
        width,
        height: 400,
        marginLeft: 52,
        marginRight: 20,
        marginTop: 16,
        marginBottom: 36,
        style: plotStyle(),
        x: { type: "utc", label: "Record date" },
        y: { type: state.scale, label: "Training time (minutes, lower = faster)" },
        marks: [
          Plot.gridY({ stroke: theme.grid, strokeOpacity: 0.7 }),
          Plot.line(accepted, {
            x: "date",
            y: "minutes",
            stroke: theme.muted,
            strokeWidth: 1.5,
            curve: "step-after",
          }),
          Plot.dot(filtered, {
            x: "date",
            y: "minutes",
            fill: (d) => agentColor(d.agent),
            stroke: theme.bg,
            strokeWidth: 0.8,
            r: (d) => (d.kind === "record" ? 4.2 : 3.2),
            fillOpacity: (d) => (d.kind === "record" ? 0.92 : 0.45),
            tip: true,
            title: (d) =>
              `Record #${d.record || "PR"} (${d.kind})\nDate: ${d.dateStr}\nTime: ${d.minutes} min\nAttribution: ${d.agent}${d.ai_system ? ` (${d.ai_system})` : ""}${d.note ? `\nNote: ${d.note}` : ""}`,
          }),
        ],
      });
    },
  });

  redrawFn = zoom.redraw;
  container.appendChild(zoom.element);
  container.appendChild(el("div", { class: "facet-section-title" }, "Additional algorithmic / optimization series queued"));
  container.appendChild(
    renderFacetGrid([
      renderPlaceholderFacet({ title: "MIPLIB & Gurobi solver speedups", subtitle: "MILP solver benchmark frontier", targetDatasetId: "algorithms-miplib", sourceHint: "ai-discovery-data" }),
      renderPlaceholderFacet({ title: "enwik9 compression & CIFAR-10 speedrun", subtitle: "Fixed-target compression & vision training records", targetDatasetId: "algorithms-enwik9", sourceHint: "ai-discovery-data" }),
      renderPlaceholderFacet({ title: "Stockfish Elo & CVRPLIB", subtitle: "Engine strength & routing bounds", targetDatasetId: "algorithms-stockfish", sourceHint: "ai-discovery-data" }),
    ])
  );
}

function renderForecastsTab(container) {
  container.appendChild(
    renderPlaceholderZoom({
      title: "Forecast Error & Economic Growth Forecasts",
      subtitle: "Real-world forecasting accuracy (Brier / log score) alongside AI excess GDP/TFP growth forecasts (2025–2035).",
      plannedChart: "Two-part view: (1) forecast error time-series from ai-discovery-data; (2) log-scale excess growth range scatter (AI insiders vs economists) cannibalized from 2025-10-19-forecasts-of-AI-growth.html.",
      targetDatasetId: "forecasts-ai-growth",
      sourceHint: "tecunningham.github.io/posts/2025-10-19-forecasts-of-AI-growth.html + ai-discovery-data/problems/forecast-error",
      plannedControls: ["Log / linear growth axis", "Forecasts only vs include scenarios", "Join repeat authors", "Group filter (Economists / AI insiders)"],
    })
  );
}

function renderOtherTab(container) {
  container.appendChild(
    renderFacetGrid([
      renderPlaceholderFacet({ title: "arXiv monthly submissions", subtitle: "Denominator frame: research paper volume", targetDatasetId: "output-arxiv", sourceHint: "ai-discovery-data" }),
      renderPlaceholderFacet({ title: "Crossref DOI registrations", subtitle: "Global scholarly publication output", targetDatasetId: "output-crossref", sourceHint: "ai-discovery-data" }),
      renderPlaceholderFacet({ title: "GitHub push volume", subtitle: "Open-source code activity baseline", targetDatasetId: "output-github-pushes", sourceHint: "ai-discovery-data" }),
      renderPlaceholderFacet({ title: "Integer factorization records", subtitle: "RSA / GNFS bit-length frontier", targetDatasetId: "integer-factorization", sourceHint: "ai-discovery-data" }),
    ])
  );
}

export const curveBendingDashboard = {
  id: "curve-bending",
  label: "Curve-Bending",
  description: "Real-world discovery, security, mathematical, algorithmic, and forecasting time-series.",
  defaultTab: "overview",
  tabs: [
    { id: "overview", label: "Overview", kind: "facet", render: renderOverviewTab },
    { id: "cyber", label: "Cyber", kind: "zoom", render: renderCyberTab },
    { id: "math-problems", label: "Math Problems", kind: "zoom", render: renderMathProblemsTab },
    { id: "math-bounds", label: "Math Bounds", kind: "facet", render: renderMathBoundsTab },
    { id: "optimization", label: "Optimization", kind: "zoom", render: renderOptimizationTab },
    { id: "forecasts", label: "Forecasts", kind: "zoom", render: renderForecastsTab },
    { id: "other", label: "Other", kind: "facet", render: renderOtherTab },
  ],
};
