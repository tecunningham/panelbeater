/**
 * AI ideas tab (#r-and-d/ideas): the main empirical results of Garicano & Imas (2026),
 * refitted by /datasets/ai-ideas-production/build.py from METR's AECI chart and Anthropic's R&D filings.
 */
import * as Plot from "@observablehq/plot";
import { el, renderFacetCard, renderFacetGroup, renderZoomFrame, segmentedControl, selectControl } from "../components.js";
import { getMeta, loadCsv } from "../data.js";
import { navigate, replaceParams } from "../router.js";
import { getPlotTheme, plotStyle } from "../theme.js";

const ID = "ai-ideas-production";
const BEFORE = "#2c6fbb";
const AFTER = "#c0622f";
const BREAK = new Date("2025-10-07T00:00:00Z");
const YEAR = 365.25 * 864e5;
const PERIOD_COLOR = { domain: ["before", "after"], range: [BEFORE, AFTER] };
const ARTICLE = "https://aleximas.substack.com/p/are-we-approaching-an-intelligence";
const SERIES_SOURCES = ["metr_aeci_main.png", "garicano_imas_appendix.pdf"];

let cached = null;
async function load() {
  if (cached) return cached;
  const [meta, points, periods, accounting, stocks, lambdas, tests, stockBand, gains, gainBand] = await Promise.all([
    getMeta(ID),
    ...["capability_points", "rd_periods", "accounting", "starting_stock", "phi_lambda", "break_tests", "stock_fit_band", "gain_per_dollar", "gain_fit_band"].map((f) => loadCsv(ID, f + ".csv")),
  ]);
  const num = (rows, text) =>
    rows.map((r) => Object.fromEntries(Object.entries(r).map(([k, v]) => [k, text.includes(k) ? v : v === "" || v == null ? null : Number(v)])));
  cached = {
    meta,
    points: num(points, ["model", "date", "is_internal", "is_frontier", "period"]).map((d) => ({
      ...d,
      date: new Date(d.date + "T00:00:00Z"),
      frontier: String(d.is_frontier) === "true",
      internal: String(d.is_internal) === "true",
    })),
    periods: num(periods, ["period", "start", "end"]).map((d) => {
      const [start, end] = [new Date(d.start + "T00:00:00Z"), new Date(d.end + "T00:00:00Z")];
      return { ...d, start, end, rate: (d.rd_usd_b * YEAR) / (end - start) };
    }),
    accounting: num(accounting, ["measure", "status"]),
    stocks: num(stocks, ["basis"]),
    lambdas: num(lambdas, ["input", "status"]),
    tests: num(tests, ["fit"]),
    stockBand: num(stockBand, []),
    gains: num(gains, ["kind", "from_model", "to_model", "period"]),
    gainBand: num(gainBand, []),
  };
  return cached;
}

/** Plot rejects false as a mark, so conditional marks are filtered out. */
const drop = (marks) => marks.filter(Boolean);
const money = (v) => "$" + (v < 1 ? v.toFixed(1) : v < 10 ? +v.toFixed(1) : Math.round(v)) + "B";
const day = (d) => d.toISOString().slice(0, 10);
const range = (a, b, n = 60) => Array.from({ length: n + 1 }, (_, i) => a + ((b - a) * i) / n);
const tipText = (d) =>
  `${d.model}${d.internal ? " (internal)" : ""}\n${day(d.date)}\nAECI ${d.aeci.toFixed(1)}\n${money(d.cum_rd_usd_b)} of R&D since Jan 2024`;

const yAxis = { label: "AECI score", labelAnchor: "center", grid: true, domain: [120, 183], ticks: 6 };
const frame = (width, big) => ({
  width,
  height: big ? Math.min(560, Math.max(360, width * 0.52)) : 250,
  style: plotStyle(!big),
  marginLeft: 56,
  marginRight: big ? 24 : 16,
  marginBottom: 44,
  marginTop: 18,
});

/** Frontier dots by period, hollow dots for public models below the frontier, optional names. */
function dots(points, x, big, names = big) {
  const t = getPlotTheme();
  const front = points.filter((d) => d.frontier);
  const named = (names, opts) =>
    Plot.text(front.filter((d) => names.includes(d.model)), {
      x, y: "aeci", text: "model", fill: t.ink, stroke: t.panel || "white", strokeWidth: 3, fontSize: 10.5, ...opts,
    });
  return drop([
    Plot.dot(points.filter((d) => !d.frontier), { x, y: "aeci", r: big ? 3.5 : 2.5, stroke: t.muted, strokeOpacity: 0.7 }),
    Plot.dot(front, { x, y: "aeci", r: big ? 5 : 3.5, fill: (d) => PERIOD_COLOR.range[PERIOD_COLOR.domain.indexOf(d.period)], stroke: t.panel || "white" }),
    names && named(["Claude 3 Opus", "Claude 3.5 Sonnet New", "Sonnet 4.5", "Opus 4.6", "Mythos 5"], { dx: 9, dy: 9, textAnchor: "start" }),
    names && named(["Claude 3.7 Sonnet", "Opus 4", "Mythos Preview Early", "Model 4"], { dx: -9, dy: -8, textAnchor: "end" }),
    Plot.tip(points, Plot.pointer({ x, y: "aeci", title: (d) => tipText(d) })),
  ]);
}

const lineMarks = (t, before, after, extension, x, big) => [
  Plot.line(extension, { x, y: "y", stroke: t.muted, strokeDasharray: "5,4", strokeWidth: 1.5 }),
  Plot.line(before, { x, y: "y", stroke: BEFORE, strokeWidth: big ? 2.2 : 1.8 }),
  Plot.line(after, { x, y: "y", stroke: AFTER, strokeWidth: big ? 2.2 : 1.8 }),
];

function slopeLabel(t, big, rows, x) {
  return Plot.text(rows, {
    x, y: "y", text: "text", fill: (d) => d.fill, stroke: t.panel || "white", strokeWidth: 4, fontWeight: 600,
    fontSize: big ? 12.5 : 10, textAnchor: "end",
  });
}

/**
 * AECI against starting stock + cumulative R&D. A numeric stock gets one slope each side of the break;
 * "est" gets the single unbroken line whose stock is fitted with it, and its bootstrap band.
 */
function stockScatter(data, choice, scale, width, big) {
  const t = getPlotTheme();
  const est = choice === "est";
  const stock = est ? data.tests[0].starting_stock_usd_b : choice;
  const s = data.stocks.find((d) => d.starting_stock_usd_b === stock) || data.stocks[0];
  const band = data.stockBand.map((d) => ({ ...d, x: stock + d.cum_rd_usd_b }));
  const x = (d) => stock + d.cum_rd_usd_b;
  const knot = stock + s.cum_rd_at_break_usd_b;
  const front = data.points.filter((d) => d.frontier);
  const [lo, hi] = [x(front[0]), x(front[front.length - 1])];
  const fit = (a, b, slope) =>
    range(Math.log2(a), Math.log2(b)).map((l) => ({ x: 2 ** l, y: s.aeci_at_break + slope * (l - Math.log2(knot)) }));
  const [b0, b1] = [s.points_per_doubling_before, s.points_per_doubling_after];
  const log = scale !== "dollars";
  const domain = log ? [lo * 0.9, 33] : [0, 31];
  return Plot.plot({
    ...frame(width, big),
    x: {
      type: log ? "log" : "linear", ...(log ? { base: 2 } : {}), domain, ticks: log ? [1, 2, 4, 8, 16, 32].filter((v) => v >= domain[0]) : [0, 10, 20, 30], tickFormat: (v) => "$" + v + "B", grid: true,
      label: `Cumulative R&D incl. ${money(stock)} ${est ? "estimated " : ""}starting stock${log && width > 640 ? " (each gridline doubles)" : ""}`, labelAnchor: "center", labelArrow: "none",
    },
    y: yAxis,
    marks: drop([
      Plot.ruleX([knot], { stroke: t.muted, strokeOpacity: 0.6, strokeDasharray: "2,3" }),
      big && Plot.text([knot], { x: (d) => d, y: 181, text: () => "October 2025", dx: 6, textAnchor: "start", fill: t.muted, fontSize: 10.5 }),
      ...(est
        ? [
            Plot.areaY(band, { x: "x", y1: "aeci_lo", y2: "aeci_hi", fill: t.muted, fillOpacity: 0.2 }),
            Plot.line(band, { x: "x", y: "aeci", stroke: t.ink, strokeWidth: 2 }),
            slopeLabel(t, big, [{ x: hi, y: 124, text: "One line, 95% band", fill: t.ink }], "x"),
          ]
        : lineMarks(t, fit(lo, knot, b0), fit(knot, hi, b1), fit(knot, hi, b0), "x", big)),
      log && !est && slopeLabel(t, big, [
        { x: hi, y: big ? 128 : 130, text: `Before: ${b0.toFixed(1)} points per doubling`, fill: BEFORE },
        { x: hi, y: 124, text: `After: ${b1.toFixed(1)} points per doubling`, fill: AFTER },
      ], "x"),
      ...dots(data.points, x, big, width > 640),
    ]),
  });
}

/** AECI gained per $1B against the AECI level: the unbroken model is a straight line here for any starting stock. */
function gainChart(data, width, big) {
  const t = getPlotTheme();
  const color = (d) => ({ before: BEFORE, after: AFTER })[d.period] || t.muted;
  const [single, avg] = ["single gap", "three-gap average"].map((k) => data.gains.filter((d) => d.kind === k));
  const [x, y] = ["aeci_mid", "gain_per_usd_b"];
  const wide = big && width > 640;
  return Plot.plot({
    ...frame(width, big),
    x: { domain: [123, 181], ticks: wide ? 7 : 4, grid: true, label: "AECI score (midpoint between models)", labelAnchor: "center", labelArrow: "none" },
    y: { type: "log", domain: [0.35, 12], ticks: [0.5, 1, 2, 5, 10], tickFormat: (v) => String(v), grid: true, label: "AECI points per $1B of R&D", labelAnchor: "center" },
    marks: drop([
      Plot.areaY(data.gainBand, { x: "aeci", y1: "gain_lo", y2: "gain_hi", fill: t.muted, fillOpacity: 0.2 }),
      Plot.line(data.gainBand, { x: "aeci", y: "gain_per_usd_b", stroke: t.ink, strokeWidth: 2 }),
      Plot.dot(single, { x, y, r: big ? 3 : 2, stroke: color, strokeOpacity: 0.6 }),
      Plot.dot(avg, { x, y, r: big ? 7 : 5, fill: color, stroke: t.panel || "white" }),
      ...[false, true].map((left) =>
        wide && Plot.text(avg.filter((d) => (d.to_model === "Model 2") === left), {
          x, y, text: (d) => `${d.from_model} → ${d.to_model}`, dx: left ? -6 : 12, dy: left ? 24 : -12, textAnchor: left ? "end" : "start",
          fill: t.ink, stroke: t.panel || "white", strokeWidth: 3, fontSize: 10.5,
        })),
      Plot.tip(data.gains, Plot.pointer({ x, y, title: (d) => `${d.from_model} → ${d.to_model}\n+${d.aeci_gain.toFixed(1)} points for $${d.rd_usd_b.toFixed(2)}B\n${d.gain_per_usd_b.toFixed(2)} points per $1B` })),
    ]),
  });
}

function timeChart(data, width, big) {
  const t = getPlotTheme();
  const rate = data.accounting.find((d) => d.measure === "AECI points per year");
  const at = data.accounting.find((d) => d.measure.startsWith("AECI at")).before;
  const front = data.points.filter((d) => d.frontier);
  const [lo, hi] = [front[0].date, front[front.length - 1].date];
  const seg = (a, b, slope) => [a, b].map((d) => ({ x: d, y: at + (slope * (d - BREAK)) / YEAR }));
  return Plot.plot({
    ...frame(width, big),
    x: { type: "utc", domain: [new Date("2024-01-01"), new Date("2026-12-01")], ticks: big ? 8 : 4, label: big && width > 640 ? "Date available to most Anthropic employees" : "Internal availability date", labelAnchor: "center", labelArrow: "none" },
    y: yAxis,
    marks: [
      Plot.ruleX([BREAK], { stroke: t.muted, strokeOpacity: 0.6, strokeDasharray: "2,3" }),
      ...lineMarks(t, seg(lo, BREAK, rate.before), seg(BREAK, hi, rate.after), seg(BREAK, hi, rate.before), "x", big),
      slopeLabel(t, big, [
        { x: hi, y: big ? 128 : 130, text: `Before: ${rate.before.toFixed(1)} points per year`, fill: BEFORE },
        { x: hi, y: 124, text: `After: ${rate.after.toFixed(1)} points per year`, fill: AFTER },
      ], "x"),
      ...dots(data.points, "date", big, width > 640),
    ],
  });
}

function spendChart(data, width, big) {
  const t = getPlotTheme();
  const mid = (d) => new Date((+d.start + +d.end) / 2);
  return Plot.plot({
    ...frame(width, big),
    x: { type: "utc", ticks: big ? 8 : 4, label: "Filing period", labelAnchor: "center", labelArrow: "none" },
    y: { label: "R&D, $B per year", labelAnchor: "center", grid: true, domain: [0, 42], tickFormat: (v) => "$" + v },
    marks: [
      Plot.rectY(data.periods, { x1: "start", x2: "end", y: "rate", fill: (d) => (d.end <= BREAK ? BEFORE : AFTER), fillOpacity: 0.75, inset: 0.5 }),
      Plot.text(data.periods, { x: mid, y: "rate", text: (d) => (big ? "$" + d.rate.toFixed(1) + "B" : d.rate.toFixed(0)), dy: -8, fill: t.ink, fontSize: big ? 12 : 10 }),
      Plot.tip(data.periods, Plot.pointerX({ x: mid, y: "rate", title: (d) => `${d.period}\n$${d.rd_usd_b.toFixed(2)}B reported\n$${d.rate.toFixed(1)}B at a yearly rate` })),
      Plot.ruleY([0], { stroke: t.muted }),
    ],
  });
}

const SHORT = {
  "R&D spending ($B per year)": "R&D spending per year",
  "Average technical workforce": "Technical workforce",
  "AECI points per year": "AECI points per year",
  "AECI points per 1,000 technical employee-years": "Points per employee-year",
  "AECI points per $1B of R&D": "Points per $1B of R&D",
};

function accountingChart(data, width, big) {
  const t = getPlotTheme();
  const rows = Object.keys(SHORT).map((m) => {
    const d = data.accounting.find((a) => a.measure === m);
    const ratio = d.status === "published" ? d.published_ratio : d.ratio;
    return { ...d, name: SHORT[m], ratio, input: /spending|workforce/.test(m) };
  });
  return Plot.plot({
    ...frame(width, big),
    height: big ? 340 : 250,
    marginLeft: big ? 190 : 142,
    marginRight: 48,
    x: { type: "log", base: 2, domain: [0.25, 8], ticks: [0.25, 0.5, 1, 2, 4, 8], tickFormat: (v) => v + "×", grid: true, label: "After October 2025 ÷ before", labelAnchor: "center", labelArrow: "none" },
    y: { label: null, domain: rows.map((d) => d.name), padding: 0.35 },
    marks: [
      Plot.barX(rows, { x1: 1, x2: "ratio", y: "name", fill: (d) => (d.input ? "#64748b" : d.ratio < 1 ? "#b91c1c" : AFTER), fillOpacity: 0.8 }),
      Plot.text(rows, { x: (d) => Math.max(d.ratio, 1), y: "name", text: (d) => d.ratio.toFixed(2) + "×", dx: 6, textAnchor: "start", fill: t.ink, fontWeight: 600, fontSize: big ? 12.5 : 11 }),
      Plot.ruleX([1], { stroke: t.ink }),
      Plot.tip(rows, Plot.pointerY({ x: "ratio", y: "name", title: (d) => `${d.measure}\nbefore ${+d.before.toFixed(2)}, after ${+d.after.toFixed(2)}\npublished ratio ${d.published_ratio}×` })),
    ],
  });
}

const phiAxis = (dom) => ({ label: "Implied φ", labelAnchor: "center", grid: true, domain: dom });

function phiStockChart(data, width, big) {
  const t = getPlotTheme();
  const rows = data.stocks.flatMap((d) => ["before", "after"].map((p) => ({ x: d.starting_stock_usd_b, p, phi: d["phi_" + p], pub: d["published_phi_" + p] })));
  return Plot.plot({
    ...frame(width, big),
    x: { domain: [0.4, 2.3], ticks: [0.6, 1, 1.4, 2.1], tickFormat: (v) => "$" + v.toFixed(1) + "B", label: "Assumed R&D stock at January 2024", labelAnchor: "center", labelArrow: "none" },
    y: phiAxis([0.35, 1.05]),
    marks: [
      Plot.ruleY([1], { stroke: t.ink, strokeDasharray: "4,3" }),
      Plot.text([1], { x: 0.42, y: 1, text: () => "φ = 1", dy: 11, textAnchor: "start", fill: t.muted, fontSize: 10.5 }),
      Plot.link(data.stocks, { x: "starting_stock_usd_b", y1: "phi_before", y2: "phi_after", stroke: t.muted, strokeWidth: 1.5 }),
      Plot.dot(rows, { x: "x", y: "phi", r: big ? 6 : 4.5, fill: (d) => (d.p === "before" ? BEFORE : AFTER), stroke: t.panel || "white" }),
      Plot.text(rows, { x: "x", y: "phi", text: (d) => d.phi.toFixed(2), dx: 9, dy: (0), textAnchor: "start", fill: (d) => (d.p === "before" ? BEFORE : AFTER), fontSize: big ? 12 : 10, filter: (d) => d.x < 2 || d.p === "after" }),
      Plot.tip(rows, Plot.pointer({ x: "x", y: "phi", title: (d) => `$${d.x}B starting stock, ${d.p} October 2025\nφ ${d.phi.toFixed(2)} (published ${d.pub.toFixed(2)})` })),
    ],
  });
}

function lambdaChart(data, width, big) {
  const t = getPlotTheme();
  const line = data.lambdas.filter((d) => d.status === "recomputed");
  const colors = { "R&D": BEFORE, "R&D, 6-month lag": "#0f766e", "Compute and labor": "#7c3aed", "Technical staff": AFTER };
  const nudge = { "R&D, 6-month lag": 0.012, "Technical staff": -0.024, "Compute and labor": -0.012 };
  const pub = data.lambdas.filter((d) => d.status === "published").map((d) => ({ ...d, x: d.lambda + (nudge[d.input] || 0) }));
  const chart = Plot.plot({
    ...frame(width, big),
    x: { domain: [0.3, 1.05], ticks: [0.4, 0.6, 0.8, 1], label: big && width > 640 ? "Assumed λ (1 = no congestion in research inputs)" : "Assumed λ", labelAnchor: "center", labelArrow: "none" },
    y: phiAxis([0.55, 1.05]),
    color: { domain: Object.keys(colors), range: Object.values(colors), legend: big },
    marks: [
      Plot.ruleY([1], { stroke: t.ink, strokeDasharray: "4,3" }),
      Plot.text([1], { x: 1.04, y: 1, text: () => "φ = 1", dy: 11, textAnchor: "end", fill: t.muted, fontSize: 10.5 }),
      Plot.line(line, { x: "lambda", y: "phi", stroke: "input", strokeWidth: 2 }),
      Plot.ruleX(pub, { x: "x", y1: "phi_lo", y2: "phi_hi", stroke: "input", strokeWidth: 1.5 }),
      Plot.dot(pub, { x: "x", y: "phi", fill: "input", r: big ? 5 : 3.5, stroke: t.panel || "white" }),
      Plot.tip(pub, Plot.pointer({ x: "x", y: "phi", title: (d) => `${d.input}, λ = ${d.lambda}\nφ ${d.phi} (95% ${d.phi_lo}–${d.phi_hi})` })),
    ],
  });
  return chart;
}

const FIGS = {
  gain: {
    title: "Gain per dollar against the level of capability",
    sub: "Large dots = averages over three model-to-model gaps; small rings = single gaps · blue before October 2025, orange after, grey spans it",
    caption:
      "In the Garicano & Imas model the current AECI score already reflects all past R&D, so this chart needs no starting stock. With unchanged returns the points follow one straight line. A one-time productivity jump would shift the line up after October 2025; a change in returns would change its slope. The line and 95% band come from the unbroken fit to all 16 scores, not from these noisy gaps. Model 4 came three days after Model 3, so that single gap says little.",
    file: "gain_per_dollar.csv", foot: "log scale · 16 frontier models", files: SERIES_SOURCES, render: gainChart, wide: true,
  },
  time: {
    title: "Capability growth sped up",
    sub: "AECI by date · hollow = public models below the frontier",
    caption: "METR's AECI scores for Anthropic models with one change of slope on October 7, 2025. The dashed line continues the earlier trend. Scores and dates are read off METR's chart.",
    file: "capability_points.csv", foot: "1.9× faster after the break", files: ["metr_aeci_main.png"], render: timeChart,
  },
  spend: {
    title: "R&D spending grew faster still",
    sub: "Anthropic R&D by filing period, at a yearly rate",
    caption: "Reported R&D expense for each filing period, scaled to a yearly rate. Spending includes compute and staff.",
    file: "rd_periods.csv", foot: "6 filing periods", files: ["garicano_imas_appendix.pdf"], render: spendChart,
  },
  accounting: {
    title: "Each dollar bought less progress",
    sub: "Ratio of the period after October 2025 to the period before",
    caption: "Capability growth rose 1.9×, while R&D spending rose about 6× and technical staff about 3×, so gains per dollar and per employee fell. The workforce averages are the authors' estimates.",
    file: "accounting.csv", foot: "log scale", files: [...SERIES_SOURCES, "garicano_imas_table_accounting.png"], render: accountingChart,
  },
  dollars: {
    title: "Capability flattens against dollars",
    sub: "AECI vs cumulative R&D on a plain dollar scale",
    caption: "The main chart's $0.6B case on a plain dollar scale. The gain from each extra dollar falls as spending accumulates.",
    file: "capability_points.csv", foot: "$0.6B starting stock", files: SERIES_SOURCES, render: (d, w, b) => stockScatter(d, 0.6, "dollars", w, b),
  },
  stock: {
    title: "φ is below 1 for every starting stock",
    sub: "Blue = before October 2025, orange = after",
    caption: "φ is the effect of existing ideas on new ones, computed as 1 − 5 ÷ (points per doubling). With a small starting stock, returns appear to rise after October 2025; with $2.1B they barely change.",
    file: "starting_stock.csv", foot: "λ = 1", files: [...SERIES_SOURCES, "garicano_imas_table_starting_stock.png"], render: phiStockChart,
  },
  lambda: {
    title: "φ depends on the assumed λ",
    sub: "Line = refitted here for R&D · dots = published, 95% interval",
    caption: "λ is how much research output rises when inputs rise at a point in time. The data identify a combination of λ and φ, not each alone. In the published estimates φ stays below 1 at λ of 0.5 or more.",
    file: "phi_lambda.csv", foot: "Table F1 and refit", files: SERIES_SOURCES, render: lambdaChart,
  },
};

function stockTable(data) {
  const cols = ["Starting stock", "Points per doubling", "φ before → after", "Speedup explained by spending", "One-time jump instead"];
  const pair = (a, b) => [a, el("div", { style: { color: "var(--muted)", fontSize: "11.5px" } }, "published " + b)];
  return el("div", { class: "data-table-wrap" }, el("table", { class: "data-table" },
    el("thead", {}, el("tr", {}, cols.map((c) => el("th", { style: { textTransform: "none" } }, c)))),
    el("tbody", {}, data.stocks.map((d) => el("tr", {},
      el("td", {}, el("strong", {}, money(d.starting_stock_usd_b)), el("div", { style: { color: "var(--muted)", fontSize: "11.5px" } }, d.basis)),
      el("td", {}, `${d.points_per_doubling_before.toFixed(1)} → ${d.points_per_doubling_after.toFixed(1)}`),
      el("td", {}, pair(`${d.phi_before.toFixed(2)} → ${d.phi_after.toFixed(2)}`, `${d.published_phi_before.toFixed(2)} → ${d.published_phi_after.toFixed(2)}`)),
      el("td", {}, pair(`${d.spending_share_pct.toFixed(0)}%`, `${d.published_spending_share_pct}%`)),
      el("td", {}, pair(`${d.jump.toFixed(1)}×`, `${d.published_jump.toFixed(1)}×`))
    )))
  ));
}

export async function renderIdeasTab(container, params = {}) {
  const data = await load();
  const { meta } = data;
  const fig = FIGS[params.fig];
  if (fig) {
    const view = renderZoomFrame({
      title: fig.title, subtitle: fig.caption, datasetId: ID, primaryFile: fig.file, meta,
      provenance: { files: fig.files },
      renderPlot: (w) => fig.render(data, w, true),
      backAction: { label: "G&I", onClick: () => navigate("r-and-d", "ideas") },
    });
    container.append(view.element);
    return;
  }

  const options = data.stocks.map((d) => d.starting_stock_usd_b);
  let stock = params.stock === "est" ? "est" : options.includes(Number(params.stock)) ? Number(params.stock) : 0.6;
  const [all, early, slope, jump] = data.tests;
  let scale = params.x === "dollars" ? "dollars" : "doubling";
  let main;
  const update = () => {
    replaceParams({ stock: stock === 0.6 ? "" : String(stock), x: scale === "doubling" ? "" : scale });
    main.redraw();
  };
  main = renderZoomFrame({
    title: "Anthropic capability vs cumulative R&D",
    subtitle:
      "Each dot is a frontier model checkpoint; hollow dots are public models below the frontier and are not fitted. The dashed line continues the slope from before October 2025. R&D before 2024 is not fully disclosed, so the starting stock is an assumption: a small stock shows returns rising after the break, a $2.1B stock shows almost one straight line. “Estimated” fits the stock together with one unbroken line.",
    datasetId: ID, primaryFile: "capability_points.csv", meta,
    provenance: { files: SERIES_SOURCES },
    controls: [
      selectControl("Starting stock", [
        ...data.stocks.map((d) => ({ value: String(d.starting_stock_usd_b), label: `${money(d.starting_stock_usd_b)} · ${d.basis}` })),
        { value: "est", label: `Estimated · ${money(all.starting_stock_usd_b)} (95% ${money(all.stock_lo)}–${money(all.stock_hi)})` },
      ], String(stock), (v) => { stock = v === "est" ? v : Number(v); update(); }),
      segmentedControl("R&D scale", [{ value: "doubling", label: "Doublings" }, { value: "dollars", label: "Dollars" }], scale, (v) => { scale = v; update(); }),
    ],
    renderPlot: (w) => stockScatter(data, stock, scale, w, true),
    showLineage: false,
  });

  const card = ([key, f]) =>
    renderFacetCard({
      title: f.title, subtitle: f.sub, footerLeft: f.foot,
      onClick: () => navigate("r-and-d", "ideas", { fig: key }),
      renderPlot: (w) => f.render(data, w, Boolean(f.wide)),
    });
  const figs = Object.entries(FIGS);
  container.append(
    main.element,
    renderFacetGroup({
      title: "The same test without a starting stock",
      subtitle: "One straight line means no change in the return to R&D",
      gridClass: "ideas-stack",
      items: figs.filter(([, f]) => f.wide).map(card),
      footer: el("p", { class: "figure-caption" },
        `With the starting stock estimated rather than assumed, neither kind of break is statistically clear: a change in slope has p = ${slope.p_break.toFixed(2)}, and a one-time jump is ${jump.jump.toFixed(1)}× (95% ${jump.jump_lo.toFixed(1)}–${jump.jump_hi.toFixed(1)}×, p = ${jump.p_break.toFixed(2)}). The test is weak: the ${early.n} models before October 2025 put ${early.stock_lo == null && early.stock_hi == null ? "no useful bounds" : "only loose bounds"} on the stock by themselves. It assumes independent errors and takes the break date as given.`),
    }),
    renderFacetGroup({
      title: "The argument in six charts",
      subtitle: "Garicano & Imas (2026), refitted from METR's capability chart and Anthropic's filings",
      gridClass: "facet-grid-3 ideas-grid",
      items: figs.filter(([, f]) => !f.wide).map(card),
    }),
    renderFacetGroup({
      title: "How much does the starting stock matter?",
      subtitle: "Refitted here, with the published figure below",
      gridClass: "ideas-stack",
      items: [stockTable(data)],
      footer: el("p", { class: "figure-caption" },
        "Spending share is how much of the October 2025 speedup one unbroken line reproduces. The jump is the one-time rise in R&D productivity that would explain the rest with returns held constant. In both readings φ is below 1, so progress would slow if inputs stopped growing. Source: ",
        el("a", { href: ARTICLE, target: "_blank", rel: "noopener" }, "Garicano & Imas, “Are we approaching an intelligence explosion?”"), "."),
    })
  );
}
