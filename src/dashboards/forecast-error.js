import { forecastInputs } from "../series-sources.js";
import { renderProvenance } from "../provenance.js";
import * as Plot from "@observablehq/plot";
import {
  el, renderFacetCard, renderFacetGroup, renderInclusionBox, renderLineageDrawer, renderZoomFrame, segmentedControl,
} from "../components.js";
import { datasetFileUrl, getMeta, loadCsv } from "../data.js";
import { navigate, replaceParams } from "../router.js";
import { getPlotTheme, plotStyle, SERIES_COLORS } from "../theme.js";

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
  { title: "At least 5 years before 2026", text: "to estimate a pre-2026 trend." },
  { title: "Data in 2026", text: "so there is something to compare with the trend. Annual series join when their 2026 verification is published." },
];
// Same 2026 highlight as the other Curve-Bending panels: crimson ribbon from 2026 to snapshot date, dashed
// boundary rule, pre-2026 in primary blue and 2026 onward in crimson.
const COLOR_2026 = SERIES_COLORS.ai;
const CUT_2026 = new Date(Date.UTC(2026, 0, 1));
const FALLBACK_AS_OF = new Date(Date.UTC(2026, 11, 18));
const parseAsOf = (asOf) => {
  const d = asOf ? new Date(`${asOf}T00:00:00Z`) : null;
  return d && !Number.isNaN(d.getTime()) ? d : FALLBACK_AS_OF;
};
const MEASURE = {
  ratio: "Error ÷ naive baseline",
  error: "Error",
};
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
      level: r.level_pct === "" ? null : +r.level_pct,
      rawDev: r.raw_dev_pct === "" ? null : +r.raw_dev_pct,
      rawLo: r.raw_dev_lo_pct === "" ? null : +r.raw_dev_lo_pct,
      rawHi: r.raw_dev_hi_pct === "" ? null : +r.raw_dev_hi_pct,
      rawLevel: r.raw_level_pct === "" ? null : +r.raw_level_pct,
    })),
    loadCsv(ID, "points.csv", r => ({
      slug: r.slug, t: +r.t, period: r.period, y: +r.y, rel: r.rel === "" ? NaN : +r.rel,
      trend: r.trend_rel === "" ? NaN : +r.trend_rel,
      low: r.low_rel === "" ? NaN : +r.low_rel,
      high: r.high_rel === "" ? NaN : +r.high_rel,
      ratio: r.ratio === "" ? NaN : +r.ratio,
      n: r.n, provisional: r.flag === "provisional",
    })),
  ]).then(([meta, series, points]) => {
    const bySlug = new Map();
    for (const p of points) {
      if (!bySlug.has(p.slug)) bySlug.set(p.slug, []);
      bySlug.get(p.slug).push(p);
    }
    const order = s => DOMAIN_ORDER.indexOf(s.domain) * 1000 + (s.included ? 0 : 500);
    series.sort((a, b) => order(a) - order(b));
    return { meta, series, bySlug, asOf: parseAsOf(meta?.as_of) };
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

// Shared card / detail chart on a log scale. field "rel" is the headline measure divided by its
// pre-2026 level, with the pre-2026 trend and its 2026 prediction band; "y" is the native error.
function seriesPlot(s, pts, { width, height, compact, field = "rel", now = FALLBACK_AS_OF }) {
  const theme = getPlotTheme();
  const monthly = s.cadence === "monthly";
  const data = pts.map(p => ({ ...p, date: toDate(p.t, s.cadence), v: p[field] })).filter(p => p.v > 0);
  // The trend is fitted to the headline measure, so it can be drawn in native units only when
  // the headline measure is the native error.
  const withTrend = field === "rel" || (field === "y" && s.measure === "error");
  const ref = pts.find(p => p.rel > 0);
  const k = field === "y" && ref ? ref.y / ref.rel : 1;
  const post = withTrend ? data.filter(p => Number.isFinite(p.low)).map(p => ({ ...p, low: p.low * k, high: p.high * k })) : [];
  const trend = withTrend ? data.filter(p => Number.isFinite(p.trend)).map(p => ({ ...p, trend: p.trend * k })) : [];
  const domain = robustDomain(data.map(p => p.v));
  const isPost = p => p.date >= CUT_2026;
  const first = data[0]?.date || CUT_2026;
  const maxData = data.length ? data[data.length - 1].date : now;
  const xEnd = maxData > now ? maxData : now;
  const smooth = monthly ? trailingMedian(data) : data;
  const confirmed = data.filter(p => !p.provisional);
  const preDots = confirmed.filter(p => !isPost(p));
  const postDots = confirmed.filter(isPost);
  const yLabel = field === "rel" ? MEASURE[s.measure] + ", relative to its pre-2026 level (log)" : s.metric + " (log)";
  return Plot.plot({
    width, height, style: plotStyle(compact),
    marginLeft: compact ? 40 : 70, marginBottom: compact ? 24 : 52, marginRight: 10, marginTop: 8,
    x: { type: "utc", domain: [first, xEnd], label: compact ? null : "Period", labelAnchor: "center", ticks: compact ? 4 : 8 },
    y: { type: "log", domain: field === "rel" ? domain : undefined, clamp: field === "rel", grid: true,
         label: compact ? null : yLabel, labelAnchor: "center", ticks: compact ? 4 : 8,
         tickFormat: v => fmt(v) },
    marks: [
      Plot.rectX([0], { x1: first > CUT_2026 ? first : CUT_2026, x2: xEnd, fill: COLOR_2026, fillOpacity: 0.16 }),
      first < CUT_2026 && Plot.ruleX([CUT_2026], { stroke: COLOR_2026, strokeOpacity: 0.65, strokeDasharray: "3,3", strokeWidth: 1.25 }),
      field === "rel" && Plot.ruleY([1], { stroke: theme.muted, strokeDasharray: "3,4" }),
      post.length > 0 && Plot.areaY(post, { x: "date", y1: "low", y2: "high", fill: theme.ink, fillOpacity: 0.12 }),
      trend.length > 0 && Plot.lineY(trend, { x: "date", y: "trend", stroke: theme.ink, strokeDasharray: "4,3", strokeWidth: 1 }),
      // Split pre/post dots so r and fillOpacity stay scalar constants (STYLE.md).
      preDots.length > 0 && Plot.dot(preDots, { x: "date", y: "v", fill: SERIES_COLORS.primary,
        fillOpacity: monthly ? 0.35 : 0.9, r: monthly ? 1.3 : 2.4 }),
      postDots.length > 0 && Plot.dot(postDots, { x: "date", y: "v", fill: COLOR_2026, fillOpacity: 0.9, r: 2.4 }),
      Plot.lineY(smooth, { x: "date", y: "v", stroke: SERIES_COLORS.primary, strokeWidth: monthly ? 2 : 1.2 }),
      // Redraw the 2026 stretch in crimson, joined to the last pre-2026 point so there is no gap.
      Plot.lineY(smooth.filter((p, i) => isPost(p) || (smooth[i + 1] && isPost(smooth[i + 1]))),
        { x: "date", y: "v", stroke: COLOR_2026, strokeWidth: monthly ? 2 : 1.2,
          strokeDasharray: data.some(p => p.provisional) ? "3,3" : null }),
      // Provisional values (not yet published by the source) are hollow and joined by a dashed line.
      Plot.dot(data.filter(p => p.provisional), { x: "date", y: "v", r: 3, fill: theme.bg, stroke: COLOR_2026, strokeWidth: 1.5 }),
      data.length > 0 && Plot.tip(data, Plot.pointerX({
        x: "date", y: "v",
        title: p => [p.period + (p.provisional ? " (provisional)" : "") + (p.n ? " · n = " + Number(p.n).toLocaleString() : ""),
          s.metric + ": " + fmt(p.y),
          Number.isFinite(p.ratio) && "Error ÷ naive baseline: " + fmt(p.ratio),
          Number.isFinite(p.rel) && MEASURE[s.measure] + " relative to pre-2026 level: " + fmt(p.rel),
          Number.isFinite(p.trend) && "Pre-2026 trend: " + fmt(p.trend)].filter(Boolean).join("\n"),
      })),
    ].filter(Boolean),
  });
}

function devText(s) {
  return s.dev === null ? "no 2026 trend test"
    : "2026 vs trend " + fmtPct(s.dev) + " [" + fmtPct(s.lo) + ", " + fmtPct(s.hi) + "]";
}

function card(s, bySlug, asOf, open) {
  // Lead with the plain-language description (acronyms spelled out), then any caveat.
  const subtitle = [s.about + ".",
    s.break_note ? " Break: " + s.break_note + "."
      : !s.included ? el("span", { class: "fe-fail" }, " Fails: " + s.fails + ".") : ""];
  return renderFacetCard({
    title: s.short,
    subtitle,
    badge: s.break_note ? "break" : s.included ? "" : "excluded",
    badgeTone: s.break_note ? "warn" : "placeholder",
    footerLeft: s.first + "–" + s.last + (s.dev === null ? "" : " · 2026 " + fmtPct(s.dev) + " vs trend"),
    onClick: () => open(s.slug),
    renderPlot: width => seriesPlot(s, bySlug.get(s.slug) || [], { width, height: 140, compact: true, now: asOf }),
  });
}

function domainGroups(list, bySlug, asOf, open) {
  return DOMAIN_ORDER.map(d => {
    const items = list.filter(s => s.domain === d);
    if (!items.length) return null;
    return renderFacetGroup({
      title: items[0].domain_label,
      subtitle: items.length + " series",
      items: items.map(s => card(s, bySlug, asOf, open)),
    });
  }).filter(Boolean);
}

// Dot-and-interval chart, one small plot per domain sharing the x axis.
function dotChart(list, { value, lo, hi, level, label, log = true, domain }) {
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
    const parts = DOMAIN_ORDER.map(d => {
      const rows = list.filter(s => s.domain === d && value(s) !== null).sort((a, b) => value(a) - value(b));
      if (!rows.length) return null;
      const plot = Plot.plot({
        width, height: 26 + 20 * rows.length, style: plotStyle(), marginLeft, marginRight: 24, marginTop: 4, marginBottom: 22,
        x: { type: log ? "log" : "linear", domain, clamp: true, grid: true, label: null,
             tickFormat: log ? (v => fmtPct(100 * (v - 1))) : (v => v + "%/yr") },
        y: { domain: rows.map(s => s.short), label: null },
        marks: [
          Plot.ruleX([log ? 1 : 0], { stroke: theme.muted }),
          lo && Plot.ruleY(rows, { y: "short", x1: s => lo(s), x2: s => hi(s), stroke: theme.accent, strokeOpacity: 0.45, strokeWidth: 2 }),
          Plot.dot(rows, { y: "short", x: value, r: 3.5, fill: s => (s.included ? theme.accent : theme.bg), stroke: theme.accent }),
          level && Plot.dot(rows.filter(s => level(s) !== null), { y: "short", x: level, r: 4, symbol: "diamond", fill: "none", stroke: COLOR_2026, strokeWidth: 1.5 }),
          Plot.tip(rows, Plot.pointerY({ y: "short", x: value, title: s => [s.title, MEASURE[s.measure], devText(s),
            s.level !== null && "2026 vs same months of 2023–25: " + fmtPct(s.level),
            s.slope !== null && "Pre-2026 trend " + s.slope + "%/yr", !s.included && "Fails rule: " + s.fails].filter(Boolean).join("\n") })),
        ].filter(Boolean),
      });
      return el("div", { class: "fe-dot-domain" }, el("div", { class: "facet-group-title" }, rows[0].domain_label), plot);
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

const devChart = list => dotChart(list, {
  value: s => (s.dev === null ? null : 1 + s.dev / 100),
  lo: s => 1 + s.lo / 100, hi: s => 1 + s.hi / 100,
  level: s => (s.level === null ? null : 1 + s.level / 100),
  domain: [0.4, 2.5],
  label: "Blue dot and bar: average 2026 value relative to each series’ extrapolated pre-2026 trend, with 95% interval. Red diamond: 2026 relative to the same months of 2023–25, with no trend assumed. Left of 0% means lower error than expected. Each series uses error ÷ naive baseline where the source has a baseline, otherwise its native error. Axis clamped to −60%…+150%.",
});

function detail(container, s, pts, meta, asOf, back) {
  const ratioHeadline = s.measure === "ratio";
  const host = url => { try { return new URL(url).hostname.replace(/^www\./, ""); } catch { return url; } };
  // The figure's "Source" credit names the original publisher; the GitHub button still opens the dataset.
  const baseCredit = s.upstream_url ? { ...meta, source_name: host(s.upstream_url), source_url: s.upstream_url } : meta;
  const frame = (field, title, subtitle) => {
    const unit = field === "rel" ? `${MEASURE[s.measure]} (pre-2026 = 1)` : s.metric;
    const elem = renderZoomFrame({
      title: s.short + " · " + title, subtitle, meta: { ...baseCredit, unit }, datasetId: ID, primaryFile: "points.csv", provenance: false,
      renderPlot: width => seriesPlot(s, pts, { width, height: 380, compact: false, field, now: asOf }),
    }).element;
    // Render one shared lineage drawer below the provenance graph instead of duplicating it under side-by-side frames.
    if (ratioHeadline) elem.querySelector(".lineage-drawer")?.remove();
    return elem;
  };
  // Some series carry the publisher's page as source_url; the dataset folder is then named by s.source.
  const folder = s.source_url.includes("/datasets/") ? s.source_url
    : "https://github.com/tecunningham/panelbeater/tree/main/datasets/" + s.source;
  const link = (url, text) => el("a", { href: url, target: "_blank", rel: "noopener noreferrer" }, text + " ↗");
  const facts = [
    ["About", s.about + "."],
    ["Forecaster", s.forecaster], ["Target", s.target], ["Lead", s.lead], ["Metric", s.metric],
    ["Naive baseline", s.baseline || "—"], ["Cadence", s.cadence + " · ~" + s.n_per_year.toLocaleString() + " forecasts/yr"],
    ["Coverage", s.first + " – " + s.last + " (" + s.n_points + " periods, " + s.pre_years + " y before 2026)"],
    ["Inclusion rule", s.included ? "Meets all criteria" : el("span", { class: "fe-fail" }, "Fails: " + s.fails)],
    ["Headline measure", ratioHeadline ? "Error ÷ naive baseline, which removes swings in how hard the period was to forecast" : "Native error (the source has no naive baseline)"],
    ["Pre-2026 trend", s.slope === null ? "too short to fit" : (s.slope > 0 ? "+" : "") + s.slope + "% per year"],
    ["2026 vs trend", s.dev === null ? "—" : devText(s).replace("2026 vs trend ", "")],
    ["2026 vs 2023–25", s.level === null ? "—" : fmtPct(s.level) + " (same calendar months, no trend assumed)"],
    ratioHeadline && s.rawDev !== null && ["Native error, 2026", fmtPct(s.rawDev) + " [" + fmtPct(s.rawLo) + ", " + fmtPct(s.rawHi) + "] vs trend"
      + (s.rawLevel === null ? "" : "; " + fmtPct(s.rawLevel) + " vs 2023–25")],
    s.break_note && ["Comparability break", s.break_note + " (not in the summary)"],
    s.note && ["Note", s.note_url ? [s.note + ". ", link(s.note_url, host(s.note_url))] : s.note],
    s.upstream_url && ["Original source", link(s.upstream_url, host(s.upstream_url))],
    ["Data and code", link(folder, "GitHub: datasets/" + folder.split("/datasets/")[1])],
  ].filter(Boolean);
  container.replaceChildren(
    el("div", { class: "cb-controls-bar" }, el("button", { class: "cb-domain-link", type: "button", onclick: back }, "← All forecast-error series")),
    el("dl", { class: "fe-facts" }, ...facts.flatMap(([k, v]) => [el("dt", {}, k), el("dd", {}, v)])),
    el("div", { class: ratioHeadline ? "facet-grid-2" : "" },
      ratioHeadline && frame("rel", "Error ÷ naive baseline", "Relative to its pre-2026 level. Naive baseline: " + (s.baseline || "naive rule") + ". Dashed: log-linear trend fitted before 2026; grey band: 95% prediction interval for 2026. Red marks 2026."),
      frame("y", "Error", ratioHeadline ? "Native units on a log scale. Red marks 2026."
        : "Native units on a log scale. Dashed: log-linear trend fitted before 2026; grey band: 95% prediction interval for 2026. Red marks 2026.")),
    renderProvenance({ datasetId: ID, meta, primaryFile: "points.csv", sources: [], provenance: forecastInputs(s) }),
    ratioHeadline ? renderLineageDrawer(baseCredit, ID) : null,
  );
}

export async function renderForecastErrorTab(container, params = {}) {
  const { meta, series, bySlug, asOf } = await load();
  if (!container.isConnected) return;
  const bySeries = new Map(series.map(s => [s.slug, s]));
  const legacy = params.grid && (LEGACY[params.grid] || "grid-" + params.grid);
  const slug = bySeries.has(params.series) ? params.series : bySeries.has(legacy) ? legacy : null;
  let view = VIEWS.some(v => v.value === params.view) ? params.view : "overview";
  const host = el("div");
  container.replaceChildren(host);

  const open = s => {
    navigate("curve-bending", "forecast-error", {
      ...(view === "overview" ? {} : { view }),
      series: s,
    });
    window.scrollTo?.(0, 0);
  };
  const back = () => {
    navigate("curve-bending", "forecast-error", view === "overview" ? {} : { view });
  };

  if (slug) {
    if (params.grid && !params.series) {
      replaceParams({ series: slug, grid: null });
    }
    detail(host, bySeries.get(slug), bySlug.get(slug) || [], meta, asOf, back);
    return;
  }

  function draw() {
    replaceParams({ view: view === "overview" ? null : view, series: null, grid: null, cutoff: null, units: null, show: null, scope: null, domain: null, ymode: null });
    const controls = el("div", { class: "cb-controls-bar" },
      segmentedControl("View", VIEWS, view, v => { view = v; draw(); }));
    const included = series.filter(s => s.included);
    const summary = included.filter(s => s.in_summary);
    const breaks = included.filter(s => !s.in_summary);
    const rule = renderInclusionBox({ criteria: RULE, label: "Inclusion rule (applied to every series)" });
    const legend = el("p", { class: "figure-caption" },
      el("strong", {}, "Cards: "),
      "each card is one forecaster at one lead: error ÷ naive baseline where the source has a baseline, otherwise error, divided by its own pre-2026 average (1 = old level, log scale, lower is better). ",
      "Dots are periods, the solid line a 12-month median for monthly series. The dashed line and grey band extend the pre-2026 trend. ",
      el("span", { style: { color: COLOR_2026, fontWeight: 600 } }, "Red marks 2026."), " Hover for values; click a card for details.");
    let body;
    if (view === "overview") {
      const median = v => { const a = v.filter(x => x !== null).sort((x, y) => x - y); const m = a.length >> 1; return a.length % 2 ? a[m] : (a[m - 1] + a[m]) / 2; };
      const med = median(summary.map(s => s.dev)), medLevel = median(summary.map(s => s.level));
      const excluded = series.filter(s => !s.included);
      const more = el("details", { class: "fe-excluded" },
        el("summary", {}, `Series that do not meet the rule (${excluded.length})`));
      more.addEventListener("toggle", () => {
        // The groups need their own wrapper: <details> lays its content out in an inner slot, so the
        // shared-row flex rule never reaches them and every grid collapses to one column.
        if (more.open && more.children.length === 1) more.append(el("div", {}, ...domainGroups(excluded, bySlug, asOf, open)));
      }, { once: false });
      body = [rule,
        el("h3", { class: "fe-h" }, `Does 2026 depart from the earlier trend? ${summary.length} series`),
        el("p", { class: "figure-caption" },
          `Median across series: ${fmtPct(med)} versus trend, ${fmtPct(medLevel)} versus the same months of 2023–25. Football odds enter with a provisional 2026 value (the part of the 2026-27 season played so far). The NHC hurricane values for 2026 are provisional and rest on too few forecasts, so they are listed below with the other series that do not meet the rule. Weather enters through monthly scores for ECMWF (four leads) and nine other centres at day 5. Those series share the same atmosphere, so they are not independent and they dominate the median. `,
          breaks.length ? "Not in this chart because of documented comparability breaks: " + breaks.map(s => s.short).join(", ") + "." : ""),
        devChart(summary),
        el("h3", { class: "fe-h" }, `Series meeting the rule, by domain (${included.length})`),
        legend, ...domainGroups(included, bySlug, asOf, open), more];
    } else if (view === "all") {
      body = [el("p", { class: "figure-caption" }, `All ${series.length} series. Excluded series are marked with the criteria they fail.`),
        legend, ...domainGroups(series, bySlug, asOf, open)];
    } else if (view === "rates") {
      body = [
        el("h3", { class: "fe-h" }, "2026 deviation from the pre-2026 trend, every series with a test"),
        devChart(series.filter(s => s.dev !== null)),
        el("h3", { class: "fe-h" }, "Pre-2026 trend (% per year)"),
        dotChart(series.filter(s => s.slope !== null), {
          value: s => s.slope, log: false, domain: [-25, 25],
          label: "Log-linear slope of each series’ headline measure before 2026. Negative means errors were already falling. Filled dots meet the inclusion rule; hollow dots do not. Axis clamped to ±25%/yr.",
        })];
    } else {
      const cols = [["short", "Series"], ["domain_label", "Domain"], ["lead", "Lead"], ["cadence", "Cadence"], ["n_per_year", "Forecasts/yr"],
        ["first", "First"], ["last", "Last"], ["included", "Meets rule"], ["fails", "Fails"], ["break_note", "Break"],
        ["measure", "Measure"], ["slope_pct_yr", "Pre-2026 %/yr"], ["dev_pct", "2026 vs trend %"], ["dev_lo_pct", "Low"], ["dev_hi_pct", "High"], ["level_pct", "2026 vs 2023–25 %"]];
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
