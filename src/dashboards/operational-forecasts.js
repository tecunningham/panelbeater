import * as Plot from "@observablehq/plot";
import { el, renderZoomFrame, segmentedControl, selectControl } from "../components.js";
import { getMeta, loadCsv } from "../data.js";
import { replaceParams } from "../router.js";
import { getPlotTheme, plotStyle } from "../theme.js";

const id = "operational-forecasts";
const names = {
  ISNE: "ISO New England", US7: "Seven grids · equal weights", CISO: "California ISO",
  ERCO: "ERCOT", MISO: "Midcontinent ISO", NYIS: "New York ISO", PJM: "PJM",
  SWPP: "Southwest Power Pool", M: "NOAA · M-class flares", X: "NOAA · X-class flares",
};

const fmt = n => Number(n.toPrecision(3)).toLocaleString("en-US", { maximumSignificantDigits: 3 });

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
  let series = Object.hasOwn(names, params.grid) ? params.grid : "ISNE";
  let year = params.cutoff === "2026" ? "2026" : "2023";
  let units = params.units === "mw" ? "mw" : "pct";

  function draw() {
    const rows = data.filter(r => r.series === series);
    const solar = series === "M" || series === "X";
    const fit = series === "ISNE" || solar;
    const cutoff = solar ? "2023" : year;
    const key = solar || units === "mw" ? "raw" : "percent";
    const label = solar ? "Brier score" : units === "mw" ? "MAE (MW)" : "MAE (% of mean load)";
    const update = () => {
      replaceParams({ grid: series, cutoff: year, units });
      draw();
    };
    const controls = el("div", { class: "cb-controls-bar" },
      selectControl("Day ahead", Object.entries(names).map(([value, label]) => ({ value, label })),
        series, v => { series = v; update(); }),
      !solar && segmentedControl("MAE", [{ value: "pct", label: "% of load" }, { value: "mw", label: "MW" }],
        units, v => { units = v; update(); }),
      series === "ISNE" && segmentedControl("Fit before", ["2023", "2026"], year, v => { year = v; update(); })
    );
    const frame = (metric, axis, title, subtitle) => renderZoomFrame({
      title: names[series] + " · " + title, subtitle, meta, datasetId: id,
      renderPlot: width => chart(rows, metric, axis, cutoff, solar, width),
    }).element;
    const baseline = solar
      ? "The reference probability uses the previous year’s flare frequency. Brier skill equals 1 minus the ratio. Months with zero reference loss have no ratio."
      : "The baseline repeats demand at the same UTC hour one week earlier. Both errors use the same hours.";
    const last = rows.at(-1);
    const skill = solar && last.ratio ? " Latest Brier skill (" + last.month + ") is " + fmt(1 - last.ratio) + "." : "";
    const period = rows[0].month + " – " + rows.at(-1).month;
    const n = rows.reduce((sum, r) => sum + Number(r.n), 0).toLocaleString();
    host.replaceChildren(controls,
      el("p", { class: "figure-caption" },
        el("strong", {}, period + " · " + n + (solar ? " matched days" : " matched grid hours")),
        " · Counts include dependent observations. Lower is better on both charts. ",
        fit ? "The dashed trend and shaded 95% prediction interval use only months before " + cutoff +
          ". A 12-observation block bootstrap accounts for serial dependence. Individual excursions don’t establish acceleration."
          : "This history is too short for a five-year trend fit.",
        series === "US7" ? " Each operator contributes equally to each metric in months with all seven grids." : ""),
      el("div", { class: "facet-grid-2" },
        frame(key, label, "Monthly error", solar
          ? "Next-day probabilities scored against observed events. Both charts use logarithmic error scales because flare activity varies with the solar cycle."
          : "Mean absolute difference between day-ahead demand forecasts and actual demand. Percentage MAE divides by that month’s mean demand."),
        frame("ratio", "Error / baseline", "Relative error", "Below 1 beats the baseline. " + baseline + skill)
      )
    );
  }
  draw();
  return host;
}
