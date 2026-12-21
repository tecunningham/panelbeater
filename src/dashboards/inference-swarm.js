import { swarmInputs } from "../series-sources.js";
/**
 * Published inference-scaling results: charts with spend or tokens on the x-axis go on Benchmarks →
 * "Inference Scaling", charts with the number of agents on the x-axis on Benchmarks → "Swarm Scaling".
 * Data: /datasets/inference-scaling/ (results.csv = one row per chart, points.csv = one row per point).
 */
import * as Plot from "@observablehq/plot";
import { el, renderFacetCard, renderFacetGroup, renderLineageDrawer, renderZoomFrame, segmentedControl } from "../components.js";
import { getMeta, loadCsv } from "../data.js";
import { navigate, replaceParams } from "../router.js";
import { getPlotTheme, logitAxis, plotStyle } from "../theme.js";
import { fmtLogTick, fmtQty, logTicks, notes } from "./benchmark-costs.js";

export const SWARM_DATASET = "inference-scaling";
/** Tab a result lives on: spend or tokens on x → Inference Scaling; agent counts (or team wall-clock) → Swarm Scaling. */
export const resultTab = (res) => (res.x_kind === "agents" || res.x_kind === "time" ? "swarm" : "scaling");
export const Y_SCALE_OPTIONS = [
  { value: "", label: "Linear" },
  { value: "logit", label: "Logit" },
];
/** `?scale=logit` (and the older `?scale=logodds`) puts share scores on a logit y-axis. */
export const isLogitParam = (v) => v === "logit" || v === "logodds";
const PALETTE = ["#2452c7", "#d96b27", "#0f766e", "#7c3aed", "#dc2626", "#ca8a04", "#0891b2", "#64748b"];
const KIND = {
  swarm: { label: "Agent team / swarm", dash: null },
  independent: { label: "Best of k independent runs", dash: "5,4" },
  single: { label: "Single agent or one long run", dash: "1.5,3.5" },
};

export async function loadSwarmData() {
  const [meta, results, points] = await Promise.all([
    getMeta(SWARM_DATASET),
    loadCsv(SWARM_DATASET, "results.csv"),
    loadCsv(SWARM_DATASET, "points.csv", (p) => ({ ...p, x: Number(p.x), y: Number(p.y) })),
  ]);
  const byResult = new Map(results.map((r) => [r.result_id, { ...r, series: [] }]));
  for (const p of points) {
    const res = byResult.get(p.result_id);
    if (!res) continue;
    let s = res.series.find((q) => q.name === p.series);
    if (!s) res.series.push((s = { name: p.series, mark: p.mark, lab: p.lab, model: p.model, pts: [] }));
    s.pts.push({ ...p, series: s.name });
  }
  for (const res of byResult.values()) {
    const models = [...new Set(res.series.map((s) => s.model))];
    const keys = [...new Set(res.series.map((s) => (models.length > 1 ? s.model : s.name)))];
    for (const s of res.series) {
      s.pts.sort((a, b) => a.x - b.x || a.y - b.y);
      // a line that starts from a single agent and continues as a team is styled as a team
      const kinds = s.pts.map((p) => p.kind);
      s.kind = kinds.includes("swarm") ? "swarm" : kinds[0];
      s.color = PALETTE[keys.indexOf(models.length > 1 ? s.model : s.name) % PALETTE.length];
    }
    res.byModel = models.length > 1;
  }
  return { meta, results: [...byResult.values()] };
}

function fmtY(res) {
  return res.y_format === "pct"
    ? (v) => `${+v.toFixed(1)}%`
    : res.y_format === "share"
      ? (v) => `${+(v * 100).toFixed(1)}%`
      : res.y_format === "times"
        ? (v) => `${+v.toFixed(2)}×`
        : (v) => String(+v.toPrecision(3));
}

/**
 * Plot `spec`, with a darker rule at y = 0 when the (linear) y-axis reaches zero, so the baseline
 * stands out from the gridlines. The rule goes just above the grid (first mark), below the data,
 * and is added only when zero is already in the domain, so it never stretches the axis.
 */
export function plotWithZeroLine(spec, linear = true) {
  const plot = Plot.plot(spec);
  if (!linear) return plot;
  const [lo, hi] = plot.scale("y")?.domain ?? [];
  if (!(lo <= 0 && hi >= 0)) return plot;
  const theme = getPlotTheme();
  const [grid, ...rest] = spec.marks;
  return Plot.plot({ ...spec, marks: [grid, Plot.ruleY([0], { stroke: theme.ink, strokeOpacity: 0.6, strokeWidth: 1.1 }), ...rest] });
}

/** Divisor that puts a result's y on 0-1 when it is a bounded share (so a logit axis applies), else null. */
export function swarmShareScale(res) {
  const div = res.y_format === "pct" ? 100 : res.y_format === "share" ? 1 : null;
  if (!div) return null;
  // "share of a reference score" can pass 100%: not a bounded share, so it stays linear
  return res.series.every((s) => s.pts.every((p) => p.y >= 0 && p.y <= div)) ? div : null;
}

function swarmPlot(res, { width, height, compact, logOdds = false }) {
  const theme = getPlotTheme();
  const isLog = res.x_scale === "log";
  const prefix = /USD/.test(res.x_label) ? "$" : "";
  const all = res.series.flatMap((s) => s.pts);
  const xs = all.map((p) => p.x);
  const xDom = isLog ? [Math.min(...xs) / 1.18, Math.max(...xs) * 1.18] : [0, Math.max(...xs) * 1.04];
  // agent counts: tick the sizes that were actually run
  const sizes = [...new Set(xs)].sort((a, b) => a - b);
  const agentAxis = /^Agents/.test(res.x_label) || (isLog && sizes.length <= 6 && sizes.every(Number.isInteger));
  const agentTicks = sizes.length <= 8 ? sizes : [1, 2, 5, 10, 20, 40, 100].filter((t) => t >= sizes[0] && t <= sizes[sizes.length - 1]);
  const fy = fmtY(res);
  const div = logOdds ? swarmShareScale(res) : null;
  const lg = div ? logitAxis(all.map((p) => p.y / div), { compact }) : null;
  const yv = lg ? (p) => lg.y(p.y / div) : "y";
  const tip = (p) =>
    [
      p.series,
      `${res.x_label.replace(/ \(log scale[^)]*\)/, "").replace(", log scale)", ")")}: ${fmtQty(p.x, prefix)}`,
      `${res.y_label}: ${fy(p.y)}`,
      p.runs ? `Runs: ${Number(p.runs).toLocaleString("en-US")}` : null,
      p.basis === "derived" ? "Derived from the publisher’s per-run data" : "As published",
      p.note || null,
    ]
      .filter(Boolean)
      .join("\n");
  const marks = [Plot.gridY({ ticks: lg?.ticks, stroke: theme.grid, strokeOpacity: 0.65 })];
  if (res.y_format === "times") marks.push(Plot.ruleY([1], { stroke: theme.muted, strokeDasharray: "2,3", strokeOpacity: 0.6 }));
  for (const s of res.series) {
    const dash = KIND[s.kind]?.dash || undefined;
    const w = compact ? 1.5 : 2.2;
    if (s.mark === "dots") {
      marks.push(Plot.dot(s.pts, { x: "x", y: yv, r: compact ? 2.6 : 4.5, fill: s.color, fillOpacity: 0.85, stroke: theme.bg, strokeWidth: 0.8, tip: true, title: tip }));
      continue;
    }
    if (s.pts.length > 1) {
      marks.push(Plot.line(s.pts, { x: "x", y: yv, stroke: s.color, strokeWidth: w, strokeDasharray: dash, curve: s.mark === "step" ? "step-after" : "linear" }));
    }
    const dense = s.pts.length > 12 || s.mark === "step";
    marks.push(
      Plot.dot(s.pts, {
        x: "x",
        y: yv,
        r: dense ? (compact ? 1 : 2) : compact ? 2.4 : 4,
        fill: s.color,
        fillOpacity: dense ? 0.55 : 1,
        stroke: dense ? undefined : theme.bg,
        strokeWidth: dense ? undefined : 1,
        tip: true,
        title: tip,
      })
    );
  }
  return plotWithZeroLine({
    width,
    height,
    marginLeft: compact ? 44 : 64,
    marginRight: compact ? 12 : 20,
    marginTop: compact ? 10 : 16,
    marginBottom: compact ? 26 : 42,
    style: plotStyle(compact),
    x: {
      type: isLog ? "log" : "linear",
      domain: xDom,
      label: compact ? null : res.x_label,
      labelAnchor: "center",
      labelArrow: "none",
      ticks: agentAxis ? agentTicks : isLog ? logTicks(...xDom, compact ? 4 : 8) : compact ? 4 : undefined,
      tickFormat: agentAxis ? (v) => String(v) : isLog ? fmtLogTick(prefix) : undefined,
    },
    y: lg
      ? { domain: lg.domain, label: compact ? null : `${res.y_label} (logit scale)`, labelAnchor: "center", labelArrow: "none", ticks: lg.ticks, tickFormat: lg.fmt }
      : {
      label: compact ? null : res.y_label,
      labelAnchor: "center",
      labelArrow: "none",
      ticks: compact ? 4 : undefined,
      nice: true,
      zero: res.y_format === "pct" || res.y_format === "share",
      tickFormat: res.y_format === "pct" ? (v) => `${v}%` : res.y_format === "share" ? (v) => `${Math.round(v * 100)}%` : res.y_format === "times" ? (v) => `${v}×` : undefined,
    },
    marks,
  }, !lg);
}

function seriesSwatch(s) {
  if (s.mark === "dots") return { background: s.color };
  const dash = KIND[s.kind]?.dash;
  return dash
    ? { background: "transparent", borderTop: `2.5px ${s.kind === "single" ? "dotted" : "dashed"} ${s.color}`, width: "18px", height: "0", borderRadius: "0" }
    : { background: s.color, width: "18px", height: "3px", borderRadius: "2px" };
}

function seriesKey(res, { compact = false } = {}) {
  return el(
    "div",
    { class: "legend-row", style: compact ? { gap: "2px 10px", marginTop: "4px" } : {} },
    res.series.map((s) =>
      el(
        "span",
        compact ? { style: { display: "inline-flex", alignItems: "center", gap: "5px", fontSize: "10.5px", color: "var(--muted)" } } : { class: "legend-pill is-static" },
        el("span", { class: "swatch", style: { display: "inline-block", flexShrink: "0", width: "9px", height: "9px", borderRadius: "50%", ...seriesSwatch(s) } }),
        s.name
      )
    )
  );
}

/** Zoomed single-result view (?result=<id>). Returns false when the id is unknown. */
export function renderSwarmZoom(container, swarm, params) {
  const res = swarm?.results.find((r) => r.result_id === params.result);
  if (!res) return false;
  const state = { logOdds: isLogitParam(params.scale) };
  const scaleParam = () => (state.logOdds ? { scale: "logit" } : {});
  let redrawFn = () => {};
  const zoom = renderZoomFrame({
    title: res.title,
    subtitle: `${res.caption} ${res.caveat} Source: ${res.publisher}, “${res.source_title}” (${res.pub_date}).`,
    datasetId: SWARM_DATASET,
    provenance: swarmInputs(res.result_id),
    primaryFile: "points.csv",
    meta: { ...swarm.meta, unit: res.benchmark },
    sources: [{ name: res.publisher, url: res.source_url }],
    legendNode: seriesKey(res),
    backAction: { label: resultTab(res) === "swarm" ? "All swarm-scaling results" : "All inference-scaling results", onClick: () => navigate("benchmarks", resultTab(res), scaleParam()) },
    footnote: `published ${res.pub_date}`,
    controls: swarmShareScale(res)
      ? [
          segmentedControl("Y-axis", Y_SCALE_OPTIONS, state.logOdds ? "logit" : "", (v) => {
            state.logOdds = v === "logit";
            replaceParams({ result: res.result_id, ...scaleParam() });
            redrawFn();
          }),
        ]
      : [],
    renderPlot: (width) => swarmPlot(res, { width, height: 480, compact: false, logOdds: state.logOdds }),
  });
  redrawFn = zoom.redraw;
  container.appendChild(zoom.element);
  return true;
}

/** Facet groups of the published results that belong on `tab`, one group per publisher. */
export function renderSwarmSection(host, swarm, { logOdds = false, tab = "scaling" } = {}) {
  if (!swarm) return;
  const results = swarm.results.filter((r) => resultTab(r) === tab);
  const groups = [...new Set(results.map((r) => r.group))];
  const nPts = results.reduce((n, r) => n + r.series.reduce((m, s) => m + s.pts.length, 0), 0);
  const lines = "solid lines are agent teams, dashed lines the best of k independent runs, dotted lines a single agent or one long run. Axes and tasks differ between cards, so compare shapes within a card, not levels across them.";
  host.append(
    // wrapper keeps the paragraph on its own row (sibling facet groups flow as a flex row)
    el("div", {}, el(
      "p",
      { class: "figure-caption", style: { margin: "2px 0 10px", maxWidth: "110ch" } },
      el("strong", {}, tab === "swarm" ? "Agent teams and swarms, by number of agents. " : "Published results, by spend or tokens. "),
      tab === "swarm"
        ? `${results.length} published comparisons (${nPts} points) of what more agents on one task buy, with the number of agents on the x-axis (one chart uses the teams’ elapsed hours), each with its own baseline where the source gives one: `
        : `${results.length} published charts (${nPts} points) of score against dollars or tokens spent on one task, comparing ways to spend the same budget where the source gives them: `,
      lines,
      " ",
      el("a", { href: `#benchmarks/${tab === "swarm" ? "scaling" : "swarm"}${logOdds ? "?scale=logit" : ""}` }, tab === "swarm" ? "Charts with spend or tokens on the x-axis are on Inference Scaling →" : "Charts with the number of agents on the x-axis are on Swarm Scaling →")
    ))
  );
  for (const g of groups) {
    const rs = results.filter((r) => r.group === g);
    host.appendChild(
      renderFacetGroup({
        title: g,
        subtitle: [...new Set(rs.map((r) => `${r.source_title} (${r.pub_date})`))].join(" · "),
        gridClass: "facet-grid-3",
        items: rs.map((res) => {
          const card = renderFacetCard({
            title: res.title.split(" — ")[0],
            subtitle: res.title.includes(" — ") ? res.title.split(" — ").slice(1).join(" — ") : res.benchmark,
            badge: res.series.some((s) => s.pts.some((p) => p.basis === "derived")) ? "derived" : "",
            badgeTone: "placeholder",
            footerLeft: `${res.x_scale === "log" ? "log x" : "linear x"}${logOdds && swarmShareScale(res) ? " · logit y" : ""}`,
            footerRight: "Zoom →",
            onClick: () => navigate("benchmarks", tab, { result: res.result_id, ...(logOdds ? { scale: "logit" } : {}) }),
            renderPlot: (width) => swarmPlot(res, { width, height: 170, compact: true, logOdds }),
          });
          if (res.series.length <= 10) card.querySelector(".facet-plot")?.after(seriesKey(res, { compact: true }));
          return card;
        }),
      })
    );
  }
  host.append(
    notes([
      [
        "Reading these.",
        "“Derived” cards are computed here from the publisher’s per-run files rather than copied from a published series (Epoch’s figures have no data download; Paradigm 3 publishes runs, not means). Anthropic’s and OpenAI’s results are self-reported on their own models. The sources do not agree: Epoch and Anthropic report gains that keep rising with team size, METR finds no clean relationship between uplift and swarm size, and Paradigm 3 finds teams roughly match or trail a single agent given the same token budget.",
      ],
    ])
  );
}

/** One "Y-axis: Linear | Logit" bar with its explanation. */
export function yScaleBar(logOdds, onChange) {
  return el(
    "div",
    { class: "zoom-chrome", style: { margin: "4px 0 10px" } },
    el(
      "div",
      { class: "zoom-chrome-left" },
      segmentedControl("Y-axis", Y_SCALE_OPTIONS, logOdds ? "logit" : "", (v) => onChange(v === "logit")),
      el("span", { class: "figure-caption" }, "Logit spreads out scores near 0% and 100%; tick labels stay raw percentages. Charts whose score is not a share of 100% stay linear.")
    )
  );
}

/** Benchmarks → "Swarm Scaling": published results with the number of agents on the x-axis. */
export async function renderSwarmScalingTab(container, params) {
  const swarm = await loadSwarmData();
  if (params.result && renderSwarmZoom(container, swarm, params)) return;
  const state = { logOdds: isLogitParam(params.scale) };
  const host = el("div", {});
  const draw = () => {
    host.replaceChildren();
    renderSwarmSection(host, swarm, { logOdds: state.logOdds, tab: "swarm" });
  };
  container.append(
    yScaleBar(state.logOdds, (on) => {
      state.logOdds = on;
      replaceParams(on ? { scale: "logit" } : {});
      draw();
    }),
    host,
    renderLineageDrawer(swarm.meta, SWARM_DATASET)
  );
  draw();
}
