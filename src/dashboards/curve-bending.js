import { operationalView } from "./operational-forecasts.js";
import * as Plot from "@observablehq/plot";
import {
  checkboxControl,
  el,
  renderFacetCard,
  renderFacetGrid,
  renderFacetGroup,
  renderLineageDrawer,
  renderZoomFrame,
  segmentedControl,
  selectControl,
} from "../components.js";
import { getMeta, loadCsv } from "../data.js";
import { navigate, replaceParams } from "../router.js";
import { SERIES_COLORS, getLabColor, getPlotTheme, normalizeLab, parseQuarterToDate, plotStyle } from "../theme.js";

const FS_DOMAIN_META = Object.freeze({
  weather: { label: "Weather", color: "#0284c7" },
  macroeconomics: { label: "Macroeconomics", color: "#b45309" },
  elections: { label: "Elections", color: "#7c3aed" },
  actuarial: { label: "Actuarial & Demography", color: "#0f766e" },
  medicine: { label: "Medicine (Clinical Risk)", color: "#dc2626" },
  sport: { label: "Sport", color: "#475569" },
  epidemiology: { label: "Epidemiology", color: "#db2777" },
});
const FS_DOMAIN_ORDER = ["weather", "macroeconomics", "elections", "actuarial", "medicine", "sport", "epidemiology"];

let cachedForecastSkill = null;
async function loadForecastSkillBundle() {
  if (cachedForecastSkill) return cachedForecastSkill;
  const numOpt = (v) => (v === "" || v === null || v === undefined ? NaN : Number(v));
  const [meta, seriesRows, ptRows] = await Promise.all([
    getMeta("forecast-skill"),
    loadCsv("forecast-skill", "series_meta.csv", (r) => ({
      slug: r.slug,
      domain: r.domain,
      group: r.group,
      short: r.short,
      title: r.title,
      subtitle: r.subtitle,
      unit: r.unit,
      lead: r.lead,
      frequency: r.frequency,
      scale: r.scale,
      forecaster: r.forecaster,
      trend_quality: r.trend_quality,
      is_headline: r.is_headline === "true",
      n_points: Number(r.n_points),
      n_fitted: Number(r.n_fitted),
      t_first: numOpt(r.t_first),
      t_last: numOpt(r.t_last),
      y_first: numOpt(r.y_first),
      y_last: numOpt(r.y_last),
      median_y: numOpt(r.median_y),
      mean_y: numOpt(r.mean_y),
      rate_pct_yr: numOpt(r.rate_pct_yr),
      rate_se: numOpt(r.rate_se),
      significant: r.significant === "true",
      r2: numOpt(r.r2),
      ols_slope: numOpt(r.ols_slope),
      ols_intercept: numOpt(r.ols_intercept),
      rate_early: numOpt(r.rate_early),
      rate_late: numOpt(r.rate_late),
      split_year: numOpt(r.split_year),
      pre_trend: r.pre_trend,
      bend: r.bend,
      ai_exposure: r.ai_exposure,
      forecaster_note: r.forecaster_note,
      caveats: r.caveats_json ? JSON.parse(r.caveats_json) : [],
      upstream_url: r.upstream_url,
      upstream: r.upstream_json ? JSON.parse(r.upstream_json) : [],
    })),
    loadCsv("forecast-skill", "points.csv", (r) => ({
      slug: r.slug,
      t: Number(r.t),
      y: Number(r.y),
      fitted: r.fitted === "true",
      credit: r.credit || "human",
      label: r.label || "",
      url: r.url || "",
    })),
  ]);
  const bySlug = new Map();
  for (const p of ptRows) {
    if (!bySlug.has(p.slug)) bySlug.set(p.slug, []);
    bySlug.get(p.slug).push(p);
  }
  const metaBySlug = new Map(seriesRows.map((s) => [s.slug, s]));
  cachedForecastSkill = { meta, seriesRows, metaBySlug, bySlug };
  return cachedForecastSkill;
}

let cachedDiscovery = null;
async function loadDiscoveryBundle() {
  if (cachedDiscovery) return cachedDiscovery;
  const [meta, smetaRows, ptRows] = await Promise.all([
    getMeta("curve-bending-series"),
    loadCsv("curve-bending-series", "series_meta.csv"),
    loadCsv("curve-bending-series", "points.csv", (r) => ({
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
  cachedDiscovery = { meta, smetaRows, metaBySlug, bySlug };
  return cachedDiscovery;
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

function renderInclusionBox({ criteria, links = [], label = "Inclusion criteria" }) {
  const items = Array.isArray(criteria) ? criteria : [criteria];
  const linkNodes = [];
  links.forEach((lnk, idx) => {
    if (idx > 0) linkNodes.push(el("span", { style: { opacity: 0.45 } }, "·"));
    if (lnk.hash) {
      linkNodes.push(
        el(
          "a",
          {
            href: lnk.hash,
            onclick: (e) => {
              e.preventDefault();
              window.location.hash = lnk.hash;
            },
          },
          lnk.label
        )
      );
    } else {
      linkNodes.push(
        el("a", { href: lnk.url, target: "_blank", rel: "noopener noreferrer" }, `${lnk.label} ↗`)
      );
    }
  });

  const listNode = el(
    "ol",
    { class: "cb-inclusion-list" },
    ...items.map((item) =>
      typeof item === "string"
        ? el("li", {}, item)
        : el("li", {}, el("strong", {}, `${item.title}: `), item.text)
    )
  );

  const metaParts = [`${items.length} ${items.length === 1 ? "criterion" : "criteria"}`];
  if (links.length) metaParts.push(`${links.length} external ${links.length === 1 ? "analysis" : "analyses"}`);

  return el(
    "details",
    { class: "cb-inclusion-box" },
    el(
      "summary",
      { class: "cb-inclusion-summary" },
      el(
        "span",
        { class: "cb-inclusion-title" },
        el("span", { class: "cb-inclusion-chevron", "aria-hidden": "true" }, "▸"),
        el("strong", {}, label),
        el("span", { class: "cb-inclusion-meta" }, `· ${metaParts.join(" · ")}`)
      ),
      el("span", { class: "cb-inclusion-hint", "aria-hidden": "true" })
    ),
    el(
      "div",
      { class: "cb-inclusion-body" },
      listNode,
      links.length
        ? el("div", { class: "cb-inclusion-links" }, el("strong", {}, "External analyses:"), ...linkNodes)
        : null
    )
  );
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
const MIN_NOW_DATE = new Date("2026-12-14T00:00:00Z");
const TODAY_NOW = new Date();
const NOW_DATE_2026 = TODAY_NOW > MIN_NOW_DATE ? TODAY_NOW : MIN_NOW_DATE;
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
 * so every Curve-Bending plot consistently runs up to the current date with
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
      const pad = Math.max(Math.abs(minY) * 0.25, 1);
      yCfg.domain = [Math.max(0, minY - pad), maxY + pad];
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
            fill: theme.panel,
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
              fill: theme.panel,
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

function makeDiscoveryFacetCard(smeta, pts, tabId, opts = {}) {
  const isDown = smeta.better === "down";
  const primarySub = pts[0]?.subseries || "primary";
  const primaryAll = pts.filter((p) => p.subseries === primarySub);
  const confirmed = primaryAll.filter((p) => p.status !== "unconfirmed");
  const unconfirmed = primaryAll.filter((p) => p.status === "unconfirmed");
  const lastConf = confirmed[confirmed.length - 1];
  const lastUnconf = unconfirmed[unconfirmed.length - 1];
  const curveType = smeta.kind === "staircase" || smeta.kind === "remaining" ? "step-after" : "linear";
  const cardTitle = opts.title || smeta.title;

  let badge = "live";
  if (lastConf && lastUnconf) {
    badge = `${fmtCompactVal(lastConf.value)} → ${fmtCompactVal(lastUnconf.value)}*`;
  } else if (lastConf) {
    badge = `${fmtCompactVal(lastConf.value)}${isDown ? " (↓=↑)" : ""}`;
  }
  const footerBase = isDown ? "inverted ↑ (better)" : "monotonic ↑";

  return renderFacetCard({
    title: cardTitle,
    subtitle: opts.subtitle || smeta.subtitle || `${smeta.source_label}`,
    badge,
    badgeTone: "live",
    footerLeft: lastUnconf ? `${footerBase} · *incl. unconfirmed` : footerBase,
    footerRight: "Zoom →",
    onClick: () => navigate("curve-bending", tabId, { series: smeta.slug }),
    renderPlot: (width) =>
      renderUnifiedFacetPlot({
        width,
        points: confirmed.map((p) => ({
          x: p.year,
          y: p.value,
          tip: `${cardTitle}\nDate: ${p.date || fmtYearDecLabel(p.year)}\n${smeta.ylabel || "Value"}: ${fmtCompactVal(p.value)}${smeta.source_label ? `\nSource: ${smeta.source_label}` : ""}`,
        })),
        unconfirmedPoints: unconfirmed.map((p) => ({
          x: p.year,
          y: p.value,
          unconfirmed: true,
          tip: `${cardTitle} (unconfirmed*)\nDate: ${p.date || fmtYearDecLabel(p.year)}\n${smeta.ylabel || "Value"}: ${fmtCompactVal(p.value)}*${p.note ? `\n${p.note}` : ""}`,
        })),
        isDate: false,
        curveType,
        yReverse: isDown,
      }),
  });
}

function renderDiscoverySeriesZoom(container, smeta, pts, tabId, tabLabel, bundleMeta) {
  const isDown = smeta.better === "down";
  const confirmedPts = pts.filter((p) => p.status !== "unconfirmed");
  const unconfirmedPts = pts.filter((p) => p.status === "unconfirmed");
  const hasUnconfirmed = unconfirmedPts.length > 0;

  let invertDown = isDown;
  let useLog = false;
  let includeUnconfirmed = true;
  let redraw = () => {};
  const canLog = pts.every((p) => p.value > 0);
  const subs = Array.from(new Set(confirmedPts.map((p) => p.subseries)));
  const curveType = smeta.kind === "staircase" || smeta.kind === "remaining" ? "step-after" : "linear";

  const controls = [];
  if (hasUnconfirmed) {
    controls.push(
      checkboxControl(`Include serious unconfirmed (${unconfirmedPts.length})`, includeUnconfirmed, (c) => {
        includeUnconfirmed = c;
        redraw();
      })
    );
  }
  if (isDown) {
    controls.push(
      checkboxControl("Orient better upward (invert Y)", invertDown, (c) => {
        invertDown = c;
        redraw();
      })
    );
  }
  if (canLog) {
    controls.push(
      segmentedControl(
        "Y-scale",
        [
          { value: "linear", label: "Linear" },
          { value: "log", label: "Log" },
        ],
        "linear",
        (v) => {
          useLog = v === "log";
          redraw();
        }
      )
    );
  }

  const legendNode = hasUnconfirmed
    ? el(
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
    : null;

  const zoom = renderZoomFrame({
    title: smeta.title,
    subtitle: `${smeta.subtitle || ""}${smeta.source_label ? ` Source: ${smeta.source_label}.` : ""}`,
    datasetId: "curve-bending-series",
    primaryFile: "points.csv",
    meta: bundleMeta,
    legendNode,
    controls,
    backAction: { label: tabLabel, onClick: () => navigate("curve-bending", tabId) },
    footnote: smeta.source_url ? `Upstream: ${smeta.source_url}` : "",
    renderPlot: (width) => {
      const theme = getPlotTheme();
      const activeUnconf = includeUnconfirmed ? unconfirmedPts : [];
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
        if (drawPts.length > 1) {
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
      const yCfg = {
        type: useLog ? "log" : "linear",
        reverse: invertDown,
        tickFormat: fmtCompactVal,
        label: `${smeta.ylabel || smeta.title}${invertDown ? " (inverted: up = better)" : ""}`,
        labelAnchor: "center",
        grid: true,
      };
      if (ys.length) {
        const minY = Math.min(...ys);
        const maxY = Math.max(...ys);
        if (minY === maxY && !useLog) {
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
          domain: computeXDomainToNow(activeAll.map((p) => p.year), false),
          label: "Year",
          labelAnchor: "center",
          tickFormat: (d) => String(Math.round(d)),
          grid: true,
        },
        y: yCfg,
        marks: [
          ...bg2026,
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
            fill: (d) => (d.year >= 2026 ? COLOR_2026 : d.subseries === subs[0] ? SERIES_COLORS.primary : SERIES_COLORS.secondary),
            r: confirmedPts.length <= 60 ? 3.8 : 2.3,
            tip: true,
            title: (d) => `${smeta.title}${subs.length > 1 ? ` (${d.subseries})` : ""}\nDate: ${d.date || fmtYearDecLabel(d.year)}\nValue: ${fmtCompactVal(d.value)}`,
          }),
          activeUnconf.length
            ? Plot.dot(activeUnconf, {
                x: "year",
                y: "value",
                fill: theme.panel,
                stroke: COLOR_2026,
                strokeWidth: 2.1,
                r: 5.0,
                tip: true,
                title: (d) =>
                  `${smeta.title} — Unconfirmed (serious*)\nDate: ${d.date || fmtYearDecLabel(d.year)}\nValue: ${fmtCompactVal(d.value)}*${d.note ? `\n${d.note}` : ""}`,
              })
            : null,
        ].filter(Boolean),
      });
    },
  });
  redraw = zoom.redraw;
  container.appendChild(zoom.element);

  if (hasUnconfirmed) {
    container.appendChild(
      el(
        "div",
        { class: "annot-strip", style: { marginTop: "10px" } },
        ...unconfirmedPts.map((u) =>
          el(
            "div",
            { class: "annot-item" },
            el("strong", {}, `${u.date || fmtYearDecLabel(u.year)} → ${fmtCompactVal(u.value)}* (unconfirmed):`),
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
                fill: theme.panel,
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
                  fill: theme.panel,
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
    primaryFile: "bounds.csv",
    meta: taoMeta,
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
          dual.upVer.pts.length > 1
            ? Plot.line(dual.upVer.pts, {
                x: "year",
                y: "value",
                stroke: COLOR_UPPER_BOUND,
                strokeWidth: dual.upVer.isConstantOnly ? 1.5 : 2.2,
                strokeDasharray: dual.upVer.isConstantOnly ? "5,4" : null,
                curve: "step-after",
              })
            : null,
          dual.loVer.pts.length > 1
            ? Plot.line(dual.loVer.pts, {
                x: "year",
                y: "value",
                stroke: COLOR_LOWER_BOUND,
                strokeWidth: dual.loVer.isConstantOnly ? 1.5 : 2.2,
                strokeDasharray: dual.loVer.isConstantOnly ? "5,4" : null,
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
            stroke: theme.panel,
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
            stroke: theme.panel,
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
                fill: theme.panel,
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
              stroke: theme.panel,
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

function fmtRateBadge(rate, sig) {
  if (!Number.isFinite(rate)) return "—";
  const sign = rate > 0.05 ? "+" : rate < -0.05 ? "−" : "";
  return `${sign}${Math.abs(rate).toFixed(1)}%/yr`;
}

function makeForecastOverviewCard(fs, slug, title, subtitle) {
  const sm = fs.metaBySlug.get(slug);
  const pts = (fs.bySlug.get(slug) || []).filter((p) => p.fitted && Number.isFinite(p.y));
  if (!sm || !pts.length) return null;
  const badgeTone = sm.significant ? (sm.rate_pct_yr < 0 ? "live" : "warn") : "";
  return renderFacetCard({
    title: title || sm.short,
    subtitle: subtitle || `${sm.lead ? `${sm.lead} · ` : ""}${Math.round(sm.t_first)}–${Math.round(sm.t_last)} (inverted ↑)`,
    badge: fmtRateBadge(sm.rate_pct_yr, sm.significant),
    badgeTone,
    footerLeft: `${sm.significant ? "sig. trend" : "flat / noisy"} · inverted ↑`,
    footerRight: "Zoom →",
    onClick: () => navigate("curve-bending", "forecast-error", { series: slug }),
    renderPlot: (width) =>
      renderUnifiedFacetPlot({
        width,
        points: pts.map((p) => ({
          x: p.t,
          y: p.y,
          tip: `${title || sm.short}\nPeriod: ${p.label || fmtYearDecLabel(p.t)}\nError: ${fmtCompactVal(p.y)} (${sm.unit})\nTrend: ${fmtRateBadge(sm.rate_pct_yr, sm.significant)} ± ${Number.isFinite(sm.rate_se) ? sm.rate_se.toFixed(1) : "—"}`,
        })),
        isDate: false,
        curveType: "linear",
        yType: sm.scale === "log" && pts.every((p) => p.y > 0) ? "log" : "linear",
        yReverse: true,
      }),
  });
}

async function renderOverviewTab(container) {
  const [erdosRows, nanoRaw, disc, fs, tao] = await Promise.all([
    loadCsv("math-erdos", "data.csv", parseErdosRow),
    loadCsv("algorithms-nanogpt", "data.csv", parseNanogptRow),
    loadDiscoveryBundle(),
    loadForecastSkillBundle(),
    loadTaoBoundsBundle(),
  ]);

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
        { label: "Cunningham: Has Forecast Error Fallen?", url: "https://tecunningham.github.io/ai-discovery-data/forecast-skill.html" },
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
      el("span", {}, "All curves run through today and orient monotonically ↑ · hover for details · click to zoom")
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

  // 5. FORECAST ERROR (3 short-horizon <=6mo, high-N independent-event flagship series)
  const forecastCards = [
    makeForecastOverviewCard(fs, "wx-nhc-track-48h", "NHC hurricane track error · 48h", "Atlantic official track error in nm (1970–2025, inverted ↑)"),
    makeForecastOverviewCard(fs, "sport-football-odds-brier", "Football pre-match odds · Brier", "Hours–days before kick-off across thousands of matches (2002–2025, inverted ↑)"),
    makeForecastOverviewCard(fs, "med-physionet2012-rerun-2026", "ICU 48h mortality · PhysioNet 2012", "1 − AUROC on 48h in-hospital mortality (2016–2026, inverted ↑)"),
  ].filter(Boolean);

  container.append(
    renderDomainSection("Cyber", "cyber", cyberCards),
    renderDomainSection("Math Problems", "math-problems", mathProblemCards),
    renderDomainSection("Math Bounds", "math-bounds", mathBoundCards),
    renderDomainSection("Optimization", "optimization", optimizationCards),
    ...(forecastCards.length ? [renderDomainSection("Forecast Error", "forecast-error", forecastCards)] : [])
  );
}

async function renderCyberTab(container, params) {
  const [disc, meta, rawRows] = await Promise.all([
    loadDiscoveryBundle(),
    getMeta("cyber-curl"),
    loadCsv("cyber-curl", "data.csv", parseCurlRow),
  ]);
  const rows = computeCurlCumulative(rawRows);

  if (params && params.series && params.series !== "curl" && disc.metaBySlug.has(params.series)) {
    const sm = disc.metaBySlug.get(params.series);
    renderDiscoverySeriesZoom(container, sm, disc.bySlug.get(sm.slug) || [], "cyber", "Cyber", disc.meta);
    return;
  }

  if (!params || params.series !== "curl") {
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

    const makeDisc = (slug) => {
      const sm = disc.metaBySlug.get(slug);
      return sm ? makeDiscoveryFacetCard(sm, disc.bySlug.get(slug) || [], "cyber") : null;
    };
    const generalSlugs = ["cyber-nvd-disclosed", "cyber-kev-exploited", "cyber-oss-fuzz"];
    const targetSlugs = ["cyber-microsoft", "cyber-firefox", "cyber-openssl"];
    const generalCards = generalSlugs.map(makeDisc).filter(Boolean);
    const targetCards = [...targetSlugs.map(makeDisc).filter(Boolean), makeCurlFacetCard(rows)];

    container.append(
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
      }),
      renderLineageDrawer(disc.meta, "curve-bending-series")
    );
    return;
  }

  const state = {
    view: params.view === "flow" ? "flow" : "cumulative",
    from: ["2000", "2014", "2022"].includes(params.from) ? params.from : "2014",
    split: params.split !== "0",
  };

  let redrawFn = () => {};
  const sync = () => {
    replaceParams({
      series: "curl",
      view: state.view === "cumulative" ? "" : state.view,
      from: state.from === "2014" ? "" : state.from,
      split: state.split ? "" : "0",
    });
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
    primaryFile: "data.csv",
    meta,
    legendNode,
    backAction: { label: "Cyber", onClick: () => navigate("curve-bending", "cyber") },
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
    ],
    renderPlot: (width) => {
      const theme = getPlotTheme();
      const minYear = Number(state.from);
      const filtered = rows.filter((d) => d.date.getUTCFullYear() >= minYear);

      const bg2026 = build2026Marks(filtered.map((d) => ({ x: d.date, y: d.cum_total })), true);
      const xDom = computeXDomainToNow(filtered.map((d) => d.date), true);

      if (state.view === "cumulative") {
        if (!state.split) {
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
              Plot.line(filtered, {
                x: "date",
                y: "cum_total",
                stroke: SERIES_COLORS.primary,
                strokeWidth: 2.1,
              }),
              Plot.dot(filtered, {
                x: "date",
                y: "cum_total",
                fill: (d) => (d.date >= CUT_DATE_2026 ? COLOR_2026 : SERIES_COLORS.primary),
                r: 3.0,
                tip: true,
                title: (d) =>
                  `${d.quarter}\nCumulative total: ${d.cum_total} (+${d.total} in qtr)\nCumulative AI: ${d.cum_ai} (+${d.ai_attributed})`,
              }),
            ],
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
                `${d.quarter} · ${d.kind}\nCount: ${d.count}\nCumulative total: ${d.cumTotal} (AI: ${d.cumAi}, Other: ${d.cumOther})`,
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
            Plot.rectY(filtered, {
              x: "date",
              y: "total",
              fill: SERIES_COLORS.primary,
              interval: "3 months",
              tip: true,
              title: (d) => `${d.quarter}\nTotal: ${d.total}\nAI-attributed: ${d.ai_attributed}\nOther: ${d.other_attributed}`,
            }),
          ],
        });
      }

      const stacked = filtered.flatMap((d) => [
        { date: d.date, quarter: d.quarter, count: d.other_attributed, kind: "Other-attributed", total: d.total, ai: d.ai_attributed },
        { date: d.date, quarter: d.quarter, count: d.ai_attributed, kind: "AI-attributed", total: d.total, ai: d.ai_attributed },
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
            interval: "3 months",
            tip: true,
            title: (d) => `${d.quarter} (${d.kind})\nCount: ${d.count}\nQuarter total: ${d.total} (AI: ${d.ai})`,
          }),
        ],
      });
    },
  });

  redrawFn = zoom.redraw;
  container.appendChild(zoom.element);
}

async function renderMathProblemsTab(container, params) {
  const [disc, meta, rows] = await Promise.all([
    loadDiscoveryBundle(),
    getMeta("math-erdos"),
    loadCsv("math-erdos", "data.csv", parseErdosRow),
  ]);

  if (params && params.series && params.series !== "erdos" && disc.metaBySlug.has(params.series)) {
    const sm = disc.metaBySlug.get(params.series);
    renderDiscoverySeriesZoom(container, sm, disc.bySlug.get(sm.slug) || [], "math-problems", "Math Problems", disc.meta);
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
  let redrawFn = () => {};
  const sync = () => {
    replaceParams({
      series: "erdos",
      cohort: state.cohort === "fixed" ? "" : state.cohort,
      mode: state.mode === "counts" ? "" : state.mode,
    });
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
    title: "Erdős Problems: Fixed Baseline Cohort (N=992) vs Full Catalogue",
    subtitle:
      "Monthly snapshots from teorth/erdosproblems (data/problems.yaml). Default holds the initial 992 problems present on 2025-08-31 fixed so newly transcribed already-solved problems do not inflate solved counts.",
    datasetId: "math-erdos",
    primaryFile: "data.csv",
    meta,
    legendNode,
    backAction: { label: "Math Problems", onClick: () => navigate("curve-bending", "math-problems") },
    controls: [
      segmentedControl(
        "Problem set",
        [
          { value: "fixed", label: "Fixed cohort (N=992)" },
          { value: "all", label: "Full catalogue (992→1,221)" },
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
                ? "Problems in fixed Aug-2025 cohort (N=992)"
                : "Problems in full catalogue (expanding)"
              : isFixed
                ? "Share of fixed N=992 cohort (%)"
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
              `${d.series} (${isFixed ? "Fixed N=992" : "Full catalogue"})\nDate: ${d.dateStr}${d.sha ? ` · commit ${d.sha}` : ""}\n${
                state.mode === "counts" ? `${d.value} problems` : `${d.value.toFixed(1)}%`
              }`,
          }),
        ],
      });
    },
  });

  redrawFn = zoom.redraw;
  container.appendChild(zoom.element);
}

async function renderMathBoundsTab(container, params) {
  const [tao, disc] = await Promise.all([loadTaoBoundsBundle(), loadDiscoveryBundle()]);

  if (params && params.constant && tao.metaById.has(params.constant)) {
    const cm = tao.metaById.get(params.constant);
    renderTaoBoundZoom(container, cm, tao.byId.get(cm.constant_id) || [], tao.meta, params);
    return;
  }
  if (params && params.series && disc.metaBySlug.has(params.series)) {
    const sm = disc.metaBySlug.get(params.series);
    renderDiscoverySeriesZoom(container, sm, disc.bySlug.get(sm.slug) || [], "math-bounds", "Math Bounds", disc.meta);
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
  const gridHost = el("div");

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

  const sync = () => {
    replaceParams({
      filter: state.filter === "all" ? "" : state.filter,
      starred: state.starred ? "" : "0",
    });
    redrawGrid();
  };

  container.appendChild(
    el(
      "div",
      { class: "cb-controls-bar" },
      segmentedControl(
        "Show",
        [
          { value: "all", label: `All curated (${tao.seriesRows.length})` },
          { value: "2026", label: `2026 updates (${n2026All})` },
        ],
        state.filter,
        (v) => {
          state.filter = v;
          sync();
        }
      ),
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
  const rows = addNanogptSpeedup(rawRows);

  if (params && params.series && params.series !== "nanogpt" && disc.metaBySlug.has(params.series)) {
    const sm = disc.metaBySlug.get(params.series);
    renderDiscoverySeriesZoom(container, sm, disc.bySlug.get(sm.slug) || [], "optimization", "Optimization", disc.meta);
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
  const sync = () => {
    replaceParams({
      series: "nanogpt",
      metric: state.metric === "speedup" ? "" : state.metric,
      scale: state.scale === "log" ? "" : state.scale,
      all: state.acceptedOnly ? "" : "1",
    });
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
    primaryFile: "data.csv",
    meta,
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
                fill: theme.panel,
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
  container.appendChild(zoom.element);
}

function fsMedian(vals) {
  const s = vals.filter(Number.isFinite).sort((a, b) => a - b);
  if (!s.length) return NaN;
  const m = Math.floor(s.length / 2);
  return s.length % 2 ? s[m] : 0.5 * (s[m - 1] + s[m]);
}

function fsQuantile(vals, q) {
  const s = vals.filter(Number.isFinite).sort((a, b) => a - b);
  if (!s.length) return NaN;
  const pos = (s.length - 1) * q;
  const lo = Math.floor(pos);
  const hi = Math.ceil(pos);
  return lo === hi ? s[lo] : s[lo] + (s[hi] - s[lo]) * (pos - lo);
}

function buildFsTrendLine(sm, pts, relativeMode) {
  if (!Number.isFinite(sm.ols_slope) || !Number.isFinite(sm.ols_intercept) || !pts.length) return [];
  const t0 = Math.min(...pts.map((p) => p.t));
  const t1 = Math.max(...pts.map((p) => p.t));
  if (!(t1 > t0)) return [];
  const med = sm.median_y;
  const out = [];
  for (let i = 0; i <= 36; i++) {
    const t = t0 + ((t1 - t0) * i) / 36;
    const z = sm.ols_intercept + sm.ols_slope * t;
    const yRaw = sm.scale === "log" ? Math.pow(10, z) : z;
    const y = relativeMode ? (med > 0 ? yRaw / med : NaN) : yRaw;
    if (Number.isFinite(y) && (!relativeMode || (y >= 0.08 && y <= 12))) {
      out.push({ t, y });
    }
  }
  return out;
}

function makeForecastSkillFacetCard(sm, rawPts, yMode, returnParams) {
  const dom = FS_DOMAIN_META[sm.domain] || { label: sm.domain, color: SERIES_COLORS.primary };
  const fittedPts = rawPts.filter((p) => p.fitted && Number.isFinite(p.y));
  const heldPts = rawPts.filter((p) => !p.fitted && Number.isFinite(p.y));
  const isRel = yMode === "rel" && Number.isFinite(sm.median_y) && sm.median_y > 0;
  const drawable = isRel ? fittedPts.filter((p) => p.y > 0) : fittedPts;
  const heldDraw = isRel ? heldPts.filter((p) => p.y > 0) : heldPts;
  const isScatter = new Set(drawable.map((p) => p.t)).size < drawable.length;
  const trendPts = buildFsTrendLine(sm, drawable, isRel);

  const badgeTone = sm.significant ? (sm.rate_pct_yr < 0 ? "live" : "warn") : "";
  const rateText = Number.isFinite(sm.rate_pct_yr)
    ? `${fmtRateBadge(sm.rate_pct_yr, sm.significant)}${Number.isFinite(sm.rate_se) ? ` ± ${sm.rate_se.toFixed(1)}` : ""}`
    : "—";

  const spanStr =
    Number.isFinite(sm.t_first) && Number.isFinite(sm.t_last)
      ? `${Math.round(sm.t_first)}–${Math.round(sm.t_last)}`
      : "";
  const tagBits = [
    sm.lead || null,
    spanStr || null,
    sm.forecaster === "fixed" ? "fixed control" : null,
    sm.trend_quality === "short" ? "short span" : null,
  ].filter(Boolean);

  return renderFacetCard({
    title: sm.short,
    subtitle: tagBits.join(" · "),
    badge: fmtRateBadge(sm.rate_pct_yr, sm.significant),
    badgeTone,
    footerLeft: `${rateText} · n=${sm.n_fitted}`,
    footerRight: "Zoom →",
    onClick: () => navigate("curve-bending", "forecast-error", { ...returnParams, series: sm.slug }),
    renderPlot: (width) => {
      const theme = getPlotTheme();
      const mapY = (y) => (isRel ? Math.max(0.1, Math.min(10, y / sm.median_y)) : y);
      const pts = drawable.map((p) => ({
        t: p.t,
        y: mapY(p.y),
        rawY: p.y,
        rel: sm.median_y > 0 ? p.y / sm.median_y : NaN,
        label: p.label || fmtYearDecLabel(p.t),
        credit: p.credit,
      }));
      const held = heldDraw.map((p) => ({
        t: p.t,
        y: mapY(p.y),
        rawY: p.y,
        rel: sm.median_y > 0 ? p.y / sm.median_y : NaN,
        label: p.label || fmtYearDecLabel(p.t),
      }));
      const aiPts = pts.filter((p) => p.credit === "ai");
      const otherPts = pts.filter((p) => p.credit !== "ai");
      const bg2026 = build2026Marks(pts.map((p) => ({ x: p.t, y: p.y })), false);

      const yCfg = isRel
        ? {
            type: "log",
            domain: [0.1, 10],
            ticks: [0.1, 0.3, 1, 3, 10],
            tickFormat: (v) => `${v}×`,
            label: null,
            grid: true,
          }
        : {
            type: sm.scale === "log" && drawable.every((p) => p.y > 0) ? "log" : "linear",
            label: null,
            ticks: 4,
            tickFormat: fmtCompactVal,
            grid: true,
          };

      return Plot.plot({
        width,
        height: 155,
        marginLeft: 42,
        marginRight: 10,
        marginTop: 10,
        marginBottom: 26,
        style: plotStyle(true),
        x: {
          domain: computeXDomainToNow(pts.map((p) => p.t), false),
          label: null,
          ticks: 4,
          tickFormat: (d) => String(Math.round(d)),
        },
        y: yCfg,
        marks: [
          ...bg2026,
          isRel ? Plot.ruleY([1], { stroke: theme.muted, strokeDasharray: "3,3", strokeOpacity: 0.6 }) : null,
          !isScatter && pts.length > 1
            ? Plot.line(pts, { x: "t", y: "y", stroke: dom.color, strokeWidth: 1.5, strokeOpacity: 0.85 })
            : null,
          trendPts.length > 1
            ? Plot.line(
                trendPts.map((p) => ({ t: p.t, y: isRel ? Math.max(0.1, Math.min(10, p.y)) : p.y })),
                {
                  x: "t",
                  y: "y",
                  stroke: theme.ink,
                  strokeWidth: 1.85,
                  strokeDasharray: sm.significant ? null : "4,3",
                  strokeOpacity: sm.significant ? 0.9 : 0.6,
                }
              )
            : null,
          otherPts.length
            ? Plot.dot(otherPts, {
                x: "t",
                y: "y",
                fill: dom.color,
                r: pts.length <= 30 ? 2.4 : 1.8,
                fillOpacity: 0.9,
              })
            : null,
          aiPts.length
            ? Plot.dot(aiPts, {
                x: "t",
                y: "y",
                fill: COLOR_2026,
                stroke: theme.panel,
                strokeWidth: 0.9,
                r: 3.1,
              })
            : null,
          held.length
            ? Plot.dot(held, {
                x: "t",
                y: "y",
                fill: theme.panel,
                stroke: dom.color,
                strokeWidth: 1.3,
                r: 3.2,
              })
            : null,
          pts.length
            ? Plot.dot(
                pts,
                Plot.pointerX({
                  x: "t",
                  y: "y",
                  r: 4.3,
                  fill: theme.panel,
                  stroke: dom.color,
                  strokeWidth: 1.8,
                })
              )
            : null,
          pts.length
            ? Plot.tip(
                pts,
                Plot.pointerX({
                  x: "t",
                  y: "y",
                  title: (d) =>
                    `${sm.short}\nPeriod: ${d.label}\nError: ${fmtCompactVal(d.rawY)} (${sm.unit})${Number.isFinite(d.rel) ? `\nRelative: ${d.rel.toFixed(2)}× median` : ""}${d.credit === "ai" ? "\nCredit: AI / ML method" : ""}`,
                })
              )
            : null,
        ].filter(Boolean),
      });
    },
  });
}

function renderForecastSkillZoom(container, sm, rawPts, meta, backParams) {
  const dom = FS_DOMAIN_META[sm.domain] || { label: sm.domain, color: SERIES_COLORS.primary };
  const canLog = rawPts.every((p) => p.y > 0);
  const state = {
    scale: sm.scale === "log" && canLog ? "log" : "linear",
    invert: false,
  };
  let redraw = () => {};

  const fittedPts = rawPts.filter((p) => p.fitted && Number.isFinite(p.y));
  const heldPts = rawPts.filter((p) => !p.fitted && Number.isFinite(p.y));
  const isScatter = new Set(fittedPts.map((p) => p.t)).size < fittedPts.length;
  const trendPts = buildFsTrendLine(sm, fittedPts, false);

  const legendItems = [
    el("span", { class: "pers-legend-item" }, el("span", { class: "pers-swatch", style: { background: dom.color } }), "Observed error (fitted)"),
    el("span", { class: "pers-legend-item" }, el("span", { class: "pers-swatch", style: { background: "var(--ink)" } }), sm.significant ? "OLS trend (|rate| > 2 SE)" : "OLS trend (dashed: n.s.)"),
  ];
  if (rawPts.some((p) => p.credit === "ai")) {
    legendItems.push(
      el("span", { class: "pers-legend-item" }, el("span", { class: "pers-swatch", style: { background: COLOR_2026 } }), "AI / ML method")
    );
  }
  if (rawPts.some((p) => p.credit === "unknown")) {
    legendItems.push(
      el("span", { class: "pers-legend-item" }, el("span", { class: "pers-swatch", style: { background: "#d97706" } }), "Hybrid / operational AI guidance")
    );
  }
  if (heldPts.length) {
    legendItems.push(el("span", { class: "pers-legend-item" }, "Hollow circle = held out of OLS fit"));
  }

  const controls = [];
  if (canLog) {
    controls.push(
      segmentedControl(
        "Y-scale",
        [
          { value: "linear", label: "Linear" },
          { value: "log", label: "Log" },
        ],
        state.scale,
        (v) => {
          state.scale = v;
          redraw();
        }
      )
    );
  }
  controls.push(
    checkboxControl("Invert Y (up = lower error)", state.invert, (c) => {
      state.invert = c;
      redraw();
    })
  );

  const zoom = renderZoomFrame({
    title: sm.title,
    subtitle: sm.subtitle,
    datasetId: "forecast-skill",
    primaryFile: "points.csv",
    meta,
    legendNode: el("div", { class: "pers-legend" }, ...legendItems),
    controls,
    backAction: {
      label: "Forecast Error",
      onClick: () => navigate("curve-bending", "forecast-error", backParams),
    },
    footnote: `Domain: ${dom.label} · Forecaster: ${sm.forecaster} · Lower error is better${sm.upstream_url ? ` · Upstream: ${sm.upstream_url}` : ""}`,
    renderPlot: (width) => {
      const theme = getPlotTheme();
      const bg2026 = build2026Marks(rawPts.map((p) => ({ x: p.t, y: p.y })), false);
      const humanPts = fittedPts.filter((p) => p.credit === "human");
      const aiPts = fittedPts.filter((p) => p.credit === "ai");
      const unkPts = fittedPts.filter((p) => p.credit !== "human" && p.credit !== "ai");

      return Plot.plot({
        width,
        height: 400,
        marginLeft: 66,
        marginRight: 24,
        marginTop: 18,
        marginBottom: 46,
        style: plotStyle(),
        x: {
          domain: computeXDomainToNow(rawPts.map((p) => p.t), false),
          label: "Year / vintage",
          labelAnchor: "center",
          tickFormat: (d) => String(Math.round(d)),
          grid: true,
        },
        y: {
          type: state.scale,
          reverse: state.invert,
          tickFormat: fmtCompactVal,
          label: `${sm.unit || "Forecast error"}${state.invert ? " (inverted: up = better)" : " (lower = better)"}`,
          labelAnchor: "center",
          grid: true,
        },
        marks: [
          ...bg2026,
          !isScatter && fittedPts.length > 1
            ? Plot.line(fittedPts, { x: "t", y: "y", stroke: dom.color, strokeWidth: 1.9, strokeOpacity: 0.8 })
            : null,
          trendPts.length > 1
            ? Plot.line(trendPts, {
                x: "t",
                y: "y",
                stroke: theme.ink,
                strokeWidth: 2,
                strokeDasharray: sm.significant ? null : "5,4",
              })
            : null,
          humanPts.length
            ? Plot.dot(humanPts, {
                x: "t",
                y: "y",
                fill: dom.color,
                stroke: theme.panel,
                strokeWidth: 0.9,
                r: 4.1,
                tip: true,
                title: (d) => `${sm.short}\nPeriod: ${d.label || d.t}\nError: ${fmtCompactVal(d.y)} (${sm.unit})\nCredit: ${d.credit}`,
              })
            : null,
          unkPts.length
            ? Plot.dot(unkPts, {
                x: "t",
                y: "y",
                symbol: "square",
                fill: "#d97706",
                stroke: theme.panel,
                strokeWidth: 0.9,
                r: 4.4,
                tip: true,
                title: (d) => `${sm.short}\nPeriod: ${d.label || d.t}\nError: ${fmtCompactVal(d.y)} (${sm.unit})\nCredit: ${d.credit}`,
              })
            : null,
          aiPts.length
            ? Plot.dot(aiPts, {
                x: "t",
                y: "y",
                fill: COLOR_2026,
                stroke: theme.panel,
                strokeWidth: 1.1,
                r: 4.8,
                tip: true,
                title: (d) => `${sm.short}\nPeriod: ${d.label || d.t}\nError: ${fmtCompactVal(d.y)} (${sm.unit})\nCredit: AI / ML`,
              })
            : null,
          heldPts.length
            ? Plot.dot(heldPts, {
                x: "t",
                y: "y",
                fill: theme.panel,
                stroke: dom.color,
                strokeWidth: 1.6,
                r: 4.6,
                tip: true,
                title: (d) => `${sm.short} (held out of OLS fit)\nPeriod: ${d.label || d.t}\nError: ${fmtCompactVal(d.y)} (${sm.unit})`,
              })
            : null,
        ].filter(Boolean),
      });
    },
  });

  redraw = zoom.redraw;

  // Clinical metadata & caveats block below plot
  const statsCells = [
    ["Span", `${Math.round(sm.t_first)}–${Math.round(sm.t_last)} (n = ${sm.n_fitted})`],
    ["Lead time", sm.lead || "—"],
    [
      "Trend (%/yr)",
      Number.isFinite(sm.rate_pct_yr)
        ? `${fmtRateBadge(sm.rate_pct_yr, sm.significant)} ± ${Number.isFinite(sm.rate_se) ? sm.rate_se.toFixed(2) : "—"} (R² = ${Number.isFinite(sm.r2) ? sm.r2.toFixed(2) : "—"})`
        : "—",
    ],
    [
      "First → Last",
      `${fmtCompactVal(sm.y_first)} → ${fmtCompactVal(sm.y_last)}`,
    ],
    [
      "Midpoint split",
      Number.isFinite(sm.rate_early) && Number.isFinite(sm.rate_late)
        ? `${fmtRateBadge(sm.rate_early)} → ${fmtRateBadge(sm.rate_late)} (split ${sm.split_year})`
        : "n < 12",
    ],
  ];

  const metaBox = el(
    "div",
    { class: "pers-table-wrap", style: { marginTop: "12px", padding: "12px 14px", background: "var(--panel)" } },
    el(
      "div",
      { style: { display: "flex", flexWrap: "wrap", gap: "18px", fontSize: "12px", marginBottom: "10px", borderBottom: "1px solid var(--line)", paddingBottom: "8px" } },
      ...statsCells.map(([k, v]) => el("div", {}, el("strong", { style: { color: "var(--muted)", fontWeight: 600 } }, `${k}: `), el("span", { style: { fontFamily: "var(--font-mono)" } }, v)))
    ),
    sm.pre_trend ? el("p", { style: { margin: "0 0 6px", fontSize: "12.5px", lineHeight: "1.45" } }, el("strong", {}, "Pre-trend: "), sm.pre_trend) : null,
    sm.bend ? el("p", { style: { margin: "0 0 6px", fontSize: "12.5px", lineHeight: "1.45" } }, el("strong", {}, "Recent / bend: "), sm.bend) : null,
    sm.ai_exposure ? el("p", { style: { margin: "0 0 6px", fontSize: "12.5px", lineHeight: "1.45" } }, el("strong", {}, "AI exposure: "), sm.ai_exposure) : null,
    sm.forecaster_note ? el("p", { style: { margin: "0 0 6px", fontSize: "12.5px", lineHeight: "1.45" } }, el("strong", {}, "Forecaster: "), sm.forecaster_note) : null,
    sm.caveats.length
      ? el(
          "details",
          { style: { marginTop: "6px", fontSize: "12px" } },
          el("summary", { style: { cursor: "pointer", fontWeight: 600, color: "var(--muted)" } }, `Caveats & construction notes (${sm.caveats.length})`),
          el(
            "ul",
            { style: { margin: "6px 0 0 18px", padding: 0, lineHeight: "1.45" } },
            ...sm.caveats.map((c) => el("li", { style: { marginBottom: "4px" } }, c))
          )
        )
      : null,
    sm.upstream.length
      ? el(
          "div",
          { style: { marginTop: "8px", fontSize: "11.5px", color: "var(--muted)", display: "flex", flexWrap: "wrap", gap: "10px" } },
          el("strong", {}, "Upstream sources:"),
          ...sm.upstream.map((u, idx) =>
            el("a", { href: u, target: "_blank", rel: "noopener noreferrer" }, `Source ${idx + 1} ↗`)
          )
        )
      : null
  );

  const lineage = zoom.element.querySelector(".lineage-drawer");
  if (lineage) zoom.element.insertBefore(metaBox, lineage);
  else zoom.element.appendChild(metaBox);

  container.appendChild(zoom.element);
}

function renderForecastSkillDomainSummary(seriesList, scopeLabel) {
  const valid = seriesList.filter((s) => Number.isFinite(s.rate_pct_yr));
  if (!valid.length) return null;

  const domRows = [];
  for (const dKey of FS_DOMAIN_ORDER) {
    const members = valid.filter((s) => s.domain === dKey);
    if (!members.length) continue;
    const rates = members.map((s) => s.rate_pct_yr);
    const med = fsMedian(rates);
    const q25 = fsQuantile(rates, 0.25);
    const q75 = fsQuantile(rates, 0.75);
    const nImp = members.filter((s) => s.significant && s.rate_pct_yr < 0).length;
    const nWorse = members.filter((s) => s.significant && s.rate_pct_yr > 0).length;
    domRows.push({
      domain: dKey,
      label: FS_DOMAIN_META[dKey]?.label || dKey,
      color: FS_DOMAIN_META[dKey]?.color || SERIES_COLORS.primary,
      n: members.length,
      med,
      q25,
      q75,
      nImp,
      nWorse,
      summaryText: `${fmtRateBadge(med)}  (n=${members.length})`,
    });
  }
  domRows.sort((a, b) => a.med - b.med);

  const X_LO = -10;
  const X_HI = 12;
  const clipped = valid.filter((s) => s.rate_pct_yr < X_LO || s.rate_pct_yr > X_HI);
  const overallMed = fsMedian(valid.map((s) => s.rate_pct_yr));
  const totalSigImp = valid.filter((s) => s.significant && s.rate_pct_yr < 0).length;
  const totalSigWorse = valid.filter((s) => s.significant && s.rate_pct_yr > 0).length;

  const plotHost = el("div", { class: "figure-canvas" });
  const draw = (w) => {
    const theme = getPlotTheme();
    const width = Math.max(480, w || 920);
    const domOrder = domRows.map((d) => d.label);
    const pts = valid.map((s) => ({
      ...s,
      domLabel: FS_DOMAIN_META[s.domain]?.label || s.domain,
      domColor: FS_DOMAIN_META[s.domain]?.color || SERIES_COLORS.primary,
      xPlot: Math.max(X_LO, Math.min(X_HI, s.rate_pct_yr)),
      isClipped: s.rate_pct_yr < X_LO || s.rate_pct_yr > X_HI,
    }));

    plotHost.innerHTML = "";
    plotHost.appendChild(
      Plot.plot({
        width,
        height: Math.max(195, domRows.length * 34 + 62),
        marginLeft: 175,
        marginRight: 135,
        marginTop: 14,
        marginBottom: 42,
        style: plotStyle(false),
        x: {
          domain: [X_LO, X_HI],
          label: "Annual change in forecast error (%/yr · negative = improvement)",
          labelAnchor: "center",
          tickFormat: (v) => (v > 0 ? `+${v}%` : `${v}%`),
          grid: true,
        },
        y: {
          domain: domOrder,
          label: null,
        },
        marks: [
          Plot.ruleX([0], { stroke: theme.ink, strokeOpacity: 0.55, strokeDasharray: "4,3", strokeWidth: 1.2 }),
          Plot.link(domRows, {
            y1: "label",
            y2: "label",
            x1: (d) => Math.max(X_LO, Math.min(X_HI, d.q25)),
            x2: (d) => Math.max(X_LO, Math.min(X_HI, d.q75)),
            stroke: "color",
            strokeWidth: 4.5,
            strokeOpacity: 0.3,
            strokeLinecap: "round",
          }),
          Plot.dot(pts, {
            x: "xPlot",
            y: "domLabel",
            fill: "domColor",
            fillOpacity: (d) => (d.significant ? 0.65 : 0.35),
            stroke: (d) => (d.isClipped ? theme.ink : "none"),
            strokeWidth: 1,
            r: 4,
            tip: true,
            title: (d) =>
              `${d.short} (${d.domLabel})\nSpan: ${Math.round(d.t_first)}–${Math.round(d.t_last)} (n=${d.n_fitted})\nRate: ${fmtRateBadge(d.rate_pct_yr, d.significant)} ± ${Number.isFinite(d.rate_se) ? d.rate_se.toFixed(2) : "—"}%/yr\nR²: ${Number.isFinite(d.r2) ? d.r2.toFixed(2) : "—"}`,
          }),
          Plot.dot(domRows, {
            x: (d) => Math.max(X_LO, Math.min(X_HI, d.med)),
            y: "label",
            fill: "color",
            stroke: theme.ink,
            strokeWidth: 1.8,
            r: 5.8,
            tip: true,
            title: (d) =>
              `${d.label} (n=${d.n} series)\nMedian: ${fmtRateBadge(d.med)} (IQR: ${fmtRateBadge(d.q25)} to ${fmtRateBadge(d.q75)})\nSig. improving: ${d.nImp} · Sig. worse: ${d.nWorse}`,
          }),
          Plot.text(domRows, {
            x: () => X_HI,
            y: "label",
            text: "summaryText",
            dx: 10,
            textAnchor: "start",
            fontSize: 11,
            fontWeight: 600,
            fill: "color",
          }),
        ],
      })
    );
  };

  const frame = el(
    "section",
    { class: "figure-frame", style: { marginBottom: "16px" } },
    el(
      "div",
      { class: "figure-head" },
      el(
        "div",
        {},
        el("h3", { class: "figure-title" }, `Rate of Forecast Error Change by Domain — ${scopeLabel}`),
        el(
          "div",
          { class: "figure-subtitle" },
          `Bold ringed circles = domain median; bands = IQR; small dots = individual series (darker = |rate| > 2 SE). Across ${valid.length} series: median ${fmtRateBadge(overallMed)}, ${totalSigImp} significantly improving, ${totalSigWorse} worsening.`
        )
      )
    ),
    plotHost,
    clipped.length
      ? el(
          "div",
          { class: "figure-foot", style: { fontSize: "11px", color: "var(--muted)", paddingTop: "4px" } },
          `Clamped to [${X_LO}%, +${X_HI}%]/yr: ${clipped.map((s) => `${s.short} (${fmtRateBadge(s.rate_pct_yr)})`).join("; ")}.`
        )
      : null
  );

  // Measure on mount + resize
  requestAnimationFrame(() => draw(plotHost.clientWidth || 920));
  if (typeof ResizeObserver !== "undefined") {
    const ro = new ResizeObserver(() => draw(plotHost.clientWidth || 920));
    ro.observe(plotHost);
  }
  return frame;
}

function renderForecastSkillRateRanking(seriesList, meta, scopeLabel, returnParams) {
  const valid = seriesList
    .filter((s) => Number.isFinite(s.rate_pct_yr))
    .sort((a, b) => a.rate_pct_yr - b.rate_pct_yr);

  const legend = el(
    "div",
    { class: "pers-legend" },
    ...FS_DOMAIN_ORDER.filter((d) => valid.some((s) => s.domain === d)).map((d) =>
      el(
        "span",
        { class: "pers-legend-item" },
        el("span", { class: "pers-swatch", style: { background: FS_DOMAIN_META[d].color } }),
        FS_DOMAIN_META[d].label
      )
    )
  );

  return renderZoomFrame({
    title: `Forecast Error Improvement Ranking (${valid.length} series — ${scopeLabel})`,
    subtitle:
      "OLS annualized percentage change in forecast error (negative = improvement). Whiskers show ±1 standard error of the slope; series whose whisker crosses 0% have no statistically distinguishable trend. Click any row in Overview + Facets or Data Table to inspect full series.",
    datasetId: "forecast-skill",
    primaryFile: "series_meta.csv",
    meta,
    legendNode: legend,
    renderPlot: (width) => {
      const theme = getPlotTheme();
      if (!valid.length) {
        return el("div", { style: { padding: "24px", color: "var(--muted)" } }, "No series match current filter.");
      }
      const rows = valid.map((s, idx) => ({
        ...s,
        yLabel: `${s.short}${s.forecaster === "fixed" ? " [ctrl]" : ""}`,
        color: FS_DOMAIN_META[s.domain]?.color || SERIES_COLORS.primary,
        lo: Number.isFinite(s.rate_se) ? s.rate_pct_yr - s.rate_se : s.rate_pct_yr,
        hi: Number.isFinite(s.rate_se) ? s.rate_pct_yr + s.rate_se : s.rate_pct_yr,
        ord: idx,
      }));
      // Ensure unique y labels in case two slugs share a short label
      const seen = new Map();
      for (const r of rows) {
        const cnt = seen.get(r.yLabel) || 0;
        seen.set(r.yLabel, cnt + 1);
        if (cnt > 0) r.yLabel = `${r.yLabel} (${r.lead || cnt + 1})`;
      }

      return Plot.plot({
        width,
        height: Math.max(240, rows.length * 22 + 64),
        marginLeft: 265,
        marginRight: 30,
        marginTop: 12,
        marginBottom: 42,
        style: plotStyle(false),
        grid: true,
        x: {
          label: "Change in forecast error, %/year (negative = improvement)",
          labelAnchor: "center",
          tickFormat: (v) => (v > 0 ? `+${v}%` : `${v}%`),
        },
        y: {
          domain: rows.map((r) => r.yLabel),
          label: null,
        },
        marks: [
          Plot.ruleX([0], { stroke: theme.ink, strokeOpacity: 0.6, strokeWidth: 1.2 }),
          Plot.barX(rows, {
            x: "rate_pct_yr",
            y: "yLabel",
            fill: "color",
            fillOpacity: (d) => (d.significant ? 0.88 : 0.42),
            rx: 2,
            tip: true,
            title: (d) =>
              `${d.title}\nDomain: ${FS_DOMAIN_META[d.domain]?.label || d.domain} · Lead: ${d.lead || "—"}\nSpan: ${Math.round(d.t_first)}–${Math.round(d.t_last)} (n=${d.n_fitted})\nRate: ${fmtRateBadge(d.rate_pct_yr, d.significant)} ± ${Number.isFinite(d.rate_se) ? d.rate_se.toFixed(2) : "—"}%/yr\nR²: ${Number.isFinite(d.r2) ? d.r2.toFixed(3) : "—"}`,
          }),
          Plot.link(rows, {
            y1: "yLabel",
            y2: "yLabel",
            x1: "lo",
            x2: "hi",
            stroke: theme.ink,
            strokeWidth: 1.3,
            strokeOpacity: 0.65,
          }),
        ],
      });
    },
  }).element;
}

function renderForecastSkillAcceleration(seriesList, meta, scopeLabel) {
  const allEligible = seriesList.filter(
    (s) => Number.isFinite(s.rate_early) && Number.isFinite(s.rate_late)
  );
  const CORE_LIMIT = 8;
  const extremeOutliers = allEligible.filter(
    (s) => Math.abs(s.rate_early) > CORE_LIMIT || Math.abs(s.rate_late) > CORE_LIMIT
  );
  let showOutliers = extremeOutliers.length === 0;
  let redraw = () => {};

  const prioritySlugs = [
    "wx-nhc-track-48h",
    "wx-nhc-intensity-48h",
    "wx-ecmwf-acc-d3",
    "macro-spf-rgdp-1y",
    "macro-spf-unemployment-1y",
    "macro-imf-country-skill-1y",
    "elec-polling-error-world",
    "act-wpp-e0-skill-10y",
    "act-population-onsuk-10y",
    "act-ssa-cost-4y",
    "sport-football-odds-brier",
    "med-mimic3-ihm-all",
  ];

  const legend = el(
    "div",
    { class: "pers-legend" },
    ...FS_DOMAIN_ORDER.filter((d) => allEligible.some((s) => s.domain === d)).map((d) =>
      el(
        "span",
        { class: "pers-legend-item" },
        el("span", { class: "pers-swatch", style: { background: FS_DOMAIN_META[d].color } }),
        FS_DOMAIN_META[d].label
      )
    )
  );

  const controls = extremeOutliers.length
    ? [
        checkboxControl(`Include extreme outliers (> ±${CORE_LIMIT}%/yr, n=${extremeOutliers.length})`, showOutliers, (c) => {
          showOutliers = c;
          redraw();
        }),
      ]
    : [];

  const frame = renderZoomFrame({
    title: `Is Forecast Improvement Speeding Up or Slowing Down? (${allEligible.length} series — ${scopeLabel})`,
    subtitle:
      "Each series with ≥12 observations and ≥5 points per half is split at its midpoint and fitted twice. Series on the diagonal improved at a constant %/yr rate; above the diagonal the rate slowed (less negative / more positive in second half); below the diagonal improvement accelerated.",
    datasetId: "forecast-skill",
    primaryFile: "series_meta.csv",
    meta,
    legendNode: legend,
    controls,
    footnote: extremeOutliers.length
      ? `Core view focuses on [−${CORE_LIMIT}%, +${CORE_LIMIT}%]/yr. Outliers (> ±${CORE_LIMIT}%/yr): ${extremeOutliers.map((s) => `${s.short} (${fmtRateBadge(s.rate_early)} → ${fmtRateBadge(s.rate_late)})`).join("; ")}.`
      : "",
    renderPlot: (width) => {
      const theme = getPlotTheme();
      const eligible = showOutliers
        ? allEligible
        : allEligible.filter((s) => Math.abs(s.rate_early) <= CORE_LIMIT && Math.abs(s.rate_late) <= CORE_LIMIT);

      if (!eligible.length) {
        return el("div", { style: { padding: "24px", color: "var(--muted)" } }, "No series have ≥12 observations with ≥5 points per half under this filter.");
      }
      const vals = eligible.flatMap((s) => [s.rate_early, s.rate_late]);
      const lo = showOutliers ? Math.min(-6, ...vals) : Math.min(-6, ...vals);
      const hi = showOutliers ? Math.max(6, ...vals) : Math.max(6, ...vals);
      const pad = Math.max(0.7, (hi - lo) * 0.1);
      const dLo = lo - pad;
      const dHi = hi + pad;
      const plotW = Math.min(width, 620);
      const plotH = Math.min(540, Math.round(plotW * 0.88));
      const mL = 62;
      const mR = 28;
      const mT = 22;
      const mB = 46;

      const xPx = (v) => mL + ((v - dLo) / (dHi - dLo)) * (plotW - mL - mR);
      const yPx = (v) => plotH - mB - ((v - dLo) / (dHi - dLo)) * (plotH - mT - mB);

      const pts = eligible.map((s) => ({
        ...s,
        color: FS_DOMAIN_META[s.domain]?.color || SERIES_COLORS.primary,
      }));

      // Greedy collision-free direct label placement for priority headline series
      const placedBoxes = [];
      const placedLabels = [];
      const candidates = [...pts]
        .filter((s) => prioritySlugs.includes(s.slug))
        .sort((a, b) => prioritySlugs.indexOf(a.slug) - prioritySlugs.indexOf(b.slug));

      for (const s of candidates) {
        const px = xPx(s.rate_early);
        const py = yPx(s.rate_late);
        const w = s.short.length * 5.7 + 8;
        const h = 13;
        const offsets = [
          { dx: 8, dy: -4, anchor: "start", x0: px + 8, y0: py - 10 },
          { dx: 8, dy: 10, anchor: "start", x0: px + 8, y0: py + 3 },
          { dx: -8, dy: -4, anchor: "end", x0: px - 8 - w, y0: py - 10 },
          { dx: -8, dy: 10, anchor: "end", x0: px - 8 - w, y0: py + 3 },
          { dx: 0, dy: -11, anchor: "middle", x0: px - w / 2, y0: py - 18 },
          { dx: 0, dy: 15, anchor: "middle", x0: px - w / 2, y0: py + 8 },
        ];
        for (const opt of offsets) {
          const box = { x1: opt.x0, x2: opt.x0 + w, y1: opt.y0, y2: opt.y0 + h };
          if (box.x1 < mL + 4 || box.x2 > plotW - mR - 4 || box.y1 < mT + 14 || box.y2 > plotH - mB - 14) continue;
          const hit = placedBoxes.some(
            (b) => box.x1 < b.x2 + 4 && box.x2 + 4 > b.x1 && box.y1 < b.y2 + 3 && box.y2 + 3 > b.y1
          );
          if (!hit) {
            placedBoxes.push(box);
            placedLabels.push({ ...s, dx: opt.dx, dy: opt.dy, anchor: opt.anchor });
            break;
          }
        }
      }

      const svg = Plot.plot({
        width: plotW,
        height: plotH,
        marginLeft: mL,
        marginRight: mR,
        marginTop: mT,
        marginBottom: mB,
        style: { ...plotStyle(false), display: "block", margin: "0 auto" },
        grid: true,
        x: {
          domain: [dLo, dHi],
          label: "First-half error change (%/yr · negative = improving)",
          labelAnchor: "center",
          tickFormat: (v) => `${v > 0 ? "+" : ""}${v}%`,
        },
        y: {
          domain: [dLo, dHi],
          label: "Second-half error change (%/yr)",
          labelAnchor: "center",
          tickFormat: (v) => `${v > 0 ? "+" : ""}${v}%`,
        },
        marks: [
          Plot.ruleX([0], { stroke: theme.grid, strokeWidth: 1.2 }),
          Plot.ruleY([0], { stroke: theme.grid, strokeWidth: 1.2 }),
          Plot.line(
            [
              { x: dLo, y: dLo },
              { x: dHi, y: dHi },
            ],
            { x: "x", y: "y", stroke: theme.muted, strokeDasharray: "5,4", strokeWidth: 1.3 }
          ),
          Plot.text([{ x: dLo + (dHi - dLo) * 0.04, y: dHi - (dHi - dLo) * 0.05, txt: "↑ Slowing down / worsening" }], {
            x: "x",
            y: "y",
            text: "txt",
            textAnchor: "start",
            fontSize: 10.5,
            fill: theme.muted,
          }),
          Plot.text([{ x: dHi - (dHi - dLo) * 0.04, y: dLo + (dHi - dLo) * 0.05, txt: "↓ Speeding up (more improvement)" }], {
            x: "x",
            y: "y",
            text: "txt",
            textAnchor: "end",
            fontSize: 10.5,
            fill: theme.muted,
          }),
          Plot.dot(pts, {
            x: "rate_early",
            y: "rate_late",
            fill: "color",
            stroke: theme.panel,
            strokeWidth: 1.1,
            r: 5.5,
            fillOpacity: 0.9,
            tip: true,
            title: (d) =>
              `${d.short} (${FS_DOMAIN_META[d.domain]?.label || d.domain})\nSplit at ${d.split_year} (n=${d.n_fitted})\nFirst half: ${fmtRateBadge(d.rate_early)}\nSecond half: ${fmtRateBadge(d.rate_late)}`,
          }),
          ...Array.from(
            placedLabels.reduce((map, d) => {
              const key = `${d.anchor}|${d.dx}|${d.dy}`;
              if (!map.has(key)) map.set(key, { anchor: d.anchor, dx: d.dx, dy: d.dy, rows: [] });
              map.get(key).rows.push(d);
              return map;
            }, new Map()).values()
          ).map((grp) =>
            Plot.text(grp.rows, {
              x: "rate_early",
              y: "rate_late",
              text: "short",
              dx: grp.dx,
              dy: grp.dy,
              textAnchor: grp.anchor,
              fontSize: 9.8,
              fontWeight: 500,
              fill: "color",
              stroke: theme.panel,
              strokeWidth: 3.2,
              paintOrder: "stroke",
            })
          ),
        ].filter(Boolean),
      });
      return svg;
    },
  });
  redraw = frame.redraw;
  return frame.element;
}

function renderForecastSkillTable(seriesList, returnParams) {
  const sortState = { col: "rate_pct_yr", dir: "asc", q: "" };
  const host = el("div");
  const countBadge = el("span", { class: "badge" });

  const COLS = [
    { key: "domain", label: "Domain" },
    { key: "short", label: "Series (click to zoom)" },
    { key: "lead", label: "Lead" },
    { key: "t_first", label: "Span", num: true },
    { key: "n_fitted", label: "n", num: true },
    { key: "rate_pct_yr", label: "Rate (%/yr ± SE)", num: true },
    { key: "r2", label: "R²", num: true },
    { key: "y_last", label: "First → Last", num: true },
    { key: "forecaster", label: "Type" },
  ];

  function getFiltered() {
    const q = sortState.q.trim().toLowerCase();
    const list = seriesList.filter((s) => {
      if (!q) return true;
      return `${s.short} ${s.title} ${s.domain} ${s.group} ${s.unit} ${s.lead}`.toLowerCase().includes(q);
    });
    const dir = sortState.dir === "asc" ? 1 : -1;
    const col = sortState.col;
    list.sort((a, b) => {
      const av = a[col];
      const bv = b[col];
      const aBad = av === null || av === undefined || av === "" || (typeof av === "number" && !Number.isFinite(av));
      const bBad = bv === null || bv === undefined || bv === "" || (typeof bv === "number" && !Number.isFinite(bv));
      if (aBad && bBad) return 0;
      if (aBad) return 1;
      if (bBad) return -1;
      if (typeof av === "number" && typeof bv === "number") return (av - bv) * dir;
      return String(av).localeCompare(String(bv)) * dir;
    });
    return list;
  }

  function downloadCsv() {
    const rows = getFiltered();
    const cols = [
      "slug", "domain", "group", "short", "title", "lead", "unit", "scale",
      "forecaster", "trend_quality", "is_headline", "n_fitted", "t_first", "t_last",
      "y_first", "y_last", "rate_pct_yr", "rate_se", "significant", "r2",
      "rate_early", "rate_late", "split_year", "upstream_url",
    ];
    const esc = (v) => {
      const s = v === null || v === undefined || (typeof v === "number" && !Number.isFinite(v)) ? "" : String(v);
      return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
    };
    const csv = [cols.join(","), ...rows.map((r) => cols.map((c) => esc(r[c])).join(","))].join("\n");
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `forecast-error-series-${rows.length}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  }

  function redraw() {
    const rows = getFiltered();
    countBadge.textContent = `${rows.length} / ${seriesList.length} series`;
    const thead = el(
      "thead",
      {},
      el(
        "tr",
        {},
        ...COLS.map((c) =>
          el(
            "th",
            {
              class: `sortable${c.num ? " num" : ""}`,
              onclick: () => {
                if (sortState.col === c.key) sortState.dir = sortState.dir === "asc" ? "desc" : "asc";
                else {
                  sortState.col = c.key;
                  sortState.dir = c.num ? "asc" : "asc";
                }
                redraw();
              },
            },
            `${c.label}${sortState.col === c.key ? (sortState.dir === "asc" ? " ▲" : " ▼") : ""}`
          )
        )
      )
    );
    const tbody = el(
      "tbody",
      {},
      ...rows.map((s) => {
        const dom = FS_DOMAIN_META[s.domain] || { label: s.domain, color: SERIES_COLORS.primary };
        const rateStr = Number.isFinite(s.rate_pct_yr)
          ? `${fmtRateBadge(s.rate_pct_yr, s.significant)} ± ${Number.isFinite(s.rate_se) ? s.rate_se.toFixed(1) : "—"}`
          : "—";
        const tags = [];
        if (s.is_headline) tags.push(el("span", { class: "pers-tag verified" }, "headline"));
        if (s.forecaster === "fixed") tags.push(el("span", { class: "pers-tag" }, "fixed ctrl"));
        if (s.trend_quality === "short") tags.push(el("span", { class: "pers-tag preprint" }, "short"));
        if (s.significant && s.rate_pct_yr < 0) tags.push(el("span", { class: "pers-tag verified" }, "sig ↓"));
        else if (s.significant && s.rate_pct_yr > 0) tags.push(el("span", { class: "pers-tag erratum" }, "sig ↑"));
        return el(
          "tr",
          {},
          el(
            "td",
            {},
            el("span", {
              class: "pers-swatch",
              style: { background: dom.color, display: "inline-block", marginRight: "6px", verticalAlign: "middle" },
            }),
            dom.label
          ),
          el(
            "td",
            {},
            el(
              "a",
              {
                href: `#curve-bending/forecast-error?series=${encodeURIComponent(s.slug)}`,
                onclick: (e) => {
                  e.preventDefault();
                  navigate("curve-bending", "forecast-error", { ...returnParams, series: s.slug });
                },
              },
              s.short
            ),
            el("div", { style: { fontSize: "10.5px", color: "var(--muted)" } }, s.unit)
          ),
          el("td", {}, s.lead || "—"),
          el("td", { class: "num" }, `${Math.round(s.t_first)}–${Math.round(s.t_last)}`),
          el("td", { class: "num" }, String(s.n_fitted)),
          el("td", { class: "num", style: { fontWeight: s.significant ? 600 : 400 } }, rateStr),
          el("td", { class: "num" }, Number.isFinite(s.r2) ? s.r2.toFixed(2) : "—"),
          el("td", { class: "num" }, `${fmtCompactVal(s.y_first)} → ${fmtCompactVal(s.y_last)}`),
          el("td", { style: { display: "flex", gap: "4px", flexWrap: "wrap" } }, ...tags)
        );
      })
    );
    host.innerHTML = "";
    host.appendChild(
      el("div", { class: "pers-table-wrap", style: { maxHeight: "640px", overflowY: "auto" } }, el("table", { class: "pers-table" }, thead, tbody))
    );
  }

  const bar = el(
    "div",
    { class: "cb-controls-bar", style: { marginTop: "0", marginBottom: "10px" } },
    el("input", {
      type: "search",
      class: "pers-search",
      placeholder: "Filter series, domain, unit…",
      oninput: (e) => {
        sortState.q = e.target.value;
        redraw();
      },
    }),
    countBadge,
    el("button", { type: "button", class: "action-btn", onclick: downloadCsv }, "Download filtered CSV")
  );

  redraw();
  return el("div", {}, bar, host);
}

const FS_SHORT_HIGH_N_SLUGS = new Set([
  "wx-ecmwf-acc-d3",
  "wx-ecmwf-acc-d7",
  "wx-nhc-intensity-48h",
  "wx-nhc-track-48h",
  "med-ehrshot-operational-all",
  "med-mimic3-ihm-all",
  "med-physionet2012-rerun-2026",
  "sport-football-closing-brier",
  "sport-football-odds-brier",
  "elec-polling-error-world",
]);

async function renderForecastErrorTab(container, params) {
  const fs = await loadForecastSkillBundle();
  const state = {
    view: ["operational", "facets", "rates", "accel", "table"].includes(params?.view)
      ? params.view : (params?.series || params?.scope || params?.domain || params?.ymode ? "facets" : "operational"),
    scope: ["short_high_n", "headline", "evolving", "all"].includes(params?.scope) ? params.scope : "headline",
    domain: params?.domain && FS_DOMAIN_META[params.domain] ? params.domain : "all",
    ymode: params?.ymode === "native" ? "native" : "rel",
  };

  const returnParams = {
    view: state.view,
    ...(state.scope !== "headline" ? { scope: state.scope } : {}),
    ...(state.domain !== "all" ? { domain: state.domain } : {}),
    ...(state.ymode !== "rel" ? { ymode: state.ymode } : {}),
  };

  if (params && params.series && fs.metaBySlug.has(params.series)) {
    const sm = fs.metaBySlug.get(params.series);
    renderForecastSkillZoom(container, sm, fs.bySlug.get(sm.slug) || [], fs.meta, returnParams);
    return;
  }

  const inclusion = renderInclusionBox({
      criteria: [
        {
          title: "No outcome selection",
          text: "Includes all domains with comparable public verification series regardless of whether forecast error has fallen, stayed flat, or worsened.",
        },
        {
          title: "Maximum 6-month forecast horizon",
          text: "Forecast lead time should be at most 6 months so near-term capability improvements can be observed promptly without multi-year verification lags (longer 1–10 yr macro and actuarial series are retained below as historical baselines only).",
        },
        {
          title: "Sufficiently many independent events",
          text: "Each period should aggregate over enough independent (or cross-sectionally diverse) events to detect skill changes above noise (e.g., daily weather grids, hundreds of matches, clinical cohorts, multi-country elections). Single national aggregates—such as US overall SPF inflation, unemployment, or GDP—provide too few independent realizations per year and are dominated by common macro shocks.",
        },
        {
          title: "Fixed lead time & population",
          text: "Tracks published operational verification statistics at a fixed lead time over a fixed population (110 series across 7 domains; lower = better).",
        },
        {
          title: "Non-redundant headline scope & consistent rate estimation",
          text: "Headline view selects 22 flagship enterprises (1–2 per agency; 10 meet the strict ≤6mo & high-N screen); all 80 long-run evolving series and 30 short-span / fixed-formula controls remain toggleable. Rates are OLS slopes on log₁₀(error) or mean-normalized linear error.",
        },
      ],
      links: [
        { label: "Cunningham: Has Forecast Error Fallen?", url: "https://tecunningham.github.io/ai-discovery-data/forecast-skill.html" },
        { label: "Cunningham: 2026 Sub-Annual Forecast Error Tracker", url: "https://tecunningham.github.io/ai-discovery-data/forecast-2026.html" },
        { label: "FRI: How Well Can LLMs Predict the Future? (ForecastBench Trend)", url: "https://forecastingresearch.substack.com/p/ai-llm-forecasting-model-forecastbench-benchmark" },
        { label: "EA Forum: AI Forecasting in 2026 — What 11 Analyses Say", url: "https://forum.effectivealtruism.org/posts/Spyz3wESZu2eeqhDj/ai-forecasting-in-2026-what-11-analyses-say" },
        { label: "ECMWF: 2025 Forecast Evaluation (IFS vs AIFS)", url: "https://www.ecmwf.int/en/about/media-centre/news/2026/2025-forecast-evaluation" },
      ],
    });

  const controlsHost = el("div", { class: "forecast-controls" });
  const bodyHost = el("div");
  let operational;

  function getSelectedSeries() {
    return fs.seriesRows.filter((s) => {
      if (state.scope === "short_high_n" && !FS_SHORT_HIGH_N_SLUGS.has(s.slug)) return false;
      if (state.scope === "headline" && !s.is_headline) return false;
      if (state.scope === "evolving" && (s.forecaster === "fixed" || s.trend_quality === "short")) return false;
      if (state.domain !== "all" && s.domain !== state.domain) return false;
      return true;
    });
  }

  function scopeLabel() {
    if (state.scope === "short_high_n") return "≤6mo & high-N flagship series (10)";
    if (state.scope === "headline") return "Headline (22 flagship enterprises)";
    if (state.scope === "evolving") return "All evolving (80 long-run series)";
    return "All series incl. short & fixed controls (110)";
  }

  function syncUrl() {
    replaceParams({
      view: state.view,
      scope: state.scope === "headline" ? "" : state.scope,
      domain: state.domain === "all" ? "" : state.domain,
      ymode: state.ymode === "rel" ? "" : state.ymode,
    });
  }

  function renderControls() {
    controlsHost.innerHTML = "";
    const domOptions = [
      { value: "all", label: "All domains" },
      ...FS_DOMAIN_ORDER.filter((d) => {
        if (state.scope === "all") return true;
        if (state.scope === "short_high_n") return ["weather", "medicine", "sport", "elections"].includes(d);
        return d !== "epidemiology";
      }).map((d) => ({
        value: d,
        label: FS_DOMAIN_META[d].label,
      })),
    ];

    const items = [
      segmentedControl(
        "View",
        [
          { value: "operational", label: "Operational" },
          { value: "facets", label: "Overview + Facets" },
          { value: "rates", label: "Rate Ranking" },
          { value: "accel", label: "Acceleration" },
          { value: "table", label: "Data Table" },
        ],
        state.view,
        (v) => {
          state.view = v;
          syncUrl();
          renderControls();
          renderBody();
        }
      ),
      segmentedControl(
        "Series",
        [
          { value: "short_high_n", label: "≤6mo & high-N (10)" },
          { value: "headline", label: "Headline (22)" },
          { value: "evolving", label: "All evolving (80)" },
          { value: "all", label: "All + controls (110)" },
        ],
        state.scope,
        (v) => {
          state.scope = v;
          if (state.scope !== "all" && state.domain === "epidemiology") state.domain = "all";
          if (state.scope === "short_high_n" && !["all", "weather", "medicine", "sport", "elections"].includes(state.domain)) {
            state.domain = "all";
          }
          syncUrl();
          renderControls();
          renderBody();
        }
      ),
      selectControl("Domain", domOptions, state.domain, (v) => {
        state.domain = v;
        syncUrl();
        renderBody();
      }),
    ];

    if (state.view === "facets") {
      items.push(
        segmentedControl(
          "Facet Y",
          [
            { value: "rel", label: "× Median (log)" },
            { value: "native", label: "Native units" },
          ],
          state.ymode,
          (v) => {
            state.ymode = v;
            syncUrl();
            renderBody();
          }
        )
      );
    }

    controlsHost.appendChild(el("div", { class: "cb-controls-bar" }, ...(state.view === "operational" ? items.slice(0, 1) : items)));
  }

  function renderBody() {
    bodyHost.innerHTML = "";
    inclusion.hidden = state.view === "operational";
    if (inclusion.hidden) {
      operational ??= operationalView(params || {});
      operational.then(node => {
        if (state.view === "operational") bodyHost.replaceChildren(node);
      }).catch(error => { if (state.view === "operational") bodyHost.textContent = error.message; });
      return;
    }
    const curReturn = {
      view: state.view,
      ...(state.scope !== "headline" ? { scope: state.scope } : {}),
      ...(state.domain !== "all" ? { domain: state.domain } : {}),
      ...(state.ymode !== "rel" ? { ymode: state.ymode } : {}),
    };
    const selected = getSelectedSeries();

    if (state.view === "rates") {
      bodyHost.appendChild(renderForecastSkillRateRanking(selected, fs.meta, scopeLabel(), curReturn));
      return;
    }

    if (state.view === "accel") {
      bodyHost.appendChild(renderForecastSkillAcceleration(selected, fs.meta, scopeLabel()));
      return;
    }

    if (state.view === "table") {
      bodyHost.append(
        renderForecastSkillTable(selected, curReturn),
        renderLineageDrawer(fs.meta, "forecast-skill")
      );
      return;
    }

    // Default: Overview + Domain-Grouped Facets
    const summaryFrame = renderForecastSkillDomainSummary(selected, scopeLabel());
    if (summaryFrame) bodyHost.appendChild(summaryFrame);

    for (const dKey of FS_DOMAIN_ORDER) {
      const members = selected.filter((s) => s.domain === dKey);
      if (!members.length) continue;
      const dom = FS_DOMAIN_META[dKey] || { label: dKey, color: SERIES_COLORS.primary };
      const med = fsMedian(members.map((s) => s.rate_pct_yr));
      const nSig = members.filter((s) => s.significant && s.rate_pct_yr < 0).length;
      const cards = members.map((s) =>
        makeForecastSkillFacetCard(s, fs.bySlug.get(s.slug) || [], state.ymode, curReturn)
      );
      bodyHost.appendChild(
        renderFacetGroup({
          title: dom.label,
          subtitle: `${members.length} ${members.length === 1 ? "series" : "series"} · median ${fmtRateBadge(med)} · ${nSig} sig. improving · solid fit = |rate| > 2 SE · lower = better`,
          gridClass: "facet-grid-3",
          items: cards,
        })
      );
    }

    bodyHost.appendChild(renderLineageDrawer(fs.meta, "forecast-skill"));
  }

  renderControls();
  renderBody();
  container.append(controlsHost, inclusion, bodyHost);
}

async function renderOtherTab(container, params) {
  const disc = await loadDiscoveryBundle();
  if (params && params.series && disc.metaBySlug.has(params.series)) {
    const sm = disc.metaBySlug.get(params.series);
    renderDiscoverySeriesZoom(container, sm, disc.bySlug.get(sm.slug) || [], "other", "Other", disc.meta);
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
      subtitle: `${cards.length} series (ai-discovery-data) · excluded from Overview`,
      gridClass: "facet-grid-3",
      items: cards,
    }),
    renderLineageDrawer(disc.meta, "curve-bending-series")
  );
}

export const curveBendingDashboard = {
  id: "curve-bending",
  label: "Curve-Bending",
  description: "Real-world discovery, security, mathematical, algorithmic, and forecast-error time-series.",
  defaultTab: "overview",
  tabs: [
    { id: "overview", label: "Overview", kind: "facet", render: renderOverviewTab },
    { id: "cyber", label: "Cyber", kind: "facet", render: renderCyberTab },
    { id: "math-problems", label: "Math Problems", kind: "facet", render: renderMathProblemsTab },
    { id: "math-bounds", label: "Math Bounds", kind: "facet", render: renderMathBoundsTab },
    { id: "optimization", label: "Optimization", kind: "facet", render: renderOptimizationTab },
    { id: "forecast-error", aliases: ["forecasts"], label: "Forecast Error", kind: "facet", render: renderForecastErrorTab },
    { id: "other", label: "Other", kind: "facet", render: renderOtherTab },
  ],
};
