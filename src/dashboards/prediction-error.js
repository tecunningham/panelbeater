import { skillInputs } from "../series-sources.js";
import * as Plot from "@observablehq/plot";
import {
  el, renderFacetCard, renderFacetGroup, renderInclusionBox, renderLineageDrawer, renderZoomFrame, segmentedControl,
} from "../components.js";
import { datasetFileUrl, getMeta, loadCsv } from "../data.js";
import { navigate, replaceParams } from "../router.js";
import { getPlotTheme, plotStyle, SERIES_COLORS } from "../theme.js";

// Supervised-learning errors on fixed held-out test sets (datasets/prediction-error-panel).
// Same layout and 2026 highlight as the Forecast Error tab. Series are grouped by `kind`; a new kind
// (classification error, word error rate, ...) is a loader in the dataset's build.py and needs no
// change here.
const ID = "prediction-error-panel";
const VIEWS = [
  { value: "overview", label: "Overview" },
  { value: "all", label: "All series" },
  { value: "data", label: "Data" },
];
const RULE = [
  { title: "Supervised prediction", text: "a model trained on examples and scored on held-out examples of the same task, with a prediction loss. Forecasts of outcomes not yet known belong on the Forecast Error tab; agentic and composite benchmarks belong under Benchmarks." },
  { title: "Held out", text: "the test data were not available to train the models scored on it." },
  { title: "Fixed test set and unit", text: "every model in a series is scored on the same data in the same unit, so each test set is its own series." },
  { title: "Measured", text: "the error is computed directly, not estimated from a proxy." },
  { title: "At least 4 record-setting models over 2 years before 2026", text: "to estimate a pre-2026 trend." },
  { title: "A model dated in 2026", text: "so there is something to compare with the trend." },
];
const COLOR_2026 = SERIES_COLORS.ai;
const CUT_2026 = new Date(Date.UTC(2026, 0, 1));
const FALLBACK_AS_OF = new Date(Date.UTC(2026, 11, 17));
const parseAsOf = (asOf) => {
  const d = asOf ? new Date(`${asOf}T00:00:00Z`) : null;
  return d && !Number.isNaN(d.getTime()) ? d : FALLBACK_AS_OF;
};
const fmtDayMonth = (d) =>
  d.toLocaleDateString("en-GB", { day: "numeric", month: "long", timeZone: "UTC" });

const num = v => (v === "" || v === undefined ? null : +v);
let bundle;
function load() {
  bundle ??= Promise.all([
    getMeta(ID),
    loadCsv(ID, "series.csv", r => ({
      ...r,
      included: r.included === "True",
      base: +r.base, pre_years: +r.pre_years,
      slope: num(r.slope_pct_yr), slope26: num(r.slope_2026_pct_yr),
      dev: num(r.dev_pct), lo: num(r.dev_lo_pct), hi: num(r.dev_hi_pct),
      chg: num(r.chg_2026_pct), accel: num(r.accel), accelAll: num(r.accel_all),
    })),
    loadCsv(ID, "points.csv", r => ({
      slug: r.slug, date: new Date(r.date + "T00:00:00Z"), model: r.model, lab: r.lab, y: +r.y, rel: +r.rel,
      frontier: num(r.frontier_rel), record: r.record === "True", released: r.released === "True",
    })),
    loadCsv(ID, "trend.csv", r => ({
      slug: r.slug, date: tToDate(+r.t), trend: +r.trend_rel, low: num(r.low_rel), high: num(r.high_rel),
    })),
  ]).then(([meta, series, points, trend]) => {
    const group = rows => { const m = new Map(); for (const p of rows) { if (!m.has(p.slug)) m.set(p.slug, []); m.get(p.slug).push(p); } return m; };
    const kinds = [...new Map(series.map(s => [s.kind, s.kind_label]))].map(([kind, label]) => ({ kind, label }));
    return { meta, series, kinds, bySlug: group(points), trendBySlug: group(trend), asOf: parseAsOf(meta?.as_of) };
  });
  return bundle;
}

function tToDate(t) {
  const y = Math.floor(t + 1e-9);
  return new Date(Date.UTC(y, 0, 1) + (t - y) * (Date.UTC(y + 1, 0, 1) - Date.UTC(y, 0, 1)));
}
const fmtPct = v => (v > 0 ? "+" : "") + Math.round(v) + "%";
const fmt = v => Number(v.toPrecision(3)).toLocaleString("en-US");
const fmtX = v => (v >= 10 ? Math.round(v) : v.toFixed(1)) + "×";
const fmtDate = d => d.toISOString().slice(0, 7);

// One chart for cards and detail pages. Faint dots are every scored model, solid dots the models
// that set a new low, the step line the frontier. `native` plots source units instead of the
// ratio to the pre-2026 level.
function seriesPlot(s, pts, trend, { width, height, compact, native = false, now = FALLBACK_AS_OF }) {
  const theme = getPlotTheme();
  const k = native ? s.base : 1;
  const data = pts.map(p => ({ ...p, v: p.rel * k }));
  const records = data.filter(p => p.record);
  const others = data.filter(p => !p.record);
  const maxData = data.length ? data[data.length - 1].date : now;
  const xEnd = maxData > now ? maxData : now;
  const tr = trend.map(p => ({ date: p.date, trend: p.trend * k, low: p.low === null ? null : p.low * k, high: p.high === null ? null : p.high * k }));
  const band = tr.filter(p => p.low !== null && p.date <= xEnd);
  const first = data[0]?.date || CUT_2026;
  const isPost = p => p.date >= CUT_2026;
  // Frontier as a step function carried to snapshot date, split at 2026 so the 2026 stretch is crimson.
  const last = records[records.length - 1];
  const step = last ? [...records, { ...last, date: xEnd }] : [];
  const lastPre = [...records].reverse().find(p => !isPost(p));
  const pre = step.filter(p => !isPost(p)).concat(lastPre && step.some(isPost) ? [{ ...lastPre, date: CUT_2026 }] : []);
  const post = (lastPre ? [{ ...lastPre, date: CUT_2026 }] : []).concat(step.filter(isPost));
  // Label record-setters with horizontal and vertical clearance so dense stretches stay legible.
  const labelledAbove = [];
  const labelledBelow = [];
  const spanMs = Math.max(1, xEnd - first);
  const minGapMs = Math.max(60 * 864e5, spanMs * 0.11);
  const ys = records.map(p => (s.transform === "log" ? Math.log(Math.max(p.v, 1e-9)) : p.v));
  const ySpan = ys.length > 1 ? Math.max(...ys) - Math.min(...ys) : 1;
  let prevLab = null;
  for (const p of records) {
    if (!prevLab) {
      labelledAbove.push(p);
      prevLab = { p, side: "above" };
      continue;
    }
    const dxOk = p.date - prevLab.p.date > minGapMs;
    const py = s.transform === "log" ? Math.log(Math.max(p.v, 1e-9)) : p.v;
    const prevY = s.transform === "log" ? Math.log(Math.max(prevLab.p.v, 1e-9)) : prevLab.p.v;
    const dyClose = ySpan > 0 && Math.abs(py - prevY) / ySpan < 0.12;
    if (dxOk) {
      if (dyClose && prevLab.side === "above") {
        labelledBelow.push(p);
        prevLab = { p, side: "below" };
      } else {
        labelledAbove.push(p);
        prevLab = { p, side: "above" };
      }
    }
  }
  const yLabel = native ? s.metric : s.metric + ", relative to its pre-2026 level";
  const tipText = p => [p.model + " · " + p.lab, fmtDate(p.date) + (p.released ? "" : " · unreleased"),
    s.metric + ": " + fmt(p.y), "Relative to pre-2026 level: " + fmt(p.rel),
    p.record ? "Set a new low" : ""].filter(Boolean).join("\n");
  return Plot.plot({
    width, height, style: plotStyle(compact),
    marginLeft: compact ? 40 : 70, marginBottom: compact ? 24 : 52, marginRight: compact ? 10 : 120, marginTop: compact ? 8 : 20,
    x: { type: "utc", domain: [first, xEnd], label: compact ? null : "Reported model date", labelAnchor: "center", labelArrow: "none", ticks: compact ? 4 : 8 },
    y: { type: s.transform === "log" ? "log" : "linear", grid: true, zero: false, label: compact ? null : yLabel, labelAnchor: "center", labelArrow: "none",
         ticks: compact ? 4 : 8, tickFormat: v => fmt(v) },
    marks: [
      Plot.rectX([0], { x1: first > CUT_2026 ? first : CUT_2026, x2: xEnd, fill: COLOR_2026, fillOpacity: 0.16 }),
      first < CUT_2026 && Plot.ruleX([CUT_2026], { stroke: COLOR_2026, strokeOpacity: 0.65, strokeDasharray: "3,3", strokeWidth: 1.25 }),
      !native && Plot.ruleY([1], { stroke: theme.muted, strokeDasharray: "3,4" }),
      band.length > 0 && Plot.areaY(band, { x: "date", y1: "low", y2: "high", fill: theme.ink, fillOpacity: 0.12 }),
      tr.length > 0 && Plot.lineY(tr.filter(p => p.date <= xEnd), { x: "date", y: "trend", stroke: theme.ink, strokeDasharray: "4,3", strokeWidth: 1 }),
      Plot.dot(others.filter(p => p.released), { x: "date", y: "v", r: compact ? 1.4 : 2.2, fill: p => (isPost(p) ? COLOR_2026 : SERIES_COLORS.primary), fillOpacity: 0.35 }),
      Plot.lineY(pre, { x: "date", y: "v", curve: "step-after", stroke: SERIES_COLORS.primary, strokeWidth: 1.6 }),
      Plot.lineY(post, { x: "date", y: "v", curve: "step-after", stroke: COLOR_2026, strokeWidth: 1.6 }),
      Plot.dot(records.filter(p => p.released), { x: "date", y: "v", r: compact ? 2.4 : 3.4, fill: p => (isPost(p) ? COLOR_2026 : SERIES_COLORS.primary) }),
      Plot.dot(data.filter(p => !p.released), {
        x: "date", y: "v", r: compact ? 2.6 : 3.8, fill: theme.bg, strokeWidth: 1.6,
        stroke: p => isPost(p) ? COLOR_2026 : SERIES_COLORS.primary,
      }),
      !compact && labelledAbove.length > 0 && Plot.text(labelledAbove, {
        x: "date", y: "v", text: p => p.model.split(" · ")[0], dy: -9, dx: 3, fontSize: 10, fill: theme.muted,
        stroke: theme.bg, strokeWidth: 3, paintOrder: "stroke", textAnchor: "start",
      }),
      !compact && labelledBelow.length > 0 && Plot.text(labelledBelow, {
        x: "date", y: "v", text: p => p.model.split(" · ")[0], dy: 12, dx: 3, fontSize: 10, fill: theme.muted,
        stroke: theme.bg, strokeWidth: 3, paintOrder: "stroke", textAnchor: "start",
      }),
      data.length > 0 && Plot.tip(data, Plot.pointer({ x: "date", y: "v", title: tipText })),
    ].filter(Boolean),
  });
}

// A levels fit reports points of the pre-2026 level per year; a log fit a percentage change per year.
const rateUnit = s => (s.transform === "log" ? "% per year" : "% of the pre-2026 level per year");
const accelText = s => (s.accel === null ? "no 2026 trend test" : "2026 pace " + fmtX(s.accel) + " the pre-2026 pace");

function card(s, B, open) {
  // Lead with the plain-language description (acronyms spelled out), then any failed criteria in pink.
  const subtitle = [s.about + ".", !s.included ? el("span", { class: "fe-fail" }, " Fails: " + s.fails + ".") : ""];
  return renderFacetCard({
    title: s.short,
    subtitle,
    badge: s.included ? "" : "excluded",
    badgeTone: "placeholder",
    footerLeft: s.first + "–" + s.last + (s.accel === null ? "" : " · 2026 pace " + fmtX(s.accel)),
    onClick: () => open(s.slug),
    renderPlot: width => seriesPlot(s, B.bySlug.get(s.slug) || [], B.trendBySlug.get(s.slug) || [], { width, height: 140, compact: true, now: B.asOf }),
  });
}

function kindGroups(list, B, open) {
  return B.kinds.map(({ kind, label }) => {
    const items = list.filter(s => s.kind === kind);
    if (!items.length) return null;
    return renderFacetGroup({ title: label, subtitle: items.length + " series", items: items.map(s => card(s, B, open)) });
  }).filter(Boolean);
}

// Dot chart, one small plot per kind sharing the x axis.
function dotChart(list, kinds, { value, lo, hi, alt, label, log, domain, ref, tickFormat }) {
  const wrap = el("div", { class: "fe-dot-chart" });
  const body = el("div");
  wrap.append(el("p", { class: "figure-caption" }, label), body);

  let lastW = 0;
  const render = () => {
    const theme = getPlotTheme();
    const width = Math.max(320, Math.min(1100, Math.floor((wrap.clientWidth || document.querySelector("main")?.clientWidth || 1100) - 8)));
    if (width === lastW && body.childElementCount > 0) return;
    lastW = width;
    const marginLeft = Math.min(260, Math.max(130, Math.floor(width * 0.34)));
    const parts = kinds.map(({ kind, label: kindLabel }) => {
      const rows = list.filter(s => s.kind === kind && value(s) !== null);
      if (!rows.length) return null;
      const plot = Plot.plot({
        width, height: 26 + 20 * rows.length, style: plotStyle(), marginLeft, marginRight: 24, marginTop: 4, marginBottom: 22,
        x: { type: log ? "log" : "linear", domain: typeof domain === "function" ? domain(rows) : domain, clamp: true, grid: true, label: null, tickFormat, ticks: log ? [0.25, 0.5, 1, 2, 4, 8, 16, 32] : undefined },
        y: { domain: rows.map(s => s.short), label: null },
        marks: [
          Plot.ruleX([ref], { stroke: theme.muted }),
          lo && Plot.ruleY(rows, { y: "short", x1: s => lo(s), x2: s => hi(s), stroke: theme.accent, strokeOpacity: 0.45, strokeWidth: 2 }),
          Plot.dot(rows, { y: "short", x: value, r: 3.5, fill: s => (s.included ? theme.accent : theme.bg), stroke: theme.accent }),
          alt && Plot.dot(rows.filter(s => alt(s) !== null), { y: "short", x: alt, r: 4, symbol: "diamond", fill: "none", stroke: COLOR_2026, strokeWidth: 1.5 }),
          Plot.tip(rows, Plot.pointerY({ y: "short", x: value, title: s => [s.title,
            s.slope !== null && "Pre-2026 trend: " + s.slope.toFixed(1) + rateUnit(s),
            s.slope26 !== null && "During 2026: " + s.slope26.toFixed(1) + rateUnit(s),
            accelText(s), s.accelAll !== null && "Fitted to every released model: " + fmtX(s.accelAll),
            s.dev !== null && "2026 records vs trend: " + fmtPct(s.dev) + " [" + fmtPct(s.lo) + ", " + fmtPct(s.hi) + "]",
            !s.included && "Fails rule: " + s.fails].filter(Boolean).join("\n") })),
        ].filter(Boolean),
      });
      return el("div", { class: "fe-dot-domain" }, el("div", { class: "facet-group-title" }, kindLabel), plot);
    }).filter(Boolean);
    body.replaceChildren(...parts);
  };
  requestAnimationFrame(render);
  let timer = null;
  const ro = new ResizeObserver(() => {
    clearTimeout(timer);
    timer = setTimeout(() => {
      if (document.body.contains(wrap)) render();
      else ro.disconnect();
    }, 120);
  });
  ro.observe(wrap);
  return wrap;
}

function predictionInputs(s) {
  if (s.kind === "clinical") {
    const slug = s.slug.replace(/^clin-/, "med-");
    return skillInputs(slug);
  }
  if (s.kind === "tabular") {
    return { files: ["tabarena_leaderboard_full.csv", "tabarena_method_dates.csv"], scripts: ["sources/extract_tabarena_dates.py"] };
  }
  const [file, table] = s.slug === "ppl-anthropic-code"
    ? ["anthropic_pacing.html", "anthropic_loss.csv"]
    : s.slug.startsWith("ppl-uncheatable")
      ? ["uncheatable_eval_2026_10.json", "open_weight_bpb.csv"]
      : ["perplexity.json", "data.csv"];
  return { dataset: "perplexity-metrics", files: [file], intermediate: [table] };
}

function detail(container, s, B, back) {
  const pts = B.bySlug.get(s.slug) || [], trend = B.trendBySlug.get(s.slug) || [];
  const host = url => { try { return new URL(url).hostname.replace(/^www\./, ""); } catch { return url; } };
  // The figure's "Source" credit names the original publisher; the GitHub button still opens the dataset.
  const credit = { ...B.meta, unit: s.metric, ...(s.upstream_url ? { source_name: host(s.upstream_url), source_url: s.upstream_url } : {}) };
  const link = (url, text) => el("a", { href: url, target: "_blank", rel: "noopener noreferrer" }, text + " ↗");
  const yesNo = (ok, text) => (ok ? "Yes" : el("span", { class: "fe-fail" }, text));
  const facts = [
    ["About", s.about + "."],
    ["Kind", s.kind_label], ["Test set", s.test_set], ["Metric", s.metric + " (lower is better)"], ["Models scored", s.scored],
    ["Held out", yesNo(s.held_out === "True", "No")], ["Measured", yesNo(s.measured === "True", "No: estimated from a proxy")],
    ["Coverage", `${s.first} – ${s.last} (${s.n_models} models; ${s.n_records_pre} set a new low before 2026 and ${s.n_records_post} in 2026)`],
    ["Inclusion rule", s.included ? "Meets all criteria" : el("span", { class: "fe-fail" }, "Fails: " + s.fails)],
    ["Pre-2026 trend", s.slope === null ? "too few record-setting models to fit" : s.slope.toFixed(1) + rateUnit(s)],
    ["During 2026", s.slope26 === null ? "—" : s.slope26.toFixed(1) + rateUnit(s) + " (frontier " + fmtPct(s.chg) + " since 1 January)"],
    ["2026 pace ÷ pre-2026 pace", s.accel === null ? "—" : fmtX(s.accel) + (s.accelAll === null ? "" : " on record-setting models; " + fmtX(s.accelAll) + " when both slopes are fitted to every released model")],
    ["2026 records vs trend", s.dev === null ? "—" : fmtPct(s.dev) + " [" + fmtPct(s.lo) + ", " + fmtPct(s.hi) + "] (average distance of the 2026 record-setting models from the extrapolated trend)"],
    s.note && ["Note", s.note],
    s.upstream_url && ["Original source", link(s.upstream_url, host(s.upstream_url))],
    ["Data and code", link(s.source_url, "GitHub: datasets/" + s.source_url.split("/datasets/")[1])],
  ].filter(Boolean);
  const frame = renderZoomFrame({
    title: s.title, meta: credit, datasetId: ID, primaryFile: "points.csv",
    provenance: { ...predictionInputs(s), outputs: ["points.csv", "series.csv", "trend.csv"] },
    subtitle: "Lower is better. The step line tracks the lowest reported error, including unreleased models (hollow dots). Faint dots are other released models. The dashed line extends the pre-2026 record trend with a grey 95% prediction interval. Red marks 2026.",
    renderPlot: width => seriesPlot(s, pts, trend, { width, height: 420, compact: false, native: true, now: B.asOf }),
  }).element;
  container.replaceChildren(
    el("div", { class: "cb-controls-bar" }, el("button", { class: "cb-domain-link", type: "button", onclick: back }, "← All prediction-error series")),
    el("dl", { class: "fe-facts" }, ...facts.flatMap(([k, v]) => [el("dt", {}, k), el("dd", {}, v)])),
    frame,
  );
}

export async function renderPredictionErrorTab(container, params = {}) {
  const B = await load();
  if (!container.isConnected) return;
  const { meta, series, kinds, asOf } = B;
  const bySeries = new Map(series.map(s => [s.slug, s]));
  const slug = bySeries.has(params.series) ? params.series : null;
  let view = VIEWS.some(v => v.value === params.view) ? params.view : "overview";
  const host = el("div");
  container.replaceChildren(host);

  const open = s => {
    navigate("curve-bending", "prediction-error", {
      ...(view === "overview" ? {} : { view }),
      series: s,
    });
    window.scrollTo?.(0, 0);
  };
  const back = () => {
    navigate("curve-bending", "prediction-error", view === "overview" ? {} : { view });
  };

  if (slug) {
    detail(host, bySeries.get(slug), B, back);
    return;
  }

  function draw() {
    replaceParams({ view: view === "overview" ? null : view, series: null });
    const controls = el("div", { class: "cb-controls-bar" },
      segmentedControl("View", VIEWS, view, v => { view = v; draw(); }));
    const included = series.filter(s => s.included);
    const excluded = series.filter(s => !s.included);
    const rule = renderInclusionBox({
      criteria: RULE, label: "Inclusion rule (applied to every series)",
      links: [{ label: "Forecast Error tab", hash: "#curve-bending/forecast-error" }, { label: "Benchmarks: perplexity", hash: "#benchmarks/perplexity" }],
    });
    const legend = el("p", { class: "figure-caption" },
      el("strong", {}, "Cards: "),
      "each card is one fixed test set. Dots are models at their reported date, scored on that test set and divided by the series’ pre-2026 average (1 = old level, lower is better). ",
      "The step line tracks new lows across all models. Hollow dots indicate unreleased models. The dashed line and grey band extend the pre-2026 trend. ",
      el("span", { style: { color: COLOR_2026, fontWeight: 600 } }, "Red marks 2026."), " Hover for values; click a card for details.");
    let body;
    if (view === "overview") {
      const more = el("details", { class: "fe-excluded" },
        el("summary", {}, `Series that do not meet the rule (${excluded.length})`));
      more.addEventListener("toggle", () => {
        if (more.open && more.children.length === 1) more.append(el("div", {}, ...kindGroups(excluded, B, open)));
      });
      body = [rule,
        el("h3", { class: "fe-h" }, `Did the frontier fall faster in 2026? ${included.length} series`),
        dotChart(included, kinds, {
          value: s => s.accel, alt: s => s.accelAll, log: true, domain: [0.25, 40], ref: 1, tickFormat: v => v + "×",
          label: `Blue dot: fall in the frontier during 2026 (1 January to ${fmtDayMonth(asOf)}), per year, divided by the pre-2026 trend fitted to record-setting models. 1× is the old pace; right of it is faster. Red diamond: the same ratio with both slopes fitted to every released model, shown where the series is one lab’s successive flagship models. A ratio of slopes does not depend on the unknown floor of the loss.`,
        }),
        dotChart(included, kinds, {
          value: s => s.dev, lo: s => s.lo, hi: s => s.hi, log: false, ref: 0,
          domain: rows => (rows.some(s => s.lo < -20 || s.hi > 20) ? [-100, 100] : [-20, 20]), tickFormat: v => fmtPct(v),
          label: "Average distance of the 2026 record-setting models from the extrapolated pre-2026 trend, in %, with 95% interval. Left of 0% means lower error than the trend predicted. A series can run faster than its old pace in 2026 and still sit on its trend if it stalled beforehand. Each kind has its own axis.",
        }),
        el("h3", { class: "fe-h" }, `Series meeting the rule (${included.length})`),
        legend, ...kindGroups(included, B, open), more];
    } else if (view === "all") {
      body = [el("p", { class: "figure-caption" }, `All ${series.length} series. Excluded series are marked with the criteria they fail.`),
        legend, ...kindGroups(series, B, open)];
    } else {
      const cols = [["short", "Series"], ["kind", "Kind"], ["metric", "Metric"], ["first", "First"], ["last", "Last"], ["n_models", "Models"],
        ["n_records_pre", "Records pre-2026"], ["n_records_post", "Records 2026"], ["included", "Meets rule"], ["fails", "Fails"],
        ["slope_pct_yr", "Pre-2026 %/yr"], ["slope_2026_pct_yr", "2026 %/yr"], ["accel", "Pace ratio"], ["accel_all", "Pace ratio, all models"],
        ["dev_pct", "2026 vs trend %"], ["dev_lo_pct", "Low"], ["dev_hi_pct", "High"]];
      const table = el("table", { class: "data-table" },
        el("thead", {}, el("tr", {}, ...cols.map(([, h]) => el("th", {}, h)))),
        el("tbody", {}, ...series.map(s => el("tr", { style: { cursor: "pointer" }, onclick: () => open(s.slug) },
          ...cols.map(([k]) => el("td", k === "fails" && s.fails ? { class: "fe-fail" } : {},
            k === "included" ? (s.included ? "yes" : "no") : String(s[k] ?? "")))))));
      body = [el("p", { class: "figure-caption" }, "Download: ",
          el("a", { href: datasetFileUrl(ID, "series.csv") }, "series.csv"), " · ",
          el("a", { href: datasetFileUrl(ID, "points.csv") }, "points.csv"), " · ",
          el("a", { href: datasetFileUrl(ID, "trend.csv") }, "trend.csv"), ". Click a row for its chart."),
        el("div", { class: "data-table-wrap" }, table), renderLineageDrawer(meta, ID)];
    }
    host.replaceChildren(controls, ...body);
  }
  draw();
}
