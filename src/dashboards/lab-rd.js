import { labInputs, aeci } from "../series-sources.js";
import * as Plot from "@observablehq/plot";
import { el, renderFacetCard, renderFacetGroup, renderLineageDrawer, renderZoomFrame, segmentedControl } from "../components.js";
import { datasetFileUrl, getMeta, loadCsv } from "../data.js";
import { navigate, replaceParams } from "../router.js";
import { getLabColor, getPlotTheme, plotStyle, SERIES_COLORS } from "../theme.js";

// Lab R&D: what AI labs have published about AI's effect on their own research and engineering
// (datasets/lab-rd-panel). One card per panel; every chart can be drawn against time or against the
// lab's public frontier score on a capability index. Panels, series and their caveats all come from
// the dataset, so adding a series or panel is a change to its build.py only.
const ID = "lab-rd-panel";
const X_OPTIONS = [
  { value: "time", label: "Time" },
  { value: "eci", label: "ECI" },
  { value: "aeci", label: "AECI" },
];
const X_NAMES = { eci: "ECI (Epoch Capabilities Index)", aeci: "AECI (Anthropic’s version of the Epoch Capabilities Index)" };
const COLOR_2026 = SERIES_COLORS.ai;
const CUT_2026 = new Date(Date.UTC(2026, 0, 1));
const FALLBACK_AS_OF = new Date(Date.UTC(2026, 11, 17));
const parseAsOf = (asOf) => {
  const d = asOf ? new Date(`${asOf}T00:00:00Z`) : null;
  return d && !Number.isNaN(d.getTime()) ? d : FALLBACK_AS_OF;
};
// Time charts share one x-axis start by default (January 2022); `from=data` starts each panel at its
// own first observation instead.
const START_2022 = new Date(Date.UTC(2022, 0, 1));
const FROM_OPTIONS = [
  { value: "2022", label: "Jan 2022" },
  { value: "data", label: "First data point" },
];
const DASHES = [null, "5,3", "2,3", "8,3,2,3", "1,4"];

const num = v => (v === "" || v === undefined ? null : +v);
const fmt = v => (Math.abs(v) >= 1000 ? Math.round(v).toLocaleString("en-US") : Number(v.toPrecision(3)).toString());
const fmtDay = d => d.toISOString().slice(0, 10);
const host = url => { try { return new URL(url).hostname.replace(/^www\./, ""); } catch { return url; } };
const link = (url, text) => el("a", { href: url, target: "_blank", rel: "noopener noreferrer" }, text + " ↗");

let bundle;
function load() {
  bundle ??= Promise.all([
    getMeta(ID),
    loadCsv(ID, "panels.csv", r => ({ ...r, reverse: r.reverse === "True", baseline: r.baseline === "" || r.baseline == null ? null : +r.baseline })),
    loadCsv(ID, "series.csv", r => ({ ...r, n: +r.n, estimate: r.estimate === "True", derived: r.derived === "True" })),
    loadCsv(ID, "points.csv", r => ({
      slug: r.slug, date: new Date(r.date + "T00:00:00Z"), value: +r.value, lo: num(r.lo), hi: num(r.hi), label: r.label,
      estimate: r.estimate === "True", eci: num(r.eci), eciModel: r.eci_model, aeci: num(r.aeci), aeciModel: r.aeci_model,
    })),
  ]).then(([meta, panels, series, points]) => {
    const bySlug = new Map();
    for (const p of points) { if (!bySlug.has(p.slug)) bySlug.set(p.slug, []); bySlug.get(p.slug).push(p); }
    // Line style: the first series of a lab in a panel is solid, later ones dashed.
    for (const panel of panels) {
      const seen = {};
      for (const s of series.filter(x => x.panel === panel.panel)) {
        s.dash = DASHES[(seen[s.lab] = (seen[s.lab] ?? -1) + 1) % DASHES.length];
        s.color = getLabColor(s.lab);
        s.points = bySlug.get(s.slug) || [];
      }
    }
    return { meta, panels, series, asOf: parseAsOf(meta?.as_of) };
  });
  return bundle;
}

const xOf = (p, x) => (x === "time" ? p.date : p[x]);

// Tick values for a log axis: 1-2-5 steps, or finer steps when the data span less than a decade.
function logTicks(lo, hi) {
  const pick = mant => {
    const out = [];
    for (let e = Math.floor(Math.log10(lo)) - 1; e <= Math.ceil(Math.log10(hi)); e++) {
      for (const m of mant) { const v = +(m * 10 ** e).toPrecision(3); if (v >= lo * 0.999 && v <= hi * 1.001) out.push(v); }
    }
    return out;
  };
  let ticks = pick([1, 2, 5]);
  if (ticks.length < 3) ticks = pick([1, 1.5, 2, 3, 4, 5, 7]);
  if (ticks.length < 3) ticks = pick([1, 1.1, 1.2, 1.3, 1.4, 1.5, 1.6, 1.8, 2, 2.2, 2.4, 2.6, 2.8, 3, 3.5, 4, 4.5, 5, 6, 7, 8, 9]);
  return ticks.length > 8 ? pick([1, 10 ** Math.ceil(Math.log10(ticks.length / 8))]).length >= 3 ? pick([1]) : ticks.filter((_, i) => i % 2 === 0) : ticks;
}

// Panels whose labs measure on different test sets (pretraining loss) get one small chart per lab,
// each with its own y axis.
function panelPlot(panel, list, opts) {
  if (panel.split !== "lab") return onePlot(panel, list, opts);
  const labs = [...new Set(list.map(s => s.lab))];
  const h = Math.round(opts.height / labs.length);
  const now = opts.now || FALLBACK_AS_OF;
  // One x domain for the stacked charts so they line up.
  const xs = list.flatMap(s => s.points.map(p => xOf(p, opts.x))).filter(v => v !== null).map(Number);
  const maxX = xs.length ? Math.max(...xs) : +now;
  const xEnd = new Date(Math.max(maxX, +now));
  const xDomain = xs.length ? (opts.x === "time" ? [opts.timeStart ?? new Date(Math.min(...xs)), xEnd] : [Math.min(...xs), Math.max(...xs)]) : null;
  return el("div", {}, ...labs.map((lab, i) => onePlot(panel, list.filter(s => s.lab === lab),
    { ...opts, height: h, hideX: i < labs.length - 1, yLabel: lab, xDomain })));
}

function onePlot(panel, list, { width, height, compact, x, hideX = false, yLabel = panel.y_label, xDomain = null, timeStart = START_2022, now = FALLBACK_AS_OF }) {
  const theme = getPlotTheme();
  const isTime = x === "time";
  const inView = p => xOf(p, x) !== null && (!isTime || !timeStart || p.date >= timeStart);
  const drawn = list.map(s => ({ s, pts: s.points.filter(inView) })).filter(d => d.pts.length);
  const all = drawn.flatMap(d => d.pts.map(p => ({ ...p, s: d.s })));
  if (!all.length) {
    return el("div", { class: "figure-caption", style: { padding: compact ? "30px 8px" : "60px 8px", textAlign: "center" } },
      `${[...new Set(list.map(s => s.lab))].join(", ")}: no ${x.toUpperCase()} score.`);
  }
  const first = isTime && timeStart ? timeStart : xDomain && isTime ? xDomain[0] : new Date(Math.min(...all.map(p => +p.date)));
  const maxDate = new Date(Math.max(...all.map(p => +p.date)));
  const xEnd = xDomain && isTime ? xDomain[1] : maxDate > now ? maxDate : now;
  const is2026 = p => p.date >= CUT_2026;
  const tip = p => [p.s.label, fmtDay(p.date) + (p.label ? " · " + p.label : ""),
    fmt(p.value) + " " + p.s.unit + (p.lo !== null ? ` [${fmt(p.lo)}, ${fmt(p.hi)}]` : ""),
    p.eci !== null && `Public frontier ECI ${p.eci} (${p.eciModel})`,
    p.aeci !== null && `Public frontier AECI ${p.aeci} (${p.aeciModel})`,
    p.estimate && "Read off a chart image"].filter(Boolean).join("\n");
  const xv = p => xOf(p, x);
  // Under an index axis many observations share one x (the frontier model did not change), so the
  // line joins the mean of the observations at each score and the observations are drawn faint.
  const means = d => {
    const m = new Map();
    for (const p of d.pts) { const k = p[x]; if (!m.has(k)) m.set(k, []); m.get(k).push(p); }
    return [...m].sort((a, b) => a[0] - b[0]).map(([k, ps]) => ({
      x: k, value: panel.scale === "log" ? Math.exp(ps.reduce((s, p) => s + Math.log(p.value), 0) / ps.length) : ps.reduce((s, p) => s + p.value, 0) / ps.length,
      post: ps.some(is2026), estimate: ps.every(p => p.estimate),
    }));
  };
  // Dense series get a line only on cards; detail pages also show every data point.
  const dotR = d => (d.pts.length > 60 ? (compact ? 0 : 1.3) : compact ? 2 : 3);
  // A panel can name a reference value (1× = no gain) that the axis always includes.
  const base = panel.baseline;
  const vals = all.flatMap(p => [p.value, p.lo, p.hi]).concat(base ?? []).filter(v => v !== null && v > 0);
  const isLog = panel.scale === "log";
  const yTicks = isLog ? logTicks(Math.min(...vals), Math.max(...vals)) : null;
  const yAxis = isLog
    ? [Plot.gridY(yTicks, { stroke: theme.grid ?? "currentColor", strokeOpacity: theme.grid ? 1 : 0.1 }),
       Plot.axisY({ ticks: yTicks, tickFormat: v => fmt(v), label: compact ? null : yLabel, labelAnchor: "center", labelArrow: "none" })]
    : [];
  return Plot.plot({
    width, height, style: plotStyle(compact),
    marginLeft: compact ? 44 : 70, marginBottom: hideX ? 8 : compact ? 24 : 52, marginRight: compact ? 10 : 30, marginTop: compact ? 8 : 20,
    x: isTime
      ? { type: "utc", domain: [first, xEnd], axis: hideX ? null : "bottom", label: compact ? null : "Date", labelAnchor: "center", labelArrow: "none", ticks: compact ? 4 : 8 }
      : { type: "linear", nice: true, ...(xDomain ? { domain: xDomain } : {}), axis: hideX ? null : "bottom", label: compact ? null : `Lab’s public frontier ${X_NAMES[x]} at the date of each observation`, labelAnchor: "center", labelArrow: "none", ticks: compact ? 4 : 8 },
    y: isLog
      ? { type: "log", reverse: panel.reverse, axis: null }
      : { type: "linear", reverse: panel.reverse, grid: true, zero: false, label: compact ? null : yLabel, labelAnchor: "center", labelArrow: "none", ticks: compact ? 4 : 8 },
    marks: [
      ...yAxis,
      isTime && Plot.rectX([0], { x1: first > CUT_2026 ? first : CUT_2026, x2: xEnd, fill: COLOR_2026, fillOpacity: 0.12 }),
      isTime && first < CUT_2026 && Plot.ruleX([CUT_2026], { stroke: COLOR_2026, strokeOpacity: 0.65, strokeDasharray: "3,3", strokeWidth: 1.25 }),
      base !== null && Plot.ruleY([base], { stroke: theme.ink, strokeOpacity: 0.7, strokeWidth: 1 }),
      base !== null && Plot.text([base], {
        y: d => d, frameAnchor: "left", dx: 4, dy: -7, textAnchor: "start", text: () => panel.baseline_label,
        fontSize: compact ? 9 : 11, fill: theme.ink, fillOpacity: 0.78, stroke: theme.bg, strokeWidth: 3, paintOrder: "stroke",
      }),
      ...drawn.map(d => Plot.ruleX(d.pts.filter(p => p.lo !== null), { x: xv, y1: "lo", y2: "hi", stroke: d.s.color, strokeOpacity: isTime ? 0.35 : 0.15, strokeWidth: compact ? 1 : 1.5 })),
      // Time axis: filled dots are published values, hollow dots values read off a chart image.
      ...drawn.map(d => isTime && d.pts.length > 1 && Plot.lineY(d.pts, { x: xv, y: "value", stroke: d.s.color, strokeWidth: compact ? 1.3 : 1.7, strokeDasharray: d.s.dash })),
      ...drawn.map(d => isTime && dotR(d) > 0 && Plot.dot(d.pts, { x: xv, y: "value", r: dotR(d), fill: p => (p.estimate ? theme.bg : d.s.color), stroke: d.s.color })),
      // Index axis: faint observations, a line through the mean at each score, and a crimson ring
      // on means that include 2026 observations (there is no 2026 band on this axis).
      ...drawn.map(d => !isTime && Plot.dot(d.pts, { x: xv, y: "value", r: compact ? 1 : 1.6, fill: d.s.color, fillOpacity: 0.3 })),
      ...drawn.map(d => !isTime && means(d).length > 1 && Plot.lineY(means(d), { x: "x", y: "value", stroke: d.s.color, strokeWidth: compact ? 1.3 : 1.7, strokeDasharray: d.s.dash })),
      ...drawn.map(d => !isTime && Plot.dot(means(d), { x: "x", y: "value", r: compact ? 2.4 : 3.6, fill: p => (p.estimate ? theme.bg : d.s.color), stroke: p => (p.post ? COLOR_2026 : d.s.color), strokeWidth: 1.4 })),
      Plot.tip(all, Plot.pointer({ x: xv, y: "value", title: tip })),
    ].flat().filter(Boolean),
  });
}

function legend(list, x) {
  const shown = s => x === "time" || s.points.some(p => p[x] !== null);
  return el("div", { class: "lrd-legend" }, ...list.map(s => el("span", { class: "lrd-legend-item", style: { opacity: shown(s) ? 1 : 0.4 } },
    el("span", { class: "lrd-swatch", style: { borderTopColor: s.color, borderTopStyle: s.dash ? "dashed" : "solid" } }),
    s.label + (shown(s) ? "" : ` (no ${x.toUpperCase()} score)`))));
}

function card(panel, list, x, timeStart, asOf, open) {
  const labs = [...new Set(list.map(s => s.lab))];
  return renderFacetCard({
    title: panel.title,
    subtitle: panel.about,
    footerLeft: `${labs.join(" · ")} · ${panel.first.slice(0, 7)}–${panel.last.slice(0, 7)}`,
    onClick: () => open(panel.panel),
    renderPlot: width => el("div", {},
      panelPlot(panel, list, { width, height: 170, compact: true, x, timeStart, now: asOf }),
      el("div", { class: "lrd-card-labs" }, ...labs.map(l => el("span", { style: { color: getLabColor(l) } }, "● " + l)))),
  });
}

function detail(container, panel, list, B, x, timeStart, setX, fromControl, back) {
  const sources = [...new Map(list.map(s => [s.upstream_url, { name: s.source_name, url: s.upstream_url }])).values()];
  const rows = list.map(s => el("tr", {},
    el("td", {}, el("span", { class: "lrd-swatch", style: { borderTopColor: s.color, borderTopStyle: s.dash ? "dashed" : "solid" } }), s.label),
    el("td", {}, s.unit),
    el("td", {}, `${s.first} – ${s.last} (${s.n} point${s.n === 1 ? "" : "s"})`),
    el("td", {},
      s.estimate ? "Read off a chart image. " : "", s.derived ? "Derived, not published as such. " : "",
      s.caveat ? el("span", { class: "fe-fail" }, s.caveat + " ") : "", s.note),
    el("td", {}, link(s.upstream_url, s.source_name), el("br"), link(s.source_url, "GitHub: datasets/" + ID)),
  ));
  const frame = renderZoomFrame({
    provenance: { choices: [
      ...list.map(s => ({ label: s.label, ...labInputs(s.slug) })),
      ...(x === "time" ? [] : [x === "aeci" ? { label: "X axis · AECI", ...aeci } : {
        label: "X axis · ECI", dataset: "eci-frontier", files: ["eci_scores.csv"],
        intermediate: ["models.csv"], dependencies: [["capability-indices", "build.py", "data.csv"]],
      }]),
    ] },
    title: panel.title, meta: { ...B.meta, unit: panel.y_label }, datasetId: ID, primaryFile: "points.csv", sources,
    subtitle: panel.about + (x === "time"
      ? " Red marks 2026. Filled dots are published values; hollow dots are read off a chart image."
      : ` Each observation (faint dot) is placed at the lab’s highest ${X_NAMES[x]} score among its publicly released models on that date; staff use internal models, which are ahead of it. Observations made under the same frontier model share one score, so the line joins their mean. A red ring marks means that include 2026 observations.`),
    controls: [segmentedControl("X axis", X_OPTIONS, x, setX), x === "time" ? fromControl() : null].filter(Boolean),
    legendNode: legend(list, x),
    renderPlot: width => panelPlot(panel, list, { width, height: 440, compact: false, x, timeStart, now: B.asOf }),
  }).element;
  container.replaceChildren(
    el("div", { class: "cb-controls-bar" }, el("button", { class: "cb-domain-link", type: "button", onclick: back }, "← All lab R&D panels")),
    frame,
    panel.missing ? el("p", { class: "figure-caption" }, el("strong", {}, "Not published: "), el("span", { class: "fe-fail" }, panel.missing)) : "",
    el("div", { class: "data-table-wrap" }, el("table", { class: "data-table lrd-table" },
      el("thead", {}, el("tr", {}, ...["Series", "Unit", "Coverage", "Notes", "Source"].map(h => el("th", {}, h)))),
      el("tbody", {}, ...rows))),
  );
}

export async function renderLabRdTab(container, params = {}) {
  const B = await load();
  if (!container.isConnected) return;
  const byPanel = new Map(B.panels.map(p => [p.panel, p]));
  const panelId = byPanel.has(params.panel) ? params.panel : null;
  let x = X_OPTIONS.some(o => o.value === params.x) ? params.x : "time";
  const root = el("div");
  container.replaceChildren(root);
  const listFor = id => B.series.filter(s => s.panel === id);
  let from = params.from === "data" ? "data" : "2022";
  const setX = v => { x = v; draw(); };
  const fromControl = () => segmentedControl("Start", FROM_OPTIONS, from, v => { from = v; draw(); });
  const navParams = (p) => ({
    ...(x === "time" ? {} : { x }),
    ...(from === "data" ? { from: "data" } : {}),
    ...(p ? { panel: p } : {}),
  });
  const open = id => { navigate("curve-bending", "lab-rd", navParams(id)); window.scrollTo?.(0, 0); };
  const back = () => { navigate("curve-bending", "lab-rd", navParams(null)); };

  function draw() {
    const timeStart = from === "data" ? null : START_2022;
    replaceParams({ x: x === "time" ? null : x, from: from === "data" ? "data" : null, panel: panelId });
    if (panelId) return detail(root, byPanel.get(panelId), listFor(panelId), B, x, timeStart, setX, fromControl, back);
    const intro = el("p", { class: "figure-caption" },
      el("strong", {}, "Lab R&D: "),
      "what AI labs have published about how AI is changing their own research and development. Every series is the lab’s own figure, with its own definition and baseline, so compare shapes within a lab and not levels across labs. ",
      x === "time"
        ? el("span", {}, from === "data" ? "" : "Every chart starts in January 2022; OpenAI’s and Anthropic’s 2021 lines of code are in the data but not drawn. ", el("span", { style: { color: COLOR_2026, fontWeight: 600 } }, "Red marks 2026. "))
        : el("span", {}, `X axis: each lab’s highest score on ${X_NAMES[x]} among its publicly released models at the date of the observation. `,
            x === "aeci" ? el("span", { class: "fe-fail" }, "AECI covers Anthropic and OpenAI models only, so Google DeepMind series drop out. ") : "",
            "Faint dots are observations; the line joins their mean at each score. ", el("span", { style: { color: COLOR_2026, fontWeight: 600 } }, "A red ring marks 2026. ")),
      "Filled dots are published values; hollow dots are read off a chart image. Hover for values; click a card for its series, caveats and sources.");
    const controls = el("div", { class: "cb-controls-bar" }, segmentedControl("X axis", X_OPTIONS, x, setX), x === "time" ? fromControl() : null);
    root.replaceChildren(controls, intro,
      renderFacetGroup({
        title: "Measures published by the labs",
        subtitle: `${B.panels.length} panels · ${B.series.length} series`,
        items: B.panels.map(p => card(p, listFor(p.panel), x, timeStart, B.asOf, open)),
      }),
      el("p", { class: "figure-caption" }, "Download: ",
        el("a", { href: datasetFileUrl(ID, "points.csv") }, "points.csv"), " · ",
        el("a", { href: datasetFileUrl(ID, "series.csv") }, "series.csv"), " · ",
        el("a", { href: datasetFileUrl(ID, "panels.csv") }, "panels.csv")),
      renderLineageDrawer(B.meta, ID));
  }
  draw();
}
