import { benchmarkInputs } from "../series-sources.js";
/**
 * Benchmarks → "Inference Scaling": how score rises as more inference is spent on the same task.
 *  1. Published results with spend or tokens on the x-axis (/datasets/inference-scaling/); those with
 *     the number of agents on the x-axis are on the "Swarm Scaling" tab (inference-swarm.js).
 *  2. Reasoning-effort sweeps: one model run at several settings on one benchmark, from the cost,
 *     token and step columns of Epoch AI's benchmark files (/datasets/benchmark-run-costs/).
 */
import * as Plot from "@observablehq/plot";
import {
  el,
  renderFacetCard,
  renderFacetGroup,
  renderLineageDrawer,
  renderZoomFrame,
  segmentedControl,
  selectControl,
} from "../components.js";
import { navigate, replaceParams } from "../router.js";
import { fmtLogitPct, getLabColor, getPlotTheme, logit, logitTicks, normalizeLab, plotStyle } from "../theme.js";
import { COST_DATASET, MEASURES, fmtLogTick, fmtQty, labsWithRuns, lineKey, loadCostData, logTicks, notes } from "./benchmark-costs.js";
import { SWARM_DATASET, Y_SCALE_OPTIONS, isLogitParam, loadSwarmData, plotWithZeroLine, renderSwarmSection, renderSwarmZoom, resultTab, yScaleBar } from "./inference-swarm.js";

const TAB = "scaling";
const median = (xs) => {
  const s = [...xs].sort((a, b) => a - b);
  return s.length ? (s[(s.length - 1) >> 1] + s[s.length >> 1]) / 2 : NaN;
};

/** Divisor that puts a benchmark's score on 0-1, or null when the score is not a share. */
function shareScale(b, rows) {
  const max = Math.max(...rows.map((r) => r.score).filter(Number.isFinite));
  if (max <= 1) return 1;
  if (max <= 100 && /percent|%/i.test(b.score_column)) return 100;
  return null;
}

/**
 * One benchmark × measure: runs with a score and the measure, grouped by model. A "sweep" is a model
 * with two or more runs at distinct values of the measure, ordered by the measure.
 */
function sweepPanel(b, rows, measure) {
  const runs = rows.filter((r) => Number.isFinite(r[measure]) && Number.isFinite(r.score) && r.model);
  const scale = shareScale(b, runs.length ? runs : rows);
  const byModel = new Map();
  for (const r of runs) {
    if (!byModel.has(r.model)) byModel.set(r.model, []);
    byModel.get(r.model).push(r);
  }
  const sweeps = [];
  const singles = [];
  for (const [model, rs] of byModel) {
    const pts = [...rs].sort((u, v) => u[measure] - v[measure] || u.score - v.score);
    const lx = pts.map((r) => Math.log10(r[measure]));
    const span = lx[lx.length - 1] - lx[0];
    if (pts.length < 2 || !(span > 0)) {
      singles.push(...pts);
      continue;
    }
    // least-squares slope of score on log10(measure): score gained per 10× more of the measure
    const mx = lx.reduce((a, c) => a + c, 0) / lx.length;
    const my = pts.reduce((a, r) => a + r.score, 0) / pts.length;
    let sxy = 0;
    let sxx = 0;
    pts.forEach((r, i) => {
      sxy += (lx[i] - mx) * (r.score - my);
      sxx += (lx[i] - mx) ** 2;
    });
    sweeps.push({ model, lab: pts[0].lab, date: pts[0].date, dateStr: pts[0].dateStr, pts, span, slope: sxy / sxx, best: Math.max(...pts.map((r) => r.score)) });
  }
  sweeps.sort((u, v) => u.date - v.date || u.model.localeCompare(v.model));
  return { b, measure, runs, sweeps, singles, scale, column: b[MEASURES[measure].col], medSlope: median(sweeps.map((s) => s.slope)) };
}

const fmtScore = (panel, v) => (panel.scale ? `${+((v / panel.scale) * 100).toPrecision(3)}%` : String(+v.toPrecision(4)));
const fmtGain = (panel, slope) =>
  panel.scale ? `${slope >= 0 ? "+" : "−"}${Math.abs((slope / panel.scale) * 100).toFixed(Math.abs(slope / panel.scale) < 0.1 ? 1 : 0)} pts` : `${slope >= 0 ? "+" : "−"}${fmtQty(Math.abs(slope))}`;

function sweepPlot(panel, { width, height, compact, lab, logOdds, eciOf, since }) {
  const theme = getPlotTheme();
  const M = MEASURES[panel.measure];
  const useLogit = logOdds && panel.scale;
  const yOf = (r) => (useLogit ? logit(r.score / panel.scale, 0.01) : panel.scale ? r.score / panel.scale : r.score);
  const keep = (d) => !since || d.dateStr >= since;
  const sweeps = panel.sweeps.filter(keep);
  const singles = panel.singles.filter(keep);
  const shown = [...sweeps.flatMap((s) => s.pts), ...singles];
  if (!shown.length) return el("div", { class: "figure-caption", style: { padding: "24px 8px" } }, "No runs in this window.");
  const xs = shown.map((r) => r[panel.measure]);
  const xDom = [Math.min(...xs) / 1.3, Math.max(...xs) * 1.3];
  const hi = (d) => !lab || d.lab === lab;
  const tip = (r) =>
    [
      `${r.run} (${r.lab})`,
      `Released ${r.dateStr}`,
      `${panel.column}: ${fmtQty(r[panel.measure], M.prefix)}`,
      `${panel.b.score_column}: ${fmtScore(panel, r.score)}`,
      eciOf.has(r.model) ? `Model's ECI: ${eciOf.get(r.model).toFixed(1)}` : null,
    ]
      .filter(Boolean)
      .join("\n");
  const seg = (rows, lit) =>
    rows.length
      ? Plot.line(
          rows.flatMap((s) => s.pts.map((r) => ({ ...r, y: yOf(r) }))),
          {
            x: panel.measure,
            y: "y",
            z: "model",
            stroke: lit ? (r) => getLabColor(r.lab) : theme.muted,
            strokeOpacity: lit ? (lab ? 0.95 : 0.8) : 0.16,
            strokeWidth: compact ? 1.2 : lit && lab ? 2 : 1.6,
          }
        )
      : null;
  const pts = (rows, lit, hollow) =>
    rows.length
      ? Plot.dot(
          rows.map((r) => ({ ...r, y: yOf(r) })),
          {
            x: panel.measure,
            y: "y",
            r: compact ? 1.8 : 3.2,
            ...(hollow
              ? { stroke: lit ? (r) => getLabColor(r.lab) : theme.muted, strokeOpacity: lit ? 0.55 : 0.15, strokeWidth: 1, fill: theme.bg, fillOpacity: 0.01 }
              : { fill: lit ? (r) => getLabColor(r.lab) : theme.muted, fillOpacity: lit ? 0.9 : 0.16 }),
            ...(lit ? { tip: true, title: tip } : {}),
          }
        )
      : null;
  // direct labels at the high-effort end of the best-scoring sweeps
  const labelled = compact
    ? []
    : [...sweeps]
        .filter(hi)
        .sort((u, v) => v.best - u.best)
        .slice(0, width < 640 ? 6 : 12)
        .map((s) => ({ ...s.pts[s.pts.length - 1], y: yOf(s.pts[s.pts.length - 1]), label: s.model }));
  const yTicks = useLogit ? logitTicks(compact) : undefined;
  return plotWithZeroLine({
    width,
    height,
    marginLeft: compact ? 44 : 62,
    marginRight: compact ? 10 : 110,
    marginTop: compact ? 10 : 16,
    marginBottom: compact ? 26 : 42,
    style: plotStyle(compact),
    x: {
      type: "log",
      domain: xDom,
      label: compact ? null : `${panel.column} (log scale)`,
      labelAnchor: "center",
      labelArrow: "none",
      ticks: logTicks(...xDom, compact ? 4 : 8),
      tickFormat: fmtLogTick(M.prefix),
    },
    y: useLogit
      ? { domain: [logit(0.008), logit(0.992)], label: compact ? null : `${panel.b.score_column} (logit scale)`, labelAnchor: "center", labelArrow: "none", ticks: yTicks, tickFormat: fmtLogitPct }
      : {
          label: compact ? null : panel.b.score_column,
          labelAnchor: "center",
          labelArrow: "none",
          ticks: compact ? 4 : undefined,
          nice: true,
          zero: Boolean(panel.scale),
          tickFormat: panel.scale ? (v) => `${Math.round(v * 100)}%` : fmtLogTick(""),
        },
    marks: [
      Plot.gridY({ ticks: yTicks, stroke: theme.grid, strokeOpacity: 0.65 }),
      pts(singles.filter((r) => !hi(r)), false, true),
      seg(sweeps.filter((s) => !hi(s)), false),
      pts(sweeps.filter((s) => !hi(s)).flatMap((s) => s.pts), false, false),
      pts(singles.filter(hi), true, true),
      seg(sweeps.filter(hi), true),
      pts(sweeps.filter(hi).flatMap((s) => s.pts), true, false),
      labelled.length
        ? Plot.text(labelled, {
            x: panel.measure,
            y: "y",
            text: "label",
            textAnchor: "start",
            dx: 6,
            fontSize: 10,
            fill: (r) => getLabColor(r.lab),
            stroke: theme.bg,
            strokeWidth: 3,
          })
        : null,
    ].filter(Boolean),
  }, !useLogit);
}

/* Headline: within-model score gain per 10× spend, one strip per benchmark */
function gainStripPlot(panels, { width, lab }) {
  const theme = getPlotTheme();
  const rows = panels
    .filter((p) => p.scale && p.sweeps.length >= 3)
    .sort((u, v) => v.medSlope / v.scale - u.medSlope / u.scale);
  const pts = rows.flatMap((p) => p.sweeps.map((s) => ({ bench: p.b.name, model: s.model, lab: s.lab, dateStr: s.dateStr, gain: (s.slope / p.scale) * 100, n: s.pts.length, span: s.span, column: p.column })));
  const meds = rows.map((p) => ({ bench: p.b.name, gain: (p.medSlope / p.scale) * 100, n: p.sweeps.length }));
  const lim = Math.min(60, Math.max(...pts.map((d) => Math.abs(d.gain))) * 1.05);
  const clip = (d) => ({ ...d, shown: Math.max(-lim, Math.min(lim, d.gain)) });
  const hi = (d) => !lab || d.lab === lab;
  return Plot.plot({
    width,
    height: 64 + rows.length * 36,
    marginLeft: Math.min(170, Math.max(120, width * 0.16)),
    marginRight: 64,
    marginTop: 12,
    marginBottom: 42,
    style: plotStyle(),
    x: { domain: [-lim, lim], label: "Score gained per 10× more spend, within one model (percentage points)", labelAnchor: "center", labelArrow: "none", tickFormat: (v) => `${v > 0 ? "+" : ""}${v}` },
    y: { domain: rows.map((p) => p.b.name), label: null, tickSize: 0 },
    marks: [
      Plot.gridX({ stroke: theme.grid, strokeOpacity: 0.7 }),
      Plot.ruleX([0], { stroke: theme.muted, strokeDasharray: "2,3" }),
      Plot.dot(pts.filter((d) => !hi(d)).map(clip), { x: "shown", y: "bench", r: 3.5, fill: theme.muted, fillOpacity: 0.15 }),
      Plot.dot(pts.filter(hi).map(clip), {
        x: "shown",
        y: "bench",
        r: 4,
        fill: (d) => getLabColor(d.lab),
        fillOpacity: lab ? 0.9 : 0.6,
        tip: true,
        title: (d) => `${d.model} (${d.lab})\nReleased ${d.dateStr}\n${d.gain >= 0 ? "+" : "−"}${Math.abs(d.gain).toFixed(1)} points per 10× ${d.column}\n${d.n} runs spanning ×${fmtQty(10 ** d.span)}`,
      }),
      Plot.tickX(meds, { x: "gain", y: "bench", stroke: theme.ink, strokeWidth: 2.5 }),
      Plot.text(meds, { x: lim, y: "bench", text: (d) => `${d.gain >= 0 ? "+" : "−"}${Math.abs(d.gain).toFixed(0)} (n=${d.n})`, textAnchor: "start", dx: 8, fontSize: 10.5, fill: theme.ink }),
    ],
  });
}

export async function renderInferenceScalingTab(container, params) {
  const [data, swarm] = await Promise.all([loadCostData(), loadSwarmData()]);
  const { meta, benches, byBench, eciOf } = data;

  // older links to agent-count charts (?result=…) land on the Swarm Scaling tab they moved to
  const linked = params.result && swarm?.results.find((r) => r.result_id === params.result);
  if (linked && resultTab(linked) === "swarm") return navigate("benchmarks", "swarm", params);
  if (params.result && renderSwarmZoom(container, swarm, params)) return;

  const labs = labsWithRuns(data.runs);
  const state = {
    measure: MEASURES[params.x] ? params.x : "cost",
    lab: labs.includes(normalizeLab(params.lab)) ? normalizeLab(params.lab) : "",
    logOdds: isLogitParam(params.scale),
    since: ["2025", "2026"].includes(params.from) ? params.from : "",
  };
  const labOptions = [{ value: "", label: "None" }, ...labs.map((l) => ({ value: l, label: l }))];
  const measureOptions = Object.entries(MEASURES).map(([value, m]) => ({ value, label: m.label }));
  const sinceOptions = [
    { value: "", label: "All" },
    { value: "2025", label: "2025+" },
    { value: "2026", label: "2026+" },
  ];
  const urlState = (extra = {}) => ({
    ...extra,
    x: state.measure === "cost" ? "" : state.measure,
    lab: state.lab,
    scale: state.logOdds ? "logit" : "",
    from: state.since,
  });
  const panelsFor = (measure) =>
    benches
      .map((b) => sweepPanel(b, byBench.get(b.id), measure))
      .filter((p) => p.sweeps.length)
      .sort((u, v) => v.sweeps.length - u.sweeps.length);
  const sinceDate = () => (state.since ? `${state.since}-01-01` : "");
  const sweepCaveat =
    "Settings of one model differ in reasoning effort, thinking budget, step budget or harness, as each benchmark’s maintainer labelled them; a cost is what that runner paid at list prices on the day. Higher settings are chosen by the runner, not randomised, and a few sweeps mix harnesses, so a line is a description of published runs, not a controlled dose-response curve.";

  /* ---------------- zoomed single-benchmark view (?bench=<id>) ---------------- */
  const zoomBench = benches.find((b) => b.id === params.bench);
  if (zoomBench) {
    const available = Object.keys(MEASURES).filter((m) => sweepPanel(zoomBench, byBench.get(zoomBench.id), m).sweeps.length);
    if (!available.includes(state.measure)) state.measure = available[0] || "cost";
    const panel = sweepPanel(zoomBench, byBench.get(zoomBench.id), state.measure);
    let redrawFn = () => {};
    const sync = () => {
      replaceParams(urlState({ bench: zoomBench.id }));
      redrawFn();
    };
    const theme = getPlotTheme();
    const zoom = renderZoomFrame({
      provenance: benchmarkInputs(zoomBench.id),
      title: `${zoomBench.name} — score against ${MEASURES[state.measure].noun}, one line per model`,
      subtitle:
        `Each line joins one model’s runs on ${zoomBench.name} at different settings, ordered by “${panel.column}” (log scale); hollow dots are models run at a single setting. ` +
        `${panel.sweeps.length} models have two or more settings; the median model gains ${fmtGain(panel, panel.medSlope)} of “${zoomBench.score_column}” per 10× more ${MEASURES[state.measure].noun}. ${sweepCaveat}`,
      datasetId: COST_DATASET,
      primaryFile: "runs.csv",
      meta: { ...meta, unit: `${zoomBench.score_column} vs ${panel.column}` },
      legendNode: lineKey([
        { label: "One model at several settings (colour = lab)", swatch: { background: theme.muted, width: "16px", height: "3px", borderRadius: "2px" } },
        { label: "Model run at one setting", swatch: { background: "transparent", border: `1.2px solid ${theme.muted}` } },
      ]),
      backAction: { label: "All benchmarks", onClick: () => navigate("benchmarks", TAB, urlState()) },
      controls: [
        available.length > 1
          ? segmentedControl("Spend", measureOptions.filter((o) => available.includes(o.value)), state.measure, (v) => {
              state.measure = v;
              navigate("benchmarks", TAB, urlState({ bench: zoomBench.id }));
            })
          : null,
        segmentedControl("Released", sinceOptions, state.since, (v) => {
          state.since = v;
          sync();
        }),
        selectControl("Highlight lab", labOptions, state.lab, (v) => {
          state.lab = v;
          sync();
        }),
        panel.scale
          ? segmentedControl("Y-axis", Y_SCALE_OPTIONS, state.logOdds ? "logit" : "", (v) => {
              state.logOdds = v === "logit";
              sync();
            })
          : null,
      ].filter(Boolean),
      renderPlot: (width) => sweepPlot(panel, { width, height: 500, compact: false, lab: state.lab, logOdds: state.logOdds, eciOf, since: sinceDate() }),
    });
    redrawFn = zoom.redraw;
    container.appendChild(zoom.element);
    return;
  }

  /* ---------------- default view ---------------- */
  const swarmHost = el("div", {});
  const stripHost = el("div", {});
  const gridHost = el("div", {});
  const notesHost = el("div", {});
  let stripRedraw = null;

  const drawStrip = () => {
    stripHost.replaceChildren();
    stripRedraw = null;
    const panels = panelsFor(state.measure);
    const usable = panels.filter((p) => p.scale && p.sweeps.length >= 3);
    if (!usable.length) return;
    const all = usable.flatMap((p) => p.sweeps.map((s) => (s.slope / p.scale) * 100));
    const noun = MEASURES[state.measure].noun;
    const zoom = renderZoomFrame({
      title: `How much score does 10× more ${noun} buy, within one model?`,
      subtitle:
        `Each dot is one model on one benchmark: the least-squares slope of its score on log₁₀(${noun}) across the settings it was run at. The bar is the benchmark’s median. ` +
        `Across ${all.length} model × benchmark sweeps on ${usable.length} benchmarks the median is ${median(all) >= 0 ? "+" : "−"}${Math.abs(median(all)).toFixed(0)} percentage points per 10×, and ${Math.round((100 * all.filter((g) => g > 0).length) / all.length)}% of sweeps slope upward. ` +
        `Benchmarks with fewer than three sweeps, or a score that is not a share, are omitted; dots beyond the axis are drawn at its edge.`,
      datasetId: COST_DATASET,
      primaryFile: "runs.csv",
      provenance: { choices: usable.map(({ b }) => ({ label: b.name, ...benchmarkInputs(b.id) })) },
      meta: { ...meta, unit: `percentage points per 10× ${noun}` },
      legendNode: lineKey([
        { label: "One model’s sweep on that benchmark (colour = lab)", swatch: { background: getPlotTheme().muted, opacity: 0.7 } },
        { label: "Benchmark median", swatch: { background: getPlotTheme().ink, width: "3px", height: "14px", borderRadius: "1px" } },
      ]),
      renderPlot: (width) => gainStripPlot(panels, { width, lab: state.lab }),
    });
    zoom.element.querySelector(".lineage-drawer")?.remove();
    stripRedraw = zoom.redraw;
    stripHost.appendChild(zoom.element);
  };

  const drawGrid = () => {
    const panels = panelsFor(state.measure);
    const theme = getPlotTheme();
    const cards = panels.map((panel) =>
      renderFacetCard({
        title: panel.b.name,
        subtitle: `${panel.b.score_column} vs ${panel.column} · ${panel.sweeps.length} model${panel.sweeps.length === 1 ? "" : "s"} swept`,
        badge: `${fmtGain(panel, panel.medSlope)} / 10×`,
        badgeTone: "live",
        footerLeft: state.logOdds && panel.scale ? "log x · logit y" : "log x",
        footerRight: "Zoom →",
        onClick: () => navigate("benchmarks", TAB, urlState({ bench: panel.b.id })),
        renderPlot: (width) => sweepPlot(panel, { width, height: 170, compact: true, lab: state.lab, logOdds: state.logOdds, eciOf, since: sinceDate() }),
      })
    );
    gridHost.replaceChildren(
      renderFacetGroup({
        title: "Reasoning-effort sweeps: one model at several settings",
        subtitle: `${panels.reduce((n, p) => n + p.sweeps.length, 0)} model × benchmark sweeps on ${panels.length} benchmarks · score against ${MEASURES[state.measure].noun}`,
        gridClass: "facet-grid-3",
        items: cards,
        footer: el(
          "div",
          { class: "facet-group-footer" },
          lineKey([
            { label: "One model at several settings (colour = lab)", swatch: { background: theme.muted, width: "16px", height: "3px", borderRadius: "2px" } },
            { label: "Model run at one setting", swatch: { background: "transparent", border: `1.2px solid ${theme.muted}` } },
          ])
        ),
      })
    );
    notesHost.replaceChildren(
      notes([
        [
          "What is plotted.",
          `For each benchmark in Epoch AI’s files that reports a ${MEASURES[state.measure].thing}, every model with runs at two or more distinct values of it. The x-axis is the file’s own column (log scale), the y-axis its score column; the badge is the median within-model gain in score per 10× more ${MEASURES[state.measure].noun}.`,
        ],
        ["Caveats.", sweepCaveat],
      ])
    );
  };

  const sync = () => replaceParams(urlState());
  const controlsBar = el(
    "div",
    { class: "zoom-chrome", style: { margin: "8px 0 10px" } },
    el(
      "div",
      { class: "zoom-chrome-left" },
      segmentedControl("Spend", measureOptions, state.measure, (v) => {
        state.measure = v;
        sync();
        drawStrip();
        drawGrid();
      }),
      segmentedControl("Released", sinceOptions, state.since, (v) => {
        state.since = v;
        sync();
        drawGrid();
      }),
      selectControl("Highlight lab", labOptions, state.lab, (v) => {
        state.lab = v;
        sync();
        if (stripRedraw) stripRedraw();
        drawGrid();
      })
    )
  );
  // one switch for every share-scored chart on the page, swarm results and effort sweeps alike
  const drawSwarm = () => {
    swarmHost.replaceChildren();
    renderSwarmSection(swarmHost, swarm, { logOdds: state.logOdds });
  };
  const scaleBar = yScaleBar(state.logOdds, (on) => {
    state.logOdds = on;
    sync();
    drawSwarm();
    drawGrid();
  });

  drawSwarm();
  const sweepIntro = el(
    "p",
    { class: "figure-caption", style: { margin: "22px 0 0", maxWidth: "110ch" } },
    el("strong", {}, "Reasoning effort within one model. "),
    "The same question for a single agent: how score moves when one model is run at several reasoning settings on one benchmark, from the cost, token and step columns of Epoch AI’s benchmark files."
  );
  container.append(
    ...[
      scaleBar,
      swarmHost,
      sweepIntro,
      controlsBar,
      stripHost,
      gridHost,
      notesHost,
      swarm ? renderLineageDrawer(swarm.meta, SWARM_DATASET) : null,
      renderLineageDrawer(meta, COST_DATASET),
    ].filter(Boolean)
  );
  drawStrip();
  drawGrid();
}
