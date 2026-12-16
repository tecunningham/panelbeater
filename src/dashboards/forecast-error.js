import * as Plot from "@observablehq/plot";
import {
  el, renderFacetCard, renderFacetGroup, renderInclusionBox, renderLineageDrawer, renderZoomFrame, segmentedControl,
} from "../components.js";
import { datasetFileUrl, getMeta, loadCsv } from "../data.js";
import { replaceParams } from "../router.js";
import { getPlotTheme, plotStyle } from "../theme.js";

// One list of series (datasets/forecast-error-panel), one inclusion rule, one card design.
const ID = "forecast-error-panel";
const DOMAIN_ORDER = ["energy", "weather", "space", "health", "economy", "sport-elections", "demography"];
const VIEWS = [
  { value: "overview", label: "Overview" },
  { value: "all", label: "All series" },
  { value: "rates", label: "Rates" },
  { value: "data", label: "Data" },
];
const RULE = [
  { title: "Prospective", text: "forecasts issued before the outcome was known; no hindcasts or reruns of methods on old benchmarks." },
  { title: "Evolving forecaster", text: "an organization or market that can improve its methods; fixed formulas are kept only as controls." },
  { title: "Lead of 6 months or less", text: "so improvements show up quickly." },
  { title: "At least ~100 forecasts a year", text: "enough realizations to see changes above noise." },
  { title: "At least 5 years before 2023", text: "to estimate a pre-2023 trend." },
  { title: "Data in 2025 or later", text: "so the post-2023 period is observed." },
];
// Old links (#…/forecast-error?grid=ISNE) still resolve.
const LEGACY = { WIND: "wind-gb", WIND_C: "wind-gb-curtail", M: "flare-M", X: "flare-X" };

let bundle;
function load() {
  bundle ??= Promise.all([
    getMeta(ID),
    loadCsv(ID, "series.csv", r => ({
      ...r,
      included: r.included === "True",
      in_summary: r.in_summary === "True",
      n_per_year: +r.n_per_year,
      slope: r.slope_pct_yr === "" ? null : +r.slope_pct_yr,
      dev: r.dev_pct === "" ? null : +r.dev_pct,
      lo: r.dev_lo_pct === "" ? null : +r.dev_lo_pct,
      hi: r.dev_hi_pct === "" ? null : +r.dev_hi_pct,
    })),
    loadCsv(ID, "points.csv", r => ({
      slug: r.slug, t: +r.t, period: r.period, y: +r.y, rel: +r.rel,
      trend: r.trend_rel === "" ? NaN : +r.trend_rel,
      low: r.low_rel === "" ? NaN : +r.low_rel,
      high: r.high_rel === "" ? NaN : +r.high_rel,
      ratio: r.ratio === "" ? NaN : +r.ratio,
      n: r.n,
    })),
  ]).then(([meta, series, points]) => {
    const bySlug = new Map();
    for (const p of points) {
      if (!bySlug.has(p.slug)) bySlug.set(p.slug, []);
      bySlug.get(p.slug).push(p);
    }
    const order = s => DOMAIN_ORDER.indexOf(s.domain) * 1000 + (s.included ? 0 : 500);
    series.sort((a, b) => order(a) - order(b));
    return { meta, series, bySlug };
  });
  return bundle;
}

const toDate = (t, cadence) => {
  const x = cadence === "annual" ? t + 0.5 : t;
  const y = Math.floor(x);
  return new Date(Date.UTC(y, 0, 1) + (x - y) * 365.25 * 864e5);
};
const fmtPct = v => (v > 0 ? "+" : "") + Math.round(v) + "%";
const fmt = v => Number(v.toPrecision(3)).toLocaleString("en-US");

function trailingMedian(points, k = 12) {
  return points.map((p, i) => {
    const w = points.slice(Math.max(0, i - k + 1), i + 1).map(q => q.v).sort((a, b) => a - b);
    const m = w.length >> 1;
    return { date: p.date, v: w.length >= 9 ? (w.length % 2 ? w[m] : (w[m - 1] + w[m]) / 2) : NaN };
  });
}

function robustDomain(values, pad = 1.3) {
  const v = values.filter(x => Number.isFinite(x) && x > 0).sort((a, b) => a - b);
  if (!v.length) return [0.5, 2];
  const q = f => v[Math.floor(f * (v.length - 1))];
  return [Math.min(q(0.02) / pad, 0.8), Math.max(q(0.98) * pad, 1.25)];
}

// Shared card / detail chart: error relative to the pre-2023 level, log scale.
function seriesPlot(s, pts, { width, height, compact, field = "rel" }) {
  const theme = getPlotTheme();
  const monthly = s.cadence === "monthly";
  const data = pts.map(p => ({ ...p, date: toDate(p.t, s.cadence), v: p[field] })).filter(p => p.v > 0);
  const ref = pts.find(p => p.rel > 0);
  const k = field === "y" && ref ? ref.y / ref.rel : 1; // pre-2023 level, to put the trend in native units
  const post = data.filter(p => Number.isFinite(p.low)).map(p => ({ ...p, low: p.low * k, high: p.high * k }));
  const trend = data.filter(p => Number.isFinite(p.trend)).map(p => ({ ...p, trend: p.trend * k }));
  const domain = robustDomain(data.map(p => p.v).concat(field === "ratio" ? [1] : []));
  const cut = new Date(Date.UTC(2023, 0, 1));
  const end = data.at(-1)?.date || cut;
  const yLabel = field === "rel" ? "Error ÷ pre-2023 level (log)" : field === "ratio" ? "Error ÷ naive baseline (log)" : s.metric + " (log)";
  return Plot.plot({
    width, height, style: plotStyle(compact),
    marginLeft: compact ? 40 : 70, marginBottom: compact ? 24 : 52, marginRight: 10, marginTop: 8,
    x: { type: "utc", label: compact ? null : "Period", labelAnchor: "center", ticks: compact ? 4 : 8 },
    y: { type: "log", domain: field === "rel" ? domain : undefined, clamp: field === "rel", grid: true,
         label: compact ? null : yLabel, labelAnchor: "center", ticks: compact ? 4 : 8,
         tickFormat: v => fmt(v) },
    marks: [
      end > cut && Plot.rectX([0], { x1: cut, x2: end, fill: theme.muted, fillOpacity: 0.08 }),
      (field === "rel" || field === "ratio") && Plot.ruleY([1], { stroke: theme.muted, strokeDasharray: "3,4" }),
      post.length > 0 && Plot.areaY(post, { x: "date", y1: "low", y2: "high", fill: theme.ink, fillOpacity: 0.09 }),
      field !== "ratio" && trend.length > 0 && Plot.lineY(trend, { x: "date", y: "trend", stroke: theme.ink, strokeDasharray: "4,3", strokeWidth: 1 }),
      Plot.dot(data, { x: "date", y: "v", fill: theme.accent, fillOpacity: monthly ? 0.35 : 0.9, r: monthly ? 1.3 : 2.4 }),
      monthly ? Plot.lineY(trailingMedian(data), { x: "date", y: "v", stroke: theme.accent, strokeWidth: 2 })
        : Plot.lineY(data, { x: "date", y: "v", stroke: theme.accent, strokeWidth: 1.2 }),
      !compact && Plot.tip(data, Plot.pointerX({
        x: "date", y: "v",
        title: p => [p.period + (p.n ? " · n = " + Number(p.n).toLocaleString() : ""),
          s.metric + ": " + fmt(p.y),
          "Relative to pre-2023 level: " + fmt(p.rel),
          Number.isFinite(p.trend) && "Pre-2023 trend: " + fmt(p.trend),
          Number.isFinite(p.ratio) && "Error ÷ baseline: " + fmt(p.ratio)].filter(Boolean).join("\n"),
      })),
    ].filter(Boolean),
  });
}

function devText(s) {
  return s.dev === null ? "no 2023+ trend test"
    : "2023+ vs trend " + fmtPct(s.dev) + " [" + fmtPct(s.lo) + ", " + fmtPct(s.hi) + "]";
}

function card(s, bySlug, open) {
  // Lead with the plain-language description (acronyms spelled out), then any caveat.
  const subtitle = [s.about + ".",
    s.break_note ? " Break: " + s.break_note + "."
      : !s.included ? el("span", { class: "fe-fail" }, " Fails: " + s.fails + ".") : ""];
  return renderFacetCard({
    title: s.short,
    subtitle,
    badge: s.break_note ? "break" : s.included ? "" : "excluded",
    badgeTone: s.break_note ? "warn" : "placeholder",
    footerLeft: s.first + "–" + s.last + (s.dev === null ? "" : " · 2023+ " + fmtPct(s.dev) + " vs trend"),
    onClick: () => open(s.slug),
    renderPlot: width => seriesPlot(s, bySlug.get(s.slug) || [], { width, height: 140, compact: true }),
  });
}

function domainGroups(list, bySlug, open) {
  return DOMAIN_ORDER.map(d => {
    const items = list.filter(s => s.domain === d);
    if (!items.length) return null;
    return renderFacetGroup({
      title: items[0].domain_label,
      subtitle: items.length + " series",
      items: items.map(s => card(s, bySlug, open)),
    });
  }).filter(Boolean);
}

// Dot-and-interval chart, one small plot per domain sharing the x axis.
function dotChart(list, { value, lo, hi, label, log = true, domain }) {
  const theme = getPlotTheme();
  const width = Math.min(1100, (document.querySelector("main")?.clientWidth || 1100) - 40);
  const parts = DOMAIN_ORDER.map(d => {
    const rows = list.filter(s => s.domain === d && value(s) !== null).sort((a, b) => value(a) - value(b));
    if (!rows.length) return null;
    const plot = Plot.plot({
      width, height: 26 + 20 * rows.length, style: plotStyle(), marginLeft: 260, marginRight: 30, marginTop: 4, marginBottom: 22,
      x: { type: log ? "log" : "linear", domain, clamp: true, grid: true, label: null,
           tickFormat: log ? (v => fmtPct(100 * (v - 1))) : (v => v + "%/yr") },
      y: { domain: rows.map(s => s.short), label: null },
      marks: [
        Plot.ruleX([log ? 1 : 0], { stroke: theme.muted }),
        lo && Plot.ruleY(rows, { y: "short", x1: s => lo(s), x2: s => hi(s), stroke: theme.accent, strokeOpacity: 0.45, strokeWidth: 2 }),
        Plot.dot(rows, { y: "short", x: value, r: 3.5, fill: s => (s.included ? theme.accent : "white"), stroke: theme.accent }),
        Plot.tip(rows, Plot.pointerY({ y: "short", x: value, title: s => s.title + "\n" + devText(s) + "\nPre-2023 trend " + s.slope + "%/yr" + (s.included ? "" : "\nFails rule: " + s.fails) })),
      ].filter(Boolean),
    });
    return el("div", { class: "fe-dot-domain" }, el("div", { class: "facet-group-title" }, rows[0].domain_label), plot);
  }).filter(Boolean);
  return el("div", { class: "fe-dot-chart" }, el("p", { class: "figure-caption" }, label), ...parts);
}

const devChart = list => dotChart(list, {
  value: s => (s.dev === null ? null : 1 + s.dev / 100),
  lo: s => 1 + s.lo / 100, hi: s => 1 + s.hi / 100,
  domain: [0.4, 2.5],
  label: "Average 2023+ error relative to each series’ extrapolated pre-2023 trend, with 95% interval. Left of 0% means errors fell faster than the earlier trend; right means slower or rising. Axis clamped to −60%…+150%.",
});

function detail(container, s, pts, meta, back) {
  const hasRatio = pts.some(p => Number.isFinite(p.ratio));
  const host = url => { try { return new URL(url).hostname.replace(/^www\./, ""); } catch { return url; } };
  // The figure's "Source" credit names the original publisher; the GitHub button still opens the dataset.
  const credit = s.upstream_url ? { ...meta, source_name: host(s.upstream_url), source_url: s.upstream_url } : meta;
  const frame = (field, title, subtitle) => renderZoomFrame({
    title: s.short + " · " + title, subtitle, meta: credit, datasetId: ID, primaryFile: "points.csv",
    renderPlot: width => seriesPlot(s, pts, { width, height: 380, compact: false, field }),
  }).element;
  const link = (url, text) => el("a", { href: url, target: "_blank", rel: "noopener noreferrer" }, text + " ↗");
  const facts = [
    ["About", s.about + "."],
    ["Forecaster", s.forecaster], ["Target", s.target], ["Lead", s.lead], ["Metric", s.metric],
    ["Naive baseline", s.baseline || "—"], ["Cadence", s.cadence + " · ~" + s.n_per_year.toLocaleString() + " forecasts/yr"],
    ["Coverage", s.first + " – " + s.last + " (" + s.n_points + " periods, " + s.pre_years + " y before 2023)"],
    ["Inclusion rule", s.included ? "Meets all criteria" : el("span", { class: "fe-fail" }, "Fails: " + s.fails)],
    ["Pre-2023 trend", s.slope === null ? "too short to fit" : (s.slope > 0 ? "+" : "") + s.slope + "% per year"],
    ["2023+ vs trend", s.dev === null ? "—" : devText(s).replace("2023+ vs trend ", "")],
    s.break_note && ["Comparability break", s.break_note + " (not in the summary)"],
    s.note && ["Note", s.note],
    s.upstream_url && ["Original source", link(s.upstream_url, host(s.upstream_url))],
    ["Data and code", link(s.source_url, "GitHub: datasets/" + s.source_url.split("/datasets/")[1])],
  ].filter(Boolean);
  container.replaceChildren(
    el("div", { class: "cb-controls-bar" }, el("button", { class: "cb-domain-link", type: "button", onclick: back }, "← All forecast-error series")),
    el("dl", { class: "fe-facts" }, ...facts.flatMap(([k, v]) => [el("dt", {}, k), el("dd", {}, v)])),
    el("div", { class: hasRatio ? "facet-grid-2" : "" },
      frame("y", "Error", "Native units on a log scale. Dashed: log-linear trend fitted before 2023; band: 95% prediction interval."),
      hasRatio && frame("ratio", "Error ÷ naive baseline", "Below 1 beats the baseline (" + (s.baseline || "naive rule") + ").")),
  );
}

export async function renderForecastErrorTab(container, params = {}) {
  const { meta, series, bySlug } = await load();
  const bySeries = new Map(series.map(s => [s.slug, s]));
  const legacy = params.grid && (LEGACY[params.grid] || "grid-" + params.grid);
  let slug = bySeries.has(params.series) ? params.series : bySeries.has(legacy) ? legacy : null;
  let view = VIEWS.some(v => v.value === params.view) ? params.view : "overview";
  const host = el("div");
  container.replaceChildren(host);

  const open = s => { slug = s; draw(); window.scrollTo?.(0, 0); };
  function draw() {
    replaceParams({ view: view === "overview" ? null : view, series: slug, grid: null, cutoff: null, units: null, show: null, scope: null, domain: null, ymode: null });
    if (slug) return detail(host, bySeries.get(slug), bySlug.get(slug) || [], meta, () => { slug = null; draw(); });
    const controls = el("div", { class: "cb-controls-bar" },
      segmentedControl("View", VIEWS, view, v => { view = v; draw(); }));
    const included = series.filter(s => s.included);
    const summary = included.filter(s => s.in_summary);
    const breaks = included.filter(s => !s.in_summary);
    const rule = renderInclusionBox({ criteria: RULE, label: "Inclusion rule (applied to every series)" });
    const legend = el("p", { class: "figure-caption" },
      el("strong", {}, "Cards: "),
      "each card is one forecaster at one lead, divided by its own pre-2023 average (1 = old level, log scale, lower is better). ",
      "Dots are periods, the solid line a 12-month median for monthly series. The dashed line and grey band extend the pre-2023 trend; shading marks 2023 onward. Click a card for details.");
    let body;
    if (view === "overview") {
      const med = summary.map(s => s.dev).sort((a, b) => a - b)[summary.length >> 1];
      const excluded = series.filter(s => !s.included);
      const more = el("details", { class: "fe-excluded" },
        el("summary", {}, `Series that do not meet the rule (${excluded.length})`));
      more.addEventListener("toggle", () => {
        // The groups need their own wrapper: <details> lays its content out in an inner slot, so the
        // shared-row flex rule never reaches them and every grid collapses to one column.
        if (more.open && more.children.length === 1) more.append(el("div", {}, ...domainGroups(excluded, bySlug, open)));
      }, { once: false });
      body = [rule,
        el("h3", { class: "fe-h" }, `Has forecast error fallen faster since 2023? ${summary.length} series`),
        el("p", { class: "figure-caption" },
          `Median across series: ${fmtPct(med)} versus trend. Several series share a forecaster (NHC and ECMWF at multiple leads), so dots are not independent. `,
          breaks.length ? "Not in this chart because of documented comparability breaks: " + breaks.map(s => s.short).join(", ") + "." : ""),
        devChart(summary),
        el("h3", { class: "fe-h" }, `Series meeting the rule, by domain (${included.length})`),
        legend, ...domainGroups(included, bySlug, open), more];
    } else if (view === "all") {
      body = [el("p", { class: "figure-caption" }, `All ${series.length} series. Excluded series are marked with the criteria they fail.`),
        legend, ...domainGroups(series, bySlug, open)];
    } else if (view === "rates") {
      body = [
        el("h3", { class: "fe-h" }, "2023+ deviation from the pre-2023 trend, every series with a test"),
        devChart(series.filter(s => s.dev !== null)),
        el("h3", { class: "fe-h" }, "Pre-2023 trend in error (% per year)"),
        dotChart(series.filter(s => s.slope !== null), {
          value: s => s.slope, log: false, domain: [-25, 25],
          label: "Log-linear slope of error before 2023. Negative means errors were already falling. Filled dots meet the inclusion rule; hollow dots do not. Axis clamped to ±25%/yr.",
        })];
    } else {
      const cols = [["short", "Series"], ["domain_label", "Domain"], ["lead", "Lead"], ["cadence", "Cadence"], ["n_per_year", "Forecasts/yr"],
        ["first", "First"], ["last", "Last"], ["included", "Meets rule"], ["fails", "Fails"], ["break_note", "Break"],
        ["slope_pct_yr", "Pre-2023 %/yr"], ["dev_pct", "2023+ vs trend %"], ["dev_lo_pct", "Low"], ["dev_hi_pct", "High"]];
      const table = el("table", { class: "data-table" },
        el("thead", {}, el("tr", {}, ...cols.map(([, h]) => el("th", {}, h)))),
        el("tbody", {}, ...series.map(s => el("tr", { style: { cursor: "pointer" }, onclick: () => open(s.slug) },
          ...cols.map(([k]) => el("td", k === "break_note" ? { title: s.break_note } : {},
            k === "included" ? (s.included ? "yes" : "no") : k === "break_note" ? (s.break_note ? "yes" : "") : String(s[k] ?? "")))))));
      body = [el("p", { class: "figure-caption" }, "Download: ",
          el("a", { href: datasetFileUrl(ID, "series.csv") }, "series.csv"), " · ",
          el("a", { href: datasetFileUrl(ID, "points.csv") }, "points.csv"), ". Click a row for its chart."),
        el("div", { class: "data-table-wrap" }, table), renderLineageDrawer(meta, ID)];
    }
    host.replaceChildren(controls, ...body);
  }
  draw();
}
