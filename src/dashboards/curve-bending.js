import { curveInputs } from "../series-sources.js";
import { renderForecastErrorTab } from "./forecast-error.js";
import { renderPredictionErrorTab } from "./prediction-error.js";
import { renderHistoricalDiscoveriesTab } from "./historical-discoveries.js";
import { renderLabRdTab } from "./lab-rd.js";
import * as Plot from "@observablehq/plot";
import {
  checkboxControl,
  el,
  renderFacetCard,
  renderFacetGroup,
  renderInclusionBox,
  renderLineageDrawer,
  renderZoomFrame,
  segmentedControl,
} from "../components.js";
import { getMeta, loadCsv } from "../data.js";
import { navigate, replaceParams } from "../router.js";
import { SERIES_COLORS, getPlotTheme, parseQuarterToDate, plotStyle } from "../theme.js";

let cachedForecastPanel = null;
async function loadForecastPanelOverview() {
  if (cachedForecastPanel) return cachedForecastPanel;
  const numOpt = (v) => (v === "" || v === null || v === undefined ? NaN : Number(v));
  const [meta, seriesRows, ptRows] = await Promise.all([
    getMeta("forecast-error-panel"),
    loadCsv("forecast-error-panel", "series.csv", (r) => ({
      slug: r.slug,
      short: r.short,
      title: r.title,
      about: r.about,
      metric: r.metric,
      cadence: r.cadence,
      first: r.first,
      last: r.last,
      included: r.included === "True",
      slope: numOpt(r.slope_pct_yr),
      dev: numOpt(r.dev_pct),
    })),
    loadCsv("forecast-error-panel", "points.csv", (r) => ({
      slug: r.slug,
      t: Number(r.t),
      period: r.period,
      y: Number(r.y),
      provisional: r.flag === "provisional",
    })),
  ]);
  const bySlug = new Map();
  for (const p of ptRows) {
    if (!bySlug.has(p.slug)) bySlug.set(p.slug, []);
    bySlug.get(p.slug).push(p);
  }
  const metaBySlug = new Map(seriesRows.map((s) => [s.slug, s]));
  cachedForecastPanel = { meta, seriesRows, metaBySlug, bySlug };
  return cachedForecastPanel;
}

let cachedPredictionPanel = null;
async function loadPredictionPanelOverview() {
  if (cachedPredictionPanel) return cachedPredictionPanel;
  const numOpt = (v) => (v === "" || v === null || v === undefined ? NaN : Number(v));
  const [meta, seriesRows, ptRows] = await Promise.all([
    getMeta("prediction-error-panel"),
    loadCsv("prediction-error-panel", "series.csv", (r) => ({
      slug: r.slug,
      short: r.short,
      title: r.title,
      about: r.about,
      metric: r.metric,
      transform: r.transform,
      first: r.first,
      last: r.last,
      included: r.included === "True",
      accel: numOpt(r.accel),
    })),
    loadCsv("prediction-error-panel", "points.csv", (r) => ({
      slug: r.slug,
      date: new Date(r.date + "T00:00:00Z"),
      dateStr: r.date,
      model: r.model,
      lab: r.lab,
      y: Number(r.y),
      record: r.record === "True",
      released: r.released === "True",
    })),
  ]);
  const bySlug = new Map();
  for (const p of ptRows) {
    if (!bySlug.has(p.slug)) bySlug.set(p.slug, []);
    bySlug.get(p.slug).push(p);
  }
  const metaBySlug = new Map(seriesRows.map((s) => [s.slug, s]));
  cachedPredictionPanel = { meta, seriesRows, metaBySlug, bySlug };
  return cachedPredictionPanel;
}

const discoveryBundles = new Map();
async function loadDiscoveryBundle(id = "curve-bending-series") {
  if (discoveryBundles.has(id)) return discoveryBundles.get(id);
  const [meta, smetaRows, ptRows] = await Promise.all([
    getMeta(id),
    loadCsv(id, "series_meta.csv"),
    loadCsv(id, "points.csv", (r) => ({
      slug: r.slug,
      category: r.category,
      subseries: r.subseries,
      date: r.date || "",
      year: Number(r.year_dec),
      value: Number(r.value),
      status: r.status || "confirmed",
      note: r.note || "",
    })),
  ]);
  const bySlug = new Map();
  for (const p of ptRows) {
    if (!bySlug.has(p.slug)) bySlug.set(p.slug, []);
    bySlug.get(p.slug).push(p);
  }
  const metaBySlug = new Map(smetaRows.map((m) => [m.slug, m]));
  const bundle = { meta, smetaRows, metaBySlug, bySlug };
  discoveryBundles.set(id, bundle);
  return bundle;
}

let cachedTaoBounds = null;
async function loadTaoBoundsBundle() {
  if (cachedTaoBounds) return cachedTaoBounds;
  const numOpt = (v) => (v === "" || v === null || v === undefined ? NaN : Number(v));
  const [meta, seriesRows, boundRows] = await Promise.all([
    getMeta("math-bounds-tao"),
    loadCsv("math-bounds-tao", "series_meta.csv", (r) => ({
      constant_id: r.constant_id,
      title: r.title,
      subtitle: r.subtitle,
      side: r.side,
      better: r.better,
      n_verified: Number(r.n_verified),
      n_lower_verified: Number(r.n_lower_verified || 0),
      n_upper_verified: Number(r.n_upper_verified || 0),
      n_starred: Number(r.n_starred),
      first_year: Number(r.first_year),
      latest_verified_year: Number(r.latest_verified_year),
      latest_verified_value: numOpt(r.latest_verified_value),
      latest_all_year: Number(r.latest_all_year),
      latest_all_value: numOpt(r.latest_all_value),
      lower_verified: numOpt(r.lower_verified),
      upper_verified: numOpt(r.upper_verified),
      lower_all: numOpt(r.lower_all),
      upper_all: numOpt(r.upper_all),
      has_both_sides: r.has_both_sides === "true",
      use_log_y: r.use_log_y === "true",
      tao_url: r.tao_url,
    })),
    loadCsv("math-bounds-tao", "bounds.csv", (r) => {
      const intYear = r.year === "" ? NaN : Number(r.year);
      const ydec = r.year_dec === "" || r.year_dec === undefined ? intYear : Number(r.year_dec);
      return {
        constant_id: r.constant_id,
        side: r.side || "upper",
        year: ydec,
        int_year: intYear,
        date: r.date || (r.year ? String(r.year) : ""),
        value: Number(r.value),
        is_starred: r.is_starred === "true",
        is_trivial: r.is_trivial === "true",
        reference: r.reference || "",
      };
    }),
  ]);
  const byId = new Map();
  for (const b of boundRows) {
    if (!byId.has(b.constant_id)) byId.set(b.constant_id, []);
    byId.get(b.constant_id).push(b);
  }
  const metaById = new Map(seriesRows.map((m) => [m.constant_id, m]));
  cachedTaoBounds = { meta, seriesRows, metaById, byId };
  return cachedTaoBounds;
}


function fmtCompactVal(v) {
  if (!Number.isFinite(v)) return "—";
  const av = Math.abs(v);
  if (av >= 1e9) return `${Number((v / 1e9).toFixed(1))}B`;
  if (av >= 1e6) return `${Number((v / 1e6).toFixed(1))}M`;
  if (av >= 1e4) return `${Math.round(v / 1e3)}K`;
  if (av >= 1e3) return `${Number((v / 1e3).toFixed(1))}K`;
  if (av >= 10) return `${Number(v.toFixed(1))}`;
  if (av >= 0.1) return `${Number(v.toFixed(3))}`;
  return `${Number(v.toFixed(5))}`;
}

const CUT_DATE_2026 = new Date("2026-01-01T00:00:00Z");
// Anchor the right edge to the dataset snapshot date (rather than live Date.now()) so axes and the
// 2026+ ribbon do not drift into empty 2027 whitespace when the calendar rolls over.
const NOW_DATE_2026 = new Date("2026-12-20T00:00:00Z");
function parseAsOfDate(asOf, fallback = NOW_DATE_2026) {
  const d = asOf ? new Date(`${asOf}T00:00:00Z`) : null;
  return d && !Number.isNaN(d.getTime()) ? d : fallback;
}
function dateToYearDec(d) {
  const yr = d.getUTCFullYear();
  const start = Date.UTC(yr, 0, 1);
  const end = Date.UTC(yr + 1, 0, 1);
  return yr + (d.getTime() - start) / (end - start);
}
const CUT_YEAR_2026 = 2026;
const NOW_YEAR_2026 = dateToYearDec(NOW_DATE_2026);
const COLOR_2026 = SERIES_COLORS.ai; // #dc2626
const COLOR_UPPER_BOUND = "#2563eb";
const COLOR_LOWER_BOUND = "#0f766e";

/**
 * Extend a plot's x-domain right edge through NOW_DATE_2026 / NOW_YEAR_2026
 * so every Curve-Bending plot consistently runs up to the snapshot date with
 * the highlighted 2026+ RHS ribbon.
 */
function computeXDomainToNow(xs, isDate) {
  const nums = xs.map((x) => (isDate ? (x instanceof Date ? x.getTime() : NaN) : Number(x))).filter(Number.isFinite);
  if (!nums.length) return isDate ? [CUT_DATE_2026, NOW_DATE_2026] : [CUT_YEAR_2026, NOW_YEAR_2026];
  const minX = Math.min(...nums);
  const maxX = Math.max(...nums);
  const nowNum = isDate ? NOW_DATE_2026.getTime() : NOW_YEAR_2026;
  const hiNum = Math.max(maxX, nowNum);
  return isDate ? [new Date(minX), new Date(hiNum)] : [minX, hiNum];
}

/**
 * Split a sorted {x, y} series at the 2026 boundary so pre-2026 renders in
 * primary blue and 2026-onwards renders in highlighted crimson with no gap.
 */
function splitSeriesAt2026(points, isDate, curveType = "linear") {
  const cut = isDate ? CUT_DATE_2026.getTime() : CUT_YEAR_2026;
  const xNum = (p) => (isDate ? p.x.getTime() : p.x);
  const sorted = [...points]
    .filter((p) => p.x != null && Number.isFinite(p.y))
    .sort((a, b) => xNum(a) - xNum(b));

  const pre = [];
  const post = [];
  for (const p of sorted) {
    if (xNum(p) < cut) pre.push(p);
    else post.push(p);
  }

  let preLine = pre;
  let postLine = post;
  if (pre.length && post.length) {
    const p0 = pre[pre.length - 1];
    const p1 = post[0];
    const x0 = xNum(p0);
    const x1 = xNum(p1);
    let yBridge = p0.y;
    if (curveType !== "step-after" && x1 > x0) {
      const t = (cut - x0) / (x1 - x0);
      yBridge = p0.y + t * (p1.y - p0.y);
    }
    const bridge = { x: isDate ? CUT_DATE_2026 : CUT_YEAR_2026, y: yBridge };
    preLine = [...pre, bridge];
    postLine = [bridge, ...post];
  }
  return { sorted, pre, post, preLine, postLine };
}

/**
 * Shared 2026-onwards RHS ribbon + dashed boundary rule for every compact facet
 * card and zoomed Curve-Bending plot — ALWAYS drawn through NOW even when no
 * 2026 contributions exist.
 */
function build2026Marks(points, isDate) {
  const cut = isDate ? CUT_DATE_2026.getTime() : CUT_YEAR_2026;
  const nowNum = isDate ? NOW_DATE_2026.getTime() : NOW_YEAR_2026;
  const xs = (points || [])
    .map((p) => (isDate ? (p.x instanceof Date ? p.x.getTime() : NaN) : Number(p.x)))
    .filter(Number.isFinite);
  const minX = xs.length ? Math.min(...xs) : cut;
  const maxX = xs.length ? Math.max(...xs, nowNum) : nowNum;
  const xStart = minX >= cut ? (isDate ? new Date(minX) : minX) : isDate ? CUT_DATE_2026 : CUT_YEAR_2026;
  const xEnd = isDate ? new Date(maxX) : maxX;
  const marks = [
    Plot.rectX([{ x1: xStart, x2: xEnd }], {
      x1: "x1",
      x2: "x2",
      fill: COLOR_2026,
      fillOpacity: 0.16,
    }),
  ];
  if (minX < cut) {
    marks.push(
      Plot.ruleX([isDate ? CUT_DATE_2026 : CUT_YEAR_2026], {
        stroke: COLOR_2026,
        strokeOpacity: 0.65,
        strokeDasharray: "3,3",
        strokeWidth: 1.25,
      })
    );
  }
  return marks;
}

/**
 * Exact unified small-multiple visual used across every Curve-Bending overview
 * card (and discovery facet cards): clean line + dots (no area fill), pre-2026
 * blue, 2026-onwards shaded ribbon on RHS + crimson highlight, and dashed line
 * with hollow circles for serious unconfirmed extensions.
 */
function yearDecToDate(y) {
  const yr = Math.floor(y);
  const start = Date.UTC(yr, 0, 1);
  const end = Date.UTC(yr + 1, 0, 1);
  return new Date(start + (y - yr) * (end - start));
}

function fmtYearDecLabel(y) {
  if (!Number.isFinite(y)) return "—";
  const yr = Math.floor(y);
  const frac = y - yr;
  if (frac < 0.002) return String(yr);
  return yearDecToDate(y).toISOString().slice(0, 10);
}

function renderUnifiedFacetPlot({
  width,
  points,
  unconfirmedPoints = [],
  isDate = false,
  curveType = "linear",
  yType = "linear",
  yReverse = false,
  yDomain = undefined,
  yTickFormat = fmtCompactVal,
  refLine = null,
  xMin = null, // optional shared left edge (year), so sibling cards start at the same date
}) {
  const theme = getPlotTheme();
  let useDate = isDate;
  let normPts = points;
  let normUnconf = unconfirmedPoints || [];
  if (!isDate && (points.length || normUnconf.length)) {
    const xs = [...points, ...normUnconf].map((p) => p.x).filter(Number.isFinite);
    if (xs.length && Math.max(...xs) - Math.min(...xs) < 2) {
      useDate = true;
      normPts = points.map((p) => ({ ...p, x: yearDecToDate(p.x) }));
      normUnconf = normUnconf.map((p) => ({ ...p, x: yearDecToDate(p.x) }));
    }
  }
  const { sorted, pre, post, preLine, postLine } = splitSeriesAt2026(normPts, useDate, curveType);
  const xNum = (p) => (useDate ? p.x.getTime() : p.x);
  const sortedUnconf = [...normUnconf]
    .filter((p) => p.x != null && Number.isFinite(p.y))
    .sort((a, b) => xNum(a) - xNum(b));

  const allPtsForDom = [...sorted, ...sortedUnconf];
  const xDom = computeXDomainToNow(allPtsForDom.map((p) => p.x), useDate);
  if (xMin != null) xDom[0] = useDate ? yearDecToDate(xMin) : xMin;
  const bg2026 = build2026Marks(allPtsForDom, useDate);
  const showPreDots = sorted.length <= 45 && pre.length > 0;
  const showPostDots = post.length > 0 && post.length <= 30;
  const lastPostDot = post.length > 30 ? [post[post.length - 1]] : [];

  const nowVal = useDate ? NOW_DATE_2026 : NOW_YEAR_2026;
  const nowNum = useDate ? NOW_DATE_2026.getTime() : NOW_YEAR_2026;
  const lastPt = sorted[sorted.length - 1];
  const lastX = lastPt ? xNum(lastPt) : NaN;

  // Carry confirmed standing-record step-after curves horizontally through NOW
  const carryLine =
    curveType === "step-after" && lastPt && lastX < nowNum
      ? [
          { x: lastPt.x, y: lastPt.y },
          { x: nowVal, y: lastPt.y },
        ]
      : null;

  // Unconfirmed extension path anchored cleanly at the first unconfirmed step (without overlapping confirmed pre-history)
  let unconfLine = [];
  if (sortedUnconf.length) {
    if (lastPt) {
      const firstUnconfX = xNum(sortedUnconf[0]);
      const anchor = [...sorted].reverse().find((p) => xNum(p) <= firstUnconfX) || lastPt;
      unconfLine.push({
        x: curveType === "step-after" ? sortedUnconf[0].x : anchor.x,
        y: anchor.y,
      });
    }
    for (const u of sortedUnconf) unconfLine.push({ x: u.x, y: u.y });
    const lastU = sortedUnconf[sortedUnconf.length - 1];
    if (curveType === "step-after" && xNum(lastU) < nowNum) {
      unconfLine.push({ x: nowVal, y: lastU.y });
    }
  }

  const yCfg = {
    type: yType,
    reverse: yReverse,
    label: null,
    ticks: 4,
    tickFormat: yTickFormat,
    grid: true,
  };
  if (yDomain) yCfg.domain = yDomain;
  else if (allPtsForDom.length) {
    const ys = allPtsForDom.map((p) => p.y).filter(Number.isFinite);
    const minY = Math.min(...ys);
    const maxY = Math.max(...ys);
    if (minY === maxY) {
      if (yType === "log" && minY > 0) {
        yCfg.domain = [minY * 0.5, maxY * 2];
      } else {
        const pad = Math.max(Math.abs(minY) * 0.25, 1);
        yCfg.domain = [Math.max(0, minY - pad), maxY + pad];
      }
    }
  }

  const isPostPt = (d) => (useDate ? d.x >= CUT_DATE_2026 : d.x >= CUT_YEAR_2026);
  const defaultTip = (d) => {
    const xLabel = useDate && d.x instanceof Date ? d.x.toISOString().slice(0, 10) : fmtYearDecLabel(d.x);
    return `Date: ${xLabel}\nValue: ${yTickFormat ? yTickFormat(d.y) : fmtCompactVal(d.y)}`;
  };
  const hoverPts = [...sorted, ...sortedUnconf].sort((a, b) => xNum(a) - xNum(b));

  return Plot.plot({
    width,
    height: 155,
    marginLeft: 44,
    marginRight: 10,
    marginTop: 10,
    marginBottom: 26,
    style: plotStyle(true),
    x: useDate
      ? { type: "utc", domain: xDom, label: null, ticks: 4 }
      : { domain: xDom, label: null, tickFormat: (d) => String(Math.round(d)), ticks: 4 },
    y: yCfg,
    marks: [
      ...bg2026,
      refLine !== null
        ? Plot.ruleY([refLine], { stroke: theme.muted, strokeDasharray: "3,3", strokeWidth: 1.25 })
        : null,
      preLine.length > 1
        ? Plot.line(preLine, {
            x: "x",
            y: "y",
            stroke: SERIES_COLORS.primary,
            strokeWidth: 1.85,
            curve: curveType,
          })
        : null,
      postLine.length > 1
        ? Plot.line(postLine, {
            x: "x",
            y: "y",
            stroke: COLOR_2026,
            strokeWidth: 2.35,
            curve: curveType,
          })
        : null,
      carryLine
        ? Plot.line(carryLine, {
            x: "x",
            y: "y",
            stroke: post.length ? COLOR_2026 : SERIES_COLORS.primary,
            strokeWidth: post.length ? 2.1 : 1.55,
            strokeOpacity: sortedUnconf.length ? 0.35 : post.length ? 0.85 : 0.72,
            strokeDasharray: sortedUnconf.length ? "2,2" : post.length ? null : "3,2",
          })
        : null,
      unconfLine.length > 1
        ? Plot.line(unconfLine, {
            x: "x",
            y: "y",
            stroke: COLOR_2026,
            strokeWidth: 2.0,
            strokeDasharray: "4,3",
            curve: curveType,
          })
        : null,
      showPreDots
        ? Plot.dot(pre, { x: "x", y: "y", fill: SERIES_COLORS.primary, r: 2.1 })
        : null,
      showPostDots
        ? Plot.dot(post, { x: "x", y: "y", fill: COLOR_2026, r: 2.6 })
        : null,
      lastPostDot.length
        ? Plot.dot(lastPostDot, { x: "x", y: "y", fill: COLOR_2026, r: 2.8 })
        : null,
      sortedUnconf.length
        ? Plot.dot(sortedUnconf, {
            x: "x",
            y: "y",
            fill: theme.bg,
            stroke: COLOR_2026,
            strokeWidth: 1.8,
            r: 3.1,
          })
        : null,
      hoverPts.length
        ? Plot.dot(
            hoverPts,
            Plot.pointerX({
              x: "x",
              y: "y",
              r: 4.3,
              fill: theme.bg,
              stroke: (d) => (d.unconfirmed || isPostPt(d) ? COLOR_2026 : SERIES_COLORS.primary),
              strokeWidth: 1.8,
            })
          )
        : null,
      hoverPts.length
        ? Plot.tip(
            hoverPts,
            Plot.pointerX({
              x: "x",
              y: "y",
              title: (d) => d.tip || defaultTip(d),
            })
          )
        : null,
    ].filter(Boolean),
  });
}

/**
 * Stock -> flow for cumulative "counts" series: first differences on the series' own
 * reporting grid (quarterly or monthly, inferred from the median spacing). Periods the
 * source skipped because nothing was added become explicit zeros, and a short final
 * period (data cut mid-quarter / mid-month) is flagged `partial` so it is never read as a drop.
 */
function computeDiscoveryFlows(pts) {
  const sorted = [...pts].filter((p) => Number.isFinite(p.year) && Number.isFinite(p.value)).sort((a, b) => a.year - b.year);
  if (sorted.length < 3) return { flows: [], step: NaN, unit: "period" };
  const gaps = sorted.slice(1).map((p, i) => p.year - sorted[i].year).sort((a, b) => a - b);
  const step = gaps[Math.floor(gaps.length / 2)];
  const unit = Math.abs(step - 0.25) < 0.03 ? "quarter" : Math.abs(step - 1 / 12) < 0.01 ? "month" : Math.abs(step - 1) < 0.1 ? "year" : "period";
  const flows = [];
  for (let i = 1; i < sorted.length; i++) {
    const prev = sorted[i - 1];
    const cur = sorted[i];
    const gap = cur.year - prev.year;
    const n = Math.round(gap / step);
    for (let k = 1; k < n; k++) {
      const y = prev.year + k * step;
      flows.push({ ...cur, year: y, date: fmtYearDecLabel(y), value: 0, cum: prev.value, partial: false });
    }
    const isPartial = i === sorted.length - 1 && (gap < step * 0.9 || cur.status === "provisional");
    flows.push({
      ...cur,
      // Year-end stocks are dated in December. Center complete annual flows at mid-year and keep
      // partial 2026 counts inside the 2026+ ribbon rather than on the x = 2026 boundary line.
      year:
        unit === "year" && cur.category === "discoveries"
          ? isPartial
            ? Math.max(Math.floor(cur.year) + 0.5, cur.year)
            : Math.floor(cur.year) + 0.5
          : cur.year,
      date: cur.date || fmtYearDecLabel(cur.year),
      value: cur.value - prev.value,
      cum: cur.value,
      partial: isPartial,
    });
  }
  return { flows, step, unit };
}

/** "NVD-published CVEs: cumulative" -> "NVD-published CVEs: per quarter" etc. */
function flowTitle(title, unit) {
  const t = title.replace(/\bcumulative\s*/i, "").replace(/[:\s]+$/, "");
  return /:/.test(t) ? `${t} per ${unit}` : `${t}: per ${unit}`;
}
function flowYLabel(ylabel, unit) {
  const base = (ylabel || "Count").replace(/\s+to date$/i, "");
  return `${base} per ${unit}`;
}

function mineralNote(point) {
  return point.slug === "sci-minerals" && point.note ? `\n${point.note}` : "";
}

function makeDiscoveryFlowCard(smeta, pts, tabId, opts = {}) {
  const primarySub = pts[0]?.subseries || "primary";
  const { flows, unit } = computeDiscoveryFlows(pts.filter((p) => p.subseries === primarySub && p.status !== "unconfirmed"));
  const complete = flows.filter((f) => !f.partial);
  const partial = flows.filter((f) => f.partial);
  const lastFull = complete[complete.length - 1];
  const median = opts.baseline?.(flows);
  const fmt = opts.formatValue || fmtCompactVal;
  const cardTitle = flowTitle(smeta.title, unit);
  const yLab = flowYLabel(smeta.ylabel, unit);
  const tipFor = (f) =>
    `${cardTitle}\n${unit[0].toUpperCase()}${unit.slice(1)} to ${f.date}${f.partial ? " (partial, still filling)" : ""}\n${yLab}: +${fmt(f.value)}\nCumulative: ${fmt(f.cum)}${mineralNote(f)}${smeta.source_label ? `\nSource: ${smeta.source_label}` : ""}`;
  return renderFacetCard({
    title: cardTitle,
    subtitle: opts.subtitle || `New events per ${unit} (first difference of the cumulative count)`,
    badge: lastFull
      ? median != null || opts.historical
        ? `${lastFull.date.slice(0, 4)} · +${fmt(lastFull.value)}`
        : `+${fmt(lastFull.value)} / ${unit}`
      : "live",
    badgeTone: opts.historical ? "warn" : "live",
    footerLeft: opts.historical ? "Historical · no 2026 comparison" : median != null && partial.length
      ? `Median ${fmt(median)} · +${fmt(partial[0].value)} to ${partial[0].date}`
      : partial.length ? `flow per ${unit} · hollow = partial ${unit}` : `flow per ${unit}`,
    footerRight: "Zoom →",
    onClick: () => navigate("curve-bending", tabId, { series: smeta.slug, view: "flow" }),
    renderPlot: (width) =>
      renderUnifiedFacetPlot({
        width,
        points: complete.map((f) => ({ x: f.year, y: f.value, tip: tipFor(f) })),
        unconfirmedPoints: partial.map((f) => ({ x: f.year, y: f.value, unconfirmed: true, tip: tipFor(f) })),
        isDate: false,
        curveType: "linear",
        yDomain: [0, Math.max(1, ...flows.map((f) => f.value)) * 1.05],
        refLine: median ?? null,
        xMin: opts.xMin,
      }),
  });
}

/* ------------------------------------------------------------------------
 * Cyber severity split (/datasets/cyber-severity/): the same seven ledgers
 * counted per period and severity level. `sev` URL param: split | critical |
 * high | medium | low (absent = all severities, the original series).
 * ---------------------------------------------------------------------- */
const SEV_LEVELS = ["Critical", "High", "Medium", "Low", "Unrated"];
// Deliberately no red: crimson is reserved for the 2026+ highlight.
const SEV_COLORS = { Critical: "#6d28d9", High: "#c2410c", Medium: "#ca8a04", Low: "#0f766e", Unrated: "#94a3b8" };
const SEV_OPTIONS = [
  { value: "all", label: "All" },
  { value: "split", label: "By level" },
  { value: "critical", label: "Critical" },
  { value: "high", label: "High" },
  { value: "medium", label: "Medium" },
  { value: "low", label: "Low" },
];
function parseSev(v) {
  return ["split", "critical", "high", "medium", "low"].includes(v) ? v : "all";
}
function sevLevelName(sel) {
  return sel[0].toUpperCase() + sel.slice(1);
}

let cachedCyberSeverity = null;
async function loadCyberSeverity() {
  if (cachedCyberSeverity) return cachedCyberSeverity;
  const [meta, infoRows, rows] = await Promise.all([
    getMeta("cyber-severity"),
    loadCsv("cyber-severity", "series.csv"),
    loadCsv("cyber-severity", "data.csv", (r) => ({
      slug: r.slug,
      period: r.period,
      year: Number(r.year_dec),
      partial: r.partial === "yes",
      severity: r.severity,
      count: Number(r.count),
    })),
  ]);
  const bySlug = new Map();
  for (const info of infoRows) {
    bySlug.set(info.slug, { info, unit: info.unit, levels: info.levels.split("|").filter(Boolean), byLevel: new Map() });
  }
  for (const r of rows) {
    const sv = bySlug.get(r.slug);
    if (!sv) continue;
    if (!sv.byLevel.has(r.severity)) sv.byLevel.set(r.severity, []);
    const arr = sv.byLevel.get(r.severity);
    const prevCum = arr.length ? arr[arr.length - 1].cum : 0;
    arr.push({ year: r.year, date: r.period, value: r.count, cum: prevCum + r.count, partial: r.partial, level: r.severity });
  }
  cachedCyberSeverity = { meta, bySlug };
  return cachedCyberSeverity;
}

function sevSeriesTitle(sv, view) {
  return `${sv.info.title}: ${view === "flow" ? `per ${sv.unit}` : "cumulative"}`;
}

/** Each level rebased so its 2025 level = 100 (flow: mean 2025 period; stock: end-2025 cumulative). */
function sevIndexBase(pts, view) {
  const y25 = pts.filter((p) => p.date.startsWith("2025"));
  if (!y25.length) return NaN;
  const base = view === "flow" ? y25.reduce((a, p) => a + p.value, 0) / y25.length : y25[y25.length - 1].cum;
  return base > 0 ? base : NaN;
}

/** One line per severity level, shared by the compact cards and the zoomed view. */
function renderSeverityPlot({ width, compact = false, sv, levels, view, indexed = false }) {
  const theme = getPlotTheme();
  const isFlow = view === "flow";
  const unitCap = sv.unit[0].toUpperCase() + sv.unit.slice(1);
  const series = [];
  for (const lv of levels) {
    const raw = sv.byLevel.get(lv) || [];
    const base = indexed ? sevIndexBase(raw, view) : 1;
    if (!raw.length || !Number.isFinite(base)) continue;
    const pts = raw.map((p) => ({ ...p, y: ((isFlow ? p.value : p.cum) / base) * (indexed ? 100 : 1) }));
    series.push({ lv, pts, solid: isFlow ? pts.filter((p) => !p.partial) : pts, tail: isFlow ? pts.filter((p) => p.partial) : [] });
  }
  const all = series.flatMap((s) => s.pts);
  const xs = all.map((p) => p.year);
  const xDom = computeXDomainToNow(xs, false);
  const span = xDom[1] - xDom[0];
  const stepYears = Math.max(1, Math.ceil(span / (compact ? 5 : 12)));
  const xTicks = [];
  for (let y = Math.ceil(xDom[0] / stepYears) * stepYears; y <= xDom[1]; y += stepYears) xTicks.push(y);
  const yMax = Math.max(1, ...all.map((p) => p.y));
  const yLabel = indexed
    ? `${isFlow ? `Per ${sv.unit}` : "Cumulative"}, each level indexed to 2025 = 100`
    : isFlow
      ? `Disclosures per ${sv.unit}`
      : "Cumulative disclosures";
  const fmtY = (v) => (indexed ? String(Math.round(v)) : fmtCompactVal(v));
  const tipFor = (d) =>
    `${sv.info.title} · ${d.level}\n${unitCap} ${d.date}${d.partial ? " (partial, still filling)" : ""}\nIn ${sv.unit}: +${fmtCompactVal(d.value)}\nCumulative: ${fmtCompactVal(d.cum)}${indexed ? `\nIndex (2025 = 100): ${Math.round(d.y)}` : ""}`;
  const showDots = !compact && series.length && series[0].pts.length <= 80;

  return Plot.plot({
    width,
    height: compact ? 155 : 410,
    marginLeft: compact ? 44 : 64,
    marginRight: compact ? 10 : 24,
    marginTop: compact ? 10 : 18,
    marginBottom: compact ? 26 : 40,
    style: plotStyle(compact),
    x: {
      domain: xDom,
      ticks: xTicks,
      tickFormat: (d) => String(Math.round(d)),
      label: compact ? null : "Year",
      labelAnchor: "center",
      grid: !compact,
    },
    y: {
      domain: [0, yMax * 1.05],
      label: compact ? null : yLabel,
      labelAnchor: "center",
      ticks: compact ? 4 : undefined,
      tickFormat: fmtY,
      grid: true,
    },
    marks: [
      ...build2026Marks(all.map((p) => ({ x: p.year })), false),
      indexed ? Plot.ruleY([100], { stroke: theme.muted, strokeDasharray: "3,3", strokeWidth: 1.1 }) : null,
      ...series.flatMap((s) => {
        const col = SEV_COLORS[s.lv];
        const lastSolid = s.solid[s.solid.length - 1];
        return [
          s.solid.length > 1 ? Plot.line(s.solid, { x: "year", y: "y", stroke: col, strokeWidth: compact ? 1.7 : 2.1 }) : null,
          s.tail.length && lastSolid
            ? Plot.line([lastSolid, ...s.tail], { x: "year", y: "y", stroke: col, strokeWidth: compact ? 1.5 : 1.9, strokeDasharray: "4,3" })
            : null,
          showDots ? Plot.dot(s.solid, { x: "year", y: "y", fill: col, r: 2.4 }) : null,
          s.tail.length ? Plot.dot(s.tail, { x: "year", y: "y", fill: theme.bg, stroke: col, strokeWidth: 1.7, r: compact ? 2.8 : 4 }) : null,
        ];
      }),
      all.length ? Plot.dot(all, Plot.pointer({ x: "year", y: "y", r: 4.2, fill: theme.bg, stroke: theme.ink || "#334155", strokeWidth: 1.6 })) : null,
      all.length ? Plot.tip(all, Plot.pointer({ x: "year", y: "y", title: tipFor })) : null,
    ].filter(Boolean),
  });
}

function renderSeverityLegend(levels, withPartial) {
  return el(
    "div",
    { class: "pers-legend" },
    ...levels.map((lv) =>
      el("span", { class: "pers-legend-item" }, el("span", { class: "pers-swatch", style: { background: SEV_COLORS[lv] } }), lv)
    ),
    el("span", { class: "pers-legend-item" }, el("span", { class: "pers-swatch", style: { background: COLOR_2026, opacity: 0.35 } }), "2026+ ribbon"),
    withPartial ? el("span", { class: "pers-legend-item" }, "hollow / dashed = period still in progress") : null
  );
}

function makeSeverityCard(sv, slugParam, sevSel, view) {
  const isFlow = view === "flow";
  const params = { series: slugParam, sev: sevSel, ...(isFlow ? { view: "flow" } : {}) };
  const onClick = () => navigate("curve-bending", "cyber", params);
  const title = sevSeriesTitle(sv, view);
  if (sevSel === "split") {
    return renderFacetCard({
      title,
      subtitle: sv.info.scheme,
      badge: `${fmtCompactVal(Number(sv.info.total))} total`,
      badgeTone: "live",
      footerLeft: sv.levels.join(" · "),
      footerRight: "Zoom →",
      onClick,
      renderPlot: (width) => renderSeverityPlot({ width, compact: true, sv, levels: sv.levels, view }),
    });
  }
  const level = sevLevelName(sevSel);
  const pts = sv.byLevel.get(level) || [];
  if (!sv.levels.includes(level) || !pts.length) {
    return renderFacetCard({
      title,
      subtitle: sv.info.scheme,
      badge: "n/a",
      badgeTone: "live",
      footerLeft: `no ${level} level in this ledger`,
      footerRight: "Zoom →",
      onClick: () => navigate("curve-bending", "cyber", { ...params, sev: "split" }),
      renderPlot: () =>
        el(
          "div",
          { style: { height: "155px", display: "flex", alignItems: "center", justifyContent: "center", color: "var(--muted)", fontSize: "12px" } },
          `This source has no ${level} rating.`
        ),
    });
  }
  const complete = isFlow ? pts.filter((p) => !p.partial) : pts;
  const partial = isFlow ? pts.filter((p) => p.partial) : [];
  const lastFull = complete[complete.length - 1];
  const unitCap = sv.unit[0].toUpperCase() + sv.unit.slice(1);
  const toPt = (p) => ({
    x: p.year,
    y: isFlow ? p.value : p.cum,
    unconfirmed: isFlow && p.partial,
    tip: `${sv.info.title} · ${level}\n${unitCap} ${p.date}${p.partial ? " (partial, still filling)" : ""}\nIn ${sv.unit}: +${fmtCompactVal(p.value)}\nCumulative: ${fmtCompactVal(p.cum)}`,
  });
  return renderFacetCard({
    title,
    subtitle: `${level} only · ${sv.info.scheme}`,
    badge: isFlow ? `+${fmtCompactVal(lastFull.value)} / ${sv.unit}` : fmtCompactVal(lastFull.cum),
    badgeTone: "live",
    footerLeft: isFlow ? `${level} · flow per ${sv.unit}${partial.length ? " · hollow = partial" : ""}` : `${level} · monotonic ↑`,
    footerRight: "Zoom →",
    onClick,
    renderPlot: (width) =>
      renderUnifiedFacetPlot({
        width,
        points: complete.map(toPt),
        unconfirmedPoints: partial.map(toPt),
        isDate: false,
        curveType: "linear",
        yDomain: [0, Math.max(1, ...pts.map((p) => (isFlow ? p.value : p.cum))) * 1.05],
      }),
  });
}

function severityInputs(slug) {
  const files = {
    "cyber-nvd-disclosed": "nvd-severity-by-quarter.csv",
    "cyber-kev-exploited": "kev-cves.csv",
    "cyber-oss-fuzz": "ossfuzz-severity-by-quarter.csv",
    "cyber-microsoft": "msrc-severity-by-month.csv",
    "cyber-firefox": "firefox-cves.csv",
    "cyber-openssl": "openssl-cves.csv",
  };
  if (slug === "cyber-curl") return { dataset: "cyber-curl", files: ["vuln.json"] };
  return files[slug] ? { files: [files[slug]] } : null;
}

function renderCyberSeverityZoom(container, sv, sevMeta, slugParam, params) {
  const state = {
    view: params.view === "flow" ? "flow" : "cumulative",
    sev: parseSev(params.sev),
    indexed: params.idx === "1",
  };
  const currentUnit = () =>
    state.indexed
      ? "index (2025 = 100)"
      : state.view === "flow"
      ? `entries per ${sv.unit}`
      : "cumulative entries";
  let redraw = () => {};
  let titleEl = null;
  let unitEl = null;
  const paint = () => {
    if (titleEl) {
      titleEl.textContent = `${sevSeriesTitle(sv, state.view)} · ${state.sev === "split" ? "by severity" : `${sevLevelName(state.sev)} only`}`;
    }
    if (unitEl) {
      unitEl.textContent = currentUnit();
    }
  };
  const sync = () => {
    replaceParams({ series: slugParam, sev: state.sev, view: state.view === "flow" ? "flow" : "", idx: state.indexed ? "1" : "" });
    paint();
    redraw();
  };
  const activeLevels = () => (state.sev === "split" ? sv.levels : sv.levels.filter((lv) => lv === sevLevelName(state.sev)));

  const zoom = renderZoomFrame({
    title: sevSeriesTitle(sv, state.view),
    subtitle: `${sv.info.scheme}. ${sv.info.note}`,
    datasetId: "cyber-severity",
    primaryFile: "data.csv",
    meta: { ...sevMeta, unit: currentUnit() },
    series: sv.info.slug,
    provenance: severityInputs(sv.info.slug),
    legendNode: renderSeverityLegend(sv.levels, true),
    footnote: `Snapshot ${sv.info.data_through}`,
    backAction: {
      label: "Cyber",
      onClick: () => navigate("curve-bending", "cyber", { sev: state.sev, ...(state.view === "flow" ? { view: "flow" } : {}) }),
    },
    controls: [
      segmentedControl(
        "Series",
        [
          { value: "cumulative", label: "Cumulative (↑)" },
          { value: "flow", label: `${sv.unit[0].toUpperCase()}${sv.unit.slice(1)}ly flow` },
        ],
        state.view,
        (v) => {
          state.view = v;
          sync();
        }
      ),
      segmentedControl("Severity", SEV_OPTIONS, state.sev, (v) => {
        if (v === "all") {
          navigate("curve-bending", "cyber", { series: slugParam, ...(state.view === "flow" ? { view: "flow" } : {}) });
          return;
        }
        state.sev = v;
        sync();
      }),
      checkboxControl("Index each level to 2025 = 100", state.indexed, (c) => {
        state.indexed = c;
        sync();
      }),
    ],
    renderPlot: (width) => {
      const levels = activeLevels();
      if (!levels.length) {
        return el(
          "div",
          { style: { height: "410px", display: "flex", alignItems: "center", justifyContent: "center", color: "var(--muted)" } },
          `This source has no ${sevLevelName(state.sev)} rating. Levels available: ${sv.levels.join(", ")}.`
        );
      }
      return renderSeverityPlot({ width, sv, levels, view: state.view, indexed: state.indexed });
    },
  });
  redraw = zoom.redraw;
  titleEl = zoom.element.querySelector(".figure-head h2");
  unitEl = zoom.element.querySelector(".figure-head .figure-subtitle");
  paint();
  container.appendChild(zoom.element);
  container.appendChild(
    el(
      "div",
      { class: "annot-strip", style: { marginTop: "10px" } },
      el("div", { class: "annot-item" }, el("strong", {}, "Rating scheme:"), el("span", {}, `${sv.info.scheme}. ${sv.info.note}`)),
      el(
        "div",
        { class: "annot-item" },
        el("strong", {}, "Reading it:"),
        el(
          "span",
          {},
          `Severity schemes differ between ledgers, so compare levels within this chart rather than across charts. The index option rebases each level to its own 2025 value (mean 2025 ${sv.unit} for flows, end-2025 total for cumulative); a level with nothing in 2025 is dropped from the indexed view.`
        )
      )
    )
  );
}

/**
 * Curve-bending scale principle (STYLE.md §2): default to log vs linear y-scale
 * so the pre-2026 baseline trajectory is approximately linear. Explicit per-series
 * metadata (`smeta.scale`) wins when present; otherwise default to log for positive
 * stock/level series whose pre-2026 log-linear R² clearly beats linear R².
 */
const LOG_DEFAULT_SLUGS = new Set([
  "algorithms-cifar10",
  "sci-exoplanets",
  "sci-near-earth-asteroids",
  "sci-molecules",
  "sci-natural-products",
  "sci-pdb-ligands",
]);

function defaultLogForSeries(smeta, stockPts) {
  if (!stockPts.length || !stockPts.every((p) => p.value > 0)) return false;
  if (smeta.scale === "log") return true;
  if (smeta.scale === "linear") return false;
  return LOG_DEFAULT_SLUGS.has(smeta.slug);
}

function makeDiscoveryFacetCard(smeta, pts, tabId, opts = {}) {
  const isDown = smeta.better === "down";
  const primarySub = pts[0]?.subseries || "primary";
  const primaryAll = pts.filter((p) => p.subseries === primarySub);
  const fmt = opts.formatValue || fmtCompactVal;
  const confirmed = primaryAll.filter((p) => p.status !== "unconfirmed" && p.status !== "provisional");
  const unconfirmed = primaryAll.filter((p) => p.status === "unconfirmed");
  const provisional = primaryAll.filter((p) => p.status === "provisional");
  const lastConf = confirmed[confirmed.length - 1];
  const lastUnconf = unconfirmed[unconfirmed.length - 1];
  const curveType = smeta.kind === "staircase" || smeta.kind === "remaining" ? "step-after" : "linear";
  const cardTitle = opts.title || smeta.title;
  const useLog = defaultLogForSeries(smeta, primaryAll);

  let badge = "live";
  if (provisional.length) {
    badge = fmt(provisional.at(-1).value);
  } else if (lastConf && lastUnconf) {
    badge = `${fmt(lastConf.value)} → ${fmt(lastUnconf.value)}*`;
  } else if (lastConf) {
    badge = `${fmt(lastConf.value)}${isDown ? " (↓=↑)" : ""}`;
  }
  function toPoint(p) {
    const pending = p.status === "unconfirmed";
    return {
      x: p.year, y: p.value, unconfirmed: pending,
      tip: `${cardTitle}${pending ? " (unconfirmed*)" : ""}\nDate: ${p.date || fmtYearDecLabel(p.year)}\n${smeta.ylabel || "Value"}: ${fmt(p.value)}${pending ? "*" : ""}${p.note ? `\n${p.note}` : ""}${smeta.source_label ? `\nSource: ${smeta.source_label}` : ""}`,
    };
  }
  const footerBase = isDown ? "inverted ↑ (better)" : "monotonic ↑";
  const rawFooter = opts.footerLeft || (lastUnconf ? `${footerBase} · *incl. unconfirmed` : footerBase);
  const footerLeft = useLog && !/log/i.test(rawFooter) ? `${rawFooter} · log Y` : rawFooter;

  return renderFacetCard({
    title: cardTitle,
    subtitle: opts.subtitle || smeta.subtitle || `${smeta.source_label}`,
    badge,
    badgeTone: opts.historical ? "warn" : "live",
    footerLeft,
    footerRight: "Zoom →",
    onClick: () => navigate("curve-bending", tabId, { series: smeta.slug }),
    renderPlot: (width) =>
      renderUnifiedFacetPlot({
        width,
        points: confirmed.map(toPoint),
        unconfirmedPoints: [...unconfirmed, ...provisional].map(toPoint),
        isDate: false,
        curveType,
        yType: useLog ? "log" : "linear",
        yReverse: isDown,
        xMin: opts.xMin,
      }),
  });
}

function renderDiscoverySeriesZoom(container, smeta, pts, tabId, tabLabel, bundleMeta, opts = {}) {
  const isDown = smeta.better === "down";
  const fmt = opts.formatValue || fmtCompactVal;
  const stock = pts.filter((p) => p.status !== "unconfirmed");
  const stockConfirmed = stock.filter((p) => p.status !== "provisional");
  const provisional = stock.filter((p) => p.status === "provisional");
  const unconfirmedPts = pts.filter((p) => p.status === "unconfirmed");
  // Only difference cumulative counts when the series has no outstanding claims.
  const canFlow = Boolean(opts.allowFlow) && smeta.kind === "counts" && !unconfirmedPts.length;
  let view = canFlow && opts.params && opts.params.view === "flow" ? "flow" : "cumulative";
  const flowBundle = canFlow
    ? (() => {
        const bySub = Array.from(new Set(stock.map((p) => p.subseries))).map((sub) =>
          computeDiscoveryFlows(stock.filter((p) => p.subseries === sub))
        );
        return { flows: bySub.flatMap((b) => b.flows), unit: bySub[0]?.unit || "period" };
      })()
    : { flows: [], unit: "period" };
  const median = opts.baseline?.(flowBundle.flows);
  let confirmedPts = stockConfirmed;
  let partialPts = [];
  const applyView = () => {
    const isFlow = view === "flow";
    confirmedPts = isFlow ? flowBundle.flows.filter((f) => !f.partial) : stockConfirmed;
    partialPts = isFlow ? flowBundle.flows.filter((f) => f.partial) : [];
  };
  applyView();
  const hasUnconfirmed = unconfirmedPts.length > 0;

  const canLogStock = pts.length > 0 && pts.every((p) => p.value > 0);
  const canLogFlow = canFlow && flowBundle.flows.length > 0 && flowBundle.flows.every((p) => p.value > 0);
  const canLogForView = (v) => (v === "flow" ? canLogFlow : canLogStock);
  const defaultLogForView = (v) => (v === "flow" ? false : defaultLogForSeries(smeta, stock));
  let invertDown = isDown ? opts.params?.invert !== "0" : false;
  let useLog =
    opts.params?.scale === "log"
      ? canLogForView(view)
      : opts.params?.scale === "linear"
      ? false
      : defaultLogForView(view);
  let includeUnconfirmed = opts.params?.unconfirmed !== "0";
  let redraw = () => {};
  const subs = Array.from(new Set(confirmedPts.map((p) => p.subseries)));
  const curveType = smeta.kind === "staircase" || smeta.kind === "remaining" ? "step-after" : "linear";
  const unitCap = flowBundle.unit[0].toUpperCase() + flowBundle.unit.slice(1);
  let titleEl = null;
  let unitEl = null;
  let captionEl = null;
  const currentUnit = () =>
    view === "flow"
      ? flowYLabel(smeta.ylabel, flowBundle.unit)
      : smeta.ylabel || bundleMeta.unit;
  const paintHeadings = () => {
    const isFlow = view === "flow";
    if (titleEl) titleEl.textContent = isFlow ? flowTitle(smeta.title, flowBundle.unit) : smeta.title;
    if (unitEl) unitEl.textContent = currentUnit();
    if (captionEl) {
      captionEl.textContent = isFlow
        ? median != null
          ? `Dotted line = 2011–2025 median (${fmt(median)} per year). Hollow point = partial year through ${smeta.through}.`
          : opts.baseline ? `${smeta.subtitle}. Historical series through ${smeta.through.slice(0, 4)}.` : `New events per ${flowBundle.unit} (first difference of the cumulative count)`
        : smeta.subtitle || "";
    }
  };
  const legendHost = el("div");
  const paintLegend = () => {
    legendHost.replaceChildren();
    if (hasUnconfirmed) {
      legendHost.appendChild(
        el(
          "div",
          { class: "pers-legend" },
          el("span", { class: "pers-legend-item" }, el("span", { class: "pers-swatch", style: { background: SERIES_COLORS.primary } }), "Confirmed (pre-2026)"),
          el("span", { class: "pers-legend-item" }, el("span", { class: "pers-swatch", style: { background: COLOR_2026 } }), "2026+ confirmed & ribbon"),
          el(
            "span",
            { class: "pers-legend-item" },
            el("span", {
              class: "pers-swatch",
              style: { background: "var(--panel)", border: `1.8px solid ${COLOR_2026}`, borderRadius: "50%" },
            }),
            "Unconfirmed (serious*, dashed)"
          )
        )
      );
      return;
    }
    if (subs.length > 1) {
      legendHost.appendChild(
        el(
          "div",
          { class: "pers-legend" },
          ...subs.map((sub, i) =>
            el(
              "span",
              { class: "pers-legend-item" },
              el("span", { class: "pers-swatch", style: { background: i === 0 ? SERIES_COLORS.primary : SERIES_COLORS.secondary } }),
              sub
            )
          ),
          el("span", { class: "pers-legend-item" }, el("span", { class: "pers-swatch", style: { background: COLOR_2026, opacity: 0.35 } }), "2026+ ribbon")
        )
      );
      return;
    }
    if (view === "flow" || provisional.length > 0) {
      legendHost.appendChild(
        el(
          "div",
          { class: "pers-legend" },
          el("span", { class: "pers-legend-item" }, el("span", { class: "pers-swatch", style: { background: SERIES_COLORS.primary } }), "Pre-2026"),
          el("span", { class: "pers-legend-item" }, el("span", { class: "pers-swatch", style: { background: COLOR_2026 } }), "2026+ & ribbon"),
          partialPts.length || provisional.length
            ? el(
                "span",
                { class: "pers-legend-item" },
                el("span", {
                  class: "pers-swatch",
                  style: { background: "var(--panel)", border: `1.8px solid ${COLOR_2026}`, borderRadius: "50%" },
                }),
                `Partial ${flowBundle.unit} (dashed)`
              )
            : null
        )
      );
    }
  };
  paintLegend();

  let scaleCtrl = null;
  const paintScaleCtrl = () => {
    if (!scaleCtrl) return;
    const allowed = canLogForView(view);
    if (!allowed && useLog) useLog = false;
    scaleCtrl.style.display = allowed ? "" : "none";
    const btns = scaleCtrl.querySelectorAll("button");
    if (btns.length === 2) {
      btns[0].setAttribute("aria-pressed", String(!useLog));
      btns[1].setAttribute("aria-pressed", String(useLog));
    }
  };

  const syncAll = () => {
    applyView();
    paintScaleCtrl();
    const defLog = defaultLogForView(view);
    replaceParams({
      view: view === "flow" ? "flow" : "",
      scale: useLog === defLog ? "" : useLog ? "log" : "linear",
      invert: isDown && !invertDown ? "0" : "",
      unconfirmed: hasUnconfirmed && !includeUnconfirmed ? "0" : "",
    });
    paintHeadings();
    paintLegend();
    redraw();
  };

  const controls = [];
  if (canFlow) {
    controls.push(
      segmentedControl(
        "Series",
        [
          { value: "cumulative", label: "Cumulative (↑)" },
          { value: "flow", label: `${unitCap}ly flow` },
        ],
        view,
        (v) => {
          view = v;
          useLog = defaultLogForView(v);
          syncAll();
        }
      )
    );
  }
  if (opts.onSeverity) {
    controls.push(segmentedControl("Severity", SEV_OPTIONS, "all", (v) => (v === "all" ? null : opts.onSeverity(v, view))));
  }
  if (hasUnconfirmed) {
    controls.push(
      checkboxControl(`Include serious unconfirmed (${unconfirmedPts.length})`, includeUnconfirmed, (c) => {
        includeUnconfirmed = c;
        syncAll();
      })
    );
  }
  if (isDown) {
    controls.push(
      checkboxControl("Orient better upward (invert Y)", invertDown, (c) => {
        invertDown = c;
        syncAll();
      })
    );
  }
  if (canLogStock || canLogFlow) {
    scaleCtrl = segmentedControl(
      "Y-scale",
      [
        { value: "linear", label: "Linear" },
        { value: "log", label: "Log" },
      ],
      useLog ? "log" : "linear",
      (v) => {
        useLog = v === "log";
        syncAll();
      }
    );
    paintScaleCtrl();
    controls.push(scaleCtrl);
  }

  const zoom = renderZoomFrame({
    title: smeta.title,
    subtitle: smeta.subtitle || "",
    datasetId: opts.datasetId || "curve-bending-series",
    primaryFile: "points.csv",
    meta: { ...bundleMeta, unit: currentUnit() },
    provenance: opts.datasetId ? {
      files: [smeta.slug + "/"],
      scripts: ["sci-exoplanets", "sci-near-earth-asteroids"].includes(smeta.slug)
        ? ["sources/" + smeta.slug + "/fetch.py"] : [],
    } : curveInputs(smeta.slug),
    // Credit the series' original publisher; the vendoring route is in the lineage drawer below.
    sources: smeta.source_label ? [{ name: smeta.source_label, url: smeta.source_url }] : null,
    lineage: () => ({
      label: view === "flow" ? flowTitle(smeta.title, flowBundle.unit) : smeta.title,
      metric: view === "flow" ? flowYLabel(smeta.ylabel, flowBundle.unit) : smeta.ylabel,
      file: `sources/${smeta.slug}/`,
      steps:
        opts.lineageSteps ||
        "The build derives this series from archived publisher files and documented transcriptions. " +
        "It compares the result with the series ledger in the folder above. See reconciliation.csv for the comparison.",
    }),
    legendNode: legendHost,
    controls,
    backAction: { label: tabLabel, onClick: () => navigate("curve-bending", tabId, view === "flow" ? { view: "flow" } : {}) },
    renderPlot: (width) => {
      const theme = getPlotTheme();
      const isFlow = view === "flow";
      // In flow view the short final period reuses the hollow/dashed "provisional" styling.
      const activeUnconf = isFlow ? partialPts : includeUnconfirmed ? [...unconfirmedPts, ...provisional] : provisional;
      const activeAll = [...confirmedPts, ...activeUnconf];
      const bg2026 = build2026Marks(activeAll.map((p) => ({ x: p.year, y: p.value })), false);

      const lineMarks = [];
      for (let i = 0; i < subs.length; i++) {
        const sub = subs[i];
        const subPts = confirmedPts.filter((p) => p.subseries === sub).sort((a, b) => a.year - b.year);
        const col = i === 0 ? SERIES_COLORS.primary : SERIES_COLORS.secondary;
        const drawPts =
          curveType === "step-after" && subPts.length && subPts[subPts.length - 1].year < NOW_YEAR_2026
            ? [...subPts, { ...subPts[subPts.length - 1], year: NOW_YEAR_2026 }]
            : subPts;
        if (subs.length === 1 && drawPts.length > 1) {
          const { preLine, postLine } = splitSeriesAt2026(
            drawPts.map((p) => ({ x: p.year, y: p.value })),
            false,
            curveType
          );
          if (preLine.length > 1) {
            lineMarks.push(
              Plot.line(preLine, {
                x: "x",
                y: "y",
                stroke: col,
                strokeWidth: 2.2,
                strokeOpacity: activeUnconf.length ? 0.65 : 1,
                curve: curveType,
              })
            );
          }
          if (postLine.length > 1) {
            lineMarks.push(
              Plot.line(postLine, {
                x: "x",
                y: "y",
                stroke: COLOR_2026,
                strokeWidth: 2.4,
                strokeOpacity: activeUnconf.length ? 0.75 : 1,
                curve: curveType,
              })
            );
          }
        } else if (drawPts.length > 1) {
          lineMarks.push(
            Plot.line(drawPts, {
              x: "year",
              y: "value",
              stroke: col,
              strokeWidth: 2.2,
              strokeOpacity: i === 0 && activeUnconf.length ? 0.65 : 1,
              curve: curveType,
            })
          );
        }
      }

      let unconfLinePts = [];
      if (activeUnconf.length) {
        const p0 = confirmedPts.filter((p) => p.subseries === subs[0]).sort((a, b) => a.year - b.year);
        const sortedU = [...activeUnconf].sort((a, b) => a.year - b.year);
        if (p0.length) {
          const anchor = [...p0].reverse().find((p) => p.year <= sortedU[0].year) || p0[p0.length - 1];
          unconfLinePts.push({
            year: curveType === "step-after" ? sortedU[0].year : anchor.year,
            value: anchor.value,
          });
        }
        for (const u of sortedU) unconfLinePts.push({ year: u.year, value: u.value });
        const lastU = sortedU[sortedU.length - 1];
        if (curveType === "step-after" && lastU.year < NOW_YEAR_2026) {
          unconfLinePts.push({ year: NOW_YEAR_2026, value: lastU.value });
        }
      }

      const ys = activeAll.map((p) => p.value).filter(Number.isFinite);
      const effectiveLog = useLog && ys.every((y) => y > 0);
      const yCfg = {
        type: effectiveLog ? "log" : "linear",
        reverse: invertDown,
        tickFormat: fmtCompactVal,
        label: isFlow
          ? `${flowYLabel(smeta.ylabel, flowBundle.unit)}${effectiveLog ? " (log scale)" : ""}`
          : `${smeta.ylabel || smeta.title}${invertDown ? " (inverted: up = better)" : ""}${effectiveLog ? " (log scale)" : ""}`,
        labelAnchor: "center",
        grid: true,
      };
      if (isFlow && ys.length && !effectiveLog) {
        yCfg.domain = [0, Math.max(1, ...ys) * 1.05];
      } else if (ys.length) {
        const minY = Math.min(...ys);
        const maxY = Math.max(...ys);
        if (minY === maxY && !effectiveLog) {
          const pad = Math.max(Math.abs(minY) * 0.25, 1);
          yCfg.domain = [Math.max(0, minY - pad), maxY + pad];
        }
      }

      return Plot.plot({
        width,
        height: 410,
        marginLeft: 64,
        marginRight: 24,
        marginTop: 18,
        marginBottom: 40,
        style: plotStyle(),
        x: {
          domain: computeXDomainToNow([...activeAll.map((p) => p.year), ...(opts.xMin != null ? [opts.xMin] : [])], false),
          label: "Year",
          labelAnchor: "center",
          // Label whole years only, so half-year ticks do not repeat a year.
          tickFormat: (d) => (Math.abs(d - Math.round(d)) < 1e-6 ? String(Math.round(d)) : ""),
          grid: true,
        },
        y: yCfg,
        marks: [
          ...bg2026,
          isFlow && median != null ? Plot.ruleY([median], { stroke: theme.muted, strokeDasharray: "3,3" }) : null,
          ...lineMarks,
          unconfLinePts.length > 1
            ? Plot.line(unconfLinePts, {
                x: "year",
                y: "value",
                stroke: COLOR_2026,
                strokeWidth: 2.2,
                strokeDasharray: "5,3",
                curve: curveType,
              })
            : null,
          Plot.dot(confirmedPts, {
            x: "year",
            y: "value",
            fill: (d) =>
              subs.length > 1
                ? d.subseries === subs[0]
                  ? SERIES_COLORS.primary
                  : SERIES_COLORS.secondary
                : d.year >= 2026
                  ? COLOR_2026
                  : SERIES_COLORS.primary,
            r: confirmedPts.length <= 60 ? 3.8 : 2.3,
            tip: true,
            title: (d) =>
              isFlow
                ? `${flowTitle(smeta.title, flowBundle.unit)}\n${unitCap} to ${d.date}\nAdded: +${fmt(d.value)}\nCumulative: ${fmt(d.cum)}${mineralNote(d)}`
                : `${smeta.title}${subs.length > 1 ? ` (${d.subseries})` : ""}\nDate: ${d.date || fmtYearDecLabel(d.year)}\nValue: ${fmt(d.value)}${mineralNote(d)}`,
          }),
          activeUnconf.length
            ? Plot.dot(activeUnconf, {
                x: "year",
                y: "value",
                fill: theme.bg,
                stroke: COLOR_2026,
                strokeWidth: 2.1,
                r: 5.0,
                tip: true,
                title: (d) =>
                  isFlow
                    ? `${flowTitle(smeta.title, flowBundle.unit)}\n${unitCap} to ${d.date} (partial, still filling)\nAdded so far: +${fmt(d.value)}\nCumulative: ${fmt(d.cum)}${mineralNote(d)}`
                    : d.status === "provisional"
                      ? `${smeta.title}\nDate: ${d.date}\nValue: ${fmt(d.value)}\n${d.note}`
                      : `${smeta.title} — Unconfirmed (serious*)\nDate: ${d.date || fmtYearDecLabel(d.year)}\nValue: ${fmt(d.value)}*${d.note ? `\n${d.note}` : ""}`,
              })
            : null,
        ].filter(Boolean),
      });
    },
  });
  redraw = zoom.redraw;
  titleEl = zoom.element.querySelector(".figure-head h2");
  unitEl = zoom.element.querySelector(".figure-head .figure-subtitle");
  captionEl = zoom.element.querySelector(".figure-caption");
  if (view === "flow") paintHeadings();
  container.appendChild(zoom.element);
  if (canFlow) {
    container.appendChild(
      el(
        "div",
        { class: "annot-strip", style: { marginTop: "10px" } },
        el(
          "div",
          { class: "annot-item" },
          el("strong", {}, "Stock vs flow:"),
          el(
            "span",
            {},
            `The flow view is the first difference of the cumulative count per ${flowBundle.unit}. A hollow, dashed final point is a ${flowBundle.unit} still in progress at the data cut-off, so it undercounts.`
          )
        )
      )
    );
  }

  if (opts.notes && opts.notes.length) {
    container.appendChild(
      el(
        "div",
        { class: "annot-strip", style: { marginTop: "10px" } },
        ...opts.notes.map((n) =>
          el("div", { class: "annot-item" }, el("strong", {}, n.label), el("span", n.fail ? { class: "fe-fail" } : {}, n.text))
        )
      )
    );
  }

  if (hasUnconfirmed) {
    container.appendChild(
      el(
        "div",
        { class: "annot-strip", style: { marginTop: "10px" } },
        ...unconfirmedPts.map((u) =>
          el(
            "div",
            { class: "annot-item" },
            el("strong", {}, `${u.date || fmtYearDecLabel(u.year)} → ${fmt(u.value)}* (unconfirmed):`),
            el("span", {}, u.note || "Pending formal verification / ratification.")
          )
        )
      )
    );
  }
}

function parseCurlRow(r) {
  return {
    quarter: r.quarter,
    date: parseQuarterToDate(r.quarter),
    total: Number(r.total),
    ai_attributed: Number(r.ai_attributed),
    other_attributed: Number(r.other_attributed),
  };
}

function parseErdosRow(r) {
  return {
    month: r.month,
    date: new Date(r.date + "T00:00:00Z"),
    dateStr: r.date,
    fixed_cohort_total: Number(r.fixed_cohort_total),
    fixed_solved: Number(r.fixed_solved),
    fixed_lean_formalized: Number(r.fixed_lean_formalized),
    fixed_newly_solved: Number(r.fixed_newly_solved),
    total_problems: Number(r.total_problems),
    total_solved: Number(r.total_solved),
    lean_formalized: Number(r.lean_formalized),
    commit_sha: r.commit_sha || "",
  };
}

function parseNanogptRow(r) {
  return {
    record: Number(r.record),
    kind: r.kind,
    date: new Date(r.date + "T00:00:00Z"),
    dateStr: r.date,
    minutes: Number(r.minutes),
    agent: r.agent || "human",
    ai_system: r.ai_system || "",
    note: r.note || "",
  };
}

function agentColor(agent) {
  if (agent === "ai" || agent === "ai_credited") return SERIES_COLORS.ai;
  if (agent === "ai_assisted") return SERIES_COLORS.aiAssisted;
  return SERIES_COLORS.primary;
}

function computeCurlCumulative(rows) {
  let cumTotal = 0;
  let cumAi = 0;
  let cumOther = 0;
  return rows
    .filter((d) => d.date)
    .sort((a, b) => a.date - b.date)
    .map((d) => {
      cumTotal += d.total;
      cumAi += d.ai_attributed;
      cumOther += d.other_attributed;
      return {
        ...d,
        cum_total: cumTotal,
        cum_ai: cumAi,
        cum_other: cumOther,
      };
    });
}

function addNanogptSpeedup(rows) {
  const accepted = rows.filter((d) => d.kind === "record" && d.minutes > 0).sort((a, b) => a.date - b.date);
  const baseline = accepted.length ? accepted[0].minutes : 45.0;
  return rows.map((d) => ({
    ...d,
    baseline,
    speedup: d.minutes > 0 ? baseline / d.minutes : NaN,
  }));
}

function computeMonotonicFrontier(rows, yKey) {
  const sorted = [...rows].sort((a, b) => a.date - b.date);
  const out = [];
  let best = -Infinity;
  for (const r of sorted) {
    if (r[yKey] >= best) {
      best = r[yKey];
      out.push(r);
    }
  }
  return out;
}

function renderDomainSection(title, tabId, cards) {
  return renderFacetGroup({
    title,
    subtitle: `${cards.length} curated series`,
    action: el(
      "button",
      {
        type: "button",
        class: "cb-domain-link",
        onclick: () => navigate("curve-bending", tabId),
      },
      `Open ${title} tab →`
    ),
    gridClass: "facet-grid-3",
    items: cards,
  });
}

function buildTaoSideLadder(rows, side, includeStarred) {
  const dir = side === "upper" ? "down" : "up";
  const sideRows = rows.filter((r) => r.side === side);
  const trivRow = sideRows.find((r) => r.is_trivial) || null;
  const dated = sideRows.filter((r) => !r.is_trivial && Number.isFinite(r.year) && (includeStarred || !r.is_starred));

  const byT = new Map();
  for (const r of dated) {
    const tkey = Math.round(r.year * 1e6);
    const prev = byT.get(tkey);
    if (!prev || (dir === "down" ? r.value < prev.value : r.value > prev.value)) {
      byT.set(tkey, r);
    }
  }
  const ladder = [];
  let best = dir === "down" ? Infinity : -Infinity;
  for (const tkey of Array.from(byT.keys()).sort((a, b) => a - b)) {
    const r = byT.get(tkey);
    if (dir === "down" ? r.value < best : r.value > best) {
      best = r.value;
      ladder.push(r);
    }
  }
  return { ladder, trivRow };
}

function buildTaoDualData(cmeta, allRows, includeStarred) {
  const up = buildTaoSideLadder(allRows, "upper", includeStarred);
  const lo = buildTaoSideLadder(allRows, "lower", includeStarred);
  const upVer = buildTaoSideLadder(allRows, "upper", false);
  const loVer = buildTaoSideLadder(allRows, "lower", false);

  const xStart = Number.isFinite(cmeta.first_year)
    ? cmeta.first_year
    : Math.min(...[...up.ladder, ...lo.ladder].map((r) => r.year));
  const xEnd = NOW_YEAR_2026;

  function buildPath(ladder, trivRow) {
    // Determine standing value at xStart
    const pre = ladder.filter((r) => r.year <= xStart);
    const startVal = pre.length ? pre[pre.length - 1].value : trivRow ? trivRow.value : null;
    const inWin = ladder.filter((r) => r.year > xStart);
    const pts = [];
    if (startVal !== null) {
      pts.push({ year: xStart, value: startVal, synthetic: pre.length === 0 });
    }
    for (const r of inWin) {
      pts.push({ year: r.year, date: r.date, value: r.value, ref: r.reference, is_starred: r.is_starred, synthetic: false });
    }
    if (pts.length) {
      const last = pts[pts.length - 1];
      if (last.year < xEnd) {
        pts.push({ year: xEnd, value: last.value, synthetic: true });
      }
    }
    // Dated dots strictly inside [xStart, xEnd] (plus anchor dot if dated == xStart)
    const dots = ladder.filter((r) => r.year >= xStart);
    const has2026Update = dots.some((r) => r.year >= CUT_YEAR_2026);
    const isConstantOnly = dots.length === 0 && startVal !== null;
    const latestVal = pts.length ? pts[pts.length - 1].value : null;
    const latestYear = ladder.length ? ladder[ladder.length - 1].year : null;
    const latestDate = ladder.length ? ladder[ladder.length - 1].date || fmtYearDecLabel(ladder[ladder.length - 1].year) : null;
    return { pts, dots, has2026Update, isConstantOnly, latestVal, latestYear, latestDate, trivRow };
  }

  const upPath = buildPath(up.ladder, up.trivRow);
  const loPath = buildPath(lo.ladder, lo.trivRow);
  const upVerPath = buildPath(upVer.ladder, upVer.trivRow);
  const loVerPath = buildPath(loVer.ladder, loVer.trivRow);

  // Build step-after feasible bracket [lo, hi] across all breakpoints in [xStart, xEnd]
  const evalStep = (pts, x) => {
    let val = null;
    for (const p of pts) {
      if (p.year <= x) val = p.value;
      else break;
    }
    return val;
  };
  const xSet = new Set([xStart, CUT_YEAR_2026, xEnd]);
  for (const p of upPath.pts) xSet.add(p.year);
  for (const p of loPath.pts) xSet.add(p.year);
  const xGrid = Array.from(xSet).filter((x) => x >= xStart && x <= xEnd).sort((a, b) => a - b);
  const bracket = [];
  for (const x of xGrid) {
    const lv = evalStep(loPath.pts, x);
    const hv = evalStep(upPath.pts, x);
    if (lv !== null && hv !== null && hv >= lv) {
      bracket.push({ year: x, lo: lv, hi: hv });
    }
  }

  const allY = [...upPath.pts, ...loPath.pts].map((p) => p.value).filter(Number.isFinite);
  const minY = Math.min(...allY);
  const maxY = Math.max(...allY);
  const canLog = minY > 0;

  return {
    xStart,
    xEnd,
    up: upPath,
    lo: loPath,
    upVer: upVerPath,
    loVer: loVerPath,
    bracket,
    minY,
    maxY,
    canLog,
  };
}

function fmtTaoBracketBadge(loVal, hiVal, hasStar) {
  const star = hasStar ? "*" : "";
  if (Number.isFinite(loVal) && Number.isFinite(hiVal)) {
    const gap = Math.abs(hiVal - loVal);
    if (gap < 1e-9) return `= ${fmtCompactVal(hiVal)}${star}`;
    let loS = fmtCompactVal(loVal);
    let hiS = fmtCompactVal(hiVal);
    if (loS === hiS) {
      const dec = Math.min(6, Math.max(4, Math.ceil(-Math.log10(gap)) + 1));
      loS = Number(loVal.toFixed(dec)).toString();
      hiS = Number(hiVal.toFixed(dec)).toString();
    }
    return `[${loS}, ${hiS}]${star}`;
  }
  const v = Number.isFinite(hiVal) ? hiVal : loVal;
  return Number.isFinite(v) ? `${fmtCompactVal(v)}${star}` : "live";
}

function buildTaoStarredTail(verPts, fullPts, starDots) {
  if (!starDots.length || !fullPts.length) return [];
  const firstStarYr = Math.min(...starDots.map((d) => d.year));
  let anchorVal = null;
  for (const p of verPts) {
    if (p.year <= firstStarYr) anchorVal = p.value;
    else break;
  }
  const tail = [];
  if (anchorVal !== null) {
    tail.push({ year: firstStarYr, value: anchorVal });
  }
  for (const p of fullPts) {
    if (p.year >= firstStarYr) tail.push(p);
  }
  return tail;
}

function makeTaoBoundCard(cmeta, allRows, includeStarred = true) {
  const dual = buildTaoDualData(cmeta, allRows, includeStarred);
  const upStarDots = includeStarred ? dual.up.dots.filter((d) => d.is_starred) : [];
  const loStarDots = includeStarred ? dual.lo.dots.filter((d) => d.is_starred) : [];
  const upStarTail = buildTaoStarredTail(dual.upVer.pts, dual.up.pts, upStarDots);
  const loStarTail = buildTaoStarredTail(dual.loVer.pts, dual.lo.pts, loStarDots);
  const hasStarLatest =
    includeStarred &&
    ((dual.up.dots.length && dual.up.dots[dual.up.dots.length - 1].is_starred) ||
      (dual.lo.dots.length && dual.lo.dots[dual.lo.dots.length - 1].is_starred));
  const useLog = cmeta.use_log_y && dual.canLog;
  const nUp = dual.up.dots.length;
  const nLo = dual.lo.dots.length;
  const latestYr = Math.max(dual.up.latestYear || 0, dual.lo.latestYear || 0) || cmeta.latest_verified_year;
  const latestDateStr =
    (dual.up.latestYear || 0) >= (dual.lo.latestYear || 0)
      ? dual.up.latestDate || String(Math.floor(latestYr))
      : dual.lo.latestDate || String(Math.floor(latestYr));

  return renderFacetCard({
    title: cmeta.title,
    subtitle: `${cmeta.subtitle}${useLog ? " (log Y)" : ""}`,
    badge: fmtTaoBracketBadge(dual.lo.latestVal, dual.up.latestVal, hasStarLatest),
    badgeTone: latestYr >= 2026 ? "live" : "",
    footerLeft: `C_${cmeta.constant_id} · ↓${nUp} / ↑${nLo} · ${cmeta.first_year}–${latestDateStr}${hasStarLatest ? " (*)" : ""}`,
    footerRight: "Zoom →",
    onClick: () =>
      navigate("curve-bending", "math-bounds", {
        constant: cmeta.constant_id,
        ...(includeStarred ? {} : { starred: "0" }),
      }),
    renderPlot: (width) => {
      const theme = getPlotTheme();
      const bg2026 = build2026Marks([{ x: dual.xStart }, { x: dual.xEnd }], false);
      const yPad = useLog ? 0 : Math.max((dual.maxY - dual.minY) * 0.12, Math.abs(dual.maxY) * 0.02 || 0.05);
      const yDom = useLog ? [dual.minY * 0.82, dual.maxY * 1.18] : [dual.minY - yPad, dual.maxY + yPad];

      const allHoverPts = [
        ...dual.up.dots.map((r) => ({
          year: r.year,
          value: r.value,
          sideLabel: "Upper bound",
          col: r.year >= 2026 || r.is_starred ? COLOR_2026 : COLOR_UPPER_BOUND,
          tip: `${cmeta.title} (C_${cmeta.constant_id})\nUpper bound (${r.date || fmtYearDecLabel(r.year)}): ${r.value}${r.is_starred ? "* (unconfirmed / minimal verification)" : ""}\nRef: ${r.reference || "—"}`,
        })),
        ...dual.lo.dots.map((r) => ({
          year: r.year,
          value: r.value,
          sideLabel: "Lower bound",
          col: r.year >= 2026 || r.is_starred ? COLOR_2026 : COLOR_LOWER_BOUND,
          tip: `${cmeta.title} (C_${cmeta.constant_id})\nLower bound (${r.date || fmtYearDecLabel(r.year)}): ${r.value}${r.is_starred ? "* (unconfirmed / minimal verification)" : ""}\nRef: ${r.reference || "—"}`,
        })),
      ];

      const splitSide = (sideData, baseCol) => {
        const pre = [];
        const post = [];
        const pts = sideData.pts;
        if (!pts.length) return { pre, post };
        if (sideData.isConstantOnly) return { pre: pts, post: [] };
        for (const p of pts) {
          if (p.year < CUT_YEAR_2026) pre.push(p);
          else post.push(p);
        }
        if (pre.length && post.length) {
          const bridge = { year: CUT_YEAR_2026, value: pre[pre.length - 1].value };
          pre.push(bridge);
          post.unshift(bridge);
        }
        return {
          pre,
          post,
          postCol: sideData.has2026Update ? COLOR_2026 : baseCol,
        };
      };

      const upVerSeg = splitSide(dual.upVer, COLOR_UPPER_BOUND);
      const loVerSeg = splitSide(dual.loVer, COLOR_LOWER_BOUND);

      return Plot.plot({
        width,
        height: 155,
        marginLeft: 44,
        marginRight: 10,
        marginTop: 10,
        marginBottom: 26,
        style: plotStyle(true),
        x: {
          domain: [dual.xStart, dual.xEnd],
          label: null,
          ticks: 4,
          tickFormat: (d) => String(Math.round(d)),
        },
        y: {
          type: useLog ? "log" : "linear",
          domain: yDom,
          label: null,
          ticks: 4,
          tickFormat: fmtCompactVal,
          grid: true,
        },
        marks: [
          ...bg2026,
          dual.bracket.length > 1
            ? Plot.areaY(dual.bracket, {
                x: "year",
                y1: "lo",
                y2: "hi",
                fill: "#64748b",
                fillOpacity: 0.1,
                curve: "step-after",
              })
            : null,
          upVerSeg.pre.length > 1
            ? Plot.line(upVerSeg.pre, {
                x: "year",
                y: "value",
                stroke: COLOR_UPPER_BOUND,
                strokeWidth: dual.upVer.isConstantOnly ? 1.3 : 1.85,
                strokeDasharray: dual.upVer.isConstantOnly ? "4,3" : null,
                strokeOpacity: dual.upVer.isConstantOnly ? 0.7 : 0.95,
                curve: "step-after",
              })
            : null,
          upVerSeg.post.length > 1
            ? Plot.line(upVerSeg.post, {
                x: "year",
                y: "value",
                stroke: upVerSeg.postCol,
                strokeWidth: dual.upVer.has2026Update ? 2.25 : 1.6,
                strokeOpacity: dual.upVer.has2026Update ? 1 : 0.75,
                curve: "step-after",
              })
            : null,
          loVerSeg.pre.length > 1
            ? Plot.line(loVerSeg.pre, {
                x: "year",
                y: "value",
                stroke: COLOR_LOWER_BOUND,
                strokeWidth: dual.loVer.isConstantOnly ? 1.3 : 1.85,
                strokeDasharray: dual.loVer.isConstantOnly ? "4,3" : null,
                strokeOpacity: dual.loVer.isConstantOnly ? 0.7 : 0.95,
                curve: "step-after",
              })
            : null,
          loVerSeg.post.length > 1
            ? Plot.line(loVerSeg.post, {
                x: "year",
                y: "value",
                stroke: loVerSeg.postCol,
                strokeWidth: dual.loVer.has2026Update ? 2.25 : 1.6,
                strokeOpacity: dual.loVer.has2026Update ? 1 : 0.75,
                curve: "step-after",
              })
            : null,
          upStarTail.length > 1
            ? Plot.line(upStarTail, {
                x: "year",
                y: "value",
                stroke: COLOR_2026,
                strokeDasharray: "4,3",
                strokeWidth: 1.9,
                curve: "step-after",
              })
            : null,
          loStarTail.length > 1
            ? Plot.line(loStarTail, {
                x: "year",
                y: "value",
                stroke: COLOR_2026,
                strokeDasharray: "4,3",
                strokeWidth: 1.9,
                curve: "step-after",
              })
            : null,
          Plot.dot(dual.upVer.dots, {
            x: "year",
            y: "value",
            fill: (d) => (d.year >= 2026 ? COLOR_2026 : COLOR_UPPER_BOUND),
            r: 2.3,
          }),
          Plot.dot(dual.loVer.dots, {
            x: "year",
            y: "value",
            fill: (d) => (d.year >= 2026 ? COLOR_2026 : COLOR_LOWER_BOUND),
            r: 2.3,
          }),
          upStarDots.length || loStarDots.length
            ? Plot.dot([...upStarDots, ...loStarDots], {
                x: "year",
                y: "value",
                fill: theme.bg,
                stroke: COLOR_2026,
                strokeWidth: 1.8,
                r: 3.1,
              })
            : null,
          allHoverPts.length
            ? Plot.dot(
                allHoverPts,
                Plot.pointer({
                  x: "year",
                  y: "value",
                  maxRadius: 24,
                  r: 4.2,
                  fill: theme.bg,
                  stroke: "col",
                  strokeWidth: 1.8,
                })
              )
            : null,
          allHoverPts.length
            ? Plot.tip(
                allHoverPts,
                Plot.pointer({
                  x: "year",
                  y: "value",
                  maxRadius: 24,
                  title: "tip",
                })
              )
            : null,
        ].filter(Boolean),
      });
    },
  });
}

function renderTaoBoundZoom(container, cmeta, allRows, taoMeta, params) {
  let includeStarred = params.starred !== "0";
  const initialDual = buildTaoDualData(cmeta, allRows, includeStarred);
  let useLog = params.scale ? params.scale === "log" && initialDual.canLog : cmeta.use_log_y && initialDual.canLog;
  let redraw = () => {};
  let updateRecentStrip = () => {};

  const sync = () => {
    replaceParams({
      constant: cmeta.constant_id,
      starred: includeStarred ? "" : "0",
      scale: useLog === (cmeta.use_log_y && initialDual.canLog) ? "" : useLog ? "log" : "linear",
    });
    redraw();
    updateRecentStrip();
  };

  const controls = [];
  if (initialDual.canLog) {
    controls.push(
      segmentedControl(
        "Y-scale",
        [
          { value: "linear", label: "Linear" },
          { value: "log", label: "Log" },
        ],
        useLog ? "log" : "linear",
        (v) => {
          useLog = v === "log";
          sync();
        }
      )
    );
  }
  if (cmeta.n_starred > 0) {
    controls.push(
      checkboxControl(`Include unconfirmed (*) bounds (${cmeta.n_starred})`, includeStarred, (c) => {
        includeStarred = c;
        sync();
      })
    );
  }

  const legend = el(
    "div",
    { class: "pers-legend" },
    el("span", { class: "pers-legend-item" }, el("span", { class: "pers-swatch", style: { background: COLOR_UPPER_BOUND } }), "Upper bound (stepping ↓)"),
    el("span", { class: "pers-legend-item" }, el("span", { class: "pers-swatch", style: { background: COLOR_LOWER_BOUND } }), "Lower bound (stepping ↑)"),
    el("span", { class: "pers-legend-item" }, el("span", { class: "pers-swatch", style: { background: COLOR_2026 } }), "2026+ update & ribbon"),
    cmeta.n_starred > 0
      ? el(
          "span",
          { class: "pers-legend-item" },
          el("span", {
            class: "pers-swatch",
            style: { background: "var(--panel)", border: `1.8px solid ${COLOR_2026}`, borderRadius: "50%" },
          }),
          "Unconfirmed (*, dashed)"
        )
      : null
  );

  const zoom = renderZoomFrame({
    title: `${cmeta.title} (C_${cmeta.constant_id})`,
    subtitle: `${cmeta.subtitle}. Both upper and lower standing-record ladders from teorth/optimizationproblems (${cmeta.first_year}–present); shaded band shows remaining open interval. Serious unconfirmed (*) bounds are included by default as dashed lines with hollow circles.`,
    datasetId: "math-bounds-tao",
    provenance: { all: true },
    primaryFile: "bounds.csv",
    meta: { ...taoMeta, unit: `${cmeta.title} (upper & lower bounds)` },
    legendNode: legend,
    controls,
    backAction: { label: "Math Bounds", onClick: () => navigate("curve-bending", "math-bounds", includeStarred ? {} : { starred: "0" }) },
    footnote: `Verified bracket: ${fmtTaoBracketBadge(cmeta.lower_verified, cmeta.upper_verified, false)} · Incl. unconfirmed (*): ${fmtTaoBracketBadge(cmeta.lower_all, cmeta.upper_all, cmeta.n_starred > 0)} · Source: ${cmeta.tao_url}`,
    renderPlot: (width) => {
      const theme = getPlotTheme();
      const dual = buildTaoDualData(cmeta, allRows, includeStarred);
      const bg2026 = build2026Marks([{ x: dual.xStart }, { x: dual.xEnd }], false);
      const effectiveLog = useLog && dual.canLog;
      const yPad = effectiveLog ? 0 : Math.max((dual.maxY - dual.minY) * 0.1, Math.abs(dual.maxY) * 0.02 || 0.05);
      const yDom = effectiveLog ? [dual.minY * 0.8, dual.maxY * 1.2] : [dual.minY - yPad, dual.maxY + yPad];

      const upVerDots = dual.upVer.dots;
      const loVerDots = dual.loVer.dots;
      const upStarDots = includeStarred ? dual.up.dots.filter((d) => d.is_starred) : [];
      const loStarDots = includeStarred ? dual.lo.dots.filter((d) => d.is_starred) : [];
      const upStarTail = buildTaoStarredTail(dual.upVer.pts, dual.up.pts, upStarDots);
      const loStarTail = buildTaoStarredTail(dual.loVer.pts, dual.lo.pts, loStarDots);
      const splitSideZoom = (sideData, baseCol) => {
        const pre = [];
        const post = [];
        const pts = sideData.pts;
        if (!pts.length) return { pre, post, postCol: baseCol };
        if (sideData.isConstantOnly) return { pre: pts, post: [], postCol: baseCol };
        for (const p of pts) {
          if (p.year < CUT_YEAR_2026) pre.push(p);
          else post.push(p);
        }
        if (pre.length && post.length) {
          const bridge = { year: CUT_YEAR_2026, value: pre[pre.length - 1].value };
          pre.push(bridge);
          post.unshift(bridge);
        }
        return { pre, post, postCol: sideData.has2026Update ? COLOR_2026 : baseCol };
      };
      const upVerSeg = splitSideZoom(dual.upVer, COLOR_UPPER_BOUND);
      const loVerSeg = splitSideZoom(dual.loVer, COLOR_LOWER_BOUND);

      const converged =
        Number.isFinite(dual.up.latestVal) &&
        Number.isFinite(dual.lo.latestVal) &&
        Math.abs(dual.up.latestVal - dual.lo.latestVal) <= 1e-9;
      const endLabels = [];
      if (Number.isFinite(dual.up.latestVal)) {
        const star = upStarDots.length || (converged && loStarDots.length) ? "*" : "";
        endLabels.push({
          year: dual.xEnd,
          value: dual.up.latestVal,
          txt: converged ? `= ${fmtCompactVal(dual.up.latestVal)}${star}` : `Upper: ${fmtCompactVal(dual.up.latestVal)}${star}`,
          col: dual.up.has2026Update || upStarDots.length || (converged && loStarDots.length) ? COLOR_2026 : COLOR_UPPER_BOUND,
          dy: -9,
        });
      }
      if (Number.isFinite(dual.lo.latestVal) && !converged) {
        endLabels.push({
          year: dual.xEnd,
          value: dual.lo.latestVal,
          txt: `Lower: ${fmtCompactVal(dual.lo.latestVal)}${loStarDots.length ? "*" : ""}`,
          col: dual.lo.has2026Update || loStarDots.length ? COLOR_2026 : COLOR_LOWER_BOUND,
          dy: 12,
        });
      }

      return Plot.plot({
        width,
        height: 410,
        marginLeft: 66,
        marginRight: 28,
        marginTop: 22,
        marginBottom: 42,
        style: plotStyle(),
        x: {
          domain: [dual.xStart, dual.xEnd],
          label: "Year",
          labelAnchor: "center",
          tickFormat: (d) => String(Math.round(d)),
          grid: true,
        },
        y: {
          type: effectiveLog ? "log" : "linear",
          domain: yDom,
          tickFormat: fmtCompactVal,
          label: `${cmeta.title} (upper & lower bounds${effectiveLog ? ", log scale" : ""})`,
          labelAnchor: "center",
          grid: true,
        },
        marks: [
          ...bg2026,
          dual.bracket.length > 1
            ? Plot.areaY(dual.bracket, {
                x: "year",
                y1: "lo",
                y2: "hi",
                fill: "#64748b",
                fillOpacity: 0.1,
                curve: "step-after",
              })
            : null,
          upVerSeg.pre.length > 1
            ? Plot.line(upVerSeg.pre, {
                x: "year",
                y: "value",
                stroke: COLOR_UPPER_BOUND,
                strokeWidth: dual.upVer.isConstantOnly ? 1.5 : 2.2,
                strokeDasharray: dual.upVer.isConstantOnly ? "5,4" : null,
                curve: "step-after",
              })
            : null,
          upVerSeg.post.length > 1
            ? Plot.line(upVerSeg.post, {
                x: "year",
                y: "value",
                stroke: upVerSeg.postCol,
                strokeWidth: dual.upVer.has2026Update ? 2.4 : 2.0,
                curve: "step-after",
              })
            : null,
          loVerSeg.pre.length > 1
            ? Plot.line(loVerSeg.pre, {
                x: "year",
                y: "value",
                stroke: COLOR_LOWER_BOUND,
                strokeWidth: dual.loVer.isConstantOnly ? 1.5 : 2.2,
                strokeDasharray: dual.loVer.isConstantOnly ? "5,4" : null,
                curve: "step-after",
              })
            : null,
          loVerSeg.post.length > 1
            ? Plot.line(loVerSeg.post, {
                x: "year",
                y: "value",
                stroke: loVerSeg.postCol,
                strokeWidth: dual.loVer.has2026Update ? 2.4 : 2.0,
                curve: "step-after",
              })
            : null,
          upStarTail.length > 1
            ? Plot.line(upStarTail, {
                x: "year",
                y: "value",
                stroke: COLOR_2026,
                strokeDasharray: "5,3",
                strokeWidth: 2.1,
                curve: "step-after",
              })
            : null,
          loStarTail.length > 1
            ? Plot.line(loStarTail, {
                x: "year",
                y: "value",
                stroke: COLOR_2026,
                strokeDasharray: "5,3",
                strokeWidth: 2.1,
                curve: "step-after",
              })
            : null,
          Plot.dot(upVerDots, {
            x: "year",
            y: "value",
            fill: (d) => (d.year >= 2026 ? COLOR_2026 : COLOR_UPPER_BOUND),
            stroke: theme.bg,
            strokeWidth: 1,
            r: 4.3,
            tip: true,
            title: (d) =>
              `${cmeta.title} (C_${cmeta.constant_id}) — Upper bound\nDate: ${d.date || fmtYearDecLabel(d.year)}\nBound: ${d.value}\nRef: ${d.reference || "—"}`,
          }),
          Plot.dot(loVerDots, {
            x: "year",
            y: "value",
            fill: (d) => (d.year >= 2026 ? COLOR_2026 : COLOR_LOWER_BOUND),
            stroke: theme.bg,
            strokeWidth: 1,
            r: 4.3,
            tip: true,
            title: (d) =>
              `${cmeta.title} (C_${cmeta.constant_id}) — Lower bound\nDate: ${d.date || fmtYearDecLabel(d.year)}\nBound: ${d.value}\nRef: ${d.reference || "—"}`,
          }),
          upStarDots.length || loStarDots.length
            ? Plot.dot([...upStarDots, ...loStarDots], {
                x: "year",
                y: "value",
                fill: theme.bg,
                stroke: COLOR_2026,
                strokeWidth: 2,
                r: 4.8,
                tip: true,
                title: (d) =>
                  `${cmeta.title} (C_${cmeta.constant_id}) — ${d.side === "upper" ? "Upper" : "Lower"} bound (* unconfirmed / minimal verification)\nDate: ${d.date || fmtYearDecLabel(d.year)}\nBound: ${d.value}*\nRef: ${d.reference || "—"}`,
              })
            : null,
          ...endLabels.map((lbl) =>
            Plot.text([lbl], {
              x: "year",
              y: "value",
              text: "txt",
              dx: -10,
              dy: lbl.dy,
              textAnchor: "end",
              fontSize: 10.5,
              fontWeight: 600,
              fill: lbl.col,
              stroke: theme.bg,
              strokeWidth: 3.2,
              paintOrder: "stroke",
            })
          ),
        ].filter(Boolean),
      });
    },
  });

  redraw = zoom.redraw;
  container.appendChild(zoom.element);

  const recentStripEl = el("div", { class: "annot-strip", style: { marginTop: "10px" } });
  container.appendChild(recentStripEl);
  updateRecentStrip = () => {
    const curDual = buildTaoDualData(cmeta, allRows, includeStarred);
    const recent2026 = [...curDual.up.dots, ...curDual.lo.dots]
      .filter((d) => d.year >= CUT_YEAR_2026)
      .sort((a, b) => a.year - b.year);
    recentStripEl.innerHTML = "";
    if (!recent2026.length) {
      recentStripEl.style.display = "none";
      return;
    }
    recentStripEl.style.display = "";
    const shown = recent2026.length > 10 ? recent2026.slice(-10) : recent2026;
    for (const d of shown) {
      recentStripEl.appendChild(
        el(
          "div",
          { class: "annot-item" },
          el(
            "strong",
            {},
            `${d.date || fmtYearDecLabel(d.year)} · ${d.side === "upper" ? "Upper ≤" : "Lower ≥"} ${d.value}${d.is_starred ? "* (unconfirmed)" : ""}:`
          ),
          el("span", {}, d.reference || "—")
        )
      );
    }
  };
  updateRecentStrip();
}

function curlQuarterIsPartial(d, asOfDate = NOW_DATE_2026) {
  const q = Math.floor(d.date.getUTCMonth() / 3) + 1;
  const end = new Date(Date.UTC(d.date.getUTCFullYear(), q * 3, 1));
  return end > asOfDate;
}

/** curl advisories are stored sparse (quarters with none are absent); fill them with zeros for the flow view. */
function fillCurlQuarters(curlCum, fromYear) {
  const byQ = new Map(curlCum.map((d) => [d.quarter, d]));
  const last = curlCum[curlCum.length - 1];
  const out = [];
  let prev = [...curlCum].reverse().find((d) => d.date.getUTCFullYear() < fromYear) || null;
  for (let y = fromYear; y <= last.date.getUTCFullYear(); y++) {
    for (let q = 1; q <= 4; q++) {
      const key = `${y}-Q${q}`;
      const date = parseQuarterToDate(key);
      if (date > last.date) break;
      const hit = byQ.get(key);
      if (hit) prev = hit;
      out.push(
        hit || {
          quarter: key,
          date,
          total: 0,
          ai_attributed: 0,
          other_attributed: 0,
          cum_total: prev ? prev.cum_total : 0,
          cum_ai: prev ? prev.cum_ai : 0,
          cum_other: prev ? prev.cum_other : 0,
        }
      );
    }
  }
  return out;
}

function makeCurlFlowCard(curlCum, asOfDate = NOW_DATE_2026) {
  const filled = fillCurlQuarters(curlCum, 2014);
  const complete = filled.filter((d) => !curlQuarterIsPartial(d, asOfDate));
  const partial = filled.filter((d) => curlQuarterIsPartial(d, asOfDate));
  const lastFull = complete[complete.length - 1];
  const toPt = (d, isPartial) => ({
    x: d.date,
    y: d.total,
    unconfirmed: isPartial,
    tip: `curl advisories (${d.quarter}${isPartial ? ", partial quarter" : ""})\nIn quarter: +${d.total} (AI-attributed: ${d.ai_attributed})\nCumulative: ${d.cum_total}`,
  });
  return renderFacetCard({
    title: "curl vulnerabilities per quarter",
    subtitle: "Disclosed curl advisories per quarter since 2014",
    badge: lastFull ? `+${lastFull.total} / quarter` : "live",
    badgeTone: "live",
    footerLeft: partial.length ? "cyber-curl · hollow = partial quarter" : `cyber-curl · ${lastFull.quarter}`,
    footerRight: "Zoom →",
    onClick: () => navigate("curve-bending", "cyber", { series: "curl", view: "flow" }),
    renderPlot: (width) =>
      renderUnifiedFacetPlot({
        width,
        points: complete.map((d) => toPt(d, false)),
        unconfirmedPoints: partial.map((d) => toPt(d, true)),
        isDate: true,
        curveType: "linear",
        yDomain: [0, Math.max(1, ...filled.map((d) => d.total)) * 1.05],
      }),
  });
}

function makeCurlFacetCard(curlCum) {
  const curlRecent = curlCum.filter((d) => d.date.getUTCFullYear() >= 2014);
  const latestCurl = curlCum[curlCum.length - 1];
  return renderFacetCard({
    title: "curl vulnerabilities (cumulative)",
    subtitle: "Cumulative disclosed curl advisories since 2014",
    badge: `${latestCurl.cum_total} total`,
    badgeTone: "live",
    footerLeft: `cyber-curl · ${latestCurl.quarter}`,
    footerRight: "Zoom →",
    onClick: () => navigate("curve-bending", "cyber", { series: "curl" }),
    renderPlot: (width) =>
      renderUnifiedFacetPlot({
        width,
        points: curlRecent.map((d) => ({
          x: d.date,
          y: d.cum_total,
          tip: `curl advisories (${d.quarter})\nCumulative: ${d.cum_total} (+${d.total} in qtr · AI: ${d.ai_attributed})`,
        })),
        isDate: true,
        curveType: "linear",
      }),
  });
}

function makeErdosSolvedCard(erdosRows) {
  const latestErdos = erdosRows[erdosRows.length - 1];
  return renderFacetCard({
    title: "Erdős problems solved (fixed N=992)",
    subtitle: "Resolved out of the fixed 992-problem Aug 2025 cohort",
    badge: `${latestErdos.fixed_solved} / ${latestErdos.fixed_cohort_total}`,
    badgeTone: "live",
    footerLeft: `+${latestErdos.fixed_newly_solved} since Aug 2025 · ${latestErdos.dateStr}`,
    footerRight: "Zoom →",
    onClick: () => navigate("curve-bending", "math-problems", { series: "erdos" }),
    renderPlot: (width) =>
      renderUnifiedFacetPlot({
        width,
        points: erdosRows.map((d) => ({
          x: d.date,
          y: d.fixed_solved,
          tip: `Erdős fixed N=992 (${d.dateStr})\nSolved: ${d.fixed_solved} / ${d.fixed_cohort_total} (+${d.fixed_newly_solved})\nCommit: ${d.commit_sha || "—"}`,
        })),
        isDate: true,
        curveType: "linear",
      }),
  });
}

function makeErdosLeanCard(erdosRows) {
  const latestErdos = erdosRows[erdosRows.length - 1];
  return renderFacetCard({
    title: "Erdős Lean formalizations (fixed N=992)",
    subtitle: "Lean-formalized statements in the fixed 992-problem cohort",
    badge: `${latestErdos.fixed_lean_formalized} (${Math.round((100 * latestErdos.fixed_lean_formalized) / latestErdos.fixed_cohort_total)}%)`,
    badgeTone: "live",
    footerLeft: `math-erdos · ${latestErdos.dateStr}`,
    footerRight: "Zoom →",
    onClick: () => navigate("curve-bending", "math-problems", { series: "erdos" }),
    renderPlot: (width) =>
      renderUnifiedFacetPlot({
        width,
        points: erdosRows.map((d) => ({
          x: d.date,
          y: d.fixed_lean_formalized,
          tip: `Erdős Lean formalizations (${d.dateStr})\nFormalized: ${d.fixed_lean_formalized} / ${d.fixed_cohort_total} (${((100 * d.fixed_lean_formalized) / d.fixed_cohort_total).toFixed(1)}%)\nCommit: ${d.commit_sha || "—"}`,
        })),
        isDate: true,
        curveType: "linear",
      }),
  });
}

function makeNanogptFacetCard(nanoAccepted) {
  const latestNano = nanoAccepted[nanoAccepted.length - 1];
  return renderFacetCard({
    title: "modded-nanogpt speedup (×)",
    subtitle: "Training speedup vs May 2024 baseline on 8×H100 (log ↑)",
    badge: `${latestNano.speedup.toFixed(1)}×`,
    badgeTone: "live",
    footerLeft: `algorithms-nanogpt · ${latestNano.dateStr}`,
    footerRight: "Zoom →",
    onClick: () => navigate("curve-bending", "optimization", { series: "nanogpt" }),
    renderPlot: (width) =>
      renderUnifiedFacetPlot({
        width,
        points: nanoAccepted.map((d) => ({
          x: d.date,
          y: d.speedup,
          tip: `modded-nanogpt #${d.record || "PR"} (${d.dateStr})\nSpeedup: ${d.speedup.toFixed(2)}× (${d.minutes} min)\nBy: ${d.agent}${d.ai_system ? ` (${d.ai_system})` : ""}`,
        })),
        isDate: true,
        curveType: "step-after",
        yType: "log",
        yTickFormat: (v) => `${v}×`,
      }),
  });
}

function fmtRateBadge(rate) {
  if (!Number.isFinite(rate)) return "—";
  const sign = rate > 0.05 ? "+" : rate < -0.05 ? "−" : "";
  return `${sign}${Math.abs(rate).toFixed(1)}%/yr`;
}

function makeForecastPanelOverviewCard(fe, slug, title, subtitle) {
  const sm = fe.metaBySlug.get(slug);
  const rawPts = (fe.bySlug.get(slug) || []).filter((p) => Number.isFinite(p.t) && Number.isFinite(p.y) && p.y > 0);
  if (!sm || !rawPts.length) return null;
  const xOf = (p) => (sm.cadence === "annual" ? p.t + 0.5 : p.t);
  const confirmed = rawPts.filter((p) => !p.provisional);
  const provisional = rawPts.filter((p) => p.provisional);
  const toPt = (p) => ({
    x: xOf(p),
    y: p.y,
    unconfirmed: p.provisional,
    tip: `${title || sm.short}\nPeriod: ${p.period}${p.provisional ? " (provisional)" : ""}\n${sm.metric}: ${fmtCompactVal(p.y)}${Number.isFinite(sm.dev) ? `\n2026 vs pre-2026 trend: ${sm.dev > 0 ? "+" : ""}${Math.round(sm.dev)}%` : ""}`,
  });
  const badge = Number.isFinite(sm.dev)
    ? `2026 ${sm.dev > 0 ? "+" : ""}${Math.round(sm.dev)}%`
    : fmtRateBadge(sm.slope);
  const badgeTone = Number.isFinite(sm.dev) ? (sm.dev < 0 ? "live" : "warn") : "";
  return renderFacetCard({
    title: title || sm.short,
    subtitle: subtitle || `${sm.about} (${sm.first}–${sm.last}, inverted ↑)`,
    badge,
    badgeTone,
    footerLeft: `${sm.first}–${sm.last}${provisional.length ? " · hollow = provisional" : ""} · inverted ↑`,
    footerRight: "Zoom →",
    onClick: () => navigate("curve-bending", "forecast-error", { series: slug }),
    renderPlot: (width) =>
      renderUnifiedFacetPlot({
        width,
        points: confirmed.map(toPt),
        unconfirmedPoints: provisional.map(toPt),
        isDate: false,
        curveType: "linear",
        yType: "log",
        yReverse: true,
      }),
  });
}

function makePredictionPanelOverviewCard(pe, slug, title, subtitle) {
  const sm = pe.metaBySlug.get(slug);
  const records = (pe.bySlug.get(slug) || []).filter((p) => p.record && Number.isFinite(p.y));
  if (!sm || !records.length) return null;
  const released = records.filter((p) => p.released);
  const unreleased = records.filter((p) => !p.released);
  const toPt = (p) => ({
    x: p.date,
    y: p.y,
    unconfirmed: !p.released,
    tip: `${title || sm.short}\n${p.model} · ${p.lab}\nDate: ${p.dateStr}${p.released ? "" : " (unreleased)"}\n${sm.metric}: ${fmtCompactVal(p.y)}`,
  });
  const fmtX = (v) => (v >= 10 ? `${Math.round(v)}×` : `${v.toFixed(1)}×`);
  return renderFacetCard({
    title: title || sm.short,
    subtitle: subtitle || `${sm.about} (${sm.first}–${sm.last}, inverted ↑)`,
    badge: Number.isFinite(sm.accel) ? `${fmtX(sm.accel)} pace` : "live",
    badgeTone: Number.isFinite(sm.accel) && sm.accel >= 1 ? "live" : "",
    footerLeft: `${sm.first}–${sm.last}${unreleased.length ? " · hollow = unreleased" : ""} · inverted ↑`,
    footerRight: "Zoom →",
    onClick: () => navigate("curve-bending", "prediction-error", { series: slug }),
    renderPlot: (width) =>
      renderUnifiedFacetPlot({
        width,
        points: released.map(toPt),
        unconfirmedPoints: unreleased.map(toPt),
        isDate: true,
        curveType: "step-after",
        yType: sm.transform === "log" && records.every((p) => p.y > 0) ? "log" : "linear",
        yReverse: true,
      }),
  });
}

async function renderOverviewTab(container) {
  const [erdosRows, nanoRaw, disc, fe, pe, tao, sci] = await Promise.all([
    loadCsv("math-erdos", "data.csv", parseErdosRow),
    loadCsv("algorithms-nanogpt", "data.csv", parseNanogptRow),
    loadDiscoveryBundle(),
    loadForecastPanelOverview(),
    loadPredictionPanelOverview(),
    loadTaoBoundsBundle(),
    loadDiscoveryBundle("scientific-discoveries"),
  ]);
  if (!container.isConnected) return;

  const nanoAll = addNanogptSpeedup(nanoRaw);
  const nanoAccepted = computeMonotonicFrontier(
    nanoAll.filter((d) => d.kind === "record"),
    "speedup"
  );

  const discCard = (tabId, slug, opts = {}) => {
    const sm = disc.metaBySlug.get(slug);
    const pts = disc.bySlug.get(slug) || [];
    return sm && pts.length ? makeDiscoveryFacetCard(sm, pts, tabId, opts) : null;
  };

  const taoCard = (cid) => {
    const cm = tao.metaById.get(cid);
    const rows = tao.byId.get(cid) || [];
    return cm && rows.length ? makeTaoBoundCard(cm, rows, true) : null;
  };

  container.appendChild(
    renderInclusionBox({
      criteria: [
        {
          title: "No outcome selection",
          text: "Series are chosen ex ante as relevant real-world progress indicators—never conditioned on recent progress or whether a curve has bent (flat and non-accelerating series are retained).",
        },
        {
          title: "Pre-AI baseline required",
          text: "Must include pre-AI / pre-trend history so any post-2026 shift can be judged against the historical trajectory (excludes AI-era-only series such as FrontierMath Open Problems).",
        },
        {
          title: "Cardinal value or fixed-cohort closures",
          text: "Prioritizes general-purpose ledgers, cardinal performance metrics (speedups, mathematical bounds, forecast error), or closures from a fixed problem set rather than raw submission volume (excludes arXiv counts).",
        },
        {
          title: "Serious unconfirmed results included",
          text: "Includes reasonably serious unconfirmed / active developments (e.g., Clay 'Active' Navier–Stokes & Lean-verified Riemann Hypothesis, pending Hutter Prize records, minimal-verification (*) math bounds) rendered as dashed lines with hollow circles.",
        },
        {
          title: "Balanced domain summary",
          text: "Displays 3 representative series per domain; full domain catalogues live in each sub-tab.",
        },
      ],
      links: [
        { label: "METR: Have We Seen an Acceleration in Discoveries? (Aug 2026)", url: "https://metr.org/notes/2026-08-14-llm-contribution-to-discoveries/" },
        { label: "FRI: How Close Is Recursive Self-Improvement? (Nov 2026)", url: "https://forecastingresearch.org/research/recursive-self-improvement" },
        { label: "Binder: Quantifying the Mathocalypse (Dec 2026)", url: "https://defensesindepth.bio/quantifying-the-mathocalypse/" },
        { label: "New Things Under the Sun: Growth with Incomplete Automation (Dec 2026)", url: "https://www.newthingsunderthesun.com/pub/c8iblevg" },
        { label: "Has forecast error fallen? (Forecast Error tab)", hash: "#curve-bending/forecast-error" },
      ],
    })
  );

  // Compact top legend strip
  container.appendChild(
    el(
      "div",
      { class: "cb-overview-bar" },
      el("span", { class: "cb-key" }, el("span", { class: "cb-line", style: { background: SERIES_COLORS.primary } }), "Pre-2026"),
      el("span", { class: "cb-key" }, el("span", { class: "cb-band" }), el("span", { class: "cb-line", style: { background: COLOR_2026 } }), "2026 onwards"),
      el("span", { class: "cb-key" }, el("span", { class: "cb-line-dashed" }), el("span", { class: "cb-hollow-dot" }), "Unconfirmed (serious*)"),
      el("span", {}, "Hollow points also mark provisional/partial 2026 values · hover for details · click to zoom")
    )
  );

  // 1. CYBER (3 general-purpose vulnerability ledgers — curl sits with target-specific ledgers on Cyber tab)
  const cyberCards = [
    discCard("cyber", "cyber-nvd-disclosed", {
      title: "NVD-published CVEs (cumulative)",
      subtitle: "Cumulative disclosed CVEs across all software in NIST NVD",
    }),
    discCard("cyber", "cyber-kev-exploited", {
      title: "CISA Known Exploited Vulnerabilities",
      subtitle: "Cumulative additions to CISA KEV catalogue",
    }),
    discCard("cyber", "cyber-oss-fuzz", {
      title: "OSS-Fuzz vulnerability records",
      subtitle: "Cumulative vulnerabilities found across open-source projects",
    }),
  ].filter(Boolean);

  // 2. MATH PROBLEMS (3 canonical lists with pre-trend — fixed N=992 Erdős cohort, Millennium Prize, Smale's 1998 list)
  const mathProblemCards = [
    makeErdosSolvedCard(erdosRows),
    discCard("math-problems", "math-millennium", {
      title: "Millennium Prize Problems",
      subtitle: "Unresolved out of 7 (2000–2026, incl. Clay Active*, inverted ↑)",
    }),
    discCard("math-problems", "math-smale", {
      title: "Smale's problems (1998 list)",
      subtitle: "Unresolved out of 19 (1998–2026, incl. Lean-verified*, inverted ↑)",
    }),
  ].filter(Boolean);

  // 3. MATH BOUNDS (3 prominent cardinal bounds from teorth/optimizationproblems — no step counts)
  const mathBoundCards = [taoCard("15a"), taoCard("8a"), taoCard("4a")].filter(Boolean);

  // 4. OPTIMIZATION (3 cards)
  const optimizationCards = [
    makeNanogptFacetCard(nanoAccepted),
    discCard("optimization", "algorithms-enwik9", {
      title: "Hutter Prize enwik9 compression",
      subtitle: "Standing compressed size record in MB (incl. unconfirmed*, inverted ↑)",
    }),
    discCard("optimization", "algorithms-stockfish", {
      title: "Stockfish dev builds (Elo gain)",
      subtitle: "Measured strength gain over baseline engine",
    }),
  ].filter(Boolean);

  // 5. FORECAST ERROR (3 short-horizon <=6mo flagship series from forecast-error-panel, incl. 2026 data)
  const forecastCards = [
    makeForecastPanelOverviewCard(fe, "ecmwf-monthly-d5", "ECMWF 500 hPa height · day 5", "Monthly northern-hemisphere RMSE (2011–2026, inverted ↑)"),
    makeForecastPanelOverviewCard(fe, "fs-sport-football-odds-brier", "Football pre-match odds · Brier", "Hours–days before kick-off across thousands of matches (2002–2026*, inverted ↑)"),
    makeForecastPanelOverviewCard(fe, "fs-wx-nhc-track-48h", "NHC hurricane track error · 48h", "Atlantic official track error in nm (1970–2026*, inverted ↑)"),
  ].filter(Boolean);

  // 6. PREDICTION ERROR (3 included 2026-active series from prediction-error-panel)
  const predictionCards = [
    makePredictionPanelOverviewCard(pe, "ppl-openai-code", "OpenAI coding perplexity", "Log-loss on OpenAI's held-out coding corpus (2022–2026, inverted ↑)"),
    makePredictionPanelOverviewCard(pe, "ppl-anthropic-code", "Anthropic coding perplexity", "Log-loss on Anthropic's held-out coding corpus (2023–2026, inverted ↑)"),
    makePredictionPanelOverviewCard(pe, "tab-tabarena-all", "TabArena tabular prediction", "Held-out tabular ML error across 51 datasets (2014–2026, inverted ↑)"),
  ].filter(Boolean);

  container.append(
    renderDomainSection("Cyber", "cyber", cyberCards),
    renderDomainSection("Math Problems", "math-problems", mathProblemCards),
    renderDomainSection("Math Bounds", "math-bounds", mathBoundCards),
    renderDomainSection("Optimization", "optimization", optimizationCards),
    renderDomainSection("Scientific Discoveries", "discoveries",
      ["sci-exoplanets", "sci-molecules", "sci-mammals"].map((slug) => scienceCard(sci, slug, false))),
    ...(forecastCards.length ? [renderDomainSection("Forecast Error", "forecast-error", forecastCards)] : []),
    ...(predictionCards.length ? [renderDomainSection("Prediction Error", "prediction-error", predictionCards)] : [])
  );
}

async function renderCyberTab(container, params) {
  const [disc, meta, rawRows] = await Promise.all([
    loadDiscoveryBundle(),
    getMeta("cyber-curl"),
    loadCsv("cyber-curl", "data.csv", parseCurlRow),
  ]);
  const rows = computeCurlCumulative(rawRows);
  const curlAsOf = parseAsOfDate(meta?.as_of);
  const sevBundle = await loadCyberSeverity();
  if (!container.isConnected) return;
  const sevSlugOf = (seriesParam) => (seriesParam === "curl" ? "cyber-curl" : seriesParam);
  const goSeverity = (seriesParam) => (v, view) =>
    navigate("curve-bending", "cyber", { series: seriesParam, sev: v, ...(view === "flow" ? { view: "flow" } : {}) });

  if (params && params.series && parseSev(params.sev) !== "all" && sevBundle.bySlug.has(sevSlugOf(params.series))) {
    renderCyberSeverityZoom(container, sevBundle.bySlug.get(sevSlugOf(params.series)), sevBundle.meta, params.series, params);
    return;
  }

  if (params && params.series && params.series !== "curl" && disc.metaBySlug.has(params.series)) {
    const sm = disc.metaBySlug.get(params.series);
    renderDiscoverySeriesZoom(container, sm, disc.bySlug.get(sm.slug) || [], "cyber", "Cyber", disc.meta, {
      allowFlow: true,
      params,
      onSeverity: sevBundle.bySlug.has(sm.slug) ? goSeverity(sm.slug) : null,
    });
    return;
  }

  if (!params || params.series !== "curl") {
    let tabView = params && params.view === "flow" ? "flow" : "cumulative";
    let tabSev = parseSev(params && params.sev);
    container.appendChild(
      renderInclusionBox({
        criteria: [
          {
            title: "No outcome selection",
            text: "Tracks established public vulnerability disclosure ledgers ex ante, regardless of whether AI-attributed disclosures have accelerated or remained flat.",
          },
          {
            title: "Pre-AI baseline required",
            text: "Requires multi-year historical disclosure records prior to 2026 so recent rates can be compared to pre-AI trajectories.",
          },
          {
            title: "General-purpose priority",
            text: "Highlights broad cross-ecosystem catalogues (NVD, CISA KEV, OSS-Fuzz) alongside major target software (Microsoft, Firefox, OpenSSL, curl).",
          },
          {
            title: "Measurement caveat",
            text: "Advisory counts reflect submission, disclosure, and triage volume as well as underlying vulnerability-discovery capability.",
          },
        ],
        links: [
          { label: "Google Threat Intel: Vulnerability Discovery & Exploitation Trends in the AI Era (Sep 2026)", url: "https://cloud.google.com/blog/topics/threat-intelligence/vulnerability-discovery-and-exploitation-trends-in-the-ai-era" },
          { label: "METR: Have We Seen an Acceleration in Discoveries? (Aug 2026)", url: "https://metr.org/notes/2026-08-14-llm-contribution-to-discoveries/" },
          { label: "VulnCheck: State of Exploitation 1H-2026", url: "https://www.vulncheck.com/blog/state-of-exploitation-1h-2026" },
          { label: "CSA Research Note: AI Vulnerability Disclosure Velocity (May 2026)", url: "https://labs.cloudsecurityalliance.org/research/csa-research-note-ai-vuln-discovery-velocity-disclosure-cris/" },
        ],
      })
    );

    const generalSlugs = ["cyber-nvd-disclosed", "cyber-kev-exploited", "cyber-oss-fuzz"];
    const targetSlugs = ["cyber-microsoft", "cyber-firefox", "cyber-openssl"];
    const gridHost = el("div");
    const legendHost = el("span", {});
    const redrawGrid = () => {
      const isFlow = tabView === "flow";
      legendHost.replaceChildren(
        tabSev === "split"
          ? renderSeverityLegend(SEV_LEVELS, isFlow)
          : el(
              "span",
              { style: { fontSize: "12px", color: "var(--muted)" } },
              tabSev === "all"
                ? "Flow = new entries per quarter (per month for Microsoft); a hollow final point is a period still in progress."
                : `${sevLevelName(tabSev)} only. Rating schemes differ by ledger (see each card); Microsoft's Important is shown as High.`
            )
      );
      const makeDisc = (slug) => {
        if (tabSev !== "all" && sevBundle.bySlug.has(slug)) return makeSeverityCard(sevBundle.bySlug.get(slug), slug, tabSev, tabView);
        const sm = disc.metaBySlug.get(slug);
        if (!sm) return null;
        const pts = disc.bySlug.get(slug) || [];
        return isFlow && sm.kind === "counts" ? makeDiscoveryFlowCard(sm, pts, "cyber") : makeDiscoveryFacetCard(sm, pts, "cyber");
      };
      const generalCards = generalSlugs.map(makeDisc).filter(Boolean);
      const curlCard =
        tabSev !== "all" && sevBundle.bySlug.has("cyber-curl")
          ? makeSeverityCard(sevBundle.bySlug.get("cyber-curl"), "curl", tabSev, tabView)
          : isFlow
            ? makeCurlFlowCard(rows, curlAsOf)
            : makeCurlFacetCard(rows);
      const targetCards = [...targetSlugs.map(makeDisc).filter(Boolean), curlCard];
      gridHost.replaceChildren(
        renderFacetGroup({
          title: "General-purpose vulnerability ledgers",
          subtitle: `${generalCards.length} cross-ecosystem catalogues · hover points for details · click to zoom`,
          gridClass: "facet-grid-3",
          items: generalCards,
        }),
        renderFacetGroup({
          title: "Target-specific disclosure ledgers",
          subtitle: `${targetCards.length} individual software targets`,
          gridClass: "facet-grid-3",
          items: targetCards,
        })
      );
    };

    container.appendChild(
      el(
        "div",
        { class: "cb-controls-bar" },
        segmentedControl(
          "Series",
          [
            { value: "cumulative", label: "Cumulative (stock)" },
            { value: "flow", label: "Per-period flow" },
          ],
          tabView,
          (v) => {
            tabView = v;
            replaceParams({ view: v === "flow" ? "flow" : "" });
            redrawGrid();
          }
        ),
        segmentedControl("Severity", SEV_OPTIONS, tabSev, (v) => {
          tabSev = v;
          replaceParams({ sev: v === "all" ? "" : v });
          redrawGrid();
        }),
        legendHost
      )
    );
    redrawGrid();
    container.append(
      gridHost,
      renderLineageDrawer(disc.meta, "curve-bending-series"),
      renderLineageDrawer(sevBundle.meta, "cyber-severity")
    );
    return;
  }

  const state = {
    view: params.view === "flow" ? "flow" : "cumulative",
    from: ["2000", "2014", "2022"].includes(params.from) ? params.from : "2014",
    split: params.split !== "0",
  };

  let redrawFn = () => {};
  let curlUnitEl = null;
  const curlUnit = () => (state.view === "flow" ? "disclosures / quarter" : "cumulative disclosures");
  const sync = () => {
    replaceParams({
      series: "curl",
      view: state.view === "cumulative" ? "" : state.view,
      from: state.from === "2014" ? "" : state.from,
      split: state.split ? "" : "0",
    });
    if (curlUnitEl) curlUnitEl.textContent = curlUnit();
    redrawFn();
  };

  const legendNode = el(
    "div",
    { class: "legend-row" },
    el("span", { class: "legend-pill is-static" }, el("span", { class: "swatch", style: { background: SERIES_COLORS.primary } }), "Total cumulative"),
    el("span", { class: "legend-pill is-static" }, el("span", { class: "swatch", style: { background: SERIES_COLORS.ai } }), "AI-attributed"),
    el("span", { class: "legend-pill is-static" }, el("span", { class: "swatch", style: { background: SERIES_COLORS.human } }), "Other-attributed")
  );

  const zoom = renderZoomFrame({
    title: "curl Vulnerability Disclosures",
    subtitle: "Published curl security advisories, defaulting to cumulative monotonic count (toggle to quarterly flow below), split by explicit AI finder credit.",
    datasetId: "cyber-curl",
    provenance: { all: true },
    primaryFile: "data.csv",
    meta: { ...meta, unit: curlUnit() },
    legendNode,
    backAction: { label: "Cyber", onClick: () => navigate("curve-bending", "cyber", state.view === "flow" ? { view: "flow" } : {}) },
    controls: [
      segmentedControl(
        "Series",
        [
          { value: "cumulative", label: "Cumulative (↑)" },
          { value: "flow", label: "Quarterly flow" },
        ],
        state.view,
        (v) => {
          state.view = v;
          sync();
        }
      ),
      segmentedControl(
        "Window",
        [
          { value: "2000", label: "2000+" },
          { value: "2014", label: "2014+" },
          { value: "2022", label: "2022+" },
        ],
        state.from,
        (v) => {
          state.from = v;
          sync();
        }
      ),
      checkboxControl("Split by AI attribution", state.split, (v) => {
        state.split = v;
        sync();
      }),
      segmentedControl("Severity", SEV_OPTIONS, "all", (v) => (v === "all" ? null : goSeverity("curl")(v, state.view))),
    ],
    renderPlot: (width) => {
      const theme = getPlotTheme();
      const minYear = Number(state.from);
      const filtered = rows.filter((d) => d.date.getUTCFullYear() >= minYear);
      const flowFilled = fillCurlQuarters(rows, minYear);

      const bg2026 = build2026Marks(filtered.map((d) => ({ x: d.date, y: d.cum_total })), true);
      const xDom = computeXDomainToNow(filtered.map((d) => d.date), true);

      if (state.view === "cumulative") {
        if (!state.split) {
          const { preLine, postLine } = splitSeriesAt2026(
            filtered.map((d) => ({ x: d.date, y: d.cum_total })),
            true,
            "linear"
          );
          return Plot.plot({
            width,
            height: 390,
            marginLeft: 60,
            marginRight: 18,
            marginTop: 14,
            marginBottom: 52,
            style: plotStyle(),
            x: { type: "utc", domain: xDom, label: "Quarter", labelAnchor: "center" },
            y: { label: "Cumulative vulnerabilities disclosed", labelAnchor: "center" },
            marks: [
              ...bg2026,
              Plot.gridY({ stroke: theme.grid, strokeOpacity: 0.7 }),
              preLine.length > 1 ? Plot.line(preLine, { x: "x", y: "y", stroke: SERIES_COLORS.primary, strokeWidth: 2.1 }) : null,
              postLine.length > 1 ? Plot.line(postLine, { x: "x", y: "y", stroke: COLOR_2026, strokeWidth: 2.3 }) : null,
              Plot.dot(filtered, {
                x: "date",
                y: "cum_total",
                fill: (d) => (d.date >= CUT_DATE_2026 ? COLOR_2026 : SERIES_COLORS.primary),
                r: 3.0,
                tip: true,
                title: (d) =>
                  `${d.quarter}${curlQuarterIsPartial(d, curlAsOf) ? " (partial quarter)" : ""}\nCumulative total: ${d.cum_total} (+${d.total} in qtr)\nCumulative AI: ${d.cum_ai} (+${d.ai_attributed})`,
              }),
            ].filter(Boolean),
          });
        }

        const lineCum = filtered.flatMap((d) => [
          { date: d.date, quarter: d.quarter, count: d.cum_total, kind: "Total cumulative", cumTotal: d.cum_total, cumAi: d.cum_ai, cumOther: d.cum_other, qTotal: d.total, qAi: d.ai_attributed },
          { date: d.date, quarter: d.quarter, count: d.cum_other, kind: "Other-attributed", cumTotal: d.cum_total, cumAi: d.cum_ai, cumOther: d.cum_other, qTotal: d.total, qAi: d.ai_attributed },
          { date: d.date, quarter: d.quarter, count: d.cum_ai, kind: "AI-attributed", cumTotal: d.cum_total, cumAi: d.cum_ai, cumOther: d.cum_other, qTotal: d.total, qAi: d.ai_attributed },
        ]);

        return Plot.plot({
          width,
          height: 390,
          marginLeft: 60,
          marginRight: 18,
          marginTop: 14,
          marginBottom: 52,
          style: plotStyle(),
          x: { type: "utc", domain: xDom, label: "Quarter", labelAnchor: "center" },
          y: { label: "Cumulative vulnerabilities disclosed", labelAnchor: "center" },
          color: { domain: ["Total cumulative", "Other-attributed", "AI-attributed"], range: [SERIES_COLORS.primary, SERIES_COLORS.human, SERIES_COLORS.ai] },
          marks: [
            ...bg2026,
            Plot.gridY({ stroke: theme.grid, strokeOpacity: 0.7 }),
            Plot.line(lineCum, {
              x: "date",
              y: "count",
              stroke: "kind",
              strokeWidth: 2,
            }),
            Plot.dot(lineCum, {
              x: "date",
              y: "count",
              fill: "kind",
              r: 2.6,
              tip: true,
              title: (d) =>
                `${d.quarter}${curlQuarterIsPartial(d, curlAsOf) ? " (partial)" : ""} · ${d.kind}\nCount: ${d.count}\nCumulative total: ${d.cumTotal} (AI: ${d.cumAi}, Other: ${d.cumOther})`,
            }),
          ],
        });
      }

      if (!state.split) {
        return Plot.plot({
          width,
          height: 390,
          marginLeft: 58,
          marginRight: 18,
          marginTop: 14,
          marginBottom: 52,
          style: plotStyle(),
          x: { type: "utc", domain: xDom, label: "Quarter", labelAnchor: "center" },
          y: { label: "Vulnerabilities disclosed / quarter", labelAnchor: "center" },
          marks: [
            ...bg2026,
            Plot.gridY({ stroke: theme.grid, strokeOpacity: 0.7 }),
            Plot.rectY(flowFilled, {
              x: "date",
              y: "total",
              fill: (d) => (d.date >= CUT_DATE_2026 ? COLOR_2026 : SERIES_COLORS.primary),
              fillOpacity: (d) => (curlQuarterIsPartial(d, curlAsOf) ? 0.5 : 0.9),
              interval: "3 months",
              tip: true,
              title: (d) => `${d.quarter}${curlQuarterIsPartial(d, curlAsOf) ? " (partial quarter)" : ""}\nTotal: ${d.total}\nAI-attributed: ${d.ai_attributed}\nOther: ${d.other_attributed}`,
            }),
          ],
        });
      }

      const stacked = flowFilled.flatMap((d) => [
        { date: d.date, quarter: d.quarter, count: d.other_attributed, kind: "Other-attributed", total: d.total, ai: d.ai_attributed, partial: curlQuarterIsPartial(d, curlAsOf) },
        { date: d.date, quarter: d.quarter, count: d.ai_attributed, kind: "AI-attributed", total: d.total, ai: d.ai_attributed, partial: curlQuarterIsPartial(d, curlAsOf) },
      ]);

      return Plot.plot({
        width,
        height: 390,
        marginLeft: 58,
        marginRight: 18,
        marginTop: 14,
        marginBottom: 52,
        style: plotStyle(),
        x: { type: "utc", domain: xDom, label: "Quarter", labelAnchor: "center" },
        y: { label: "Vulnerabilities disclosed / quarter", labelAnchor: "center" },
        color: { domain: ["Other-attributed", "AI-attributed"], range: [SERIES_COLORS.human, SERIES_COLORS.ai] },
        marks: [
          ...bg2026,
          Plot.gridY({ stroke: theme.grid, strokeOpacity: 0.7 }),
          Plot.rectY(stacked, {
            x: "date",
            y: "count",
            fill: "kind",
            fillOpacity: (d) => (d.partial ? 0.55 : 0.92),
            interval: "3 months",
            tip: true,
            title: (d) => `${d.quarter}${d.partial ? " (partial quarter)" : ""} (${d.kind})\nCount: ${d.count}\nQuarter total: ${d.total} (AI: ${d.ai})`,
          }),
        ],
      });
    },
  });

  redrawFn = zoom.redraw;
  curlUnitEl = zoom.element.querySelector(".figure-head .figure-subtitle");
  container.appendChild(zoom.element);
}

async function renderMathProblemsTab(container, params) {
  const [disc, meta, rows] = await Promise.all([
    loadDiscoveryBundle(),
    getMeta("math-erdos"),
    loadCsv("math-erdos", "data.csv", parseErdosRow),
  ]);
  if (!container.isConnected) return;

  if (params && params.series && params.series !== "erdos" && disc.metaBySlug.has(params.series)) {
    const sm = disc.metaBySlug.get(params.series);
    renderDiscoverySeriesZoom(container, sm, disc.bySlug.get(sm.slug) || [], "math-problems", "Math Problems", disc.meta, { params });
    return;
  }

  if (!params || params.series !== "erdos") {
    container.appendChild(
      renderInclusionBox({
        criteria: [
          {
            title: "No outcome selection",
            text: "Tracks canonical open-problem lists chosen ex ante, regardless of whether resolution rates have recently changed (lists with zero recent closures such as Millennium and Landau are retained).",
          },
          {
            title: "Fixed problem universe",
            text: "Measures closures and formalizations within a fixed, pre-specified cohort (fixed N=992 Aug-2025 Erdős cohort; Smale, Hilbert, Millennium & Landau lists) so catalogue expansion cannot inflate progress.",
          },
          {
            title: "Pre-AI baseline required",
            text: "AI-era-only lists without a pre-trend baseline (e.g., FrontierMath Open Problems, launched Mar 2026) are omitted from Overview and kept here for reference only.",
          },
          {
            title: "Serious unconfirmed resolutions included",
            text: "Highly likely or formally checked resolutions awaiting multi-year prize or journal ratification (e.g., Clay 'Active' Navier–Stokes & Lean-verified Riemann Hypothesis, Hilbert 6b) are plotted as dashed lines with hollow circles.",
          },
        ],
        links: [
          { label: "Binder: Quantifying the Mathocalypse (Dec 2026)", url: "https://defensesindepth.bio/quantifying-the-mathocalypse/" },
          { label: "METR: Have We Seen an Acceleration in Discoveries? (Aug 2026)", url: "https://metr.org/notes/2026-08-14-llm-contribution-to-discoveries/" },
          { label: "Terence Tao on AI — Living Summary", url: "https://teorth.github.io/tao-web/ai-views.html" },
          { label: "Quanta: Why the Legendary Erdős Problems Are Falling to AI (Aug 2026)", url: "https://www.quantamagazine.org/why-the-legendary-erdos-problems-are-falling-to-ai-20260803/" },
        ],
      })
    );

    const mathMeta = disc.smetaRows.filter((m) => m.category === "math-problems");
    const histOrder = ["math-smale", "math-hilbert", "math-millennium", "math-landau"];
    const histMeta = histOrder
      .map((slug) => disc.metaBySlug.get(slug))
      .filter(Boolean);
    const historicalMath = [
      makeErdosSolvedCard(rows),
      makeErdosLeanCard(rows),
      ...histMeta.map((m) => makeDiscoveryFacetCard(m, disc.bySlug.get(m.slug) || [], "math-problems")),
    ];
    const noPretrendMath = mathMeta
      .filter((m) => m.slug === "math-frontiermath-open")
      .map((m) => makeDiscoveryFacetCard(m, disc.bySlug.get(m.slug) || [], "math-problems"));

    container.appendChild(
      renderFacetGroup({
        title: "Fixed open-problem lists with pre-AI baseline",
        subtitle: `${historicalMath.length} panels · hover points for details · click to zoom`,
        gridClass: "facet-grid-3",
        items: historicalMath,
      })
    );
    if (noPretrendMath.length) {
      container.appendChild(
        renderFacetGroup({
          title: "AI-era only (no pre-trend · excluded from Overview)",
          subtitle: "Launched in 2026 with no pre-AI baseline; kept for reference only",
          gridClass: "facet-grid-3",
          items: noPretrendMath,
        })
      );
    }
    container.appendChild(renderLineageDrawer(meta, "math-erdos"));
    return;
  }

  const state = {
    cohort: params.cohort === "all" ? "all" : "fixed",
    mode: params.mode === "pct" ? "pct" : "counts",
  };
  const firstTotal = rows[0]?.total_problems ?? 992;
  const lastTotal = rows[rows.length - 1]?.total_problems ?? firstTotal;
  const fixedN = rows[0]?.fixed_cohort_total ?? 992;
  let redrawFn = () => {};
  let erdosUnitEl = null;
  const erdosUnit = () => (state.mode === "pct" ? "% of cohort" : "problems (cumulative stock)");
  const sync = () => {
    replaceParams({
      series: "erdos",
      cohort: state.cohort === "fixed" ? "" : state.cohort,
      mode: state.mode === "counts" ? "" : state.mode,
    });
    if (erdosUnitEl) erdosUnitEl.textContent = erdosUnit();
    redrawFn();
  };

  const legendNode = el(
    "div",
    { class: "legend-row" },
    el("span", { class: "legend-pill is-static" }, el("span", { class: "swatch", style: { background: SERIES_COLORS.human } }), "Cohort size"),
    el("span", { class: "legend-pill is-static" }, el("span", { class: "swatch", style: { background: SERIES_COLORS.primary } }), "Marked solved"),
    el("span", { class: "legend-pill is-static" }, el("span", { class: "swatch", style: { background: SERIES_COLORS.secondary } }), "Lean formalized")
  );

  const zoom = renderZoomFrame({
    title: `Erdős Problems: Fixed Baseline Cohort (N=${fixedN}) vs Full Catalogue`,
    subtitle:
      `Monthly snapshots from teorth/erdosproblems (data/problems.yaml). Default holds the initial ${fixedN} problems present on 2025-08-31 fixed so newly transcribed already-solved problems do not inflate solved counts.`,
    datasetId: "math-erdos",
    provenance: { all: true },
    primaryFile: "data.csv",
    meta: { ...meta, unit: erdosUnit() },
    legendNode,
    backAction: { label: "Math Problems", onClick: () => navigate("curve-bending", "math-problems") },
    controls: [
      segmentedControl(
        "Problem set",
        [
          { value: "fixed", label: `Fixed cohort (N=${fixedN})` },
          { value: "all", label: `Full catalogue (${firstTotal.toLocaleString("en-US")}→${lastTotal.toLocaleString("en-US")})` },
        ],
        state.cohort,
        (v) => {
          state.cohort = v;
          sync();
        }
      ),
      segmentedControl(
        "Display",
        [
          { value: "counts", label: "Problem counts" },
          { value: "pct", label: "% of cohort" },
        ],
        state.mode,
        (v) => {
          state.mode = v;
          sync();
        }
      ),
    ],
    renderPlot: (width) => {
      const theme = getPlotTheme();
      const isFixed = state.cohort === "fixed";
      const bg2026 = build2026Marks(rows.map((d) => ({ x: d.date, y: d.fixed_solved })), true);
      const getTot = (d) => (isFixed ? d.fixed_cohort_total : d.total_problems);
      const getSol = (d) => (isFixed ? d.fixed_solved : d.total_solved);
      const getLean = (d) => (isFixed ? d.fixed_lean_formalized : d.lean_formalized);

      const series =
        state.mode === "counts"
          ? rows.flatMap((d) => [
              { date: d.date, dateStr: d.dateStr, value: getTot(d), series: "Cohort size", sha: d.commit_sha },
              { date: d.date, dateStr: d.dateStr, value: getSol(d), series: "Marked solved", sha: d.commit_sha },
              { date: d.date, dateStr: d.dateStr, value: getLean(d), series: "Lean formalized", sha: d.commit_sha },
            ])
          : rows.flatMap((d) => [
              { date: d.date, dateStr: d.dateStr, value: (getSol(d) / getTot(d)) * 100, series: "Marked solved", sha: d.commit_sha },
              { date: d.date, dateStr: d.dateStr, value: (getLean(d) / getTot(d)) * 100, series: "Lean formalized", sha: d.commit_sha },
            ]);

      const maxTot = Math.max(...rows.map(getTot));

      return Plot.plot({
        width,
        height: 390,
        marginLeft: 62,
        marginRight: 20,
        marginTop: 16,
        marginBottom: 52,
        style: plotStyle(),
        x: {
          type: "utc",
          domain: computeXDomainToNow(rows.map((d) => d.date), true),
          label: "Snapshot date",
          labelAnchor: "center",
        },
        y: {
          label:
            state.mode === "counts"
              ? isFixed
                ? `Problems in fixed Aug-2025 cohort (N=${fixedN})`
                : "Problems in full catalogue (expanding)"
              : isFixed
                ? `Share of fixed N=${fixedN} cohort (%)`
                : "Share of full catalogue (%)",
          labelAnchor: "center",
          domain: state.mode === "pct" ? [0, 100] : [0, maxTot * 1.06],
        },
        color: {
          domain: ["Cohort size", "Marked solved", "Lean formalized"],
          range: [SERIES_COLORS.human, SERIES_COLORS.primary, SERIES_COLORS.secondary],
        },
        marks: [
          ...bg2026,
          Plot.gridY({ stroke: theme.grid, strokeOpacity: 0.7 }),
          Plot.line(series, { x: "date", y: "value", stroke: "series", strokeWidth: 2 }),
          Plot.dot(series, {
            x: "date",
            y: "value",
            fill: "series",
            r: 3.5,
            tip: true,
            title: (d) =>
              `${d.series} (${isFixed ? `Fixed N=${fixedN}` : "Full catalogue"})\nDate: ${d.dateStr}${d.sha ? ` · commit ${d.sha}` : ""}\n${
                state.mode === "counts" ? `${d.value} problems` : `${d.value.toFixed(1)}%`
              }`,
          }),
        ],
      });
    },
  });

  redrawFn = zoom.redraw;
  erdosUnitEl = zoom.element.querySelector(".figure-head .figure-subtitle");
  container.appendChild(zoom.element);
}

async function renderMathBoundsTab(container, params) {
  const [tao, disc] = await Promise.all([loadTaoBoundsBundle(), loadDiscoveryBundle()]);
  if (!container.isConnected) return;

  if (params && params.constant && tao.metaById.has(params.constant)) {
    const cm = tao.metaById.get(params.constant);
    renderTaoBoundZoom(container, cm, tao.byId.get(cm.constant_id) || [], tao.meta, params);
    return;
  }
  if (params && params.series && disc.metaBySlug.has(params.series)) {
    const sm = disc.metaBySlug.get(params.series);
    renderDiscoverySeriesZoom(container, sm, disc.bySlug.get(sm.slug) || [], "math-bounds", "Math Bounds", disc.meta, { params });
    return;
  }

  const state = {
    filter: params.filter === "2026" ? "2026" : "all",
    starred: params.starred !== "0",
  };

  container.appendChild(
    renderInclusionBox({
      criteria: [
        {
          title: "No outcome selection",
          text: "Constants are selected for mathematical prominence and historical record depth—never conditioned on recent tightening or 2026 updates (flat historical constants such as Berry–Esseen [2013] and Moser's worm [2021] are retained).",
        },
        {
          title: "Historical record depth",
          text: "Scalar optimization constants from teorth/optimizationproblems with multi-decade pre-AI history and ≥ 4 verified (unstarred) dated improvements.",
        },
        {
          title: "Cardinal dual bounds",
          text: "Plots both upper and lower standing-record values on natural axes (shading the remaining open bracket; dashed baseline = classical/trivial bound) rather than raw counts of record steps.",
        },
        {
          title: "Serious unconfirmed bounds included",
          text: "Excludes RH/GRH-conditional and withdrawn results; serious unconfirmed / minimal-verification (*) claims are included by default as dashed lines with hollow circles (toggleable off for verified-only).",
        },
      ],
      links: [
        { label: "Terence Tao: Tracking Optimization Constants (Jan 2026)", url: "https://terrytao.wordpress.com/2026/01/22/a-crowdsourced-repository-for-optimization-constants/" },
        { label: "Terence Tao on AI — Living Summary", url: "https://teorth.github.io/tao-web/ai-views.html" },
        { label: "arXiv:2610.17090 — Mining OpenAI's Oct 2026 Math Release", url: "https://arxiv.org/html/2610.17090v1" },
        { label: "METR: Have We Seen an Acceleration in Discoveries? (Aug 2026)", url: "https://metr.org/notes/2026-08-14-llm-contribution-to-discoveries/" },
      ],
    })
  );

  const n2026All = tao.seriesRows.filter((m) => m.latest_all_year >= 2026).length;
  const n2026Verified = tao.seriesRows.filter((m) => m.latest_verified_year >= 2026).length;
  const gridHost = el("div");
  const filterHost = el("div");

  const redrawGrid = () => {
    gridHost.innerHTML = "";
    const filtered = tao.seriesRows.filter((m) => {
      if (state.filter === "2026") {
        const yr = state.starred ? m.latest_all_year : m.latest_verified_year;
        return yr >= 2026;
      }
      return true;
    });
    const cards = filtered.map((m) => makeTaoBoundCard(m, tao.byId.get(m.constant_id) || [], state.starred));
    gridHost.appendChild(el("div", { class: "facet-grid-3" }, ...cards));
  };

  const renderFilterControl = () => {
    const label2026 = state.starred
      ? `2026 updates (${n2026All})`
      : `2026 verified (${n2026Verified})`;
    filterHost.replaceChildren(
      segmentedControl(
        "Show",
        [
          { value: "all", label: `All curated (${tao.seriesRows.length})` },
          { value: "2026", label: label2026 },
        ],
        state.filter,
        (v) => {
          state.filter = v;
          sync();
        }
      )
    );
  };

  const sync = () => {
    replaceParams({
      filter: state.filter === "all" ? "" : state.filter,
      starred: state.starred ? "" : "0",
    });
    renderFilterControl();
    redrawGrid();
  };

  renderFilterControl();
  container.appendChild(
    el(
      "div",
      { class: "cb-controls-bar" },
      filterHost,
      checkboxControl("Include unconfirmed (*) bounds", state.starred, (v) => {
        state.starred = v;
        sync();
      })
    )
  );

  container.appendChild(
    el(
      "div",
      { class: "cb-overview-bar" },
      el("span", { class: "cb-key" }, el("span", { class: "cb-line", style: { background: COLOR_UPPER_BOUND } }), "Upper bound (↓)"),
      el("span", { class: "cb-key" }, el("span", { class: "cb-line", style: { background: COLOR_LOWER_BOUND } }), "Lower bound (↑)"),
      el("span", { class: "cb-key" }, el("span", { class: "cb-band" }), el("span", { class: "cb-line", style: { background: COLOR_2026 } }), "2026+ ribbon & updates"),
      el("span", { class: "cb-key" }, el("span", { class: "cb-line-dashed" }), el("span", { class: "cb-hollow-dot" }), "Unconfirmed (*)"),
      el("span", {}, "Shaded gray = open interval between bounds · click any card to zoom")
    )
  );

  redrawGrid();
  container.append(gridHost, renderLineageDrawer(tao.meta, "math-bounds-tao"));
}

async function renderOptimizationTab(container, params) {
  const [disc, meta, rawRows] = await Promise.all([
    loadDiscoveryBundle(),
    getMeta("algorithms-nanogpt"),
    loadCsv("algorithms-nanogpt", "data.csv", parseNanogptRow),
  ]);
  if (!container.isConnected) return;
  const rows = addNanogptSpeedup(rawRows);

  if (params && params.series && params.series !== "nanogpt" && disc.metaBySlug.has(params.series)) {
    const sm = disc.metaBySlug.get(params.series);
    renderDiscoverySeriesZoom(container, sm, disc.bySlug.get(sm.slug) || [], "optimization", "Optimization", disc.meta, { params });
    return;
  }

  if (!params || params.series !== "nanogpt") {
    container.appendChild(
      renderInclusionBox({
        criteria: [
          {
            title: "No outcome selection",
            text: "Tracks prominent fixed computational benchmarks ex ante—regardless of whether recent records have accelerated or whether breakthroughs are human- or AI-driven.",
          },
          {
            title: "Cardinal performance metric",
            text: "Measures objective scalar records (training speedup, compressed bytes, Elo strength, MILP runtime/solutions) rather than commit or submission volume.",
          },
          {
            title: "Human / pre-AI baseline",
            text: "Requires an established human or pre-AI trajectory so recent record improvements can be evaluated against prior rates of progress.",
          },
        ],
        links: [
          { label: "METR: Expenditure Horizon on modded-nanogpt (Jul 2026)", url: "https://metr.org/blog/2026-07-21-expenditure-horizon/" },
          { label: "METR: Have We Seen an Acceleration in Discoveries? (Aug 2026)", url: "https://metr.org/notes/2026-08-14-llm-contribution-to-discoveries/" },
          { label: "METR: AI R&D Acceleration Assessment at Anthropic (Nov 2026)", url: "https://metr.org/blog/2026-11-05-anthropic-ai-rd-acceleration-assessment/" },
          { label: "Zo Computer: Achieving SOTA on the Hutter Prize (Dec 2026)", url: "https://www.zo.computer/blog/achieving-sota-on-hutter-prize" },
        ],
      })
    );

    const nanoAccepted = computeMonotonicFrontier(
      rows.filter((d) => d.kind === "record"),
      "speedup"
    );
    const optCards = [
      makeNanogptFacetCard(nanoAccepted),
      ...disc.smetaRows
        .filter((m) => m.category === "optimization")
        .map((m) => makeDiscoveryFacetCard(m, disc.bySlug.get(m.slug) || [], "optimization")),
    ];

    container.append(
      renderFacetGroup({
        title: "Algorithmic & optimization frontiers",
        subtitle: `${optCards.length} fixed computational benchmarks · hover points for details · click to zoom`,
        gridClass: "facet-grid-3",
        items: optCards,
      }),
      renderLineageDrawer(disc.meta, "curve-bending-series")
    );
    return;
  }

  const state = {
    metric: params.metric === "minutes" ? "minutes" : "speedup",
    scale: params.scale === "linear" ? "linear" : "log",
    acceptedOnly: params.all !== "1",
  };
  let redrawFn = () => {};
  let nanoUnitEl = null;
  const nanoUnit = () =>
    state.metric === "speedup" ? "speedup vs May 2024 baseline (×)" : "minutes (lower is faster)";
  const sync = () => {
    replaceParams({
      series: "nanogpt",
      metric: state.metric === "speedup" ? "" : state.metric,
      scale: state.scale === "log" ? "" : state.scale,
      all: state.acceptedOnly ? "" : "1",
    });
    if (nanoUnitEl) nanoUnitEl.textContent = nanoUnit();
    redrawFn();
  };

  const legendNode = el(
    "div",
    { class: "legend-row" },
    el("span", { class: "legend-pill is-static" }, el("span", { class: "swatch", style: { background: SERIES_COLORS.primary } }), "Human"),
    el("span", { class: "legend-pill is-static" }, el("span", { class: "swatch", style: { background: SERIES_COLORS.aiAssisted } }), "AI-assisted"),
    el("span", { class: "legend-pill is-static" }, el("span", { class: "swatch", style: { background: SERIES_COLORS.ai } }), "AI-credited")
  );

  const zoom = renderZoomFrame({
    title: "modded-nanogpt Training Speedrun",
    subtitle: "Training efficiency to fixed validation loss target (<=3.28) on 8×H100, oriented monotonically increasing as speedup (×) vs the May 2024 baseline (45.0 min).",
    datasetId: "algorithms-nanogpt",
    provenance: { all: true },
    primaryFile: "data.csv",
    meta: { ...meta, unit: nanoUnit() },
    legendNode,
    backAction: { label: "Optimization", onClick: () => navigate("curve-bending", "optimization") },
    controls: [
      segmentedControl(
        "Metric",
        [
          { value: "speedup", label: "Speedup (×, ↑)" },
          { value: "minutes", label: "Minutes (↓)" },
        ],
        state.metric,
        (v) => {
          state.metric = v;
          sync();
        }
      ),
      segmentedControl(
        "Y-axis",
        [
          { value: "log", label: "Log" },
          { value: "linear", label: "Linear" },
        ],
        state.scale,
        (v) => {
          state.scale = v;
          sync();
        }
      ),
      checkboxControl("Accepted records only", state.acceptedOnly, (v) => {
        state.acceptedOnly = v;
        sync();
      }),
    ],
    renderPlot: (width) => {
      const theme = getPlotTheme();
      const filtered = state.acceptedOnly ? rows.filter((d) => d.kind === "record") : rows;
      const accepted = rows.filter((d) => d.kind === "record").sort((a, b) => a.date - b.date);
      const yKey = state.metric;
      const frontier = state.metric === "speedup" ? computeMonotonicFrontier(accepted, "speedup") : accepted;

      const bg2026 = build2026Marks(filtered.map((d) => ({ x: d.date, y: d[yKey] })), true);
      const xDom = computeXDomainToNow(filtered.map((d) => d.date), true);
      const frontierToNow =
        frontier.length && frontier[frontier.length - 1].date < NOW_DATE_2026
          ? [...frontier, { ...frontier[frontier.length - 1], date: NOW_DATE_2026 }]
          : frontier;
      const recPts = filtered.filter((d) => d.kind === "record");
      const prPts = filtered.filter((d) => d.kind !== "record");

      return Plot.plot({
        width,
        height: 400,
        marginLeft: 64,
        marginRight: 20,
        marginTop: 14,
        marginBottom: 52,
        style: plotStyle(),
        x: { type: "utc", domain: xDom, label: "Record date", labelAnchor: "center" },
        y: {
          type: state.scale,
          label:
            state.metric === "speedup"
              ? "Training speedup vs baseline (×, higher = faster)"
              : "Training time (minutes, lower = faster)",
          labelAnchor: "center",
          tickFormat: state.metric === "speedup" ? (v) => `${v}×` : undefined,
        },
        marks: [
          ...bg2026,
          Plot.gridY({ stroke: theme.grid, strokeOpacity: 0.7 }),
          Plot.line(frontierToNow, {
            x: "date",
            y: yKey,
            stroke: theme.muted,
            strokeWidth: 1.5,
            curve: "step-after",
          }),
          prPts.length
            ? Plot.dot(prPts, {
                x: "date",
                y: yKey,
                fill: theme.bg,
                stroke: (d) => agentColor(d.agent),
                strokeWidth: 1.6,
                r: 3.6,
                tip: true,
                title: (d) =>
                  `Record #${d.record || "PR"} (${d.kind}, unconfirmed)\nDate: ${d.dateStr}\nSpeedup: ${d.speedup.toFixed(2)}× (${d.minutes} min)\nAttribution: ${d.agent}${d.ai_system ? ` (${d.ai_system})` : ""}${d.note ? `\nNote: ${d.note}` : ""}`,
              })
            : null,
          Plot.dot(recPts, {
            x: "date",
            y: yKey,
            fill: (d) => agentColor(d.agent),
            stroke: theme.bg,
            strokeWidth: 0.8,
            r: 4.2,
            fillOpacity: 0.92,
            tip: true,
            title: (d) =>
              `Record #${d.record || "PR"} (${d.kind})\nDate: ${d.dateStr}\nSpeedup: ${d.speedup.toFixed(2)}× (${d.minutes} min)\nAttribution: ${d.agent}${d.ai_system ? ` (${d.ai_system})` : ""}${d.note ? `\nNote: ${d.note}` : ""}`,
          }),
        ].filter(Boolean),
      });
    },
  });

  redrawFn = zoom.redraw;
  nanoUnitEl = zoom.element.querySelector(".figure-head .figure-subtitle");
  container.appendChild(zoom.element);
}

async function renderOtherTab(container, params) {
  const disc = await loadDiscoveryBundle();
  if (!container.isConnected) return;
  if (params && params.series && disc.metaBySlug.has(params.series)) {
    const sm = disc.metaBySlug.get(params.series);
    renderDiscoverySeriesZoom(container, sm, disc.bySlug.get(sm.slug) || [], "other", "Other", disc.meta, { params });
    return;
  }
  container.appendChild(
    renderInclusionBox({
      criteria: [
        {
          title: "No outcome selection",
          text: "Tracks secondary reference series without conditioning on recent progress or whether a curve has bent.",
        },
        {
          title: "Excluded from Overview",
          text: "Raw output volumes (arXiv, Crossref, GitHub pushes) and historical reference series (integer factorization) are retained for completeness but omitted from Overview in favor of cardinal value metrics.",
        },
      ],
      links: [
        { label: "arXiv:2610.34449 — Break in Preprint Growth (Oct 2026)", url: "https://arxiv.org/pdf/2610.34449" },
        { label: "arXiv:2609.04872 — Generative AI Gold Rush in Theory/Comp (Sep 2026)", url: "https://arxiv.org/html/2609.04872v1" },
        { label: "METR: Have We Seen an Acceleration in Discoveries? (Aug 2026)", url: "https://metr.org/notes/2026-08-14-llm-contribution-to-discoveries/" },
      ],
    })
  );
  const cards = disc.smetaRows
    .filter((m) => m.category === "other")
    .map((m) => makeDiscoveryFacetCard(m, disc.bySlug.get(m.slug) || [], "other"));
  container.append(
    renderFacetGroup({
      title: "Secondary reference series",
      subtitle: `${cards.length} series · excluded from Overview`,
      gridClass: "facet-grid-3",
      items: cards,
    }),
    renderLineageDrawer(disc.meta, "curve-bending-series")
  );
}

/* ------------------------------------------------------------------------
 * Scientific discoveries (/datasets/scientific-discoveries/): catalogue
 * counts of planets, asteroids, molecules and species, in the points.csv/series_meta.csv
 * layout of curve-bending-series so the discovery cards and zoom are reused.
 * ---------------------------------------------------------------------- */
const SCI_X_MIN = 2000; // shared left edge of every chart on the tab
const SCI_GROUPS = [
  { title: "Astronomy & mineralogy", slugs: ["sci-exoplanets", "sci-near-earth-asteroids", "sci-pulsars", "sci-molecules", "sci-minerals"] },
  { title: "Animal species", slugs: ["sci-mammals", "sci-amphibians", "sci-fishes", "sci-spiders", "sci-dinosaurs", "sci-reptiles"] },
  { title: "Chemistry, pharmacology & plants", slugs: ["sci-fda-drugs", "sci-pdb-ligands", "sci-natural-products", "sci-plants"] },
  { title: "Structural biology & biochemistry", slugs: ["sci-pdb-structures", "sci-ecod-folds", "sci-protein-folds", "sci-enzymes"] },
];

function scienceCard(sci, slug, isFlow) {
  const sm = sci.metaBySlug.get(slug);
  const pts = sci.bySlug.get(slug);
  const subtitle = [sm.subtitle + ".", sm.flag ? el("span", { class: "fe-fail" }, " " + sm.flag) : ""];
  const historical = sm.kind === "counts" && sm.through < "2026";
  const options = { subtitle, historical, xMin: SCI_X_MIN, formatValue: (n) => n.toLocaleString("en-US") };
  if (isFlow) {
    return makeDiscoveryFlowCard(sm, pts, "discoveries", { ...options, baseline: scienceMedian });
  }
  return makeDiscoveryFacetCard(sm, pts, "discoveries", {
    ...options,
    footerLeft: historical ? `Historical · through ${sm.through.slice(0, 4)}` : sm.kind === "counts" ? `Partial year · through ${sm.through}` : `Release totals · ${sm.through}`,
  });
}

// Same fixed pre-period for all annual ledgers. Keep genuine zero years.
function scienceMedian(flows) {
  const values = flows.filter((f) => !f.partial && f.year >= 2011 && f.year < 2026)
    .map((f) => f.value).sort((a, b) => a - b);
  return values.length === 15 ? values[7] : null;
}

async function renderDiscoveriesTab(container, params) {
  const sci = await loadDiscoveryBundle("scientific-discoveries");
  if (!container.isConnected) return;
  const TAB = "discoveries";

  if (params && params.series && sci.metaBySlug.has(params.series)) {
    const sm = sci.metaBySlug.get(params.series);
    renderDiscoverySeriesZoom(container, sm, sci.bySlug.get(sm.slug) || [], TAB, "Scientific Discoveries", { ...sci.meta, unit: "count", as_of: sm.through }, {
      allowFlow: true,
      params,
      xMin: SCI_X_MIN,
      datasetId: "scientific-discoveries",
      baseline: scienceMedian,
      formatValue: (n) => n.toLocaleString("en-US"),
      lineageSteps:
        "See NOTES.md in the source folder for the catalogue revision and counting rules. " +
        "The offline build groups records by year or reads annual counts, then accumulates them. " +
        "Reptile totals come directly from the release table.",
      notes: [
        sm.flag ? { label: "Caveat:", text: sm.flag, fail: true } : null,
        {
          label: `Data through ${sm.through}:`,
          text:
            sm.kind === "counts" && sm.through < "2026"
              ? "Historical coverage only. Blank years after the cutoff are missing. There is no 2026 comparison."
              : sm.kind === "counts"
              ? "The hollow point covers part of 2026. Catalogues can revise earlier years as they process publications."
              : "Each point is the published total at one release of the database.",
        },
      ].filter(Boolean),
    });
    return;
  }

  let tabView = params && params.view === "flow" ? "flow" : "cumulative";
  container.appendChild(
    renderInclusionBox({
      linksLabel: "Catalogues",
      criteria: [
        {
          title: "Authoritative public catalogue",
          text: "Each series is a count published by, or counted directly from, the field's reference catalogue. No series rests on our own estimate.",
        },
        {
          title: "Date the scientific event",
          text: "Use the year of discovery, first secure detection or description. Protein folds use the earliest matched structure release and enzyme activities use the classification year. Asteroid first observations and the year listed for approved minerals are proxies. Reptile release totals appear only as context in the cumulative view.",
        },
        {
          title: "No selection by trend",
          text: "Include distinct discoveries regardless of whether the pace has changed. Exclude publication volume, candidate lists and repeat observations.",
        },
        {
          title: "Pre-2026 baseline",
          text: "The 2026 comparison requires all fifteen years from 2011 to 2025. Older archives appear as historical series without a comparison.",
        },
        {
          title: "Measurement caveat",
          text: "Instrumentation, survey coverage and taxonomy affect these counts. Recent years can change. Only the amphibian table remains a manual transcription; the other catalogues are archived verbatim or extracted deterministically.",
        },
      ],
      links: [
        { label: "NASA Exoplanet Archive", url: "https://exoplanetarchive.ipac.caltech.edu/" },
        { label: "JPL Small-Body Database", url: "https://ssd.jpl.nasa.gov/tools/sbdb_query.html" },
        { label: "ATNF Pulsar Catalogue (CSIRO)", url: sci.metaBySlug.get("sci-pulsars").source_url },
        { label: "McGuire’s molecule census", url: sci.metaBySlug.get("sci-molecules").source_url },
        { label: "IMA mineral list via RRUFF", url: sci.metaBySlug.get("sci-minerals").source_url },
        { label: "Mammal Diversity Database", url: "https://www.mammaldiversity.org/" },
        { label: "AmphibiaWeb", url: "https://amphibiaweb.org/amphibian/newspecies.html" },
        { label: "Eschmeyer’s Catalog of Fishes", url: sci.metaBySlug.get("sci-fishes").source_url },
        { label: "World Spider Catalog", url: sci.metaBySlug.get("sci-spiders").source_url },
        { label: "Paleobiology Database (PBDB)", url: sci.metaBySlug.get("sci-dinosaurs").source_url },
        { label: "The Reptile Database", url: "https://www.reptile-database.com/db-info/SpeciesStat.html" },
        ...["sci-fda-drugs", "sci-pdb-ligands", "sci-plants", "sci-natural-products", "sci-pdb-structures", "sci-ecod-folds", "sci-protein-folds", "sci-enzymes"].map(slug => {
          const item = sci.metaBySlug.get(slug);
          return { label: item.source_label, url: item.source_url };
        }),
      ],
    })
  );

  const gridHost = el("div", { class: "science-groups" });
  const redrawGrid = () => {
    const isFlow = tabView === "flow";
    gridHost.replaceChildren(
      ...SCI_GROUPS.map((g) => {
        const items = g.slugs
          .filter((slug) => !isFlow || sci.metaBySlug.get(slug).kind === "counts")
          .map((slug) => scienceCard(sci, slug, isFlow));
        return renderFacetGroup({
          title: g.title,
          subtitle: `${items.length} catalogues · hover points for details · click to zoom`,
          gridClass: "facet-grid-3",
          items,
        });
      })
    );
  };

  container.appendChild(
    el(
      "div",
      { class: "cb-controls-bar" },
      segmentedControl(
        "Series",
        [
          { value: "cumulative", label: "Cumulative (stock)" },
          { value: "flow", label: "Per-year flow" },
        ],
        tabView,
        (v) => {
          tabView = v;
          replaceParams({ view: v === "flow" ? "flow" : "" });
          redrawGrid();
        }
      ),
      el(
        "span",
        { style: { fontSize: "12px", color: "var(--muted)" } },
        "Hollow points mark partial years. Dotted lines show the 2011–2025 median where available. Blank years after a cutoff are missing."
      )
    )
  );
  container.appendChild(gridHost);
  redrawGrid();
  container.appendChild(renderLineageDrawer(sci.meta, "scientific-discoveries"));
}

export const curveBendingDashboard = {
  id: "curve-bending",
  label: "Curve-Bending",
  description: "Real-world discovery, security, mathematical, algorithmic, scientific-catalogue, forecast-error, prediction-error, and lab R&D time-series.",
  defaultTab: "overview",
  tabs: [
    { id: "overview", label: "Overview", kind: "facet", render: renderOverviewTab },
    { id: "cyber", label: "Cyber", kind: "facet", render: renderCyberTab },
    { id: "math-problems", label: "Math Problems", kind: "facet", render: renderMathProblemsTab },
    { id: "math-bounds", label: "Math Bounds", kind: "facet", render: renderMathBoundsTab },
    { id: "optimization", label: "Optimization", kind: "facet", render: renderOptimizationTab },
    { id: "discoveries", aliases: ["scientific-discoveries"], label: "Scientific Discoveries", kind: "facet", render: renderDiscoveriesTab },
    { id: "historical-discoveries", aliases: ["history"], label: "Historical Discoveries", kind: "facet", render: renderHistoricalDiscoveriesTab },
    { id: "forecast-error", aliases: ["forecasts"], label: "Forecast Error", kind: "facet", render: renderForecastErrorTab },
    { id: "prediction-error", label: "Prediction Error", kind: "facet", render: renderPredictionErrorTab },
    { id: "lab-rd", aliases: ["lab-r-and-d"], label: "Lab R&D", kind: "facet", render: renderLabRdTab },
    { id: "other", label: "Other", kind: "facet", render: renderOtherTab },
  ],
};
