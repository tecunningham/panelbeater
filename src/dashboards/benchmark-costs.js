import { benchmarkInputs } from "../series-sources.js";
/**
 * Benchmarks → "Cost & Tokens": what benchmark runs cost, and how many tokens and steps they used,
 * against each model's release date. Data: /datasets/benchmark-run-costs/ (Epoch AI benchmark files).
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
import { getMeta, loadCsv } from "../data.js";
import { navigate, replaceParams } from "../router.js";
import { PRIMARY_LABS, getLabColor, getPlotTheme, normalizeLab, plotStyle } from "../theme.js";

export const COST_DATASET = "benchmark-run-costs";
const DAY = 86400000;
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

export const MEASURES = Object.freeze({
  cost: { label: "Cost ($)", noun: "cost", thing: "dollar cost", col: "cost_column", prefix: "$" },
  tokens: { label: "Tokens", noun: "tokens", thing: "token count", col: "tokens_column", prefix: "" },
  steps: { label: "Steps or time", noun: "steps or time", thing: "step count or duration", col: "steps_column", prefix: "" },
});

const numOrNaN = (s) => (s === "" || s == null ? NaN : Number(s));
const utc = (s) => new Date(`${s}T00:00:00Z`);
const yearOf = (d) => d.getTime() / (365.25 * DAY);
export const fmtMonth = (d) => `${MONTHS[d.getUTCMonth()]} ${d.getUTCFullYear()}`;
export const fmtTimes = (f) => `×${f >= 10 ? f.toFixed(0) : f.toFixed(1)}`;

/** Compact magnitude: $0.0042, $1.9, $340, $12k, 1.36M. */
export function fmtQty(v, prefix = "") {
  if (!Number.isFinite(v)) return "n/a";
  const s =
    v >= 1e9
      ? `${+(v / 1e9).toPrecision(3)}B`
      : v >= 1e6
        ? `${+(v / 1e6).toPrecision(3)}M`
        : v >= 1e4
          ? `${(v / 1e3).toFixed(0)}k`
          : v >= 100
            ? v.toFixed(0)
            : v >= 1
              ? String(+v.toFixed(2))
              : String(+v.toPrecision(2));
  return prefix + s;
}

/** Log-axis tick label: 1-2 significant figures. */
export function fmtLogTick(prefix = "") {
  return (v) => {
    const a = Math.abs(v);
    const s =
      a >= 1e9 ? `${+(v / 1e9).toPrecision(2)}B` : a >= 1e6 ? `${+(v / 1e6).toPrecision(2)}M` : a >= 1e3 ? `${+(v / 1e3).toPrecision(2)}k` : String(+v.toPrecision(2));
    return prefix + s;
  };
}

/** Ticks for a log axis: decades when the data span enough of them, else 1-2-5. */
export function logTicks(lo, hi, maxCount = 6) {
  if (!(lo > 0) || !(hi > lo)) return undefined;
  const a = Math.floor(Math.log10(lo));
  const b = Math.ceil(Math.log10(hi));
  const dec = Math.log10(hi) - Math.log10(lo);
  const out = [];
  const mult = dec >= 2.2 ? [1] : dec >= 0.9 ? [1, 3] : [1, 2, 5];
  for (let e = a; e <= b; e++) for (const m of mult) out.push(m * 10 ** e);
  let ticks = out.filter((t) => t >= lo * 0.999 && t <= hi * 1.001);
  while (ticks.length > maxCount) ticks = ticks.filter((_, i) => i % 2 === 0);
  return ticks.length >= 2 ? ticks : undefined;
}

/** Least-squares line of log10(y) on time in years; f is the factor y multiplies by each year. */
export function logTrend(dates, ys) {
  const n = dates.length;
  if (n < 2) return null;
  const t = dates.map(yearOf);
  const ly = ys.map(Math.log10);
  const mx = t.reduce((a, b) => a + b, 0) / n;
  const my = ly.reduce((a, b) => a + b, 0) / n;
  let sxy = 0;
  let sxx = 0;
  t.forEach((v, i) => {
    sxy += (v - mx) * (ly[i] - my);
    sxx += (v - mx) ** 2;
  });
  if (!(sxx > 0)) return null;
  const b = sxy / sxx;
  return { f: 10 ** b, span: Math.max(...t) - Math.min(...t), at: (d) => 10 ** (my + b * (yearOf(d) - mx)) };
}

export async function loadCostData() {
  const [meta, runs, benches, index, fitRows] = await Promise.all([
    getMeta(COST_DATASET),
    loadCsv(COST_DATASET, "runs.csv", (r) => ({
      benchId: r.benchmark_id,
      bench: r.benchmark,
      run: r.run,
      model: r.model,
      lab: normalizeLab(r.lab),
      date: utc(r.date),
      dateStr: r.date,
      score: numOrNaN(r.score),
      cost: numOrNaN(r.cost),
      tokens: numOrNaN(r.tokens),
      steps: numOrNaN(r.steps),
    })),
    loadCsv(COST_DATASET, "benchmarks.csv", (r) => ({
      id: r.benchmark_id,
      name: r.benchmark,
      inEci: r.in_eci === "true",
      score_column: r.score_column,
      cost_column: r.cost_column,
      tokens_column: r.tokens_column,
      steps_column: r.steps_column,
    })),
    loadCsv(COST_DATASET, "cost_index.csv", (r) => ({
      model: r.model,
      lab: normalizeLab(r.lab),
      date: utc(r.date),
      dateStr: r.date,
      index: Number(r.cost_index),
      n: Number(r.benchmarks),
      eci: numOrNaN(r.eci),
      record: r.eci_record === "true",
    })),
    loadCsv(COST_DATASET, "cost_index_fit.csv"),
  ]);
  const fit = Object.fromEntries(fitRows.map((r) => [r.stat, Number(r.value)]));
  const eciOf = new Map(index.filter((m) => Number.isFinite(m.eci)).map((m) => [m.model, m.eci]));
  const byBench = new Map(benches.map((b) => [b.id, []]));
  for (const r of runs) byBench.get(r.benchId)?.push(r);
  return { meta, runs, benches, index, fit, eciOf, byBench };
}

export function sortLabs(labs) {
  return [...labs].sort((a, b) => {
    const ia = PRIMARY_LABS.indexOf(a);
    const ib = PRIMARY_LABS.indexOf(b);
    if (ia !== -1 && ib !== -1) return ia - ib;
    if (ia !== -1) return -1;
    if (ib !== -1) return 1;
    return a.localeCompare(b);
  });
}

/** Labs with at least `min` rows, canonical order. */
export function labsWithRuns(rows, min = 5) {
  const n = new Map();
  for (const r of rows) n.set(r.lab, (n.get(r.lab) || 0) + 1);
  return sortLabs([...n].filter(([l, c]) => c >= min && l !== "Other").map(([l]) => l));
}

/** One benchmark × measure: runs reporting it, the runs that set a new best score, and their trend. */
function benchPanel(b, rows, measure) {
  const runs = rows.filter((r) => Number.isFinite(r[measure])); // already sorted by date, then score
  let best = -Infinity;
  const top = [];
  for (const r of runs) {
    if (Number.isFinite(r.score) && r.score > best) {
      if (top.length && top[top.length - 1].dateStr === r.dateStr) top.pop();
      best = r.score;
      top.push(r);
    }
  }
  const tr = top.length >= 5 ? logTrend(top.map((r) => r.date), top.map((r) => r[measure])) : null;
  return { b, runs, top, trend: tr && tr.span >= 1 ? tr : null, column: b[MEASURES[measure].col] };
}

function runTip(panel, measure, eciOf) {
  const M = MEASURES[measure];
  return (r) =>
    [
      `${r.run} (${r.lab})`,
      `Released ${r.dateStr}`,
      `${panel.column}: ${fmtQty(r[measure], M.prefix)}`,
      `${panel.b.score_column}: ${Number.isFinite(r.score) ? +r.score.toPrecision(4) : "n/a"}`,
      eciOf.has(r.model) ? `Model's ECI: ${eciOf.get(r.model).toFixed(1)}` : null,
    ]
      .filter(Boolean)
      .join("\n");
}

function panelMarks(panel, measure, { theme, lab, eciOf, compact, ticks }) {
  const hi = (r) => !lab || r.lab === lab;
  const dim = panel.runs.filter((r) => !hi(r));
  const lit = panel.runs.filter(hi);
  const title = runTip(panel, measure, eciOf);
  return [
    Plot.gridY({ ticks, stroke: theme.grid, strokeOpacity: 0.65 }),
    dim.length
      ? Plot.dot(dim, { x: "date", y: measure, r: compact ? 2 : 3, fill: theme.muted, fillOpacity: 0.16 })
      : null,
    Plot.line(panel.top, { x: "date", y: measure, stroke: theme.ink, strokeWidth: compact ? 1.5 : 2 }),
    Plot.dot(lit, {
      x: "date",
      y: measure,
      r: compact ? 2.5 : 4,
      fill: (r) => getLabColor(r.lab),
      fillOpacity: lab ? 0.95 : 0.7,
      tip: true,
      title,
    }),
    Plot.dot(panel.top, { x: "date", y: measure, r: compact ? 3 : 4.5, fill: theme.ink, stroke: theme.bg, strokeWidth: 1 }),
  ];
}

function xDomain(rows) {
  const ts = rows.map((r) => r.date.getTime());
  const t0 = Math.min(...ts);
  const t1 = Math.max(...ts);
  const pad = Math.max(25 * DAY, (t1 - t0) * 0.07);
  return [new Date(t0 - pad), new Date(t1 + pad)];
}

function measureDomain(rows, measure) {
  const v = rows.map((r) => r[measure]);
  const lo = Math.min(...v);
  const hi = Math.max(...v);
  return lo === hi ? [lo / 2, hi * 2] : [lo / 1.25, hi * 1.25];
}

export function lineKey(items) {
  return el(
    "div",
    { class: "legend-row" },
    items.map(({ label, swatch }) =>
      el("span", { class: "legend-pill is-static" }, el("span", { class: "swatch", style: swatch }), label)
    )
  );
}

export function notes(paragraphs) {
  return el(
    "div",
    { style: { marginTop: "12px", maxWidth: "92ch" } },
    paragraphs.filter(Boolean).map(([head, body]) =>
      el("p", { class: "figure-caption", style: { marginTop: "6px" } }, el("strong", {}, `${head} `), body)
    )
  );
}

/* ------------------------------------------------------------------------------------------
   Cost index: one cost number per model against release date
   ------------------------------------------------------------------------------------------ */
function costIndexStats(data) {
  const rec = data.index.filter((m) => m.record);
  const all = logTrend(rec.map((m) => m.date), rec.map((m) => m.index));
  const r25 = rec.filter((m) => m.dateStr >= "2025-01-01");
  const since25 = logTrend(r25.map((m) => m.date), r25.map((m) => m.index));
  return { rec, all, since25 };
}

function buildCostIndexPlot(data, { width, height = 460, lab }) {
  const theme = getPlotTheme();
  const { rec, all } = costIndexStats(data);
  const hi = (m) => !lab || m.lab === lab;
  const others = data.index.filter((m) => !m.record);
  const tip = (m) =>
    [
      `${m.model} (${m.lab})`,
      `Released ${m.dateStr}${Number.isFinite(m.eci) ? ` · ECI ${m.eci.toFixed(1)}` : ""}`,
      `Cost index: ${fmtQty(m.index, "$")} per task, from ${m.n} benchmark${m.n === 1 ? "" : "s"}`,
      m.record ? "Set a new ECI record on release" : null,
    ]
      .filter(Boolean)
      .join("\n");
  const narrow = width < 640;
  // direct labels on record-setters, thinned so neighbours in time do not collide
  const labelled = [];
  let last = Infinity;
  const gap = (narrow ? 260 : 95) * DAY;
  for (const m of [...rec].reverse()) {
    if (Math.abs(last - m.date.getTime()) < gap) continue;
    last = m.date.getTime();
    labelled.push(m);
  }
  const x0 = new Date(Math.min(...data.index.map((m) => m.date.getTime())) - 40 * DAY);
  const x1 = new Date(Math.max(...data.index.map((m) => m.date.getTime())) + 40 * DAY);
  const dots = (rows, multi, lit) =>
    rows.length
      ? Plot.dot(rows, {
          x: "date",
          y: "index",
          r: lit && lab ? 4 : 3,
          ...(multi
            ? { fill: lit ? (m) => getLabColor(m.lab) : theme.muted, fillOpacity: lit ? (lab ? 0.95 : 0.6) : 0.14 }
            : { stroke: lit ? (m) => getLabColor(m.lab) : theme.muted, strokeOpacity: lit ? (lab ? 0.95 : 0.7) : 0.18, strokeWidth: 1.2, fill: theme.bg, fillOpacity: 0.01 }),
          ...(lit ? { tip: true, title: tip } : {}),
        })
      : null;
  return Plot.plot({
    width,
    height,
    marginLeft: 68,
    marginRight: 16,
    marginTop: 16,
    marginBottom: 52,
    style: plotStyle(),
    x: { type: "utc", domain: [x0, x1], label: "Model release date", labelAnchor: "center", labelArrow: "none" },
    y: {
      type: "log",
      label: "Cost index (≈ $ per task on a typical benchmark, log scale)",
      labelAnchor: "center",
      labelArrow: "none",
      ticks: logTicks(...measureDomain(data.index, "index"), 8),
      tickFormat: fmtLogTick("$"),
      domain: measureDomain(data.index, "index"),
    },
    marks: [
      Plot.gridY({ ticks: logTicks(...measureDomain(data.index, "index"), 8), stroke: theme.grid, strokeOpacity: 0.7 }),
      dots(others.filter((m) => m.n > 1 && !hi(m)), true, false),
      dots(others.filter((m) => m.n === 1 && !hi(m)), false, false),
      dots(others.filter((m) => m.n > 1 && hi(m)), true, true),
      dots(others.filter((m) => m.n === 1 && hi(m)), false, true),
      all
        ? Plot.line(
            [rec[0].date, x1].map((d) => ({ date: d, y: all.at(d) })),
            { x: "date", y: "y", stroke: theme.accent, strokeWidth: 1.6, strokeDasharray: "5,4" }
          )
        : null,
      Plot.line(rec, { x: "date", y: "index", stroke: theme.ink, strokeWidth: 2 }),
      Plot.dot(rec, { x: "date", y: "index", r: 4.5, fill: theme.ink, stroke: theme.bg, strokeWidth: 1.5, tip: true, title: tip }),
      Plot.text(labelled, {
        x: "date",
        y: "index",
        text: "model",
        textAnchor: "end",
        dx: -7,
        dy: -9,
        fontSize: 11,
        fill: theme.ink,
        stroke: theme.bg,
        strokeWidth: 3.5,
      }),
    ].filter(Boolean),
  });
}

function costIndexSummary(data) {
  const { rec, all, since25 } = costIndexStats(data);
  if (rec.length < 3 || !all) return "";
  const a = rec[0];
  const z = rec[rec.length - 1];
  return (
    `Models at the ECI frontier have become more expensive to run on benchmarks. Among the ${rec.length} models that set a new ECI record and have a reported cost, ` +
    `the fitted trend multiplies by ${fmtTimes(all.f).slice(1)} a year${since25 ? ` (${fmtTimes(since25.f).slice(1)} since 2025)` : ""}: from about ` +
    `${fmtQty(+all.at(a.date).toPrecision(2), "$")} a task in ${fmtMonth(a.date)} to about ${fmtQty(+all.at(z.date).toPrecision(2), "$")} in ${fmtMonth(z.date)}. ` +
    `Individual models scatter widely around it. The index is one number per model, fitted from ${data.fit.pairs} reported costs on ${data.fit.benchmarks} benchmarks; ` +
    `a typical reported cost is within a factor of ${data.fit.resid_factor} of what it predicts.`
  );
}

function costIndexKey(data, theme) {
  const { all } = costIndexStats(data);
  return lineKey([
    { label: "Models that set a new ECI record", swatch: { background: theme.ink, width: "16px", height: "3px", borderRadius: "2px" } },
    {
      label: `Their trend${all ? ` (${fmtTimes(all.f)} a year)` : ""}`,
      swatch: { background: "transparent", borderTop: `2px dashed ${theme.accent}`, width: "16px", height: "0", borderRadius: "0" },
    },
    { label: "Other models, costs on 2+ benchmarks (colour = lab)", swatch: { background: theme.muted, opacity: 0.7 } },
    { label: "Cost on 1 benchmark", swatch: { background: "transparent", border: `1.2px solid ${theme.muted}` } },
  ]);
}

/* ------------------------------------------------------------------------------------------
   Tab entry point
   ------------------------------------------------------------------------------------------ */
export async function renderCostTab(container, params) {
  const data = await loadCostData();
  const { meta, benches, byBench, eciOf } = data;
  const labs = labsWithRuns(data.runs);
  const state = {
    measure: MEASURES[params.m] ? params.m : "cost",
    lab: labs.includes(normalizeLab(params.lab)) ? normalizeLab(params.lab) : "",
  };
  const labOptions = [{ value: "", label: "None" }, ...labs.map((l) => ({ value: l, label: l }))];
  const measureOptions = Object.entries(MEASURES).map(([value, m]) => ({ value, label: m.label }));
  const panelsFor = (measure) =>
    benches
      .map((b) => benchPanel(b, byBench.get(b.id), measure))
      .filter((p) => p.runs.length)
      .sort((u, v) => v.runs.length - u.runs.length);
  const caveat = (measure) =>
    measure === "cost"
      ? "A cost is what that benchmark’s runner paid: list price × tokens used, with their harness and reasoning setting, at prices on the day. It is not a price per token, and later price cuts are not applied. Many of the newest rows have a score but no cost yet, and several benchmarks stopped reporting costs partway, so the right-hand edge is thin. "
      : measure === "tokens"
        ? "Token columns mix total and output-only counts, and only ALE-Bench reports them for more than a year. "
        : "Step and time columns depend on each benchmark’s harness and step budget. ";

  /* ---------------- zoomed single-benchmark view (?bench=<id>) ---------------- */
  const zoomBench = benches.find((b) => b.id === params.bench);
  if (zoomBench) {
    const available = Object.keys(MEASURES).filter((m) => zoomBench[MEASURES[m].col]);
    if (!available.includes(state.measure)) state.measure = available[0];
    let redrawFn = () => {};
    const sync = () => {
      replaceParams({ bench: zoomBench.id, m: state.measure === "cost" ? "" : state.measure, lab: state.lab });
      redrawFn();
    };
    const theme = getPlotTheme();
    const zoom = renderZoomFrame({
      provenance: benchmarkInputs(zoomBench.id),
      title: `${zoomBench.name} — ${MEASURES[state.measure].noun} of each run, by model release date`,
      subtitle:
        `Each dot is one run in Epoch AI’s ${zoomBench.name} file (a model at one harness or reasoning setting), coloured by lab. The y-axis is the file’s own column, on a log scale. ` +
        `The bold line joins the runs that set a new best score (“${zoomBench.score_column}”) on this benchmark. ${zoomBench.inEci ? "This benchmark feeds the ECI." : "This benchmark is not in the ECI."} ` +
        caveat(state.measure),
      datasetId: COST_DATASET,
      primaryFile: "runs.csv",
      meta: { ...meta, unit: zoomBench[MEASURES[state.measure].col] },
      legendNode: lineKey([
        { label: "One run (colour = lab)", swatch: { background: theme.muted, opacity: 0.7 } },
        { label: "Runs that set a new best score on this benchmark", swatch: { background: theme.ink, width: "16px", height: "3px", borderRadius: "2px" } },
      ]),
      backAction: { label: "All benchmarks", onClick: () => navigate("benchmarks", "costs", { m: state.measure === "cost" ? "" : state.measure, lab: state.lab }) },
      controls: [
        available.length > 1
          ? segmentedControl("Measure", measureOptions.filter((o) => available.includes(o.value)), state.measure, (v) => {
              // title, unit and caption depend on the measure: re-route so the whole frame redraws
              navigate("benchmarks", "costs", { bench: zoomBench.id, m: v === "cost" ? "" : v, lab: state.lab });
            })
          : null,
        selectControl("Highlight lab", labOptions, state.lab, (v) => {
          state.lab = v;
          sync();
        }),
      ].filter(Boolean),
      renderPlot: (width) => {
        const t = getPlotTheme();
        const panel = benchPanel(zoomBench, byBench.get(zoomBench.id), state.measure);
        const M = MEASURES[state.measure];
        const dom = measureDomain(panel.runs, state.measure);
        const labelled = [];
        let last = Infinity;
        for (const r of [...panel.top].reverse()) {
          if (Math.abs(last - r.date.getTime()) < 75 * DAY) continue;
          last = r.date.getTime();
          labelled.push(r);
        }
        return Plot.plot({
          width,
          height: 480,
          marginLeft: 68,
          marginRight: 16,
          marginTop: 16,
          marginBottom: 52,
          style: plotStyle(),
          x: { type: "utc", domain: xDomain(panel.runs), label: "Model release date", labelAnchor: "center", labelArrow: "none" },
          y: {
            type: "log",
            domain: dom,
            label: `${panel.column} (log scale)`,
            labelAnchor: "center",
            labelArrow: "none",
            ticks: logTicks(...dom, 8),
            tickFormat: fmtLogTick(M.prefix),
          },
          marks: [
            ...panelMarks(panel, state.measure, { theme: t, lab: state.lab, eciOf, compact: false, ticks: logTicks(...dom, 8) }),
            Plot.text(labelled, {
              x: "date",
              y: state.measure,
              text: "run",
              textAnchor: "end",
              dx: -7,
              dy: -9,
              fontSize: 10.5,
              fill: t.ink,
              stroke: t.bg,
              strokeWidth: 3.5,
            }),
          ].filter(Boolean),
        });
      },
    });
    redrawFn = zoom.redraw;
    container.appendChild(zoom.element);
    return;
  }

  /* ---------------- default view: cost index + one panel per benchmark ---------------- */
  const indexHost = el("div", {});
  const gridHost = el("div", {});
  const notesHost = el("div", {});
  let indexRedraw = null;

  const drawIndex = () => {
    indexHost.replaceChildren();
    indexRedraw = null;
    if (state.measure !== "cost") return;
    const zoom = renderZoomFrame({
      title: "What frontier models cost to run on benchmarks",
      subtitle: costIndexSummary(data),
      datasetId: COST_DATASET,
      primaryFile: "cost_index.csv",
      provenance: { costIndex: true },
      meta: { ...meta, unit: "≈ USD per task on a typical benchmark" },
      legendNode: costIndexKey(data, getPlotTheme()),
      renderPlot: (width) => buildCostIndexPlot(data, { width, lab: state.lab }),
    });
    // the tab has one lineage drawer, at the foot
    zoom.element.querySelector(".lineage-drawer")?.remove();
    indexRedraw = zoom.redraw;
    indexHost.appendChild(zoom.element);
  };

  const drawGrid = () => {
    const M = MEASURES[state.measure];
    const panels = panelsFor(state.measure);
    const cards = panels.map((panel) =>
      renderFacetCard({
        title: panel.b.name,
        subtitle: `${panel.column} · ${panel.runs.length} runs${panel.b.inEci ? "" : " · not in ECI"}`,
        badge: panel.trend ? `record runs ${fmtTimes(panel.trend.f)}/yr` : "",
        badgeTone: "live",
        footerLeft: "log scale",
        footerRight: "Zoom →",
        onClick: () => navigate("benchmarks", "costs", { bench: panel.b.id, m: state.measure === "cost" ? "" : state.measure, lab: state.lab }),
        renderPlot: (width) => {
          const theme = getPlotTheme();
          const dom = measureDomain(panel.runs, state.measure);
          return Plot.plot({
            width,
            height: 165,
            marginLeft: 46,
            marginRight: 10,
            marginTop: 10,
            marginBottom: 26,
            style: plotStyle(true),
            x: { type: "utc", domain: xDomain(panel.runs), label: null, ticks: 4 },
            y: { type: "log", domain: dom, label: null, ticks: logTicks(...dom, 4), tickFormat: fmtLogTick(M.prefix) },
            marks: panelMarks(panel, state.measure, { theme, lab: state.lab, eciOf, compact: true, ticks: logTicks(...dom, 4) }).filter(Boolean),
          });
        },
      })
    );
    const theme = getPlotTheme();
    const nRuns = panels.reduce((n, p) => n + p.runs.length, 0);
    gridHost.replaceChildren(
      renderFacetGroup({
        title:
          state.measure === "cost"
            ? "What each benchmark run cost"
            : state.measure === "tokens"
              ? "Tokens used by each benchmark run"
              : "Steps or time taken by each benchmark run",
        subtitle: `${nRuns.toLocaleString("en-US")} runs on ${panels.length} benchmarks · by model release date`,
        gridClass: "facet-grid-3",
        items: cards,
        footer: el("div", { class: "facet-group-footer" }, lineKey([
          { label: "One run: a model at one harness or reasoning setting (colour = lab)", swatch: { background: theme.muted, opacity: 0.7 } },
          { label: "Runs that set a new best score on that benchmark", swatch: { background: theme.ink, width: "16px", height: "3px", borderRadius: "2px" } },
        ])),
      })
    );
    notesHost.replaceChildren(
      notes([
        [
          "What is plotted.",
          `Every run in Epoch AI’s benchmark files that reports a ${M.thing}, against the release date of its model. Each y-axis is the file’s own column, named under the panel title, so units differ between panels: per task, per run, or for the whole benchmark. All axes are logarithmic. The bold line joins the runs that set a new best score on that benchmark among runs reporting the measure; “record runs ×N/yr” is a least-squares trend through them, shown when there are five or more spanning a year. With so few runs these trends are rough, and early record runs were often cheap models, which steepens them.`,
        ],
        state.measure === "cost"
          ? [
              "Cost index.",
              `Costs differ by orders of magnitude between benchmarks, so the top chart fits log₁₀(cost) = model effect + benchmark effect by least squares, using each model’s best-scoring run on each benchmark, and plots 10^(model effect): roughly, dollars per task on a typical benchmark. R² is ${data.fit.r2}. A model with a cost on one benchmark (hollow) can be off by a factor of two or more. ECI and the record-setting models come from the same ${meta.as_of} Epoch download.`,
            ]
          : null,
        [
          "Caveats.",
          `${caveat(state.measure)}Rising ${M.noun} at the frontier is partly a choice: labs and benchmark runners now use higher reasoning settings and longer agent runs. The same score usually becomes cheaper over time, which these charts do not show.`,
        ],
      ])
    );
  };

  const sync = () => replaceParams({ m: state.measure === "cost" ? "" : state.measure, lab: state.lab });
  const controlsBar = el(
    "div",
    { class: "zoom-chrome", style: { marginBottom: "10px" } },
    el(
      "div",
      { class: "zoom-chrome-left" },
      segmentedControl("Measure", measureOptions, state.measure, (v) => {
        state.measure = v;
        sync();
        drawIndex();
        drawGrid();
      }),
      selectControl("Highlight lab", labOptions, state.lab, (v) => {
        state.lab = v;
        sync();
        if (indexRedraw) indexRedraw();
        drawGrid();
      })
    )
  );

  container.append(controlsBar, indexHost, gridHost, notesHost, renderLineageDrawer(meta, COST_DATASET));
  drawIndex();
  drawGrid();
}
