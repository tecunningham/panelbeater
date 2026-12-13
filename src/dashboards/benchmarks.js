import * as Plot from "@observablehq/plot";
import {
  checkboxControl,
  el,
  renderFacetCard,
  renderFacetGrid,
  renderLabLegend,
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

function computeFrontier(rows) {
  const sorted = [...rows].sort((a, b) => a.date - b.date);
  const out = [];
  let best = -Infinity;
  for (const r of sorted) {
    if (r.eci > best) {
      best = r.eci;
      out.push(r);
    }
  }
  return out;
}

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

  const benchmarkNames = Array.from(new Set(scores.map((s) => s.benchmark))).sort();

  const state = {
    mode: params.mode === "benchmark" ? "benchmark" : "eci",
    bench: benchmarkNames.includes(params.bench) ? params.bench : (benchmarkNames.includes("MATH level 5") ? "MATH level 5" : benchmarkNames[0]),
    yScale: params.scale === "pct" ? "pct" : "logodds",
    from: ["2023", "2024", "2025"].includes(params.from) ? params.from : "2023",
    showCi: params.ci === "1",
    frontierOnly: params.frontier === "1",
    activeLabs: new Set(
      params.labs
        ? params.labs.split(",").map(normalizeLab).filter((l) => allLabs.includes(l))
        : allLabs
    ),
  };
  if (state.activeLabs.size === 0) allLabs.forEach((l) => state.activeLabs.add(l));

  const syncUrl = () => {
    const labsParam = state.activeLabs.size === allLabs.length ? "" : Array.from(state.activeLabs).join(",");
    replaceParams({
      mode: state.mode === "eci" ? "" : state.mode,
      bench: state.mode === "benchmark" ? state.bench : "",
      scale: state.mode === "benchmark" && state.yScale !== "logodds" ? state.yScale : "",
      from: state.from === "2023" ? "" : state.from,
      ci: state.showCi ? "1" : "",
      frontier: state.frontierOnly ? "1" : "",
      labs: labsParam,
    });
  };

  let redrawFn = () => {};

  const legendWrap = el("div", {});
  const rebuildLegend = () => {
    legendWrap.innerHTML = "";
    legendWrap.appendChild(
      renderLabLegend(allLabs, {
        activeSet: state.activeLabs,
        onToggle: (lab) => {
          if (state.activeLabs.has(lab) && state.activeLabs.size > 1) {
            state.activeLabs.delete(lab);
          } else {
            state.activeLabs.add(lab);
          }
          rebuildLegend();
          syncUrl();
          redrawFn();
        },
      })
    );
  };
  rebuildLegend();

  const benchSelectWrap = el("span", { style: { display: state.mode === "benchmark" ? "inline-flex" : "none" } });
  const scaleSegWrap = el("span", { style: { display: state.mode === "benchmark" ? "inline-flex" : "none" } });
  const ciWrap = el("span", { style: { display: state.mode === "eci" ? "inline-flex" : "none" } });

  benchSelectWrap.appendChild(
    selectControl("Benchmark", benchmarkNames, state.bench, (val) => {
      state.bench = val;
      syncUrl();
      redrawFn();
    })
  );

  scaleSegWrap.appendChild(
    segmentedControl(
      "Y-axis",
      [
        { value: "logodds", label: "Log-odds" },
        { value: "pct", label: "Accuracy %" },
      ],
      state.yScale,
      (val) => {
        state.yScale = val;
        syncUrl();
        redrawFn();
      }
    )
  );

  ciWrap.appendChild(
    checkboxControl("90% CI bars", state.showCi, (v) => {
      state.showCi = v;
      syncUrl();
      redrawFn();
    })
  );

  const controls = [
    segmentedControl(
      "Series",
      [
        { value: "eci", label: "ECI composite" },
        { value: "benchmark", label: "Single benchmark" },
      ],
      state.mode,
      (val) => {
        state.mode = val;
        benchSelectWrap.style.display = val === "benchmark" ? "inline-flex" : "none";
        scaleSegWrap.style.display = val === "benchmark" ? "inline-flex" : "none";
        ciWrap.style.display = val === "eci" ? "inline-flex" : "none";
        syncUrl();
        redrawFn();
      }
    ),
    benchSelectWrap,
    scaleSegWrap,
    segmentedControl(
      "From",
      [
        { value: "2023", label: "2023+" },
        { value: "2024", label: "2024+" },
        { value: "2025", label: "2025+" },
      ],
      state.from,
      (val) => {
        state.from = val;
        syncUrl();
        redrawFn();
      }
    ),
    ciWrap,
    checkboxControl("Frontier only", state.frontierOnly, (v) => {
      state.frontierOnly = v;
      syncUrl();
      redrawFn();
    }),
  ];

  const zoom = renderZoomFrame({
    title: "Epoch Capabilities Index (ECI) & Benchmark Log-Odds",
    subtitle:
      "Model capability over release date (ECI points on a log-odds scale, or single-benchmark accuracy / log-odds). Hover any point for model details; click lab pills to filter.",
    datasetId: "eci-frontier",
    primaryFile: "models.csv",
    meta,
    controls,
    legendNode: legendWrap,
    footnote: "Click any lab pill above to toggle series",
    renderPlot: (width) => {
      const theme = getPlotTheme();
      const minDate = new Date(`${state.from}-01-01T00:00:00Z`);

      if (state.mode === "eci") {
        const filtered = models.filter((m) => m.date >= minDate && state.activeLabs.has(m.lab));
        const frontier = computeFrontier(filtered);
        const pts = state.frontierOnly ? frontier : filtered;
        const marks = [
          Plot.gridY({ stroke: theme.grid, strokeOpacity: 0.7 }),
          Plot.gridX({ stroke: theme.grid, strokeOpacity: 0.45 }),
        ];
        if (state.showCi) {
          marks.push(
            Plot.link(pts, {
              x1: "date",
              x2: "date",
              y1: "eci_lo",
              y2: "eci_hi",
              stroke: (d) => getLabColor(d.lab),
              strokeOpacity: 0.45,
              strokeWidth: 1.4,
            })
          );
        }
        marks.push(
          Plot.line(frontier, {
            x: "date",
            y: "eci",
            stroke: theme.ink,
            strokeWidth: 1.75,
            strokeOpacity: 0.75,
            curve: "step-after",
          }),
          Plot.dot(pts, {
            x: "date",
            y: "eci",
            fill: (d) => getLabColor(d.lab),
            stroke: theme.bg,
            strokeWidth: 0.8,
            r: (d) => (frontier.includes(d) ? 4.8 : 3.4),
            fillOpacity: (d) => (frontier.includes(d) ? 0.96 : 0.72),
            tip: true,
            title: (d) =>
              `${d.model}\nLab: ${d.lab}\nDate: ${d.dateStr}\nECI: ${d.eci.toFixed(1)} (${d.eci_lo.toFixed(1)}–${d.eci_hi.toFixed(1)})`,
          })
        );
        return Plot.plot({
          width,
          height: 430,
          marginLeft: 52,
          marginRight: 20,
          marginTop: 18,
          marginBottom: 38,
          style: plotStyle(),
          x: { type: "utc", label: "Model release date" },
          y: { label: "ECI score (log-odds scale)" },
          marks,
        });
      }

      // Single benchmark mode (log-odds with % labels, or linear accuracy %)
      const bRows = scores
        .filter((s) => s.benchmark === state.bench && s.date >= minDate && state.activeLabs.has(s.lab))
        .map((s) => ({ ...s, yVal: state.yScale === "logodds" ? logit(s.score) : s.score * 100 }));
      const bFrontier = [];
      let best = -Infinity;
      for (const r of [...bRows].sort((a, b) => a.date - b.date)) {
        if (r.yVal > best) {
          best = r.yVal;
          bFrontier.push(r);
        }
      }
      const pts = state.frontierOnly ? bFrontier : bRows;
      const yMin = bRows.length ? Math.min(...bRows.map((d) => d.yVal)) : logit(0.01);
      const yMax = bRows.length ? Math.max(...bRows.map((d) => d.yVal)) : logit(0.99);
      const yAxis =
        state.yScale === "logodds"
          ? {
              label: `${state.bench} — accuracy (log-odds scale)`,
              ticks: logitTicks(false, yMin, yMax),
              tickFormat: fmtLogitPct,
            }
          : {
              label: `${state.bench} — accuracy (%)`,
              domain: [0, 100],
              tickFormat: (v) => `${v}%`,
            };

      return Plot.plot({
        width,
        height: 430,
        marginLeft: 56,
        marginRight: 20,
        marginTop: 18,
        marginBottom: 38,
        style: plotStyle(),
        x: { type: "utc", label: "Model release date" },
        y: yAxis,
        marks: [
          Plot.gridY({ stroke: theme.grid, strokeOpacity: 0.7 }),
          Plot.gridX({ stroke: theme.grid, strokeOpacity: 0.45 }),
          state.yScale === "logodds"
            ? Plot.ruleY([0], { stroke: theme.muted, strokeDasharray: "3,3", strokeOpacity: 0.55 })
            : null,
          Plot.line(bFrontier, {
            x: "date",
            y: "yVal",
            stroke: theme.ink,
            strokeWidth: 1.6,
            strokeOpacity: 0.7,
            curve: "step-after",
          }),
          Plot.dot(pts, {
            x: "date",
            y: "yVal",
            fill: (d) => getLabColor(d.lab),
            stroke: theme.bg,
            strokeWidth: 0.8,
            r: 4,
            fillOpacity: 0.85,
            tip: true,
            title: (d) =>
              `${d.model} (${d.lab})\n${d.benchmark} · ${d.dateStr}\nAccuracy: ${fmtPct(d.score, 1)} | Log-odds: ${logit(d.score).toFixed(2)}\nModel ECI: ${d.eci.toFixed(1)}`,
          }),
        ].filter(Boolean),
      });
    },
  });

  redrawFn = zoom.redraw;
  container.appendChild(zoom.element);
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

  // Sort benchmarks by count of observations descending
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
            yVal: useLogOdds ? logit(r.score) : r.score,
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
      sourceHint: "Epoch AI / open-weight evals / tom-dashboard perplexity series",
      plannedControls: ["X metric selector", "Y metric selector", "Log / linear axes", "Lab filter pills", "Fit regression line"],
      notes: "Stage 2 migration target. Will join with /datasets/eci-frontier/models.csv on canonical model IDs.",
    })
  );
}

export const benchmarksDashboard = {
  id: "benchmarks",
  label: "Benchmarks",
  description: "Aggregate and benchmark-level model capability series (ECI log-odds, time horizon, domain facets, perplexity).",
  defaultTab: "eci",
  tabs: [
    { id: "eci", label: "ECI Log-Odds", kind: "zoom", render: renderEciTab },
    { id: "time-horizon", label: "Time Horizon", kind: "zoom", render: renderTimeHorizonTab },
    { id: "facets", label: "All Benchmarks", kind: "facet", render: renderBenchmarkFacets },
    { id: "perplexity", label: "Perplexity", kind: "zoom", render: renderPerplexityTab },
  ],
};
