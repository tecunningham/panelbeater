import * as Plot from "@observablehq/plot";
import {
  checkboxControl,
  el,
  renderFacetCard,
  renderFacetGrid,
  renderPlaceholderFacet,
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
  labSlug,
  logit,
  logitTicks,
  normalizeLab,
  plotStyle,
} from "../theme.js";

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

function frontierOf(rows) {
  const byDay = new Map();
  for (const r of rows) {
    const prev = byDay.get(r.dateStr);
    if (!prev || r.eci > prev.eci) byDay.set(r.dateStr, r);
  }
  const out = [];
  let best = -Infinity;
  for (const r of Array.from(byDay.values()).sort((a, b) => a.date - b.date)) {
    if (r.eci > best) {
      best = r.eci;
      out.push(r);
    }
  }
  return out;
}

const ECI_SLOPE = 0.116811;
const ECI_MID = 135;
const eciToLogit = (e) => (e - ECI_MID) * ECI_SLOPE;

async function renderLabsOverview(container) {
  const models = await loadCsv("eci-frontier", "models.csv", parseModelRow);
  const globalFrontier = frontierOf(models);
  const xDomain = [new Date("2023-01-01T00:00:00Z"), new Date("2026-12-01T00:00:00Z")];
  const yDomain = [75, 182];

  const cards = PRIMARY_LABS.map((lab) => {
    const labRows = models.filter((m) => m.lab === lab);
    const labFront = frontierOf(labRows);
    const latest = labFront[labFront.length - 1];
    const color = getLabColor(lab);

    return renderFacetCard({
      title: lab,
      subtitle: `${labRows.length} models · frontier ${latest ? latest.eci.toFixed(1) : "—"} ECI (${latest ? latest.model : ""})`,
      badge: latest ? `${latest.eci.toFixed(1)} ECI` : "—",
      badgeTone: "live",
      footerLeft: "eci-frontier (shared)",
      footerRight: "Lab panels →",
      onClick: () => navigate("labs", labSlug(lab)),
      renderPlot: (width) => {
        const theme = getPlotTheme();
        return Plot.plot({
          width,
          height: 160,
          marginLeft: 38,
          marginRight: 10,
          marginTop: 10,
          marginBottom: 26,
          style: plotStyle(true),
          x: { type: "utc", domain: xDomain, label: null, ticks: 4 },
          y: { domain: yDomain, label: null, ticks: 4 },
          marks: [
            Plot.gridY({ stroke: theme.grid, strokeOpacity: 0.65 }),
            Plot.line(globalFrontier, {
              x: "date",
              y: "eci",
              stroke: theme.muted,
              strokeDasharray: "3,3",
              strokeWidth: 1.2,
              strokeOpacity: 0.65,
              curve: "step-after",
            }),
            Plot.line(labFront, {
              x: "date",
              y: "eci",
              stroke: color,
              strokeWidth: 2,
              curve: "step-after",
            }),
            Plot.dot(labRows, {
              x: "date",
              y: "eci",
              fill: color,
              r: 2.6,
              fillOpacity: 0.78,
            }),
          ],
        });
      },
    });
  });

  container.appendChild(renderFacetGrid(cards));
}

function renderLabEciZoom(container, labName, meta, models, params) {
  const state = {
    from: ["2023", "2024", "2025"].includes(params.from) ? params.from : "2023",
    showGlobal: params.global !== "0",
    showCi: params.ci === "1",
  };
  let redrawFn = () => {};
  const sync = () => {
    replaceParams({
      zoom: "eci",
      from: state.from === "2023" ? "" : state.from,
      global: state.showGlobal ? "" : "0",
      ci: state.showCi ? "1" : "",
    });
    redrawFn();
  };

  const color = getLabColor(labName);
  const legendNode = el(
    "div",
    { class: "legend-row" },
    el("span", { class: "legend-pill is-static" }, el("span", { class: "swatch", style: { background: color } }), `${labName} models & frontier`),
    el("span", { class: "legend-pill is-static" }, el("span", { class: "swatch", style: { background: "#9aa3b5" } }), "Industry frontier")
  );

  const zoom = renderZoomFrame({
    title: `${labName} — Capability Frontier (ECI)`,
    subtitle: `Released models from ${labName} plotted against the industry-wide ECI frontier (shared dataset /datasets/eci-frontier/).`,
    datasetId: "eci-frontier",
    primaryFile: "models.csv",
    meta,
    legendNode,
    backAction: { label: `${labName} panels`, onClick: () => navigate("labs", labSlug(labName)) },
    controls: [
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
          sync();
        }
      ),
      checkboxControl("Industry frontier", state.showGlobal, (v) => {
        state.showGlobal = v;
        sync();
      }),
      checkboxControl("90% CI", state.showCi, (v) => {
        state.showCi = v;
        sync();
      }),
    ],
    renderPlot: (width) => {
      const theme = getPlotTheme();
      const minDate = new Date(`${state.from}-01-01T00:00:00Z`);
      const allFiltered = models.filter((m) => m.date >= minDate);
      const labRows = allFiltered.filter((m) => m.lab === labName);
      const labFront = frontierOf(labRows);
      const globalFront = frontierOf(allFiltered);

      const marks = [
        Plot.gridY({ stroke: theme.grid, strokeOpacity: 0.7 }),
        Plot.gridX({ stroke: theme.grid, strokeOpacity: 0.45 }),
      ];
      if (state.showGlobal) {
        marks.push(
          Plot.line(globalFront, {
            x: "date",
            y: "eci",
            stroke: theme.muted,
            strokeDasharray: "4,4",
            strokeWidth: 1.5,
            curve: "step-after",
          })
        );
      }
      if (state.showCi) {
        marks.push(
          Plot.link(labRows, {
            x1: "date",
            x2: "date",
            y1: "eci_lo",
            y2: "eci_hi",
            stroke: color,
            strokeOpacity: 0.45,
            strokeWidth: 1.5,
          })
        );
      }
      marks.push(
        Plot.line(labFront, {
          x: "date",
          y: "eci",
          stroke: color,
          strokeWidth: 2.2,
          curve: "step-after",
        }),
        Plot.dot(labRows, {
          x: "date",
          y: "eci",
          fill: color,
          stroke: theme.bg,
          strokeWidth: 0.9,
          r: 4.5,
          tip: true,
          title: (d) => `${d.model}\nDate: ${d.dateStr}\nECI: ${d.eci.toFixed(1)} (${d.eci_lo.toFixed(1)}–${d.eci_hi.toFixed(1)})`,
        })
      );

      return Plot.plot({
        width,
        height: 400,
        marginLeft: 50,
        marginRight: 20,
        marginTop: 14,
        marginBottom: 34,
        style: plotStyle(),
        x: { type: "utc", label: "Release date" },
        y: { label: "ECI score" },
        marks,
      });
    },
  });

  redrawFn = zoom.redraw;
  container.appendChild(zoom.element);
}

function renderLabDomainsZoom(container, labName, meta, scores, params) {
  const labScores = scores.filter((s) => s.lab === labName);
  const areas = Array.from(new Set(labScores.map((s) => s.area))).sort();
  const state = {
    area: areas.includes(params.area) ? params.area : "All",
    scale: params.scale === "pct" ? "pct" : "logodds",
  };
  let redrawFn = () => {};
  const sync = () => {
    replaceParams({
      zoom: "domains",
      area: state.area === "All" ? "" : state.area,
      scale: state.scale === "logodds" ? "" : state.scale,
    });
    redrawFn();
  };

  const legendNode = el(
    "div",
    { class: "legend-row" },
    areas.map((a) =>
      el(
        "span",
        { class: "legend-pill is-static" },
        el("span", { class: "swatch", style: { background: AREA_COLORS[a] || "#6b7280" } }),
        a
      )
    )
  );

  const zoom = renderZoomFrame({
    title: `${labName} — Benchmark Scores by Domain`,
    subtitle: `All Epoch benchmark evaluations for ${labName} models across domains (shared /datasets/eci-frontier/scores.csv).`,
    datasetId: "eci-frontier",
    primaryFile: "scores.csv",
    meta,
    legendNode,
    backAction: { label: `${labName} panels`, onClick: () => navigate("labs", labSlug(labName)) },
    controls: [
      selectControl("Domain", ["All", ...areas], state.area, (v) => {
        state.area = v;
        sync();
      }),
      segmentedControl(
        "Y-axis",
        [
          { value: "logodds", label: "Log-odds (%)" },
          { value: "pct", label: "Linear %" },
        ],
        state.scale,
        (v) => {
          state.scale = v;
          sync();
        }
      ),
    ],
    renderPlot: (width) => {
      const theme = getPlotTheme();
      const filtered = labScores
        .filter((s) => state.area === "All" || s.area === state.area)
        .map((s) => ({ ...s, yVal: state.scale === "logodds" ? logit(s.score) : s.score * 100 }));
      const yConfig =
        state.scale === "logodds"
          ? { label: "Benchmark accuracy (log-odds scale)", domain: [logit(0.008), logit(0.992)], ticks: logitTicks(false), tickFormat: fmtLogitPct }
          : { label: "Benchmark accuracy (%)", domain: [0, 100], tickFormat: (v) => `${v}%` };

      return Plot.plot({
        width,
        height: 400,
        marginLeft: 54,
        marginRight: 20,
        marginTop: 14,
        marginBottom: 34,
        style: plotStyle(),
        x: { type: "utc", label: "Release date" },
        y: yConfig,
        marks: [
          Plot.gridY({ stroke: theme.grid, strokeOpacity: 0.7 }),
          Plot.dot(filtered, {
            x: "date",
            y: "yVal",
            fill: (d) => AREA_COLORS[d.area] || "#6b7280",
            r: 3.4,
            fillOpacity: 0.72,
            tip: true,
            title: (d) => `${d.model} · ${d.benchmark} (${d.area})\nDate: ${d.dateStr}\nScore: ${fmtPct(d.score, 1)} | ECI: ${d.eci.toFixed(1)}`,
          }),
        ],
      });
    },
  });

  redrawFn = zoom.redraw;
  container.appendChild(zoom.element);
}

function makeLabTabRenderer(labName) {
  return async function renderLabTab(container, params) {
    const [meta, models, scores, idxRows] = await Promise.all([
      getMeta("eci-frontier"),
      loadCsv("eci-frontier", "models.csv", parseModelRow),
      loadCsv("eci-frontier", "scores.csv", parseScoreRow),
      loadCsv("capability-indices", "data.csv", (r) => ({
        index: r.index,
        model: r.model,
        lab: normalizeLab(r.lab),
        date: new Date(r.date + "T00:00:00Z"),
        dateStr: r.date,
        score: Number(r.score),
        is_internal: r.is_internal === "true",
      })),
    ]);

    if (params.zoom === "eci") {
      renderLabEciZoom(container, labName, meta, models, params);
      return;
    }
    if (params.zoom === "domains") {
      renderLabDomainsZoom(container, labName, meta, scores, params);
      return;
    }

    // Default lab view: multi-panel facet grid (Panel 1 = ECI, plus other live & queued lab panels)
    const slug = labSlug(labName);
    const color = getLabColor(labName);
    const labModels = models.filter((m) => m.lab === labName);
    const labFront = frontierOf(labModels);
    const globalFront = frontierOf(models);
    const latest = labFront[labFront.length - 1];
    const labScores = scores.filter((s) => s.lab === labName);
    const labFrontNames = new Set(labFront.map((m) => m.model));

    // Group frontier benchmark scores for Panel 2 (log-odds overlay)
    const benchLines = labScores
      .filter((s) => labFrontNames.has(s.model))
      .map((s) => ({ ...s, yLogit: logit(s.score, 0.01) }))
      .sort((a, b) => a.date - b.date);

    // Top 4 domain frontiers for Panel 3
    const focusAreas = ["Math", "Software engineering", "Agents & computer use", "Science"];
    const domainFrontierPts = [];
    for (const area of focusAreas) {
      const aRows = labScores.filter((s) => s.area === area).sort((a, b) => a.date - b.date);
      const byDate = new Map();
      for (const r of aRows) {
        if (!byDate.has(r.dateStr)) byDate.set(r.dateStr, { date: r.date, sum: 0, n: 0, area });
        const g = byDate.get(r.dateStr);
        g.sum += r.score;
        g.n += 1;
      }
      for (const g of Array.from(byDate.values()).sort((a, b) => a.date - b.date)) {
        domainFrontierPts.push({ date: g.date, area: g.area, meanScore: g.sum / g.n });
      }
    }

    // Panel 4: Lab-specific internal capability index (AECI / OCI / GCI) when available
    const labIdxKey = labName === "Anthropic" ? "AECI" : labName === "OpenAI" ? "OCI" : labName === "Google DeepMind" ? "GCI" : null;
    const labIdxData = labIdxKey ? idxRows.filter((r) => r.index === labIdxKey && r.lab === labName) : [];
    const internalIndexCard =
      labIdxKey && labIdxData.length
        ? renderFacetCard({
            title: `${labName} — ${labIdxKey} (internal index)`,
            subtitle: `${labIdxData.length} scored models${labIdxKey === "AECI" ? " incl. unreleased internal" : ""}`,
            badge: `${labIdxKey} · live`,
            badgeTone: "live",
            footerLeft: "capability-indices",
            footerRight: "Compare all 5 →",
            onClick: () => navigate("benchmarks", "indices", { lab: labName }),
            renderPlot: (width) => {
              const theme = getPlotTheme();
              const pub = labIdxData.filter((d) => !d.is_internal).sort((a, b) => a.date - b.date);
              const intl = labIdxData.filter((d) => d.is_internal);
              const fr = [];
              let best = -Infinity;
              for (const r of pub) {
                if (r.score > best) {
                  best = r.score;
                  fr.push(r);
                }
              }
              return Plot.plot({
                width,
                height: 165,
                marginLeft: 40,
                marginRight: 10,
                marginTop: 10,
                marginBottom: 26,
                style: plotStyle(true),
                x: { type: "utc", label: null, ticks: 4 },
                y: { label: null, ticks: 4 },
                marks: [
                  Plot.gridY({ stroke: theme.grid, strokeOpacity: 0.65 }),
                  Plot.line(fr, { x: "date", y: "score", stroke: color, strokeWidth: 2 }),
                  Plot.dot(pub, { x: "date", y: "score", fill: color, r: 2.8, fillOpacity: 0.85 }),
                  intl.length
                    ? Plot.dot(intl, { x: "date", y: "score", symbol: "diamond", fill: theme.bg, stroke: color, strokeWidth: 1.6, r: 3.6 })
                    : null,
                ].filter(Boolean),
              });
            },
          })
        : renderPlaceholderFacet({
            title: `${labName} — internal capability index`,
            subtitle: "No published internal ECI fork yet (compare ECI & MCI)",
            chartType: "dual-index time-series",
            targetDatasetId: "capability-indices",
            sourceHint: "System cards / safety reports",
            onClick: () => navigate("benchmarks", "indices"),
          });

    const cards = [
      // Panel 1: ECI Frontier
      renderFacetCard({
        title: `${labName} — ECI frontier`,
        subtitle: `${labModels.length} models · latest ${latest ? `${latest.model} (${latest.eci.toFixed(1)})` : "—"}`,
        badge: latest ? `${latest.eci.toFixed(1)} ECI` : "live",
        badgeTone: "live",
        footerLeft: "eci-frontier",
        footerRight: "Zoom →",
        onClick: () => navigate("labs", slug, { zoom: "eci" }),
        renderPlot: (width) => {
          const theme = getPlotTheme();
          return Plot.plot({
            width,
            height: 165,
            marginLeft: 38,
            marginRight: 10,
            marginTop: 10,
            marginBottom: 26,
            style: plotStyle(true),
            x: { type: "utc", label: null, ticks: 4 },
            y: { domain: [75, 182], label: null, ticks: 4 },
            marks: [
              Plot.gridY({ stroke: theme.grid, strokeOpacity: 0.65 }),
              Plot.line(globalFront, {
                x: "date",
                y: "eci",
                stroke: theme.muted,
                strokeDasharray: "3,3",
                strokeWidth: 1.2,
                curve: "step-after",
              }),
              Plot.line(labFront, {
                x: "date",
                y: "eci",
                stroke: color,
                strokeWidth: 2,
                curve: "step-after",
              }),
              Plot.dot(labModels, {
                x: "date",
                y: "eci",
                fill: color,
                r: 2.6,
                fillOpacity: 0.78,
              }),
            ],
          });
        },
      }),

      // Panel 2: Lab ECI + Benchmark Log-Odds
      renderFacetCard({
        title: `${labName} — benchmarks (log-odds)`,
        subtitle: `${new Set(benchLines.map((d) => d.benchmark)).size} benchmarks on frontier models + bold ECI`,
        badge: `${labScores.length} scores`,
        badgeTone: "live",
        footerLeft: "eci-frontier",
        footerRight: "Log-odds zoom →",
        onClick: () => navigate("benchmarks", "eci", { lab: labName }),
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
            y: { domain: [logit(0.008), logit(0.992)], label: null, ticks: logitTicks(true), tickFormat: fmtLogitPct },
            marks: [
              Plot.gridY({ stroke: theme.grid, strokeOpacity: 0.65 }),
              Plot.line(benchLines, {
                x: "date",
                y: "yLogit",
                z: "benchmark",
                stroke: (d) => AREA_COLORS[d.area] || "#6b7280",
                strokeOpacity: 0.42,
                strokeWidth: 1.1,
              }),
              Plot.line(labFront, {
                x: "date",
                y: (d) => eciToLogit(d.eci),
                stroke: color,
                strokeWidth: 2.6,
              }),
            ],
          });
        },
      }),

      // Panel 3: Domain mean benchmark accuracy over time
      renderFacetCard({
        title: `${labName} — domain scores`,
        subtitle: "Math, SWE, Agents & Science mean accuracy by release",
        badge: "live",
        badgeTone: "live",
        footerLeft: "eci-frontier",
        footerRight: "Zoom →",
        onClick: () => navigate("labs", slug, { zoom: "domains" }),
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
            y: { domain: [0, 1], label: null, ticks: 3, tickFormat: (v) => `${Math.round(v * 100)}%` },
            marks: [
              Plot.gridY({ stroke: theme.grid, strokeOpacity: 0.65 }),
              Plot.dot(domainFrontierPts, {
                x: "date",
                y: "meanScore",
                fill: (d) => AREA_COLORS[d.area] || "#6b7280",
                r: 2.8,
                fillOpacity: 0.8,
              }),
            ],
          });
        },
      }),

      // Panel 4: Live internal capability index (AECI / OCI / GCI)
      internalIndexCard,

      // Panels 5–9: Lab-specific AI R&D & resource placeholders
      renderPlaceholderFacet({
        title: `${labName} — METR time horizon`,
        subtitle: "50% & 80% autonomous task duration over time (log)",
        chartType: "log time-series",
        targetDatasetId: "metr-time-horizon",
        sourceHint: "METR evals / tom-dashboard",
        onClick: () => navigate("benchmarks", "time-horizon"),
      }),
      renderPlaceholderFacet({
        title: `${labName} — AI R&D speedup & uplift`,
        subtitle: "System-card AI R&D benchmarks, staff uplift surveys, autonomous task share",
        chartType: "time-series",
        targetDatasetId: `labs-${slug}-rnd`,
        sourceHint: "tecunningham/ai-rnd-benchmarks",
      }),
      renderPlaceholderFacet({
        title: `${labName} — pretraining loss / perplexity`,
        subtitle: "Base-model pretraining loss curve over time",
        chartType: "log time-series",
        targetDatasetId: `labs-${slug}-loss`,
        sourceHint: "tecunningham/open-labs / pacing reports",
      }),
      renderPlaceholderFacet({
        title: `${labName} — compute & researchers`,
        subtitle: "Training FLOPs, cluster capacity, headcount & compute/researcher",
        chartType: "log time-series",
        targetDatasetId: `labs-${slug}-resources`,
        sourceHint: "Epoch Notable Models / open-labs",
      }),
      renderPlaceholderFacet({
        title: `${labName} — ARR & valuation`,
        subtitle: "Annualized revenue & private valuation rounds",
        chartType: "log time-series",
        targetDatasetId: "financials-lab-arr",
        sourceHint: "tom-dashboard / disclosures",
        onClick: () => navigate("financials", "revenue"),
      }),
    ];

    container.appendChild(renderFacetGrid(cards));
  };
}

export const labsDashboard = {
  id: "labs",
  label: "Labs",
  description: "Per-lab panels for capability frontiers, benchmarks, and AI R&D parameters.",
  defaultTab: "overview",
  tabs: [
    { id: "overview", label: "Overview", kind: "facet", render: renderLabsOverview },
    ...PRIMARY_LABS.map((lab) => ({
      id: labSlug(lab),
      label: lab,
      kind: "facet",
      render: makeLabTabRenderer(lab),
    })),
  ],
};
