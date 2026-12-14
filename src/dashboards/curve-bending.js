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
} from "../components.js";
import { getMeta, loadCsv } from "../data.js";
import { navigate, replaceParams } from "../router.js";
import { SERIES_COLORS, getLabColor, getPlotTheme, normalizeLab, parseQuarterToDate, plotStyle } from "../theme.js";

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
      year: Number(r.year_dec),
      value: Number(r.value),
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

let cachedFb = null;
async function loadForecastBench() {
  if (cachedFb) return cachedFb;
  const [meta, rows] = await Promise.all([
    getMeta("forecastbench-error"),
    loadCsv("forecastbench-error", "data.csv", (r) => ({
      board: r.board,
      rank: r.rank ? Number(r.rank) : null,
      org: normalizeLab(r.org),
      rawOrg: r.org,
      model: r.model,
      date: r.date ? new Date(r.date + "T00:00:00Z") : null,
      dateStr: r.date,
      is_human: r.is_human === "true",
      overall: Number(r.overall_acc),
      overall_lo: r.overall_lo ? Number(r.overall_lo) : NaN,
      overall_hi: r.overall_hi ? Number(r.overall_hi) : NaN,
      dataset: r.dataset_acc ? Number(r.dataset_acc) : NaN,
      market: r.market_acc ? Number(r.market_acc) : NaN,
      brier: r.brier_overall ? Number(r.brier_overall) : NaN,
      brier_dataset: r.brier_dataset ? Number(r.brier_dataset) : NaN,
      brier_market: r.brier_market ? Number(r.brier_market) : NaN,
      n: r.n_questions ? Number(r.n_questions) : null,
    })),
  ]);
  cachedFb = { meta, rows };
  return cachedFb;
}

let cachedTaoBounds = null;
async function loadTaoBoundsBundle() {
  if (cachedTaoBounds) return cachedTaoBounds;
  const [meta, seriesRows, boundRows] = await Promise.all([
    getMeta("math-bounds-tao"),
    loadCsv("math-bounds-tao", "series_meta.csv", (r) => ({
      constant_id: r.constant_id,
      title: r.title,
      subtitle: r.subtitle,
      side: r.side,
      better: r.better,
      n_verified: Number(r.n_verified),
      n_starred: Number(r.n_starred),
      first_year: Number(r.first_year),
      latest_verified_year: Number(r.latest_verified_year),
      latest_verified_value: Number(r.latest_verified_value),
      latest_all_year: Number(r.latest_all_year),
      latest_all_value: Number(r.latest_all_value),
      tao_url: r.tao_url,
    })),
    loadCsv("math-bounds-tao", "bounds.csv", (r) => ({
      constant_id: r.constant_id,
      year: Number(r.year),
      value: Number(r.value),
      is_starred: r.is_starred === "true",
      reference: r.reference || "",
    })),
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

function renderInclusionBox({ criteria, links = [] }) {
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
  return el(
    "div",
    { class: "cb-inclusion-box" },
    el("div", {}, el("strong", {}, "Inclusion criteria: "), criteria),
    links.length
      ? el("div", { class: "cb-inclusion-links" }, el("strong", {}, "External analyses:"), ...linkNodes)
      : null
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
const CUT_YEAR_2026 = 2026;
const COLOR_2026 = SERIES_COLORS.ai; // #dc2626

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
 * Shared 2026-onwards background highlight band + dashed boundary rule for
 * both compact facet cards and full zoomed Curve-Bending plots.
 */
function build2026Marks(points, isDate) {
  if (!points.length) return [];
  const cut = isDate ? CUT_DATE_2026.getTime() : CUT_YEAR_2026;
  const xs = points.map((p) => (isDate ? p.x.getTime() : p.x));
  const minX = Math.min(...xs);
  const maxX = Math.max(...xs);
  if (maxX < cut) return [];
  const xStart = minX >= cut ? (isDate ? new Date(minX) : minX) : isDate ? CUT_DATE_2026 : CUT_YEAR_2026;
  const xEnd = isDate ? new Date(maxX) : maxX;
  const marks = [];
  if (maxX > (isDate ? xStart.getTime() : xStart)) {
    marks.push(
      Plot.rectX([{ x1: xStart, x2: xEnd }], {
        x1: "x1",
        x2: "x2",
        fill: COLOR_2026,
        fillOpacity: 0.085,
      })
    );
  }
  if (minX < cut) {
    marks.push(
      Plot.ruleX([isDate ? CUT_DATE_2026 : CUT_YEAR_2026], {
        stroke: COLOR_2026,
        strokeOpacity: 0.45,
        strokeDasharray: "3,3",
        strokeWidth: 1.1,
      })
    );
  }
  return marks;
}

/**
 * Exact unified small-multiple visual used across every Curve-Bending overview
 * card (and discovery facet cards): clean line + dots (no area fill), pre-2026
 * blue, 2026-onwards shaded band + crimson highlight.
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
  if (frac < 0.01) return String(yr);
  const mo = Math.min(12, Math.max(1, Math.round(frac * 12) + 1));
  return `${yr}-${String(mo).padStart(2, "0")}`;
}

function renderUnifiedFacetPlot({
  width,
  points,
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
  if (!isDate && points.length) {
    const xs = points.map((p) => p.x).filter(Number.isFinite);
    if (xs.length && Math.max(...xs) - Math.min(...xs) < 2) {
      useDate = true;
      normPts = points.map((p) => ({ ...p, x: yearDecToDate(p.x) }));
    }
  }
  const { sorted, pre, post, preLine, postLine } = splitSeriesAt2026(normPts, useDate, curveType);
  const bg2026 = build2026Marks(sorted, useDate);
  const showPreDots = sorted.length <= 45 && pre.length > 0;
  const showPostDots = post.length > 0 && post.length <= 30;
  const lastPostDot = post.length > 30 ? [post[post.length - 1]] : [];

  const yCfg = {
    type: yType,
    reverse: yReverse,
    label: null,
    ticks: 4,
    tickFormat: yTickFormat,
    grid: true,
  };
  if (yDomain) yCfg.domain = yDomain;

  const isPostPt = (d) => (useDate ? d.x >= CUT_DATE_2026 : d.x >= CUT_YEAR_2026);
  const defaultTip = (d) => {
    const xLabel = useDate && d.x instanceof Date ? d.x.toISOString().slice(0, 10) : fmtYearDecLabel(d.x);
    return `Date: ${xLabel}\nValue: ${yTickFormat ? yTickFormat(d.y) : fmtCompactVal(d.y)}`;
  };

  return Plot.plot({
    width,
    height: 155,
    marginLeft: 44,
    marginRight: 10,
    marginTop: 10,
    marginBottom: 26,
    style: plotStyle(true),
    x: useDate
      ? { type: "utc", label: null, ticks: 4 }
      : { label: null, tickFormat: (d) => String(Math.round(d)), ticks: 4 },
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
      showPreDots
        ? Plot.dot(pre, { x: "x", y: "y", fill: SERIES_COLORS.primary, r: 2.1 })
        : null,
      showPostDots
        ? Plot.dot(post, { x: "x", y: "y", fill: COLOR_2026, r: 2.6 })
        : null,
      lastPostDot.length
        ? Plot.dot(lastPostDot, { x: "x", y: "y", fill: COLOR_2026, r: 2.8 })
        : null,
      sorted.length
        ? Plot.dot(
            sorted,
            Plot.pointerX({
              x: "x",
              y: "y",
              r: 4.3,
              fill: theme.panel,
              stroke: (d) => (isPostPt(d) ? COLOR_2026 : SERIES_COLORS.primary),
              strokeWidth: 1.8,
            })
          )
        : null,
      sorted.length
        ? Plot.tip(
            sorted,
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
  const primary = pts.filter((p) => p.subseries === primarySub);
  const last = primary[primary.length - 1];
  const curveType = smeta.kind === "staircase" ? "step-after" : "linear";
  const cardTitle = opts.title || smeta.title;
  return renderFacetCard({
    title: cardTitle,
    subtitle: opts.subtitle || smeta.subtitle || `${smeta.source_label}`,
    badge: last ? `${fmtCompactVal(last.value)}${isDown ? " (↓=↑)" : ""}` : "live",
    badgeTone: "live",
    footerLeft: isDown ? "inverted ↑ (better)" : "monotonic ↑",
    footerRight: "Zoom →",
    onClick: () => navigate("curve-bending", tabId, { series: smeta.slug }),
    renderPlot: (width) =>
      renderUnifiedFacetPlot({
        width,
        points: primary.map((p) => ({
          x: p.year,
          y: p.value,
          tip: `${cardTitle}\nDate: ${fmtYearDecLabel(p.year)}\n${smeta.ylabel || "Value"}: ${fmtCompactVal(p.value)}${smeta.source_label ? `\nSource: ${smeta.source_label}` : ""}`,
        })),
        isDate: false,
        curveType,
        yReverse: isDown,
      }),
  });
}

function renderDiscoverySeriesZoom(container, smeta, pts, tabId, tabLabel, bundleMeta) {
  const isDown = smeta.better === "down";
  let invertDown = isDown;
  let useLog = false;
  let redraw = () => {};
  const canLog = pts.every((p) => p.value > 0);
  const subs = Array.from(new Set(pts.map((p) => p.subseries)));
  const curveType = smeta.kind === "staircase" ? "step-after" : "linear";

  const controls = [];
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

  const zoom = renderZoomFrame({
    title: smeta.title,
    subtitle: `${smeta.subtitle || ""}${smeta.source_label ? ` Source: ${smeta.source_label}.` : ""}`,
    datasetId: "curve-bending-series",
    primaryFile: "points.csv",
    meta: bundleMeta,
    controls,
    backAction: { label: tabLabel, onClick: () => navigate("curve-bending", tabId) },
    footnote: smeta.source_url ? `Upstream: ${smeta.source_url}` : "",
    renderPlot: (width) => {
      const bg2026 = build2026Marks(pts.map((p) => ({ x: p.year, y: p.value })), false);
      return Plot.plot({
        width,
        height: 410,
        marginLeft: 64,
        marginRight: 24,
        marginTop: 18,
        marginBottom: 40,
        style: plotStyle(),
        x: { label: "Year", labelAnchor: "center", tickFormat: (d) => String(Math.round(d)), grid: true },
        y: {
          type: useLog ? "log" : "linear",
          reverse: invertDown,
          tickFormat: fmtCompactVal,
          label: `${smeta.ylabel || smeta.title}${invertDown ? " (inverted: up = better)" : ""}`,
          labelAnchor: "center",
          grid: true,
        },
        marks: [
          ...bg2026,
          ...subs.map((sub, i) =>
            Plot.line(
              pts.filter((p) => p.subseries === sub),
              {
                x: "year",
                y: "value",
                stroke: i === 0 ? SERIES_COLORS.primary : SERIES_COLORS.secondary,
                strokeWidth: 2.2,
                curve: curveType,
              }
            )
          ),
          Plot.dot(pts, {
            x: "year",
            y: "value",
            fill: (d) => (d.year >= 2026 ? COLOR_2026 : d.subseries === subs[0] ? SERIES_COLORS.primary : SERIES_COLORS.secondary),
            r: pts.length <= 60 ? 3.8 : 2.3,
            tip: true,
            title: (d) => `${smeta.title}${subs.length > 1 ? ` (${d.subseries})` : ""}\nYear: ${d.year.toFixed(2)}\nValue: ${fmtCompactVal(d.value)}`,
          }),
        ],
      });
    },
  });
  redraw = zoom.redraw;
  container.appendChild(zoom.element);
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

function buildTaoLadder(rows, better, includeStarred) {
  const filt = rows.filter((r) => includeStarred || !r.is_starred);
  const byYr = new Map();
  for (const r of filt) {
    const prev = byYr.get(r.year);
    if (!prev || (better === "down" ? r.value < prev.value : r.value > prev.value)) {
      byYr.set(r.year, r);
    }
  }
  const out = [];
  let best = better === "down" ? Infinity : -Infinity;
  for (const yr of Array.from(byYr.keys()).sort((a, b) => a - b)) {
    const r = byYr.get(yr);
    if (better === "down" ? r.value < best : r.value > best) {
      best = r.value;
      out.push(r);
    }
  }
  return out;
}

function makeTaoBoundCard(cmeta, allRows, includeStarred = false) {
  const isDown = cmeta.better === "down";
  const ladder = buildTaoLadder(allRows, cmeta.better, includeStarred);
  const last = ladder[ladder.length - 1];
  const hasStarLatest = includeStarred && last && last.is_starred;
  return renderFacetCard({
    title: cmeta.title,
    subtitle: cmeta.subtitle,
    badge: last ? `${fmtCompactVal(last.value)}${hasStarLatest ? "*" : ""}${isDown ? " (↓=↑)" : ""}` : "live",
    badgeTone: "live",
    footerLeft: `C_${cmeta.constant_id} · ${ladder.length} records · ${cmeta.first_year}–${last ? last.year : cmeta.latest_verified_year}`,
    footerRight: "Zoom →",
    onClick: () =>
      navigate("curve-bending", "math-bounds", {
        constant: cmeta.constant_id,
        ...(includeStarred ? { starred: "1" } : {}),
      }),
    renderPlot: (width) =>
      renderUnifiedFacetPlot({
        width,
        points: ladder.map((r) => ({
          x: r.year,
          y: r.value,
          tip: `${cmeta.title} (C_${cmeta.constant_id})\nYear: ${r.year}\nBound: ${r.value}${r.is_starred ? "*" : ""}\nRef: ${r.reference || "—"}`,
        })),
        isDate: false,
        curveType: "step-after",
        yReverse: isDown,
      }),
  });
}

function renderTaoBoundZoom(container, cmeta, allRows, taoMeta, params) {
  const isDown = cmeta.better === "down";
  let invertDown = isDown;
  let includeStarred = params.starred === "1";
  let redraw = () => {};

  const sync = () => {
    replaceParams({
      constant: cmeta.constant_id,
      starred: includeStarred ? "1" : "",
    });
    redraw();
  };

  const controls = [];
  if (isDown) {
    controls.push(
      checkboxControl("Orient tighter bound upward (invert Y)", invertDown, (c) => {
        invertDown = c;
        redraw();
      })
    );
  }
  if (cmeta.n_starred > 0) {
    controls.push(
      checkboxControl(`Include minimal-verification (*) bounds (${cmeta.n_starred})`, includeStarred, (c) => {
        includeStarred = c;
        sync();
      })
    );
  }

  const zoom = renderZoomFrame({
    title: `${cmeta.title} (C_${cmeta.constant_id})`,
    subtitle: `${cmeta.subtitle}. Verified standing-record ladder from teorth/optimizationproblems (${cmeta.first_year}–${cmeta.latest_verified_year}); minimal-verification (*) claims excluded by default.`,
    datasetId: "math-bounds-tao",
    primaryFile: "bounds.csv",
    meta: taoMeta,
    controls,
    backAction: { label: "Math Bounds", onClick: () => navigate("curve-bending", "math-bounds", includeStarred ? { starred: "1" } : {}) },
    footnote: `Source page: ${cmeta.tao_url}`,
    renderPlot: (width) => {
      const theme = getPlotTheme();
      const ladder = buildTaoLadder(allRows, cmeta.better, includeStarred);
      const verifiedPts = ladder.filter((r) => !r.is_starred);
      const starredPts = ladder.filter((r) => r.is_starred);
      const bg2026 = build2026Marks(ladder.map((r) => ({ x: r.year, y: r.value })), false);

      return Plot.plot({
        width,
        height: 410,
        marginLeft: 66,
        marginRight: 24,
        marginTop: 18,
        marginBottom: 40,
        style: plotStyle(),
        x: { label: "Year", labelAnchor: "center", tickFormat: (d) => String(Math.round(d)), grid: true },
        y: {
          reverse: invertDown,
          tickFormat: fmtCompactVal,
          label: `${cmeta.title} (${cmeta.side} bound${invertDown ? ", inverted: up = tighter" : ""})`,
          labelAnchor: "center",
          grid: true,
        },
        marks: [
          ...bg2026,
          Plot.line(verifiedPts, {
            x: "year",
            y: "value",
            stroke: SERIES_COLORS.primary,
            strokeWidth: 2.2,
            curve: "step-after",
          }),
          includeStarred && starredPts.length && ladder.length > 1
            ? Plot.line(ladder, {
                x: "year",
                y: "value",
                stroke: SERIES_COLORS.aiAssisted,
                strokeDasharray: "4,3",
                strokeWidth: 1.8,
                curve: "step-after",
              })
            : null,
          Plot.dot(verifiedPts, {
            x: "year",
            y: "value",
            fill: (d) => (d.year >= 2026 ? COLOR_2026 : SERIES_COLORS.primary),
            stroke: theme.panel,
            strokeWidth: 1,
            r: 4.2,
            tip: true,
            title: (d) =>
              `${cmeta.title} (C_${cmeta.constant_id})\nYear: ${d.year}\nBound: ${d.value}\nRef: ${d.reference || "—"}`,
          }),
          includeStarred && starredPts.length
            ? Plot.dot(starredPts, {
                x: "year",
                y: "value",
                symbol: "diamond",
                fill: theme.panel,
                stroke: SERIES_COLORS.aiAssisted,
                strokeWidth: 2,
                r: 5,
                tip: true,
                title: (d) =>
                  `${cmeta.title} (C_${cmeta.constant_id}) — minimal verification (*)\nYear: ${d.year}\nBound: ${d.value}*\nRef: ${d.reference || "—"}`,
              })
            : null,
        ].filter(Boolean),
      });
    },
  });

  redraw = zoom.redraw;
  container.appendChild(zoom.element);
}

function makeCurlFacetCard(curlCum) {
  const curlRecent = curlCum.filter((d) => d.date.getUTCFullYear() >= 2014);
  const latestCurl = curlCum[curlCum.length - 1];
  return renderFacetCard({
    title: "curl vulnerabilities (cumulative)",
    subtitle: "Cumulative disclosed curl advisories since 2014",
    badge: `${latestCurl.cum_total} total`,
    badgeTone: "live",
    footerLeft: "cyber-curl · 2026-10",
    footerRight: "Zoom →",
    onClick: () => navigate("curve-bending", "cyber", { series: "curl" }),
    renderPlot: (width) =>
      renderUnifiedFacetPlot({
        width,
        points: curlRecent.map((d) => ({
          x: d.date,
          y: d.cum_total,
          tip: `curl advisories (${d.quarter})\nCumulative: ${d.cum_total} (+${d.total} in qtr · AI: ${d.ai})`,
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
    footerLeft: `+${latestErdos.fixed_newly_solved} since Aug 2025`,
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
    footerLeft: "math-erdos · 2026-12",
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
    footerLeft: "algorithms-nanogpt · 2026-12",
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

function makeForecastBenchFacetCard(fb, splitKey, title, subtitle) {
  const fbDated = fb.rows
    .filter((r) => r.board === "baseline" && r.date && Number.isFinite(r.overall))
    .sort((a, b) => a.date - b.date);
  const fbSuper = fb.rows.find((r) => r.board === "baseline" && r.model.toLowerCase().includes("superforecaster"));
  const fbTop = fb.rows.filter((r) => r.board === "tournament" && !r.is_human)[0];
  const valid = fbDated.filter((r) => Number.isFinite(r[splitKey]));
  const fr = computeMonotonicFrontier(valid, splitKey);
  const frExt = [...fr];
  if (frExt.length && valid.length && valid[valid.length - 1].date > frExt[frExt.length - 1].date) {
    const lastFr = frExt[frExt.length - 1];
    frExt.push({
      ...lastFr,
      date: valid[valid.length - 1].date,
      dateStr: valid[valid.length - 1].dateStr,
      isCarried: true,
    });
  }
  const superVal = fbSuper && Number.isFinite(fbSuper[splitKey]) ? fbSuper[splitKey] : null;
  const topVal = fbTop && Number.isFinite(fbTop[splitKey]) ? fbTop[splitKey] : fr[fr.length - 1]?.[splitKey];
  return renderFacetCard({
    title,
    subtitle: `${subtitle}${superVal ? ` · dashed = Super (${superVal.toFixed(1)}%)` : ""}`,
    badge: Number.isFinite(topVal) ? `AI ${topVal.toFixed(1)}%` : "live",
    badgeTone: "live",
    footerLeft: "forecastbench-error",
    footerRight: "Zoom →",
    onClick: () => navigate("curve-bending", "forecasts", { split: splitKey }),
    renderPlot: (width) =>
      renderUnifiedFacetPlot({
        width,
        points: frExt.map((d) => ({
          x: d.date,
          y: d[splitKey],
          tip: `${d.model} (${d.rawOrg || d.org})\nDate: ${d.dateStr}${d.isCarried ? " (standing frontier)" : ""}\n${title.replace("ForecastBench: ", "")}: ${d[splitKey].toFixed(1)}%${Number.isFinite(d.brier) ? ` · Brier ${d.brier.toFixed(3)}` : ""}`,
        })),
        isDate: true,
        curveType: "step-after",
        yDomain: [42, 74],
        yTickFormat: (v) => `${Math.round(v)}%`,
        refLine: superVal,
      }),
  });
}

async function renderOverviewTab(container) {
  const [erdosRows, nanoRaw, disc, fb, tao] = await Promise.all([
    loadCsv("math-erdos", "data.csv", parseErdosRow),
    loadCsv("algorithms-nanogpt", "data.csv", parseNanogptRow),
    loadDiscoveryBundle(),
    loadForecastBench(),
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
    return cm && rows.length ? makeTaoBoundCard(cm, rows, false) : null;
  };

  container.appendChild(
    renderInclusionBox({
      criteria:
        "Requires pre-AI baseline / pre-trend data so any inflection can be judged against the historical trajectory (excluding AI-era-only series such as FrontierMath Open Problems). Shows 3 prominent series per domain prioritizing general-purpose ledgers, cardinal performance metrics (speedups, mathematical bounds, accuracy), or closures from a fixed problem set rather than raw paper or step counts; excludes arXiv volume.",
      links: [
        { label: "ai-discovery-data", url: "https://tecunningham.github.io/ai-discovery-data/" },
        { label: "Tao Optimization Constants", url: "https://teorth.github.io/optimizationproblems/" },
        { label: "Erdős Problems", url: "https://www.erdosproblems.com/" },
        { label: "ForecastBench", url: "https://www.forecastbench.org/" },
      ],
    })
  );

  // Compact top legend strip
  container.appendChild(
    el(
      "div",
      { class: "cb-overview-bar" },
      el("span", { class: "cb-key" }, el("span", { class: "cb-line", style: { background: SERIES_COLORS.primary } }), "Pre-2026"),
      el("span", { class: "cb-key" }, el("span", { class: "cb-band" }), el("span", { class: "cb-line", style: { background: COLOR_2026 } }), "2026 onwards (highlighted)"),
      el("span", {}, "All curves oriented monotonically ↑ (higher = more progress / tighter bound) · hover points for details · click any card to zoom")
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

  // 2. MATH PROBLEMS (3 cards with pre-trend — fixed N=992 Erdős cohort + Smale's 1998 problem list)
  const mathProblemCards = [
    makeErdosSolvedCard(erdosRows),
    makeErdosLeanCard(erdosRows),
    discCard("math-problems", "math-smale", {
      title: "Smale's problems (1998 list)",
      subtitle: "Unresolved out of 19 problems (1998–2026, inverted ↑)",
    }),
  ].filter(Boolean);

  // 3. MATH BOUNDS (3 prominent cardinal bounds from teorth/optimizationproblems — no step counts)
  const mathBoundCards = [taoCard("15a"), taoCard("8a"), taoCard("4a")].filter(Boolean);

  // 4. OPTIMIZATION (3 cards)
  const optimizationCards = [
    makeNanogptFacetCard(nanoAccepted),
    discCard("optimization", "algorithms-enwik9", {
      title: "Hutter Prize enwik9 compression",
      subtitle: "Standing compressed size record in MB (inverted ↑)",
    }),
    discCard("optimization", "algorithms-stockfish", {
      title: "Stockfish dev builds (Elo gain)",
      subtitle: "Measured strength gain over baseline engine",
    }),
  ].filter(Boolean);

  // 5. FORECASTS (3 cards from ForecastBench: Overall, Market, Dataset)
  const hasFb = fb.rows.some((r) => r.board === "baseline" && r.date && Number.isFinite(r.overall));
  const forecastCards = hasFb
    ? [
        makeForecastBenchFacetCard(fb, "overall", "ForecastBench: Overall accuracy", "Frontier baseline LLMs"),
        makeForecastBenchFacetCard(fb, "market", "ForecastBench: Market questions", "Live prediction-market questions"),
        makeForecastBenchFacetCard(fb, "dataset", "ForecastBench: Dataset questions", "FRED, ACLED & statistical series"),
      ]
    : [];

  container.append(
    renderDomainSection("Cyber", "cyber", cyberCards),
    renderDomainSection("Math Problems", "math-problems", mathProblemCards),
    renderDomainSection("Math Bounds", "math-bounds", mathBoundCards),
    renderDomainSection("Optimization", "optimization", optimizationCards),
    ...(forecastCards.length ? [renderDomainSection("Forecasts", "forecasts", forecastCards)] : [])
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
        criteria:
          "Public vulnerability disclosure ledgers with multi-year pre-AI baselines, prioritizing general-purpose catalogues (NVD, CISA KEV, OSS-Fuzz) alongside major software targets (Microsoft, Firefox, OpenSSL, curl). Caveat: advisory counts can reflect submission/triage volume as well as capability.",
        links: [
          { label: "NIST NVD", url: "https://nvd.nist.gov/" },
          { label: "CISA KEV Catalogue", url: "https://www.cisa.gov/known-exploited-vulnerabilities-catalog" },
          { label: "Google Project Zero", url: "https://googleprojectzero.blogspot.com/" },
          { label: "UK AISI Cyber Evals", url: "https://www.aisi.gov.uk/" },
          { label: "curl Security & AI Reports", url: "https://daniel.haxx.se/blog/" },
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
            x: { type: "utc", label: "Quarter", labelAnchor: "center" },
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
          x: { type: "utc", label: "Quarter", labelAnchor: "center" },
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
          x: { type: "utc", label: "Quarter", labelAnchor: "center" },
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
        x: { type: "utc", label: "Quarter", labelAnchor: "center" },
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
        criteria:
          "Closures and formalizations from fixed, pre-specified open-problem lists with pre-AI / pre-trend baseline data (fixed N=992 Aug-2025 Erdős cohort; Smale, Hilbert, Millennium & Landau lists). AI-era-only lists without a pre-trend baseline (such as FrontierMath Open Problems, launched Mar 2026) fail the curve-bending criterion and are excluded from Overview.",
        links: [
          { label: "erdosproblems.com", url: "https://www.erdosproblems.com/" },
          { label: "teorth/erdosproblems", url: "https://github.com/teorth/erdosproblems" },
          { label: "Epoch FrontierMath Open", url: "https://epoch.ai/frontiermath/open-problems" },
          { label: "Terence Tao's Blog", url: "https://terrytao.wordpress.com/" },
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
        x: { type: "utc", label: "Snapshot date", labelAnchor: "center" },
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
    starred: params.starred === "1",
  };

  container.appendChild(
    renderInclusionBox({
      criteria:
        "Cardinal standing-record scalar bounds from teorth/optimizationproblems with multi-decade pre-AI history, ≥ 4 verified (unstarred) dated improvements, and active recent progress (one primary tightening bound per constant). Excludes raw counts of record steps, RH-conditional results, and minimal-verification (*) claims by default.",
      links: [
        { label: "teorth/optimizationproblems", url: "https://teorth.github.io/optimizationproblems/" },
        { label: "Tao Announcement Post", url: "https://terrytao.wordpress.com/2026/01/22/a-crowdsourced-repository-for-optimization-constants/" },
        { label: "DeepMind AlphaEvolve Problems", url: "https://github.com/google-deepmind/alphaevolve_repository_of_problems" },
        { label: "ExpDB (Tao & Trudgian)", url: "https://teorth.github.io/expdb/" },
      ],
    })
  );

  const n2026Verified = tao.seriesRows.filter((m) => m.latest_verified_year >= 2026).length;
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
      starred: state.starred ? "1" : "",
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
          { value: "2026", label: `2026 updates (${n2026Verified} verified)` },
        ],
        state.filter,
        (v) => {
          state.filter = v;
          sync();
        }
      ),
      checkboxControl("Include minimal-verification (*) bounds", state.starred, (v) => {
        state.starred = v;
        sync();
      })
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
        criteria:
          "Cardinal performance records with human / pre-AI baseline history on fixed computational benchmarks (training speedup, compressed bytes, Elo strength, MILP runtime/solutions) rather than commit or submission volume.",
        links: [
          { label: "modded-nanogpt Speedrun", url: "https://github.com/KellerJordan/modded-nanogpt" },
          { label: "Hutter Prize (enwik9)", url: "http://prize.hutter1.net/" },
          { label: "Stockfish Regression Tests", url: "https://tests.stockfishchess.org/" },
          { label: "MIPLIB 2017", url: "https://miplib.zib.de/" },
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
        x: { type: "utc", label: "Record date", labelAnchor: "center" },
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
          Plot.line(frontier, {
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
                fill: (d) => agentColor(d.agent),
                stroke: theme.bg,
                strokeWidth: 0.8,
                r: 3.2,
                fillOpacity: 0.45,
                tip: true,
                title: (d) =>
                  `Record #${d.record || "PR"} (${d.kind})\nDate: ${d.dateStr}\nSpeedup: ${d.speedup.toFixed(2)}× (${d.minutes} min)\nAttribution: ${d.agent}${d.ai_system ? ` (${d.ai_system})` : ""}${d.note ? `\nNote: ${d.note}` : ""}`,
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

async function renderForecastsTab(container, params) {
  const fb = await loadForecastBench();
  const { meta, rows } = fb;
  const isZoomed = Boolean(params && (params.split || params.metric || params.zoom));

  if (!isZoomed) {
    container.appendChild(
      renderInclusionBox({
        criteria:
          "Out-of-sample, proper-scoring forecasting benchmarks (difficulty-adjusted accuracy and Brier score) evaluating dated LLMs against human superforecaster and public medians on live market and dataset questions.",
        links: [
          { label: "ForecastBench (FRI)", url: "https://www.forecastbench.org/" },
          { label: "Metaculus AI Benchmarking", url: "https://www.metaculus.com/aib/" },
          { label: "Panelbeater Econ Forecasts", hash: "#econ-forecasts/timeline" },
        ],
      })
    );

    const cards = [
      makeForecastBenchFacetCard(fb, "overall", "ForecastBench: Overall accuracy", "Frontier baseline LLMs"),
      makeForecastBenchFacetCard(fb, "market", "ForecastBench: Market questions", "Live prediction-market questions"),
      makeForecastBenchFacetCard(fb, "dataset", "ForecastBench: Dataset questions", "FRED, ACLED & statistical series"),
    ];

    container.append(
      renderFacetGroup({
        title: "ForecastBench accuracy frontiers",
        subtitle: "3 question splits · hover points for model & Brier details · click any panel to zoom & view leaderboard",
        action: el(
          "button",
          { type: "button", class: "cb-domain-link", onclick: () => navigate("econ-forecasts", "timeline") },
          "Open Econ Forecasts panel →"
        ),
        gridClass: "facet-grid-3",
        items: cards,
      }),
      renderLineageDrawer(meta, "forecastbench-error")
    );
    return;
  }

  const state = {
    metric: params.metric === "brier" ? "brier" : "acc",
    split: ["overall", "dataset", "market"].includes(params.split) ? params.split : "overall",
  };
  let redraw = () => {};

  const baselineDated = rows
    .filter((r) => r.board === "baseline" && r.date && Number.isFinite(r.overall))
    .sort((a, b) => a.date - b.date);
  const superBase = rows.find((r) => r.board === "baseline" && r.model.toLowerCase().includes("superforecaster"));
  const pubBase = rows.find((r) => r.board === "baseline" && r.model.toLowerCase().includes("public median"));
  const topTourney = rows.filter((r) => r.board === "tournament").slice(0, 15);
  const bestTourneyAi = topTourney.find((r) => !r.is_human);

  const getY = (r) => {
    if (state.metric === "brier") {
      return state.split === "dataset" ? r.brier_dataset : state.split === "market" ? r.brier_market : r.brier;
    }
    return state.split === "dataset" ? r.dataset : state.split === "market" ? r.market : r.overall;
  };

  const legend = el(
    "div",
    { class: "pers-legend" },
    ...["Anthropic", "OpenAI", "Google DeepMind", "DeepSeek", "Alibaba", "xAI"].map((lab) =>
      el("span", { class: "pers-legend-item" }, el("span", { class: "pers-swatch", style: { background: getLabColor(lab) } }), lab)
    ),
    el("span", { class: "pers-legend-item", style: { borderLeft: "1px solid var(--line)", paddingLeft: "12px" } }, "Red dashed = Superforecaster median · Grey dashed = Public median")
  );

  const zoom = renderZoomFrame({
    title: "ForecastBench: LLM Forecasting Accuracy & Brier Error vs Human Superforecasters",
    subtitle:
      "Difficulty-adjusted forecasting accuracy (higher = better) or Brier score (inverted so up = lower error) across 54 dated baseline LLMs over release date, anchored against ForecastBench's Public median, Superforecaster median, and top tournament AI ensembles. For economic growth forecasts, see the dedicated Econ Forecasts panel.",
    datasetId: "forecastbench-error",
    primaryFile: "data.csv",
    meta,
    legendNode: legend,
    backAction: { label: "Forecasts", onClick: () => navigate("curve-bending", "forecasts") },
    controls: [
      segmentedControl(
        "Metric",
        [
          { value: "acc", label: "Difficulty-adj. accuracy (↑)" },
          { value: "brier", label: "Brier score (inverted ↑)" },
        ],
        state.metric,
        (v) => {
          state.metric = v;
          replaceParams({ metric: v === "acc" ? "" : v, split: state.split });
          redraw();
        }
      ),
      segmentedControl(
        "Question set",
        [
          { value: "overall", label: "Overall" },
          { value: "dataset", label: "Dataset" },
          { value: "market", label: "Market" },
        ],
        state.split,
        (v) => {
          state.split = v;
          replaceParams({ metric: state.metric === "acc" ? "" : state.metric, split: v });
          redraw();
        }
      ),
      el(
        "button",
        { type: "button", class: "action-btn", onclick: () => navigate("econ-forecasts", "timeline") },
        "Open Econ Forecasts panel →"
      ),
    ],
    renderPlot: (width) => {
      const theme = getPlotTheme();
      const isBrier = state.metric === "brier";
      const pts = baselineDated.map((r) => ({ ...r, yVal: getY(r) })).filter((r) => Number.isFinite(r.yVal));
      const frontier = [];
      let best = isBrier ? Infinity : -Infinity;
      for (const p of pts) {
        if ((isBrier && p.yVal < best) || (!isBrier && p.yVal > best)) {
          best = p.yVal;
          frontier.push(p);
        }
      }
      const superY = superBase ? getY(superBase) : null;
      const pubY = pubBase ? getY(pubBase) : null;
      const tourneyY = bestTourneyAi ? getY(bestTourneyAi) : null;
      const maxDate = pts.length ? pts[pts.length - 1].date : new Date();
      const bg2026 = build2026Marks(pts.map((p) => ({ x: p.date, y: p.yVal })), true);

      const marks = [
        ...bg2026,
        Plot.gridY({ stroke: theme.grid, strokeOpacity: 0.7 }),
        Plot.gridX({ stroke: theme.grid, strokeOpacity: 0.45 }),
        pubY !== null ? Plot.ruleY([pubY], { stroke: theme.muted, strokeDasharray: "4,3", strokeWidth: 1.4 }) : null,
        superY !== null ? Plot.ruleY([superY], { stroke: SERIES_COLORS.ai, strokeDasharray: "5,3", strokeWidth: 1.8 }) : null,
        tourneyY !== null ? Plot.ruleY([tourneyY], { stroke: "#0f766e", strokeDasharray: "2,3", strokeWidth: 1.5 }) : null,
        superY !== null
          ? Plot.text([{ date: maxDate, y: superY }], {
              x: "date",
              y: "y",
              text: () => `Superforecaster median (${superY.toFixed(isBrier ? 3 : 1)})`,
              dx: -4,
              dy: -8,
              textAnchor: "end",
              fontSize: 10.5,
              fontWeight: 600,
              fill: SERIES_COLORS.ai,
              stroke: theme.panel,
              strokeWidth: 3,
              paintOrder: "stroke",
            })
          : null,
        pubY !== null
          ? Plot.text([{ date: maxDate, y: pubY }], {
              x: "date",
              y: "y",
              text: () => `Public median (${pubY.toFixed(isBrier ? 3 : 1)})`,
              dx: -4,
              dy: 11,
              textAnchor: "end",
              fontSize: 10,
              fill: theme.muted,
              stroke: theme.panel,
              strokeWidth: 3,
              paintOrder: "stroke",
            })
          : null,
        Plot.line(frontier, { x: "date", y: "yVal", stroke: theme.ink, strokeWidth: 1.9, curve: "step-after" }),
        Plot.dot(pts, {
          x: "date",
          y: "yVal",
          r: 4.4,
          fill: (d) => getLabColor(d.org),
          stroke: theme.panel,
          strokeWidth: 1,
          tip: true,
          title: (d) =>
            `${d.model} (${d.rawOrg})\nDate: ${d.dateStr}\nOverall acc: ${d.overall.toFixed(1)} | Brier: ${d.brier.toFixed(3)} (N=${d.n})`,
        }),
      ].filter(Boolean);

      return Plot.plot({
        width,
        height: 410,
        marginLeft: 62,
        marginRight: 24,
        marginTop: 18,
        marginBottom: 52,
        style: plotStyle(),
        x: { type: "utc", label: "Model release date", labelAnchor: "center" },
        y: {
          reverse: isBrier,
          label: isBrier
            ? `Brier score — ${state.split} (inverted: up = lower error)`
            : `Difficulty-adjusted accuracy — ${state.split} (higher = better)`,
          labelAnchor: "center",
        },
        marks,
      });
    },
  });

  redraw = zoom.redraw;

  const tourneyTable = el(
    "div",
    { style: { marginTop: "14px" } },
    el("div", { class: "pers-subhead" }, "ForecastBench Tournament Leaderboard — Top 15 (AI Systems vs Superforecaster Median)"),
    el(
      "div",
      { class: "pers-table-wrap" },
      el(
        "table",
        { class: "pers-table" },
        el(
          "thead",
          {},
          el(
            "tr",
            {},
            el("th", { class: "num" }, "Rank"),
            el("th", {}, "Organization"),
            el("th", {}, "System / Forecaster"),
            el("th", { class: "num" }, "Overall Acc"),
            el("th", { class: "num" }, "Dataset"),
            el("th", { class: "num" }, "Market"),
            el("th", { class: "num" }, "Brier Overall"),
            el("th", { class: "num" }, "N")
          )
        ),
        el(
          "tbody",
          {},
          topTourney.map((r) =>
            el(
              "tr",
              { class: r.is_human ? "pool-row" : "" },
              el("td", { class: "num" }, r.rank ? String(r.rank) : "—"),
              el("td", {}, r.rawOrg),
              el("td", {}, el("strong", {}, r.model), r.is_human ? el("span", { class: "pers-tag verified", style: { marginLeft: "6px" } }, "human") : null),
              el("td", { class: "num" }, r.overall.toFixed(1)),
              el("td", { class: "num" }, Number.isFinite(r.dataset) ? r.dataset.toFixed(1) : "—"),
              el("td", { class: "num" }, Number.isFinite(r.market) ? r.market.toFixed(1) : "—"),
              el("td", { class: "num" }, Number.isFinite(r.brier) ? r.brier.toFixed(3) : "—"),
              el("td", { class: "num" }, r.n ? String(r.n) : "—")
            )
          )
        )
      )
    )
  );

  const lineage = zoom.element.querySelector(".lineage-drawer");
  if (lineage) zoom.element.insertBefore(tourneyTable, lineage);
  else zoom.element.appendChild(tourneyTable);

  container.appendChild(zoom.element);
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
      criteria:
        "Secondary reference series (including raw output volumes such as arXiv/Crossref/GitHub pushes and historical integer factorization) kept for completeness but excluded from the Overview in favor of cardinal value metrics.",
      links: [
        { label: "ai-discovery-data", url: "https://tecunningham.github.io/ai-discovery-data/" },
        { label: "Crossref Stats", url: "https://www.crossref.org/" },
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
  description: "Real-world discovery, security, mathematical, algorithmic, and forecasting time-series.",
  defaultTab: "overview",
  tabs: [
    { id: "overview", label: "Overview", kind: "facet", render: renderOverviewTab },
    { id: "cyber", label: "Cyber", kind: "facet", render: renderCyberTab },
    { id: "math-problems", label: "Math Problems", kind: "facet", render: renderMathProblemsTab },
    { id: "math-bounds", label: "Math Bounds", kind: "facet", render: renderMathBoundsTab },
    { id: "optimization", label: "Optimization", kind: "facet", render: renderOptimizationTab },
    { id: "forecasts", label: "Forecasts", kind: "facet", render: renderForecastsTab },
    { id: "other", label: "Other", kind: "facet", render: renderOtherTab },
  ],
};
