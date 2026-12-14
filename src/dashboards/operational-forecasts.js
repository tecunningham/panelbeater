import * as Plot from "@observablehq/plot";
import { el, renderFacetCard, renderFacetGroup, renderZoomFrame, segmentedControl, selectControl } from "../components.js";
import { getMeta, loadCsv } from "../data.js";
import { replaceParams } from "../router.js";
import { getPlotTheme, plotStyle } from "../theme.js";

const id = "operational-forecasts";
const names = {
  ISNE: "ISO New England", US7: "Seven grids · equal weights", CISO: "California ISO",
  ERCO: "ERCOT", MISO: "Midcontinent ISO", NYIS: "New York ISO", PJM: "PJM",
  SWPP: "Southwest Power Pool", WIND: "GB wind · vs metered output",
  WIND_C: "GB wind · vs output + curtailment", M: "NOAA · M-class flares", X: "NOAA · X-class flares",
};

const fmt = n => Number(n.toPrecision(3)).toLocaleString("en-US", { maximumSignificantDigits: 3 });

// Overview layout: one framed group per forecasting domain.
const domains = [
  {
    title: "Electricity demand · day-ahead load forecasts",
    subtitle: "Grid operators’ own next-day hourly demand forecasts vs. metered demand (EIA-930), July 2015 – 2026",
    series: ["US7", "ISNE", "PJM", "MISO", "ERCO", "NYIS", "CISO", "SWPP"],
    unit: "MAE, % of mean load",
  },
  {
    title: "Renewable generation · day-ahead wind forecasts",
    subtitle: "NESO WINDFOR run published before 12:00 London the day before, vs. Elexon metered GB wind, March 2016 – 2026",
    series: ["WIND", "WIND_C"],
    unit: "MAE, % of transmission-metered wind capacity",
  },
  {
    title: "Space weather · next-day solar flare probabilities",
    subtitle: "NOAA SWPC 24-hour M- and X-class flare probabilities vs. observed flares, 1996 – 2026",
    series: ["M", "X"],
    unit: "Brier score (log scale)",
  },
];

// Known definitional breaks and target choices shown directly on the cards (see acquisition/eia930/NOTES.md).
const notes = {
  WIND: "Curtailment growth since 2022 adds error the forecast does not target (bias up to +1.5 GW)",
  WIND_C: "Curtailment data start April 2018: too short for a pre-2023 trend; no persistence baseline",
  US7: "Average includes the CISO and SWPP definitional breaks below",
  CISO: "Forecast increasingly below reported demand since 2022, possibly a storage/definition mismatch",
  SWPP: "Level break May 2025 (bias +2–6 GW), likely a reporting or footprint change",
};

function rolling(points, k = 12) {
  return points.map((p, i) => {
    const w = points.slice(Math.max(0, i - k + 1), i + 1).map(q => q.value).filter(Number.isFinite);
    // Trailing median: robust to single-month reporting glitches.
    w.sort((a, b) => a - b);
    const m = w.length >> 1;
    return { date: p.date, value: w.length >= k * 0.75 ? (w.length % 2 ? w[m] : (w[m - 1] + w[m]) / 2) : NaN };
  });
}

function timeline(rows) {
  const byMonth = new Map(rows.map(r => [r.month, r]));
  const out = [];
  for (let date = new Date(rows[0].month + "-01T00:00Z");
       date <= new Date(rows.at(-1).month + "-01T00:00Z");
       date.setUTCMonth(date.getUTCMonth() + 1)) {
    const month = date.toISOString().slice(0, 7);
    out.push(byMonth.get(month) || { month });
  }
  return out;
}

function sparkline(rows, key, solar, width) {
  const theme = getPlotTheme();
  const ratio = key === "ratio";
  const field = stat => key + "_2023_" + stat;
  const points = timeline(rows).map(r => ({
    date: new Date(r.month + "-01T00:00Z"),
    value: r[key] ? +r[key] : NaN,
    trend: +r[field("trend")] || NaN,
    low: +r[field("low")] || NaN,
    high: +r[field("high")] || NaN,
  }));
  const cut = new Date("2023-01-01T00:00Z");
  const after = points.filter(p => p.date >= cut && Number.isFinite(p.trend));
  const finite = points.filter(p => Number.isFinite(p.value));
  // Robust linear axis: a few reporting glitches (e.g. PJM 2021–22) would otherwise flatten the card.
  const sorted = finite.map(p => p.value).sort((a, b) => a - b);
  const top = sorted.length ? Math.max(sorted[Math.floor(0.97 * (sorted.length - 1))] * 1.35,
    ...after.map(p => p.high).filter(Number.isFinite).map(v => Math.min(v, 3 * sorted.at(-1)))) : 1;
  const clipped = !solar && sorted.at(-1) > top;
  const yDomain = solar ? undefined : [0, Math.max(Math.min(top, sorted.at(-1) * 1.05), ratio ? 1.1 : 0)];
  return Plot.plot({
    width, height: 190, style: plotStyle(true), marginLeft: 44, marginBottom: 26, marginRight: 8, marginTop: 8,
    x: { type: "utc", label: null, ticks: 4, domain: [points[0].date, points.at(-1).date] },
    y: { type: solar ? "log" : "linear", domain: yDomain, clamp: !solar, grid: true, label: null, ticks: 4 },
    marks: [
      clipped && Plot.text([0], { frameAnchor: "top-left", dx: 4, dy: 2, text: () => "outliers clamped to top", fill: theme.muted, fontSize: 9 }),
      Plot.rectX([0], { x1: cut, x2: points.at(-1).date, fill: theme.muted, fillOpacity: 0.07 }),
      ratio && Plot.ruleY([1], { stroke: theme.muted, strokeDasharray: "3,4" }),
      after.length > 0 && Plot.areaY(after, { x: "date", y1: "low", y2: "high", fill: theme.ink, fillOpacity: 0.08 }),
      after.length > 0 && Plot.lineY(after, { x: "date", y: "trend", stroke: theme.ink, strokeDasharray: "4,3", strokeWidth: 1 }),
      Plot.dot(finite, { x: "date", y: "value", fill: theme.accent, fillOpacity: 0.35, r: 1.3 }),
      Plot.lineY(rolling(points), { x: "date", y: "value", stroke: theme.accent, strokeWidth: 2 }),
    ].filter(Boolean),
  });
}

function overview(data, meta, metric, onPick, onMetric) {
  const controls = el("div", { class: "cb-controls-bar" },
    segmentedControl("Show", [{ value: "error", label: "Forecast error" }, { value: "ratio", label: "Error ÷ naive baseline" }],
      metric, onMetric));
  const caption = el("p", { class: "figure-caption" },
    el("strong", {}, "How to read: "),
    "dots are monthly forecast errors, the solid line their trailing 12-month median. ",
    "The dashed line and grey band extrapolate a log-linear trend fitted only to months before 2023 (95% prediction interval). ",
    "The shaded region is 2023 onward. Lower is better. A line falling below the band means errors fell faster than the pre-2023 trend. ",
    metric === "ratio"
      ? "Baselines: demand at the same hour one week earlier (grids); the previous year’s flare frequency (flares). Below 1 beats the baseline."
      : "Click a card for full-size charts, tooltips and counts.");
  const groups = domains.map(d => renderFacetGroup({
    title: d.title,
    subtitle: d.subtitle + " · " + (metric === "ratio" ? "error ÷ baseline" : d.unit),
    items: d.series.filter(s => data.some(r => r.series === s && (metric !== "ratio" || r.ratio))).map(s => {
      const rows = data.filter(r => r.series === s);
      const solar = s === "M" || s === "X";
      const key = metric === "ratio" ? "ratio" : solar ? "raw" : "percent";
      const n = rows.reduce((sum, r) => sum + Number(r.n), 0);
      return renderFacetCard({
        title: names[s],
        subtitle: notes[s] || "",
        badge: notes[s] && ["CISO", "SWPP"].includes(s) ? "break" : "",
        badgeTone: "warn",
        footerLeft: rows[0].month + " – " + rows.at(-1).month + " · " + n.toLocaleString() + (solar ? " days" : " hours"),
        onClick: () => onPick(s),
        renderPlot: width => sparkline(rows, key, solar, width),
      });
    }),
  }));
  return [controls, caption, ...groups];
}

function chart(rows, key, label, year, solar, width) {
  const theme = getPlotTheme();
  const ratio = key === "ratio";
  const field = stat => key + "_" + year + "_" + stat;
  // Include missing calendar months so lines break across gaps in the archive.
  const byMonth = new Map(rows.map(r => [r.month, r]));
  const timeline = [];
  for (let date = new Date(rows[0].month + "-01T00:00Z");
       date <= new Date(rows.at(-1).month + "-01T00:00Z");
       date.setUTCMonth(date.getUTCMonth() + 1)) {
    const month = date.toISOString().slice(0, 7);
    timeline.push(byMonth.get(month) || { month });
  }
  const points = timeline.map(r => ({
    date: new Date(r.month + "-01T00:00Z"),
    value: r[key] ? +r[key] : NaN,
    trend: +r[field("trend")] || NaN,
    low: +r[field("low")] || NaN,
    high: +r[field("high")] || NaN,
    row: r,
  }));
  const projection = points.filter(p => p.date.getUTCFullYear() >= Number(year));
  const title = p => [
    p.row.month + " · " + (+p.row.n).toLocaleString() + (solar ? " days" : " hours"),
    label + " " + fmt(p.value),
    solar && ratio && "Brier skill " + fmt(1 - p.value),
    !ratio && "Baseline " + fmt(+p.row.baseline) + (solar ? "" : " MW"),
    p.trend && "Expected " + fmt(p.trend) + "  [" + fmt(p.low) + ", " + fmt(p.high) + "]",
  ].filter(Boolean).join("\n");
  return Plot.plot({
    width, height: 360, style: plotStyle(), marginLeft: 76, marginBottom: 52, marginRight: 22,
    x: { type: "utc", label: "Verification month", labelAnchor: "center", ticks: 5 },
    y: { type: solar ? "log" : "linear", zero: !solar, grid: true, labelAnchor: "center", label },
    marks: [
      ratio && Plot.ruleY([1], { stroke: theme.muted, strokeDasharray: "3,4" }),
      projection.length > 0 && Plot.areaY(projection, {
        x: "date", y1: "low", y2: "high", fill: theme.accent, fillOpacity: 0.14,
      }),
      projection.length > 0 && Plot.lineY(projection, {
        x: "date", y: "trend", stroke: theme.ink, strokeDasharray: "5,4",
      }),
      Plot.lineY(points, { x: "date", y: "value", stroke: theme.accent, strokeWidth: 1.4 }),
      Plot.dot(points, { x: "date", y: "value", fill: theme.accent, r: solar ? 1.6 : 2.4 }),
      Plot.tip(points.filter(p => Number.isFinite(p.value)), Plot.pointerX({ x: "date", y: "value", title })),
    ].filter(Boolean),
  });
}

export async function operationalView(params) {
  const [meta, data] = await Promise.all([getMeta(id), loadCsv(id)]);
  const host = el("div", { class: "zoom-shell" });
  let series = Object.hasOwn(names, params.grid) ? params.grid : null;
  let metric = params.show === "ratio" ? "ratio" : "error";
  let year = params.cutoff === "2026" ? "2026" : "2023";
  let units = params.units === "mw" ? "mw" : "pct";

  function draw() {
    if (!series) {
      replaceParams({ grid: null, cutoff: null, units: null, show: metric === "ratio" ? "ratio" : null });
      host.replaceChildren(...overview(data, meta, metric,
        s => { series = s; draw(); window.scrollTo?.(0, 0); },
        v => { metric = v; draw(); }));
      return;
    }
    const rows = data.filter(r => r.series === series);
    const solar = series === "M" || series === "X";
    const wind = series.startsWith("WIND");
    const hasRatio = rows.some(r => r.ratio);
    const fit = rows.some(r => r.raw_2023_trend);
    const cutoff = solar ? "2023" : year;
    const key = solar || units === "mw" ? "raw" : "percent";
    const label = solar ? "Brier score" : units === "mw" ? "MAE (MW)" : wind ? "MAE (% of wind capacity)" : "MAE (% of mean load)";
    const update = () => {
      replaceParams({ grid: series, cutoff: year, units, show: null });
      draw();
    };
    const controls = el("div", { class: "cb-controls-bar" },
      el("button", { class: "cb-domain-link", type: "button", onclick: () => { series = null; draw(); } }, "← All series"),
      selectControl("Day ahead", Object.entries(names).map(([value, label]) => ({ value, label })),
        series, v => { series = v; update(); }),
      !solar && segmentedControl("MAE", [{ value: "pct", label: wind ? "% of capacity" : "% of load" }, { value: "mw", label: "MW" }],
        units, v => { units = v; update(); }),
      !solar && segmentedControl("Fit before", ["2023", "2026"], year, v => { year = v; update(); })
    );
    const frame = (metric, axis, title, subtitle) => renderZoomFrame({
      title: names[series] + " · " + title, subtitle, meta, datasetId: id,
      renderPlot: width => chart(rows, metric, axis, cutoff, solar, width),
    }).element;
    const baseline = solar
      ? "The reference probability uses the previous year’s flare frequency. Brier skill equals 1 minus the ratio. Months with zero reference loss have no ratio."
      : wind
        ? "The baseline persists metered wind output from the last whole hour before the forecast was issued. Both errors use the same hours."
        : "The baseline repeats demand at the same UTC hour one week earlier. Both errors use the same hours.";
    const last = rows.at(-1);
    const skill = solar && last.ratio ? " Latest Brier skill (" + last.month + ") is " + fmt(1 - last.ratio) + "." : "";
    const period = rows[0].month + " – " + rows.at(-1).month;
    const n = rows.reduce((sum, r) => sum + Number(r.n), 0).toLocaleString();
    if (!solar) replaceParams({ grid: series, cutoff: year, units, show: null });
    host.replaceChildren(controls,
      notes[series] ? el("p", { class: "figure-caption" }, el("strong", {}, "Caution: "), notes[series] + ".") : null,
      el("p", { class: "figure-caption" },
        el("strong", {}, period + " · " + n + (solar ? " matched days" : wind ? " matched hours" : " matched grid hours")),
        " · Counts include dependent observations. Lower is better on both charts. ",
        fit ? "The dashed trend and shaded 95% prediction interval use only months before " + cutoff +
          ". A 12-observation block bootstrap accounts for serial dependence. Individual excursions don’t establish acceleration."
          : "This history is too short for a five-year trend fit.",
        series === "US7" ? " Each operator contributes equally to each metric in months with all seven grids." : ""),
      el("div", { class: "facet-grid-2" },
        frame(key, label, "Monthly error", solar
          ? "Next-day probabilities scored against observed events. Both charts use logarithmic error scales because flare activity varies with the solar cycle."
          : wind
            ? "Mean absolute difference between the day-ahead NESO wind forecast and " + (series === "WIND_C" ? "metered output plus curtailed wind." : "metered output.") + " Percentage MAE divides by transmission-metered wind capacity (DESNZ total minus NESO embedded estimate)."
            : "Mean absolute difference between day-ahead demand forecasts and actual demand. Percentage MAE divides by that month’s mean demand."),
        hasRatio && frame("ratio", "Error / baseline", "Relative error", "Below 1 beats the baseline. " + baseline + skill)
      )
    );
  }
  draw();
  return host;
}
