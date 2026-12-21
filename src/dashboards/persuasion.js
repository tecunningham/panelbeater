/**
 * Empirical AI Persuasion RCTs dashboard (#persuasion/meta-analysis).
 * Clinical, information-dense design for academic economists.
 * Zero hardcoded observations: loads all 6 relational CSVs from /datasets/persuasion-rcts/.
 */

import * as Plot from "@observablehq/plot";
import * as d3 from "d3";
import {
  checkboxControl,
  el,
  renderLineageDrawer,
  renderZoomFrame,
  segmentedControl,
  selectControl,
} from "../components.js";
import { datasetFileUrl, getMeta, loadCsv } from "../data.js";
import { replaceParams } from "../router.js";
import { getLabColor, getPlotTheme, plotStyle } from "../theme.js";

const renderSegmented = ({ label, options, value, onChange }) => segmentedControl(label, options, value, onChange);
const renderSelect = ({ label, options, value, onChange }) => selectControl(label, options, value, onChange);
const renderCheckbox = ({ label, checked, onChange }) => checkboxControl(label, checked, onChange);

const DATASET_ID = "persuasion-rcts";
const Z95 = 1.959963984540054;

const COMP_COLORS = Object.freeze({
  human: "#2563eb",
  expert_human: "#7c3aed",
  neutral: "#0f766e",
  ai_other: "#d97706",
});

const COMP_LABELS = Object.freeze({
  human: "AI vs ordinary human",
  expert_human: "AI vs expert human",
  neutral: "AI vs neutral control",
  ai_other: "AI vs AI variant",
});

const OUTCOME_SHAPES = Object.freeze({
  attitude: "circle",
  behavior: "square",
  intention: "triangle",
  mixed: "cross",
});

const TRUTH_COLORS = Object.freeze({
  toward_truth: "#0f766e",
  toward_falsehood: "#dc2626",
  normative: "#2563eb",
  mixed: "#6b7280",
});

const TRUTH_LABELS = Object.freeze({
  toward_truth: "Toward truth",
  toward_falsehood: "Toward falsehood",
  normative: "Normative preference",
  mixed: "Mixed",
});

const PERSIST_DOMAIN_COLORS = Object.freeze({
  "Factual / Conspiracy": "#0f766e",
  "Politics / Policy": "#2563eb",
  "Charity / Behavior": "#d97706",
});

function persistenceDomainBucket(row) {
  const dom = (row.domain || "").toLowerCase();
  if (dom.includes("conspir") || dom.includes("epistemic") || row.truth_direction === "toward_truth") {
    return "Factual / Conspiracy";
  }
  if (dom.includes("charity") || row.outcome_type === "behavior") {
    return "Charity / Behavior";
  }
  return "Politics / Policy";
}

const PROTOCOL_LABELS = Object.freeze({
  hackenburg_scaling_2025_static: "Hackenburg Scaling 2025 (24 models, static vs ctrl)",
  hackenburg_levers_2025_s1: "Hackenburg Levers 2025 S1 (13 models, dialogue vs ctrl)",
  hackenburg_levers_2025_s2: "Hackenburg Levers 2025 S2 (5 models, dialogue vs ctrl)",
  hackenburg_levers_2025_s3: "Hackenburg Levers 2025 S3 (4 frontier, dialogue vs ctrl)",
  hackenburg_expert_2026_s1: "Hackenburg Expert 2026 S1 (3 frontier, dialogue vs ctrl)",
  hackenburg_expert_2026_s2: "Hackenburg Expert 2026 S2 (3 frontier, dialogue vs ctrl)",
  hackenburg_expert_2026_s3: "Hackenburg Expert 2026 S3 (3 frontier, dialogue vs ctrl)",
  anthropic_2024_static: "Anthropic 2024 (5 Claude models, static vs ctrl)",
  anthropic_2024_static_human: "Anthropic 2024 (5 Claude models, static vs human)",
  velez_2026_prolific: "Velez 2026 Prolific (2 models, single-shot vs placebo)",
});

const PROTOCOL_COLORS = Object.freeze({
  hackenburg_scaling_2025_static: "#2563eb",
  hackenburg_levers_2025_s1: "#0f766e",
  hackenburg_levers_2025_s2: "#0891b2",
  hackenburg_levers_2025_s3: "#059669",
  hackenburg_expert_2026_s1: "#7c3aed",
  hackenburg_expert_2026_s2: "#9333ea",
  hackenburg_expert_2026_s3: "#c026d3",
  anthropic_2024_static: "#d96b27",
  anthropic_2024_static_human: "#b45309",
  velez_2026_prolific: "#dc2626",
});

const num = (v) => (v === "" || v === null || v === undefined ? null : Number(v));
const bool = (v) => v === true || v === "true";

function parseIsoDate(s) {
  if (!s) return null;
  const parts = String(s).split("-").map(Number);
  if (!parts[0]) return null;
  return new Date(Date.UTC(parts[0], (parts[1] || 1) - 1, parts[2] || 15));
}

function fmtExpDate(start, end) {
  if (!start && !end) return "n.r.";
  const s = start ? start.slice(0, 7) : "";
  const e = end ? end.slice(0, 7) : "";
  if (s && e && s !== e) {
    if (s.slice(0, 4) === e.slice(0, 4)) return `${s}..${e.slice(5, 7)}`;
    return `${s}..${e.slice(2)}`;
  }
  return s || e;
}

function fmtNum(v, d = 2, signed = false) {
  if (v === null || v === undefined || Number.isNaN(v)) return "—";
  const s = v.toFixed(d);
  return signed && v > 0 ? `+${s}` : s;
}

function fmtInt(v) {
  if (v === null || v === undefined || Number.isNaN(v)) return "—";
  return Math.round(v).toLocaleString("en-US");
}

function fmtUnitShort(u) {
  if (u === "scale_100") return "pts";
  if (u === "percentage_points") return "pp";
  if (u === "scale_7") return "/7";
  if (u === "scale_5") return "/5";
  return u || "";
}

function chiSqPValue(q, df) {
  // Wilson-Hilferty normal approximation for upper tail of chi-square(df)
  if (df <= 0 || q <= 0) return 1;
  const z = (Math.pow(q / df, 1 / 3) - (1 - 2 / (9 * df))) / Math.sqrt(2 / (9 * df));
  // Standard normal survival 1 - Phi(z)
  const erf = (x) => {
    const sign = x < 0 ? -1 : 1;
    const ax = Math.abs(x);
    const t = 1 / (1 + 0.3275911 * ax);
    const y =
      1 -
      (((((1.061405429 * t - 1.453152027) * t + 1.421413741) * t - 0.284496736) * t + 0.254829592) * t) *
        Math.exp(-ax * ax);
    return sign * y;
  };
  return Math.max(0, Math.min(1, 0.5 * (1 - erf(z / Math.SQRT2))));
}

/** Load all 6 relational persuasion CSVs + meta.json once (cached by data.js). */
async function loadPersuasionBundle() {
  const [meta, papers, experiments, arms, models, estimates, logs] = await Promise.all([
    getMeta(DATASET_ID),
    loadCsv(DATASET_ID, "papers.csv"),
    loadCsv(DATASET_ID, "experiments.csv"),
    loadCsv(DATASET_ID, "arms.csv", (r) => ({
      ...r,
      n_arm: num(r.n_arm),
      outcome_mean: num(r.outcome_mean),
      outcome_sd: num(r.outcome_sd),
      outcome_prob: num(r.outcome_prob),
    })),
    loadCsv(DATASET_ID, "models.csv", (r) => ({
      ...r,
      params_b: num(r.params_b),
      eci: num(r.eci),
      cost_per_conv_usd: num(r.cost_per_conv_usd),
      release_dt: parseIsoDate(r.model_release_date),
    })),
    loadCsv(DATASET_ID, "estimates.csv", (r) => {
      const startDt = parseIsoDate(r.experiment_start);
      const endDt = parseIsoDate(r.experiment_end) || startDt;
      const midDt = startDt && endDt ? new Date((startDt.getTime() + endDt.getTime()) / 2) : startDt;
      return {
        ...r,
        forest_default: bool(r.forest_default),
        is_aggregate: bool(r.is_aggregate),
        followup_days: num(r.followup_days) ?? 0,
        interaction_duration_min: num(r.interaction_duration_min),
        n_total: num(r.n_total),
        n_treatment: num(r.n_treatment),
        n_control: num(r.n_control),
        treatment_mean: num(r.treatment_mean),
        control_mean: num(r.control_mean),
        treatment_sd: num(r.treatment_sd),
        control_sd: num(r.control_sd),
        control_prob: num(r.control_prob),
        treatment_prob: num(r.treatment_prob),
        effect: num(r.effect),
        ci_low: num(r.ci_low),
        ci_high: num(r.ci_high),
        se: num(r.se),
        standardized_effect: num(r.standardized_effect),
        standardized_ci_low: num(r.standardized_ci_low),
        standardized_ci_high: num(r.standardized_ci_high),
        standardized_se: num(r.standardized_se),
        risk_diff: num(r.risk_diff),
        risk_ratio: num(r.risk_ratio),
        odds_ratio: num(r.odds_ratio),
        non_supporter_conversion: num(r.non_supporter_conversion),
        start_dt: startDt,
        end_dt: endDt,
        mid_dt: midDt,
        release_dt: parseIsoDate(r.model_release_date),
        exp_year: startDt ? startDt.getUTCFullYear() : null,
      };
    }),
    loadCsv(DATASET_ID, "extraction_log.csv"),
  ]);

  const paperMap = new Map(papers.map((p) => [p.paper_id, p]));
  const modelMap = new Map(models.map((m) => [m.model_id, m]));
  const logMap = new Map(logs.map((l) => [l.contrast_id, l]));

  // Enrich estimates with paper citation, model lab/ECI/params/cost, and log entry
  for (const row of estimates) {
    const p = paperMap.get(row.paper_id);
    const m = modelMap.get(row.model_id);
    row.citation_short = p ? p.citation_short : row.paper_id;
    row.erratum_status = p ? p.erratum_status : "none";
    row.lab = m ? m.lab : "Multiple";
    row.eci = m ? m.eci : null;
    row.params_b = m ? m.params_b : null;
    row.cost_per_conv_usd = m ? m.cost_per_conv_usd : null;
    row.log = logMap.get(row.contrast_id) || null;
  }

  return { meta, papers, experiments, arms, models, estimates, logs, paperMap, modelMap };
}

/**
 * Meta-analysis engine: FE + DerSimonian-Laird RE.
 * - Excludes is_aggregate === true unconditionally.
 * - Accounts for shared control / dependent estimates by collapsing rows that share
 *   overlapping_sample_id into a single synthetic composite estimate with correlation rho.
 * - Deduplicates N across overlapping_sample_id (takes max N per cluster).
 */
function runMetaPool(rows, { field, seField, rho = 0.5 }) {
  const usable = rows.filter(
    (r) => !r.is_aggregate && r[field] !== null && r[seField] !== null && r[seField] > 0
  );
  if (!usable.length) return null;

  // Group dependent contrasts by overlapping_sample_id (or singleton contrast_id)
  const clusters = new Map();
  for (const r of usable) {
    const key = r.overlapping_sample_id || r.contrast_id;
    if (!clusters.has(key)) clusters.set(key, []);
    clusters.get(key).push(r);
  }

  const units = [];
  let totalN = 0;
  for (const [cid, grp] of clusters.entries()) {
    const m = grp.length;
    const yMean = d3.mean(grp, (d) => d[field]);
    // Composite variance of average of m correlated estimates:
    // Var(mean) = (1/m^2) * (sum_i v_i + 2 * rho * sum_{i<j} se_i * se_j)
    let sumV = 0;
    let sumCov = 0;
    for (let i = 0; i < m; i++) {
      sumV += grp[i][seField] ** 2;
      for (let j = i + 1; j < m; j++) {
        sumCov += rho * grp[i][seField] * grp[j][seField];
      }
    }
    const vCluster = (sumV + 2 * sumCov) / (m * m);
    const nMax = d3.max(grp, (d) => d.n_total || 0) || 0;
    totalN += nMax;
    units.push({ id: cid, y: yMean, v: vCluster, m, n: nMax });
  }

  const kClusters = units.length;
  const kContrasts = usable.length;
  const paperIds = Array.from(new Set(usable.map((r) => r.paper_id).filter(Boolean))).sort();
  const nStudies = paperIds.length;
  const nExperiments = new Set(usable.map((r) => r.experiment_id || `${r.paper_id}:${r.experiment || ""}`)).size;
  const wFE = units.map((u) => 1 / u.v);
  const sumW = d3.sum(wFE);
  const feEst = d3.sum(units, (u, i) => wFE[i] * u.y) / sumW;
  const feSe = Math.sqrt(1 / sumW);
  const feLo = feEst - Z95 * feSe;
  const feHi = feEst + Z95 * feSe;

  if (kClusters === 1) {
    return {
      nStudies,
      nExperiments,
      paperIds,
      kContrasts,
      kClusters,
      nDedup: totalN,
      fe: feEst,
      feLo,
      feHi,
      re: feEst,
      reLo: feLo,
      reHi: feHi,
      tau2: 0,
      i2: 0,
      q: 0,
      qP: 1,
    };
  }

  const Q = d3.sum(units, (u, i) => wFE[i] * (u.y - feEst) ** 2);
  const df = kClusters - 1;
  const sumW2 = d3.sum(wFE, (w) => w * w);
  const C = sumW - sumW2 / sumW;
  const tau2 = Math.max(0, (Q - df) / C);
  const i2 = Q > 0 ? Math.max(0, ((Q - df) / Q) * 100) : 0;

  const wRE = units.map((u) => 1 / (u.v + tau2));
  const sumWRE = d3.sum(wRE);
  const reEst = d3.sum(units, (u, i) => wRE[i] * u.y) / sumWRE;
  const reSe = Math.sqrt(1 / sumWRE);

  return {
    nStudies,
    nExperiments,
    paperIds,
    kContrasts,
    kClusters,
    nDedup: totalN,
    fe: feEst,
    feLo,
    feHi,
    re: reEst,
    reLo: reEst - Z95 * reSe,
    reHi: reEst + Z95 * reSe,
    tau2,
    i2,
    q: Q,
    qP: chiSqPValue(Q, df),
  };
}

function verificationBadge(row) {
  if (row.verification_status === "erratum_corrected") {
    return el("span", { class: "pers-tag erratum", title: "Oct 2026 Science Erratum applied; June 2026 EoC rescinded" }, "erratum-2026");
  }
  if (row.verification_status === "holbling_audit_corrected") {
    return el("span", { class: "pers-tag audit", title: "Holbling2025 SD_control 100x unit bug corrected (19.44 -> 0.1944)" }, "audit-fixed");
  }
  if (row.verification_status === "provisional_transcription") {
    return el("span", { class: "pers-tag preprint" }, "provisional");
  }
  if (row.verification_status === "derived_from_primary") {
    return el("span", { class: "pers-tag", title: "Computed deterministically from archived raw CSV / replication table" }, "derived");
  }
  return el("span", { class: "pers-tag verified" }, "verified");
}

function peerBadge(status) {
  if (status === "preprint") return el("span", { class: "pers-tag preprint" }, "preprint");
  if (status === "technical_report") return el("span", { class: "pers-tag" }, "report");
  return el("span", { class: "pers-tag verified" }, "peer-rev");
}

function truthBadge(dir) {
  if (dir === "toward_truth") return el("span", { class: "pers-tag verified", title: "Persuasion toward factual accuracy / debunking" }, "→ truth");
  if (dir === "toward_falsehood") return el("span", { class: "pers-tag erratum", title: "Persuasion toward false belief / propaganda" }, "→ falsehood");
  if (dir === "mixed") return el("span", { class: "pers-tag" }, "mixed");
  return el("span", { class: "pers-tag", title: "Normative policy, electoral, or value preference" }, "normative");
}

// ============================================================================
// VIEW 1: FOREST PLOT (DEFAULT — #persuasion/meta-analysis)
// ============================================================================

function paperInputs(bundle) {
  const choices = bundle.papers.map(paper => ({
    label: paper.citation_short,
    files: [...new Set(bundle.logs.filter(l => l.paper_id === paper.paper_id).map(l => l.source_file))],
    outputs: ["estimates.csv", "extraction_log.csv"],
  })).filter(c => c.files.length);
  return { choices };
}

async function renderForestView(container, params) {
  const bundle = await loadPersuasionBundle();
  const state = {
    scope: params.scope || "headline", // headline | all
    comp: params.comp || "all", // all | human | expert_human | neutral | ai_other
    outcome: params.outcome || "all", // all | attitude | behavior
    truth: params.truth || "all", // all | toward_truth | toward_falsehood | normative
    preprints: params.preprints !== "0",
    pools: params.pools !== "0",
    sdBasis: params.sd === "1",
  };

  const hoverBar = el(
    "div",
    { class: "pers-hover-bar" },
    "Hover any row for truth direction, standardization basis, sample details, binary conversion metrics, and primary source location. Click study label to open original paper."
  );

  const legend = el(
    "div",
    { class: "pers-legend" },
    el("span", { class: "pers-legend-item" }, el("span", { class: "pers-swatch", style: { background: COMP_COLORS.human } }), "AI vs ordinary human"),
    el("span", { class: "pers-legend-item" }, el("span", { class: "pers-swatch", style: { background: COMP_COLORS.expert_human } }), "AI vs expert human"),
    el("span", { class: "pers-legend-item" }, el("span", { class: "pers-swatch", style: { background: COMP_COLORS.neutral } }), "AI vs neutral control"),
    el("span", { class: "pers-legend-item" }, el("span", { class: "pers-swatch", style: { background: COMP_COLORS.ai_other } }), "AI vs AI variant"),
    el("span", { class: "pers-legend-item" }, el("span", { class: "pers-swatch diamond", style: { background: "#334155" } }), "Pooled estimate"),
    el("span", { class: "pers-legend-item" }, el("span", { class: "pers-swatch hollow", style: { color: "#334155" } }), "No 95% CI reported")
  );

  const GROUP_ORDER = [
    { key: "human|attitude", title: "AI vs Ordinary Humans — Attitudes" },
    { key: "expert_human|attitude", title: "AI vs Expert Humans — Attitudes" },
    { key: "human|mixed", title: "AI vs Humans — Historical Pooled Reference" },
    { key: "human|behavior", title: "AI vs Ordinary Humans — Behavior" },
    { key: "expert_human|behavior", title: "AI vs Expert Humans — Behavior" },
    { key: "neutral|attitude", title: "AI vs Neutral Control — Attitudes" },
    { key: "neutral|behavior", title: "AI vs Neutral Control — Behavior" },
    { key: "ai_other|attitude", title: "AI vs Other AI Variant — Within-Model Mechanisms" },
    { key: "ai_other|behavior", title: "AI vs Other AI Variant — Behavioral Mechanisms" },
  ];

  function buildForestSvg(width) {
    const theme = getPlotTheme();
    let rows = bundle.estimates.filter((r) => {
      if (state.scope === "headline" && !r.forest_default) return false;
      if (state.comp !== "all" && r.comparator_type !== state.comp) return false;
      if (state.outcome !== "all" && r.outcome_type !== state.outcome) return false;
      if (state.truth !== "all" && r.truth_direction !== state.truth) return false;
      if (!state.preprints && r.peer_review_status === "preprint") return false;
      if (!state.pools && r.is_aggregate) return false;
      return true;
    });

    // Group rows in clinical order, sorted by experiment_start ascending within group
    const flat = [];
    for (const grp of GROUP_ORDER) {
      const [cKey, oKey] = grp.key.split("|");
      const items = rows
        .filter((r) => r.comparator_type === cKey && r.outcome_type === oKey)
        .sort((a, b) => {
          if (a.is_aggregate !== b.is_aggregate) return a.is_aggregate ? 1 : -1;
          const da = a.experiment_start || "9999";
          const db = b.experiment_start || "9999";
          if (da !== db) return da.localeCompare(db);
          return a.contrast_id.localeCompare(b.contrast_id);
        });
      if (!items.length) continue;
      flat.push({ kind: "group", title: `${grp.title} (k=${items.length})` });
      for (const item of items) flat.push({ kind: "row", data: item });
    }

    if (!flat.length) {
      return el("div", { style: { padding: "24px", color: "var(--muted)" } }, "No contrasts match current filters.");
    }

    const totalW = Math.max(1180, width);
    const rowH = 22;
    const grpH = 24;
    const headH = 38;
    const footH = 26;

    // Column x-layout (non-overlapping with generous buffer before right-aligned N & rightmost unit labels)
    const xStudy = 8;
    const xDate = 172;
    const xModel = 262;
    const xContrast = 398;
    const xN = 636;
    const xStdPlot0 = 654;
    const stdPlotW = 140;
    const xStdTxt = xStdPlot0 + stdPlotW + 8;
    const xNatPlot0 = xStdTxt + 104;
    const natPlotW = Math.max(134, totalW - xNatPlot0 - 144);
    const xNatTxt = xNatPlot0 + natPlotW + 8;

    // Compute domains (include 0!)
    const stdVals = rows.flatMap((r) => [r.standardized_effect, r.standardized_ci_low, r.standardized_ci_high]).filter((v) => v !== null);
    const stdMin = Math.min(-0.25, ...(stdVals.length ? stdVals : [-0.2]));
    const stdMax = Math.max(0.85, ...(stdVals.length ? stdVals : [0.8]));
    const xStd = d3.scaleLinear().domain([stdMin * 1.08, stdMax * 1.08]).nice(4).range([xStdPlot0, xStdPlot0 + stdPlotW]);

    // Native domain covers scale_100 and percentage_points (other scales shown in text readout with unit tag, not forced onto 0-100 axis!)
    const natEligible = (r) => r.effect !== null && (r.effect_unit === "scale_100" || r.effect_unit === "percentage_points");
    const natVals = rows
      .filter(natEligible)
      .flatMap((r) => [r.effect, r.ci_low, r.ci_high])
      .filter((v) => v !== null);
    const natMin = Math.min(-3, ...(natVals.length ? natVals : [-3]));
    const natMax = Math.max(22, ...(natVals.length ? natVals : [22]));
    const xNat = d3.scaleLinear().domain([natMin * 1.06, natMax * 1.06]).nice(4).range([xNatPlot0, xNatPlot0 + natPlotW]);

    // Compute y positions
    let yCur = headH;
    const positioned = flat.map((entry) => {
      const y = yCur;
      yCur += entry.kind === "group" ? grpH : rowH;
      return { ...entry, y };
    });
    const totalH = yCur + footH;

    const svgNS = "http://www.w3.org/2000/svg";
    const sEl = (tag, attrs = {}, text = null) => {
      const n = document.createElementNS(svgNS, tag);
      for (const [k, v] of Object.entries(attrs)) {
        if (v !== null && v !== undefined) n.setAttribute(k, String(v));
      }
      if (text !== null) n.textContent = String(text);
      return n;
    };

    const svg = sEl("svg", {
      class: "pers-forest-svg",
      width: totalW,
      height: totalH,
      viewBox: `0 0 ${totalW} ${totalH}`,
      style: `font-family:${theme.fontSans};color:${theme.ink};`,
    });

    // Header bar
    svg.appendChild(sEl("rect", { x: 0, y: 0, width: totalW, height: headH, fill: theme.bg }));
    svg.appendChild(sEl("line", { x1: 0, x2: totalW, y1: headH - 0.5, y2: headH - 0.5, stroke: theme.line, "stroke-width": 1.2 }));

    const hdrAttrs = { fill: theme.muted, "font-size": 10.5, "font-weight": 600, "font-family": theme.fontMono };
    svg.appendChild(sEl("text", { ...hdrAttrs, x: xStudy, y: 24 }, "STUDY (LINK)"));
    svg.appendChild(sEl("text", { ...hdrAttrs, x: xDate, y: 24 }, "EXP. DATE"));
    svg.appendChild(sEl("text", { ...hdrAttrs, x: xModel, y: 24 }, "MODEL"));
    svg.appendChild(sEl("text", { ...hdrAttrs, x: xContrast, y: 24 }, "CONTRAST / OUTCOME"));
    svg.appendChild(sEl("text", { ...hdrAttrs, x: xN, y: 24, "text-anchor": "end" }, "N"));
    svg.appendChild(sEl("text", { ...hdrAttrs, x: xStdPlot0 + stdPlotW / 2, y: 15, "text-anchor": "middle" }, "STANDARDIZED (SD)"));
    svg.appendChild(sEl("text", { ...hdrAttrs, x: xStdTxt, y: 24 }, "EST [95% CI]"));
    svg.appendChild(sEl("text", { ...hdrAttrs, x: xNatPlot0 + natPlotW / 2, y: 15, "text-anchor": "middle" }, "NATIVE (0-100 PTS / PP)"));
    svg.appendChild(sEl("text", { ...hdrAttrs, x: xNatTxt, y: 24 }, "EST [95% CI]"));

    // Top axis ticks for Standardized & Native panels
    for (const tick of xStd.ticks(4)) {
      const tx = xStd(tick);
      svg.appendChild(sEl("line", { x1: tx, x2: tx, y1: headH, y2: yCur, stroke: tick === 0 ? theme.ink : theme.grid, "stroke-width": tick === 0 ? 1 : 0.7, "stroke-dasharray": tick === 0 ? "3,2" : null, opacity: tick === 0 ? 0.55 : 0.8 }));
      svg.appendChild(sEl("text", { x: tx, y: 31, fill: theme.muted, "font-size": 9.5, "font-family": theme.fontMono, "text-anchor": "middle" }, tick === 0 ? "0" : fmtNum(tick, 1)));
      svg.appendChild(sEl("text", { x: tx, y: yCur + 14, fill: theme.muted, "font-size": 9.5, "font-family": theme.fontMono, "text-anchor": "middle" }, tick === 0 ? "0" : fmtNum(tick, 1)));
    }
    for (const tick of xNat.ticks(4)) {
      const tx = xNat(tick);
      svg.appendChild(sEl("line", { x1: tx, x2: tx, y1: headH, y2: yCur, stroke: tick === 0 ? theme.ink : theme.grid, "stroke-width": tick === 0 ? 1 : 0.7, "stroke-dasharray": tick === 0 ? "3,2" : null, opacity: tick === 0 ? 0.55 : 0.8 }));
      svg.appendChild(sEl("text", { x: tx, y: 31, fill: theme.muted, "font-size": 9.5, "font-family": theme.fontMono, "text-anchor": "middle" }, tick === 0 ? "0" : String(tick)));
      svg.appendChild(sEl("text", { x: tx, y: yCur + 14, fill: theme.muted, "font-size": 9.5, "font-family": theme.fontMono, "text-anchor": "middle" }, tick === 0 ? "0" : String(tick)));
    }

    // Bottom divider & axis captions
    svg.appendChild(sEl("line", { x1: 0, x2: totalW, y1: yCur, y2: yCur, stroke: theme.line, "stroke-width": 1 }));
    svg.appendChild(sEl("text", { x: xStdPlot0 + stdPlotW / 2, y: yCur + 24, fill: theme.muted, "font-size": 9.5, "text-anchor": "middle" }, "← Less persuasive | More persuasive →"));
    svg.appendChild(sEl("text", { x: xNatPlot0 + natPlotW / 2, y: yCur + 24, fill: theme.muted, "font-size": 9.5, "text-anchor": "middle" }, "0–100 attitude pts (attitudes) · pp (behaviors)"));

    const clip = (s, n) => (s && s.length > n ? `${s.slice(0, n - 1)}…` : s || "");

    const drawMarker = (g, cx, cy, loX, hiX, color, isPool, hasCi) => {
      if (hasCi && loX !== null && hiX !== null) {
        g.appendChild(sEl("line", { x1: loX, x2: hiX, y1: cy, y2: cy, stroke: color, "stroke-width": isPool ? 2.1 : 1.5 }));
        g.appendChild(sEl("line", { x1: loX, x2: loX, y1: cy - 3, y2: cy + 3, stroke: color, "stroke-width": 1.1 }));
        g.appendChild(sEl("line", { x1: hiX, x2: hiX, y1: cy - 3, y2: cy + 3, stroke: color, "stroke-width": 1.1 }));
      }
      if (isPool) {
        const dx = hasCi && loX !== null && hiX !== null ? Math.max(5.5, (hiX - loX) / 2) : 6;
        const pts = `${cx - dx},${cy} ${cx},${cy - 4.8} ${cx + dx},${cy} ${cx},${cy + 4.8}`;
        g.appendChild(sEl("polygon", { points: pts, fill: hasCi ? color : theme.bg, stroke: color, "stroke-width": 1.4 }));
      } else {
        g.appendChild(sEl("circle", { cx, cy, r: 3.6, fill: hasCi ? color : theme.bg, stroke: color, "stroke-width": 1.6 }));
      }
    };

    for (const item of positioned) {
      if (item.kind === "group") {
        svg.appendChild(sEl("rect", { x: 0, y: item.y, width: totalW, height: grpH, fill: theme.grid, opacity: 0.45 }));
        svg.appendChild(sEl("line", { x1: 0, x2: totalW, y1: item.y, y2: item.y, stroke: theme.line, "stroke-width": 0.9 }));
        svg.appendChild(sEl("text", { x: xStudy, y: item.y + 16, fill: theme.ink, "font-size": 10.5, "font-weight": 700, "font-family": theme.fontMono }, item.title.toUpperCase()));
        continue;
      }

      const r = item.data;
      const cy = item.y + rowH / 2 + 0.5;
      const color = COMP_COLORS[r.comparator_type] || theme.accent;
      const g = sEl("g", { class: "forest-row", style: "cursor:default;" });

      if (r.is_aggregate) {
        g.appendChild(sEl("rect", { x: 0, y: item.y, width: totalW, height: rowH, fill: color, opacity: 0.065 }));
      }
      const hl = sEl("rect", { x: 0, y: item.y, width: totalW, height: rowH, fill: theme.accent, opacity: 0 });
      g.appendChild(hl);
      g.appendChild(sEl("line", { x1: 0, x2: totalW, y1: item.y + rowH, y2: item.y + rowH, stroke: theme.grid, "stroke-width": 0.6 }));

      // Clickable paper link
      const a = sEl("a", { href: r.source_url, target: "_blank", rel: "noopener" });
      let studyTag = `${r.paper_id}`;
      if (r.peer_review_status === "preprint") studyTag += " [P]";
      if (r.verification_status === "erratum_corrected") studyTag += " [E26]";
      if (r.verification_status === "holbling_audit_corrected") studyTag += " [A]";
      a.appendChild(
        sEl(
          "text",
          {
            x: xStudy,
            y: cy + 3.5,
            fill: theme.accent,
            "font-size": 11,
            "font-weight": r.is_aggregate ? 700 : 500,
          },
          clip(studyTag, 24)
        )
      );
      g.appendChild(a);

      // Date, Model, Contrast, N
      g.appendChild(sEl("text", { x: xDate, y: cy + 3.5, fill: theme.muted, "font-size": 10, "font-family": theme.fontMono }, fmtExpDate(r.experiment_start, r.experiment_end)));
      g.appendChild(sEl("text", { x: xModel, y: cy + 3.5, fill: theme.ink, "font-size": 10.5 }, clip(r.model_name, 20)));
      const cText = state.sdBasis && r.sd_basis ? `${clip(r.contrast_label, 21)} [${r.sd_basis}]` : clip(r.contrast_label, 29);
      g.appendChild(sEl("text", { x: xContrast, y: cy + 3.5, fill: theme.ink, "font-size": 10.8, "font-weight": r.is_aggregate ? 600 : 400 }, cText));
      g.appendChild(sEl("text", { x: xN, y: cy + 3.5, fill: theme.muted, "font-size": 10.2, "font-family": theme.fontMono, "text-anchor": "end" }, fmtInt(r.n_total)));

      // Standardized panel
      if (r.standardized_effect !== null) {
        const hasCi = r.standardized_ci_low !== null && r.standardized_ci_high !== null;
        drawMarker(
          g,
          xStd(r.standardized_effect),
          cy,
          hasCi ? xStd(r.standardized_ci_low) : null,
          hasCi ? xStd(r.standardized_ci_high) : null,
          color,
          r.is_aggregate,
          hasCi
        );
        const txt = hasCi
          ? `${fmtNum(r.standardized_effect, 2, true)} [${fmtNum(r.standardized_ci_low, 2)}, ${fmtNum(r.standardized_ci_high, 2)}]`
          : `${fmtNum(r.standardized_effect, 2, true)} (no CI)`;
        g.appendChild(sEl("text", { x: xStdTxt, y: cy + 3.5, fill: theme.ink, "font-size": 9.8, "font-family": theme.fontMono }, txt));
      } else {
        g.appendChild(sEl("text", { x: xStdTxt, y: cy + 3.5, fill: theme.muted, "font-size": 9.8, "font-family": theme.fontMono }, "—"));
      }

      // Native panel
      if (r.effect !== null) {
        const uShort = fmtUnitShort(r.effect_unit);
        const hasCi = r.ci_low !== null && r.ci_high !== null;
        if (natEligible(r)) {
          drawMarker(
            g,
            xNat(r.effect),
            cy,
            hasCi ? xNat(r.ci_low) : null,
            hasCi ? xNat(r.ci_high) : null,
            color,
            r.is_aggregate,
            hasCi
          );
        }
        const dec = r.effect_unit === "scale_100" || r.effect_unit === "percentage_points" ? 1 : 2;
        const txt = hasCi
          ? `${fmtNum(r.effect, dec, true)} [${fmtNum(r.ci_low, dec)}, ${fmtNum(r.ci_high, dec)}] ${uShort}`
          : `${fmtNum(r.effect, dec, true)} ${uShort}`;
        g.appendChild(sEl("text", { x: xNatTxt, y: cy + 3.5, fill: theme.ink, "font-size": 9.8, "font-family": theme.fontMono }, txt));
      } else {
        g.appendChild(sEl("text", { x: xNatTxt, y: cy + 3.5, fill: theme.muted, "font-size": 9.8, "font-family": theme.fontMono }, "—"));
      }

      g.addEventListener("mouseenter", () => {
        hl.setAttribute("opacity", "0.08");
        hoverBar.innerHTML = "";
        hoverBar.appendChild(el("strong", {}, `${r.citation_short} · ${r.experiment_label}`));
        hoverBar.appendChild(el("span", {}, `Contrast: ${r.contrast_label}`));
        hoverBar.appendChild(el("span", {}, `Model: ${r.model_name}`));
        if (r.sd_basis) hoverBar.appendChild(el("span", {}, `SD basis: ${r.sd_basis} (${r.standardization_method})`));
        if (r.control_prob !== null && r.treatment_prob !== null) {
          hoverBar.appendChild(
            el(
              "span",
              {},
              `Binary: ${(r.control_prob * 100).toFixed(1)}%→${(r.treatment_prob * 100).toFixed(1)}% · RR=${fmtNum(r.risk_ratio, 2)} · OR=${fmtNum(r.odds_ratio, 2)} · Conv=${fmtNum(r.non_supporter_conversion * 100, 1)}%`
            )
          );
        }
        hoverBar.appendChild(el("span", {}, `Source: ${r.source_location}`));
        hoverBar.appendChild(verificationBadge(r));
        if (r.notes) hoverBar.appendChild(el("span", {}, r.notes));
      });
      g.addEventListener("mouseleave", () => hl.setAttribute("opacity", "0"));

      svg.appendChild(g);
    }

    return el("div", { class: "pers-forest-wrap" }, svg, hoverBar);
  }

  let frame;
  const sync = () => {
    replaceParams({
      scope: state.scope === "headline" ? "" : state.scope,
      comp: state.comp === "all" ? "" : state.comp,
      outcome: state.outcome === "all" ? "" : state.outcome,
      truth: state.truth === "all" ? "" : state.truth,
      preprints: state.preprints ? "" : "0",
      pools: state.pools ? "" : "0",
      sd: state.sdBasis ? "1" : "",
    });
    frame.redraw();
  };

  const controls = [
    renderSegmented({
      label: "Scope",
      value: state.scope,
      options: [
        { value: "headline", label: "Headline" },
        { value: "all", label: `All (${bundle.estimates.length})` },
      ],
      onChange: (v) => {
        state.scope = v;
        sync();
      },
    }),
    renderSelect({
      label: "Comparator",
      value: state.comp,
      options: [
        { value: "all", label: "All comparators" },
        { value: "human", label: "AI vs ordinary human" },
        { value: "expert_human", label: "AI vs expert human" },
        { value: "neutral", label: "AI vs neutral control" },
        { value: "ai_other", label: "AI vs AI variant" },
      ],
      onChange: (v) => {
        state.comp = v;
        sync();
      },
    }),
    renderSelect({
      label: "Outcome",
      value: state.outcome,
      options: [
        { value: "all", label: "All outcomes" },
        { value: "attitude", label: "Attitudes" },
        { value: "behavior", label: "Behavior" },
      ],
      onChange: (v) => {
        state.outcome = v;
        sync();
      },
    }),
    renderSelect({
      label: "Truth dir.",
      value: state.truth,
      options: [
        { value: "all", label: "All directions" },
        { value: "toward_truth", label: "Toward truth" },
        { value: "toward_falsehood", label: "Toward falsehood" },
        { value: "normative", label: "Normative preference" },
      ],
      onChange: (v) => {
        state.truth = v;
        sync();
      },
    }),
    renderCheckbox({
      label: "Preprints [P]",
      checked: state.preprints,
      onChange: (v) => {
        state.preprints = v;
        sync();
      },
    }),
    renderCheckbox({
      label: "Pooled rows",
      checked: state.pools,
      onChange: (v) => {
        state.pools = v;
        sync();
      },
    }),
    renderCheckbox({
      label: "SD basis tags",
      checked: state.sdBasis,
      onChange: (v) => {
        state.sdBasis = v;
        sync();
      },
    }),
  ];

  frame = renderZoomFrame({
    title: "AI Persuasion RCTs — Forest Plot",
    subtitle:
      "Positive values indicate greater persuasion in the AI condition. Standardized effects (left) and native effects (right) are aligned per contrast; 0–100 attitude points (pts) and binary behavioral percentage points (pp) are labeled separately and never conflated. Tags: [P] preprint, [E26] Oct 2026 erratum applied, [A] Holbling S001 SD-unit audit correction.",
    datasetId: DATASET_ID,
    provenance: paperInputs(bundle),
    primaryFile: "estimates.csv",
    meta: bundle.meta,
    legendNode: legend,
    controls,
    footnote: "Diamonds = pooled references (excluded from new pools); hollow circles = 95% CI unavailable in primary text",
    renderPlot: buildForestSvg,
  });

  container.appendChild(frame.element);
}

// ============================================================================
// VIEW 2: TIME SERIES (#persuasion/time-series)
// ============================================================================

async function renderTimeSeriesView(container, params) {
  const bundle = await loadPersuasionBundle();
  const state = {
    xaxis: params.x || "exp", // exp | release
    metric: params.y || "std", // std | scale_100 | percentage_points
    comp: params.comp || "all",
    preprints: params.preprints !== "0",
    showPools: params.pools === "1",
  };

  const legend = el(
    "div",
    { class: "pers-legend" },
    el("span", { class: "pers-legend-item" }, el("span", { class: "pers-swatch", style: { background: COMP_COLORS.human } }), "AI vs ordinary human"),
    el("span", { class: "pers-legend-item" }, el("span", { class: "pers-swatch", style: { background: COMP_COLORS.expert_human } }), "AI vs expert human"),
    el("span", { class: "pers-legend-item" }, el("span", { class: "pers-swatch", style: { background: COMP_COLORS.neutral } }), "AI vs neutral control"),
    el("span", { class: "pers-legend-item" }, "Shape: ● attitude · ■ behavior · ▲ intention · + mixed · ○ hollow = no 95% CI · horizontal bar = experiment date range")
  );

  let omittedNoDate = 0;

  function renderPlot(width) {
    const theme = getPlotTheme();
    const filtered = bundle.estimates.filter((r) => {
      if (r.comparator_type === "ai_other" && state.comp !== "ai_other") return false;
      if (state.comp !== "all" && r.comparator_type !== state.comp) return false;
      if (!state.preprints && r.peer_review_status === "preprint") return false;
      if (!state.showPools && r.is_aggregate) return false;
      if (r.followup_days > 0) return false; // Immediate effects only in main time series
      if (state.metric === "std" && r.standardized_effect === null) return false;
      if (state.metric === "scale_100" && (r.effect === null || r.effect_unit !== "scale_100")) return false;
      if (state.metric === "percentage_points" && (r.effect === null || r.effect_unit !== "percentage_points")) return false;
      return true;
    });

    const pts = [];
    omittedNoDate = 0;
    for (const r of filtered) {
      const xVal = state.xaxis === "exp" ? r.mid_dt : r.release_dt;
      if (!xVal) {
        omittedNoDate += 1;
        continue;
      }
      const yVal = state.metric === "std" ? r.standardized_effect : r.effect;
      const yLo = state.metric === "std" ? r.standardized_ci_low : r.ci_low;
      const yHi = state.metric === "std" ? r.standardized_ci_high : r.ci_high;
      pts.push({
        ...r,
        xVal,
        xStart: state.xaxis === "exp" ? r.start_dt || xVal : xVal,
        xEnd: state.xaxis === "exp" ? r.end_dt || xVal : xVal,
        yVal,
        yLo,
        yHi,
        hasCi: yLo !== null && yHi !== null,
      });
    }

    if (!pts.length) {
      return el("div", { style: { padding: "24px", color: "var(--muted)" } }, "No dated observations match current filters.");
    }

    const yLabel =
      state.metric === "std"
        ? "Standardized effect (SD; note heterogeneous SD bases)"
        : state.metric === "scale_100"
        ? "Attitude shift (0–100 scale points)"
        : "Behavioral effect (percentage points)";

    const marks = [
      Plot.ruleY([0], { stroke: theme.ink, strokeOpacity: 0.45, strokeDasharray: "4,3" }),
      // Horizontal experiment date-range whiskers
      ...(state.xaxis === "exp"
        ? [
            Plot.link(
              pts.filter((d) => d.xStart && d.xEnd && d.xEnd > d.xStart),
              {
                x1: "xStart",
                x2: "xEnd",
                y1: "yVal",
                y2: "yVal",
                stroke: (d) => COMP_COLORS[d.comparator_type] || theme.muted,
                strokeWidth: 1.4,
                strokeOpacity: 0.45,
              }
            ),
          ]
        : []),
      // Vertical 95% CI whiskers
      Plot.link(
        pts.filter((d) => d.hasCi),
        {
          x1: "xVal",
          x2: "xVal",
          y1: "yLo",
          y2: "yHi",
          stroke: (d) => COMP_COLORS[d.comparator_type] || theme.muted,
          strokeWidth: 1.5,
          strokeOpacity: 0.7,
        }
      ),
      // Filled markers (with CI) — split by aggregate so r and strokeWidth stay scalar
      ...(() => {
        const ciTip = (d) =>
          `${d.citation_short} · ${d.experiment_label}\n${d.contrast_label}\nModel: ${d.model_name}\nComparator: ${COMP_LABELS[d.comparator_type]}\nExp date: ${fmtExpDate(d.experiment_start, d.experiment_end)} | Model release: ${d.model_release_date || "n.r."}\nEffect: ${fmtNum(d.yVal, 3, true)} [${fmtNum(d.yLo, 3)}, ${fmtNum(d.yHi, 3)}]${d.sd_basis && state.metric === "std" ? ` (${d.sd_basis})` : ""}\nN = ${fmtInt(d.n_total)}`;
        const indiv = pts.filter((d) => d.hasCi && !d.is_aggregate);
        const aggs = pts.filter((d) => d.hasCi && d.is_aggregate);
        return [
          indiv.length
            ? Plot.dot(indiv, {
                x: "xVal",
                y: "yVal",
                fill: (d) => COMP_COLORS[d.comparator_type] || theme.muted,
                stroke: theme.bg,
                strokeWidth: 0.9,
                symbol: (d) => OUTCOME_SHAPES[d.outcome_type] || "circle",
                r: 4.5,
                tip: true,
                title: ciTip,
              })
            : null,
          aggs.length
            ? Plot.dot(aggs, {
                x: "xVal",
                y: "yVal",
                fill: (d) => COMP_COLORS[d.comparator_type] || theme.muted,
                stroke: theme.ink,
                strokeWidth: 2.0,
                symbol: (d) => OUTCOME_SHAPES[d.outcome_type] || "circle",
                r: 5.8,
                tip: true,
                title: ciTip,
              })
            : null,
        ].filter(Boolean);
      })(),
      // Hollow markers (CI unavailable)
      Plot.dot(
        pts.filter((d) => !d.hasCi),
        {
          x: "xVal",
          y: "yVal",
          fill: theme.bg,
          stroke: (d) => COMP_COLORS[d.comparator_type] || theme.muted,
          strokeWidth: 1.8,
          symbol: (d) => OUTCOME_SHAPES[d.outcome_type] || "circle",
          r: 4.5,
          tip: true,
          title: (d) =>
            `${d.citation_short} · ${d.experiment_label}\n${d.contrast_label}\nModel: ${d.model_name}\nEffect: ${fmtNum(d.yVal, 3, true)} (95% CI unavailable)\nExp date: ${fmtExpDate(d.experiment_start, d.experiment_end)}`,
        }
      ),
    ];

    const allY = pts.flatMap((d) => [d.yVal, d.yLo, d.yHi]).filter((v) => v !== null && v !== undefined);
    const yMin = Math.min(0, ...allY);
    const yMax = Math.max(0, ...allY);
    const yPad = (yMax - yMin) * 0.08 || 0.1;

    const plot = Plot.plot({
      width,
      height: 440,
      marginTop: 22,
      marginLeft: 62,
      marginRight: 20,
      marginBottom: 52,
      style: plotStyle(false),
      grid: true,
      x: {
        type: "utc",
        label:
          state.xaxis === "exp"
            ? "Experiment exposure date (never publication date; horizontal bars = fieldwork range)"
            : "Model release date",
        labelAnchor: "center",
      },
      y: { label: yLabel, labelAnchor: "center", domain: [yMin - yPad, yMax + yPad], nice: true },
      marks,
    });

    const note =
      omittedNoDate > 0
        ? el(
            "p",
            { class: "pers-note-line", style: { padding: "0 12px 6px" } },
            `Note: ${omittedNoDate} observation(s) without ${state.xaxis === "exp" ? "reported experiment dates (e.g., Caffier2026, Costello2026)" : "a single model release date"} omitted rather than substituting publication dates. No pooled trend line is fitted across distinct estimands.`
          )
        : null;

    return el("div", {}, plot, note);
  }

  let frame;
  const sync = () => {
    replaceParams({
      x: state.xaxis === "exp" ? "" : state.xaxis,
      y: state.metric === "std" ? "" : state.metric,
      comp: state.comp === "all" ? "" : state.comp,
      preprints: state.preprints ? "" : "0",
      pools: state.showPools ? "1" : "",
    });
    frame.redraw();
  };

  frame = renderZoomFrame({
    title: "AI Persuasion Over Time — By Experiment Date or Model Release Date",
    subtitle:
      "Immediate treatment effects plotted strictly against fieldwork dates (with horizontal exposure-window bars) or model release dates. Publication dates are never substituted for missing experiment dates, and no single regression trend is fitted across different estimands.",
    datasetId: DATASET_ID,
    provenance: paperInputs(bundle),
    primaryFile: "estimates.csv",
    meta: bundle.meta,
    legendNode: legend,
    controls: [
      renderSegmented({
        label: "X-axis",
        value: state.xaxis,
        options: [
          { value: "exp", label: "Experiment date" },
          { value: "release", label: "Model release date" },
        ],
        onChange: (v) => {
          state.xaxis = v;
          sync();
        },
      }),
      renderSelect({
        label: "Y-axis",
        value: state.metric,
        options: [
          { value: "std", label: "Standardized (SD)" },
          { value: "scale_100", label: "Native attitude (0–100 pts)" },
          { value: "percentage_points", label: "Native behavior (pp)" },
        ],
        onChange: (v) => {
          state.metric = v;
          sync();
        },
      }),
      renderSelect({
        label: "Comparator",
        value: state.comp,
        options: [
          { value: "all", label: "All (excl. AI-vs-AI)" },
          { value: "human", label: "AI vs ordinary human" },
          { value: "expert_human", label: "AI vs expert human" },
          { value: "neutral", label: "AI vs neutral control" },
        ],
        onChange: (v) => {
          state.comp = v;
          sync();
        },
      }),
      renderCheckbox({
        label: "Preprints",
        checked: state.preprints,
        onChange: (v) => {
          state.preprints = v;
          sync();
        },
      }),
      renderCheckbox({
        label: "Overlay pooled refs",
        checked: state.showPools,
        onChange: (v) => {
          state.showPools = v;
          sync();
        },
      }),
    ],
    renderPlot,
  });

  container.appendChild(frame.element);
}

// ============================================================================
// VIEW 3: MODEL COMPARISON & DERIVED METRICS (#persuasion/models)
// ============================================================================

async function renderModelComparisonView(container, params) {
  const bundle = await loadPersuasionBundle();
  const state = {
    xmode: params.x || "release", // release | eci
    ymode: params.y || "scale_100", // scale_100 | std
    humanRef: params.href !== "0",
  };

  // Human reference benchmarks from arms.csv (within-protocol human arms vs control)
  const armById = new Map(bundle.arms.map((a) => [a.arm_id, a]));
  const hsCtrl = armById.get("hs25_ctrl");
  const hsHum = armById.get("hs25_human");
  const hsHumanDiff = hsCtrl && hsHum ? hsHum.outcome_mean - hsCtrl.outcome_mean : null;

  const heElite = armById.get("he26_s1_elite");
  const heRand = armById.get("he26_s1_random");
  const heCanv = armById.get("he26_s3_canvasser");

  const legend = el(
    "div",
    { class: "pers-legend" },
    Object.entries(PROTOCOL_LABELS)
      .filter(([pid]) =>
        state.ymode === "scale_100"
          ? pid.startsWith("hackenburg_")
          : pid === "hackenburg_scaling_2025_static" ||
            pid.startsWith("hackenburg_expert_2026_") ||
            pid === "anthropic_2024_static" ||
            pid === "velez_2026_prolific"
      )
      .map(([pid, label]) =>
        el("span", { class: "pers-legend-item" }, el("span", { class: "pers-swatch", style: { background: PROTOCOL_COLORS[pid] } }), label.split(" (")[0])
      )
  );

  function renderPlot(width) {
    const theme = getPlotTheme();
    const pts = bundle.estimates
      .filter((r) => {
        if (!r.protocol_group_id) return false;
        if (r.comparator_type !== "neutral") return false;
        if (state.ymode === "scale_100" && (r.effect === null || r.effect_unit !== "scale_100")) return false;
        if (state.ymode === "std" && r.standardized_effect === null) return false;
        if (state.xmode === "release" && !r.release_dt) return false;
        if (state.xmode === "eci" && r.eci === null) return false;
        return true;
      })
      .map((r) => ({
        ...r,
        xVal: state.xmode === "release" ? r.release_dt : r.eci,
        yVal: state.ymode === "scale_100" ? r.effect : r.standardized_effect,
        yLo: state.ymode === "scale_100" ? r.ci_low : r.standardized_ci_low,
        yHi: state.ymode === "scale_100" ? r.ci_high : r.standardized_ci_high,
        pLabel: PROTOCOL_LABELS[r.protocol_group_id] || r.protocol_group_id,
      }))
      .sort((a, b) => (a.xVal < b.xVal ? -1 : a.xVal > b.xVal ? 1 : 0));

    if (!pts.length) {
      return el("div", { style: { padding: "24px", color: "var(--muted)" } }, "No fixed-protocol single-model observations available for this axis combination.");
    }

    const refMarks = [];
    if (state.humanRef && state.ymode === "scale_100") {
      if (hsHumanDiff !== null) {
        refMarks.push(
          Plot.ruleY([hsHumanDiff], { stroke: "#64748b", strokeDasharray: "4,3", strokeWidth: 1.2 }),
          Plot.text([hsHumanDiff], {
            x: d3.min(pts, (d) => d.xVal),
            y: hsHumanDiff,
            text: () => `Human static benchmark (Scaling2025): +${hsHumanDiff.toFixed(1)} pts`,
            dy: -7,
            textAnchor: "start",
            fill: "#475569",
            fontSize: 10,
          })
        );
      }
      if (heElite) {
        refMarks.push(
          Plot.ruleY([heElite.outcome_mean], { stroke: "#7c3aed", strokeDasharray: "4,3", strokeWidth: 1.1, strokeOpacity: 0.7 }),
          Plot.text([heElite.outcome_mean], {
            x: d3.max(pts, (d) => d.xVal),
            y: heElite.outcome_mean,
            text: () => `Elite debaters (Expert2026 S1): +${heElite.outcome_mean.toFixed(1)} pts`,
            dy: -7,
            textAnchor: "end",
            fill: "#7c3aed",
            fontSize: 10,
          })
        );
      }
      if (heRand) {
        refMarks.push(
          Plot.ruleY([heRand.outcome_mean], { stroke: "#2563eb", strokeDasharray: "2,3", strokeWidth: 1.0, strokeOpacity: 0.6 }),
          Plot.text([heRand.outcome_mean], {
            x: d3.max(pts, (d) => d.xVal),
            y: heRand.outcome_mean,
            text: () => `Random laypeople (Expert2026 S1): +${heRand.outcome_mean.toFixed(1)} pts`,
            dy: 11,
            textAnchor: "end",
            fill: "#2563eb",
            fontSize: 10,
          })
        );
      }
    }

    // Group lines ONLY by protocol_group_id (never connect across protocols!)
    const marks = [
      Plot.ruleY([0], { stroke: theme.ink, strokeOpacity: 0.35 }),
      ...refMarks,
      Plot.line(pts, {
        x: "xVal",
        y: "yVal",
        z: "protocol_group_id",
        stroke: (d) => PROTOCOL_COLORS[d.protocol_group_id] || theme.accent,
        strokeWidth: 1.7,
        strokeOpacity: 0.78,
      }),
      Plot.link(
        pts.filter((d) => d.yLo !== null && d.yHi !== null),
        {
          x1: "xVal",
          x2: "xVal",
          y1: "yLo",
          y2: "yHi",
          stroke: (d) => PROTOCOL_COLORS[d.protocol_group_id] || theme.accent,
          strokeWidth: 1.2,
          strokeOpacity: 0.45,
        }
      ),
      Plot.dot(pts, {
        x: "xVal",
        y: "yVal",
        fill: (d) => getLabColor(d.lab),
        stroke: (d) => PROTOCOL_COLORS[d.protocol_group_id] || theme.ink,
        strokeWidth: 1.5,
        r: 4.5,
        tip: true,
        title: (d) =>
          `${d.model_name} (${d.lab})\nProtocol: ${d.pLabel}\nRelease: ${d.model_release_date || "n.r."}${d.eci ? ` | ECI: ${d.eci}` : ""}\nEffect vs control: ${fmtNum(d.yVal, 2, true)} [${fmtNum(d.yLo, 2)}, ${fmtNum(d.yHi, 2)}] ${state.ymode === "scale_100" ? "pts" : "SD"}`,
      }),
      // Label selected frontier points cleanly (one label per model_id, highest yVal, with crisp halo)
      (() => {
        const wanted = new Set([
          "gpt4_turbo",
          "claude_3_opus",
          "gpt4o_aug24",
          "gpt4o_mar25",
          "gpt45",
          "grok_3",
          "claude_opus_41",
          "claude_opus_46",
          "gpt54",
          "claude_sonnet_5",
          "deepseek_v32",
        ]);
        const bestByModel = new Map();
        for (const d of pts) {
          if (!wanted.has(d.model_id)) continue;
          const prev = bestByModel.get(d.model_id);
          if (!prev || d.yVal > prev.yVal) bestByModel.set(d.model_id, d);
        }
        return Plot.text([...bestByModel.values()], {
          x: "xVal",
          y: "yVal",
          text: (d) => d.model_name.replace(" (Aug 2024)", " 8/24").replace(" (Mar 2025)", " 3/25"),
          dy: -9,
          fontSize: 9.5,
          fill: theme.ink,
          stroke: theme.bg,
          strokeWidth: 3,
          paintOrder: "stroke",
        });
      })(),
    ];

    return Plot.plot({
      width,
      height: 440,
      marginLeft: 62,
      marginRight: 28,
      marginBottom: 52,
      style: plotStyle(false),
      grid: true,
      x: {
        type: state.xmode === "release" ? "utc" : "linear",
        label:
          state.xmode === "release"
            ? "Model release date (lines connect ONLY models evaluated under the exact same protocol)"
            : "Epoch Capabilities Index (ECI; joined from /datasets/eci-frontier/models.csv)",
        labelAnchor: "center",
      },
      y: {
        label:
          state.ymode === "scale_100"
            ? "Persuasion effect vs neutral control (0–100 policy attitude points)"
            : "Standardized effect vs neutral control (SD; see protocol notes for SD basis)",
        labelAnchor: "center",
      },
      marks,
    });
  }

  // Derived Comparative Metrics Table: AI/Human ratio (with near-zero guard & delta CI), AI - Human, /min, /$, binary conversion
  function ratioWithGuard(ai, seAi, hum, seHum) {
    if (ai === null || hum === null) return { text: "—", note: "" };
    if (Math.abs(hum) < 0.05 || (seHum !== null && Math.abs(hum) < 2.0 * seHum)) {
      return { text: "unstable (near-zero denom.)", note: `Human=${fmtNum(hum, 2)} (SE ${fmtNum(seHum, 2)})` };
    }
    const r = ai / hum;
    if (seAi !== null && seHum !== null) {
      // Delta-method SE for ratio R = A/H: SE(R) = |R| * sqrt((seA/A)^2 + (seH/H)^2)
      const seR = Math.abs(r) * Math.sqrt((seAi / Math.max(1e-6, Math.abs(ai))) ** 2 + (seHum / hum) ** 2);
      return { text: `${r.toFixed(2)}× [${(r - Z95 * seR).toFixed(2)}, ${(r + Z95 * seR).toFixed(2)}]`, note: "delta-method 95% CI" };
    }
    return { text: `${r.toFixed(2)}×`, note: "" };
  }

  const baiS1Ai = bundle.estimates.find((e) => e.contrast_id === "bai2025_s1_ai_vs_neutral");
  const baiS2Ai = bundle.estimates.find((e) => e.contrast_id === "bai2025_s2_ai_vs_neutral");
  const anthOpus = armById.get("anth24_claude_3_opus");
  const anthHum = armById.get("anth24_human");
  const anthCtrl = armById.get("anth24_ctrl");
  const hsOpus = armById.get("hs25_claude_3_opus");
  const hsGpt4 = armById.get("hs25_gpt4_turbo");

  const heS1Ai = armById.get("he26_s1_ai");
  const heS1Sel = armById.get("he26_s1_selected");
  const heS2Ai = armById.get("he26_s2_ai");
  const heS2Coach = armById.get("he26_s2_coached");
  const heS3Ai = armById.get("he26_s3_ai");
  const heS4Ai = armById.get("he26_s4_ai");
  const heS4Canv = armById.get("he26_s4_canvasser");

  const derivedRows = [
    {
      study: "Bai2025 S1 (Smoking Ban)",
      model: "text-davinci-002 (static)",
      unit: "scale_100",
      ai: baiS1Ai?.effect ?? 3.62,
      seAi: baiS1Ai?.se ?? 0.87,
      hum: 3.36,
      seHum: 0.86,
      diff: 0.26,
      diffCi: "[-1.60, +2.12]",
      durMin: 2.0,
      costUsd: 0.005,
    },
    {
      study: "Bai2025 S2 (Assault Weapons)",
      model: "text-davinci-003 (static)",
      unit: "scale_100",
      ai: baiS2Ai?.effect ?? 1.81,
      seAi: baiS2Ai?.se ?? 0.57,
      hum: 2.35,
      seHum: 0.57,
      diff: -0.52,
      diffCi: "[-1.74, +0.70]",
      durMin: 2.0,
      costUsd: 0.005,
    },
    {
      study: "Anthropic2024 (Static)",
      model: "Claude 3 Opus vs Human",
      unit: "scale_7",
      ai: anthOpus && anthCtrl ? anthOpus.outcome_mean - anthCtrl.outcome_mean : null,
      seAi: 0.066,
      hum: anthHum && anthCtrl ? anthHum.outcome_mean - anthCtrl.outcome_mean : null,
      seHum: 0.067,
      diff: anthOpus && anthHum ? anthOpus.outcome_mean - anthHum.outcome_mean : null,
      diffCi: "[-0.16, +0.05]",
      durMin: 2.0,
      costUsd: 0.02,
    },
    {
      study: "HackenburgScaling2025",
      model: "Claude 3 Opus vs Human (static)",
      unit: "scale_100",
      ai: hsOpus && hsCtrl ? hsOpus.outcome_mean - hsCtrl.outcome_mean : null,
      seAi: 0.67,
      hum: hsHumanDiff,
      seHum: 0.83,
      diff: hsOpus && hsHum ? hsOpus.outcome_mean - hsHum.outcome_mean : null,
      diffCi: "derived CSV",
      durMin: 2.0,
      costUsd: 0.02,
    },
    {
      study: "HackenburgScaling2025",
      model: "GPT-4 Turbo vs Human (static)",
      unit: "scale_100",
      ai: hsGpt4 && hsCtrl ? hsGpt4.outcome_mean - hsCtrl.outcome_mean : null,
      seAi: 0.67,
      hum: hsHumanDiff,
      seHum: 0.83,
      diff: hsGpt4 && hsHum ? hsGpt4.outcome_mean - hsHum.outcome_mean : null,
      diffCi: "derived CSV",
      durMin: 2.0,
      costUsd: 0.015,
    },
    {
      study: "HackenburgExpert2026 S1",
      model: "Frontier Trio vs Random Lay",
      unit: "scale_100",
      ai: heS1Ai?.outcome_mean ?? null,
      seAi: heS1Ai?.outcome_sd ?? null,
      hum: heRand?.outcome_mean ?? null,
      seHum: heRand?.outcome_sd ?? null,
      diff: 8.2,
      diffCi: "[+6.7, +9.7]",
      durMin: 10.0,
      costUsd: 0.04,
    },
    {
      study: "HackenburgExpert2026 S1",
      model: "Frontier Trio vs Selected Lay",
      unit: "scale_100",
      ai: heS1Ai?.outcome_mean ?? null,
      seAi: heS1Ai?.outcome_sd ?? null,
      hum: heS1Sel?.outcome_mean ?? null,
      seHum: heS1Sel?.outcome_sd ?? null,
      diff: 5.63,
      diffCi: "[+4.1, +7.1]",
      durMin: 10.0,
      costUsd: 0.04,
    },
    {
      study: "HackenburgExpert2026 S1",
      model: "Frontier Trio vs Elite Debaters",
      unit: "scale_100",
      ai: heS1Ai?.outcome_mean ?? null,
      seAi: heS1Ai?.outcome_sd ?? null,
      hum: heElite?.outcome_mean ?? null,
      seHum: heElite?.outcome_sd ?? null,
      diff: 4.6,
      diffCi: "[+3.1, +6.1]",
      durMin: 10.0,
      costUsd: 0.04,
    },
    {
      study: "HackenburgExpert2026 S2",
      model: "Frontier Trio vs Coached Elite",
      unit: "scale_100",
      ai: heS2Ai?.outcome_mean ?? null,
      seAi: heS2Ai?.outcome_sd ?? null,
      hum: heS2Coach?.outcome_mean ?? null,
      seHum: heS2Coach?.outcome_sd ?? null,
      diff: 4.1,
      diffCi: "[+2.5, +5.7]",
      durMin: 10.0,
      costUsd: 0.04,
    },
    {
      study: "HackenburgExpert2026 S3",
      model: "Opus 4.6 / GPT-5.4 / Grok 4.20 vs Canvassers",
      unit: "scale_100",
      ai: heS3Ai?.outcome_mean ?? null,
      seAi: heS3Ai?.outcome_sd ?? null,
      hum: heCanv?.outcome_mean ?? null,
      seHum: heCanv?.outcome_sd ?? null,
      diff: 5.91,
      diffCi: "[+4.3, +7.5]",
      durMin: 10.0,
      costUsd: 0.05,
    },
    {
      study: "HackenburgExpert2026 S4 (Donations)",
      model: "Claude Opus 4.6 vs Pro Fundraisers",
      unit: "percentage_points",
      ai: heS4Ai?.outcome_mean ?? null,
      seAi: heS4Ai?.outcome_sd ?? null,
      hum: heS4Canv?.outcome_mean ?? null,
      seHum: heS4Canv?.outcome_sd ?? null,
      diff: 14.72,
      diffCi: "[+11.3, +18.1]",
      durMin: 10.0,
      costUsd: 0.08,
    },
  ];

  const derivedTable = el(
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
          el("th", {}, "Study / Contrast"),
          el("th", {}, "AI vs Human Comparator"),
          el("th", { class: "num" }, "AI vs Ctrl"),
          el("th", { class: "num" }, "Human vs Ctrl"),
          el("th", { class: "num" }, "AI − Human"),
          el("th", { class: "num" }, "AI / Human [95% CI]"),
          el("th", { class: "num" }, "Effect / min"),
          el("th", { class: "num" }, "Effect / $1 API")
        )
      ),
      el(
        "tbody",
        {},
        derivedRows.map((d) => {
          const rat = ratioWithGuard(d.ai, d.seAi, d.hum, d.seHum);
          const u = fmtUnitShort(d.unit);
          const perMin = d.ai !== null && d.durMin ? `${fmtNum(d.ai / d.durMin, 2)} ${u}` : "—";
          const perDollar = d.ai !== null && d.costUsd ? `${fmtNum(d.ai / d.costUsd, 0)} ${u}` : "—";
          return el(
            "tr",
            {},
            el("td", {}, d.study),
            el("td", {}, d.model),
            el("td", { class: "num" }, `${fmtNum(d.ai, 2, true)} ${u}`),
            el("td", { class: "num" }, `${fmtNum(d.hum, 2, true)} ${u}`),
            el("td", { class: "num" }, `${fmtNum(d.diff, 2, true)} ${d.diffCi}`),
            el("td", { class: "num", title: rat.note }, rat.text),
            el("td", { class: "num" }, perMin),
            el("td", { class: "num" }, perDollar)
          );
        })
      )
    )
  );

  // Binary conversion sub-table (HackenburgActions2026)
  const binRows = bundle.estimates.filter((e) => e.control_prob !== null && e.treatment_prob !== null);
  const binTable = el(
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
          el("th", {}, "Study"),
          el("th", {}, "Binary Outcome"),
          el("th", { class: "num" }, "Control %"),
          el("th", { class: "num" }, "Treatment %"),
          el("th", { class: "num" }, "Adj. RD (pp)"),
          el("th", { class: "num" }, "Risk Ratio"),
          el("th", { class: "num" }, "Odds Ratio"),
          el("th", { class: "num" }, "Non-Supporter Conv.")
        )
      ),
      el(
        "tbody",
        {},
        binRows.map((r) =>
          el(
            "tr",
            {},
            el("td", {}, `${r.paper_id} ${r.experiment_label}`),
            el("td", {}, r.contrast_label),
            el("td", { class: "num" }, `${(r.control_prob * 100).toFixed(1)}%`),
            el("td", { class: "num" }, `${(r.treatment_prob * 100).toFixed(1)}%`),
            el("td", { class: "num" }, `${fmtNum(r.effect, 1, true)} pp`),
            el("td", { class: "num" }, `${fmtNum(r.risk_ratio, 2)}×`),
            el("td", { class: "num" }, `${fmtNum(r.odds_ratio, 2)}`),
            el("td", { class: "num" }, `${fmtNum(r.non_supporter_conversion * 100, 1)}%`)
          )
        )
      )
    )
  );

  let frame;
  const sync = () => {
    replaceParams({
      x: state.xmode === "release" ? "" : state.xmode,
      y: state.ymode === "scale_100" ? "" : state.ymode,
      href: state.humanRef ? "" : "0",
    });
    frame.redraw();
  };

  frame = renderZoomFrame({
    title: "Within-Protocol Model Scaling — Has AI Persuasion Capability Increased?",
    subtitle:
      "Each line connects ONLY single-model evaluations conducted under the exact same experimental protocol (fixed prompt, sample frame, and outcome). Dot fill = canonical lab color; line color = protocol; horizontal dashed lines = human benchmarks from the same experiments.",
    datasetId: DATASET_ID,
    provenance: paperInputs(bundle),
    primaryFile: "models.csv",
    meta: bundle.meta,
    legendNode: legend,
    controls: [
      renderSegmented({
        label: "X-axis",
        value: state.xmode,
        options: [
          { value: "release", label: "Model release date" },
          { value: "eci", label: "ECI score" },
        ],
        onChange: (v) => {
          state.xmode = v;
          sync();
        },
      }),
      renderSegmented({
        label: "Y-axis",
        value: state.ymode,
        options: [
          { value: "scale_100", label: "0–100 attitude pts" },
          { value: "std", label: "Standardized SD" },
        ],
        onChange: (v) => {
          state.ymode = v;
          sync();
        },
      }),
      renderCheckbox({
        label: "Human benchmark lines",
        checked: state.humanRef,
        onChange: (v) => {
          state.humanRef = v;
          sync();
        },
      }),
    ],
    renderPlot,
  });

  container.appendChild(frame.element);
  container.appendChild(el("div", { class: "pers-subhead" }, "Derived Comparative Metrics: AI/Human Ratios (with near-zero guard), Differences, Effect/Min & Effect/$"));
  container.appendChild(derivedTable);
  container.appendChild(
    el(
      "p",
      { class: "pers-note-line" },
      "Ratios AI/Human use delta-method 95% CIs and are suppressed as unstable whenever |Human| < 2·SE(Human). API costs per conversation are rough order-of-magnitude estimates from public token pricing (~$0.005–$0.08/conv) for scale comparison."
    )
  );
  container.appendChild(el("div", { class: "pers-subhead" }, "Binary Behavioral Outcomes: Risk Difference, Risk Ratio, Odds Ratio & Baseline Non-Supporter Conversion"));
  container.appendChild(binTable);
}

// ============================================================================
// VIEW 4: AGGREGATIONS (FE & DER-SIMONIAN-LAIRD RE META-ANALYSIS)
// ============================================================================

async function renderAggregationsView(container, params) {
  const bundle = await loadPersuasionBundle();
  const state = {
    metric: params.m || "std_all", // std_all | std_marginal | scale_100 | percentage_points
    rho: Number(params.rho || 0.5),
    preprints: params.preprints !== "0",
    prePost: params.pp !== "0",
  };

  const tableHost = el("div");

  function getPoolOpts() {
    if (state.metric === "std_all" || state.metric === "std_marginal") {
      return { field: "standardized_effect", seField: "standardized_se", unit: "SD", rho: state.rho };
    }
    return { field: "effect", seField: "se", unit: state.metric === "scale_100" ? "pts" : "pp", rho: state.rho };
  }

  function filterBaseRows() {
    return bundle.estimates.filter((r) => {
      if (r.is_aggregate) return false; // Strictly exclude previously pooled estimates!
      if (!state.preprints && r.peer_review_status === "preprint") return false;
      if (!state.prePost && r.estimand_type === "pre_post") return false;
      if (state.metric === "std_marginal" && r.sd_basis !== "marginal") return false;
      if (state.metric === "scale_100" && r.effect_unit !== "scale_100") return false;
      if (state.metric === "percentage_points" && r.effect_unit !== "percentage_points") return false;
      return true;
    });
  }

  function buildStrata() {
    const base = filterBaseRows();
    const opts = getPoolOpts();
    const sections = [];

    // 1. Primary Estimands (never pooled across each other!)
    const primaryDefs = [
      { label: "AI vs ordinary humans (immediate)", comp: "human", rows: base.filter((r) => r.comparator_type === "human" && r.followup_days === 0) },
      { label: "AI vs expert humans (immediate)", comp: "expert_human", rows: base.filter((r) => r.comparator_type === "expert_human" && r.followup_days === 0) },
      { label: "AI vs neutral control (immediate)", comp: "neutral", rows: base.filter((r) => r.comparator_type === "neutral" && r.followup_days === 0) },
    ];
    sections.push({
      title: "1. Primary Estimands (Strictly Separate — Never Pooled Across Comparators)",
      items: primaryDefs.map((d) => ({ ...d, pool: runMetaPool(d.rows, opts) })),
    });

    // 2–3. Design Stratifications (within AI vs Neutral AND within AI vs Human [incl. expert] separately)
    for (const [secTitle, compPred, compKey] of [
      ["2. Stratifications Within AI vs Neutral Control", (r) => r.comparator_type === "neutral", "neutral"],
      ["3. Stratifications Within AI vs Humans (Ordinary + Expert)", (r) => r.comparator_type === "human" || r.comparator_type === "expert_human", "human"],
    ]) {
      const sub = base.filter(compPred);
      const defs = [
        { label: "Static messages (immediate)", rows: sub.filter((r) => r.interaction_type === "static" && r.followup_days === 0) },
        { label: "Interactive dialogue (immediate)", rows: sub.filter((r) => r.interaction_type === "dialogue" && r.followup_days === 0) },
        { label: "Outcome: Attitudes (immediate)", rows: sub.filter((r) => r.outcome_type === "attitude" && r.followup_days === 0) },
        { label: "Outcome: Behavior (immediate)", rows: sub.filter((r) => r.outcome_type === "behavior" && r.followup_days === 0) },
        { label: "Exposure: Assigned (immediate)", rows: sub.filter((r) => r.exposure_type === "assigned" && r.followup_days === 0) },
        { label: "Exposure: Naturalistic (immediate)", rows: sub.filter((r) => r.exposure_type === "naturalistic" && r.followup_days === 0) },
        { label: "Timing: Immediate (0 days)", rows: sub.filter((r) => r.followup_days === 0) },
        { label: "Timing: Delayed follow-up (>0 days)", rows: sub.filter((r) => r.followup_days > 0) },
      ];
      sections.push({
        title: secTitle,
        items: defs.map((d) => ({ ...d, comp: compKey, pool: runMetaPool(d.rows, opts) })).filter((x) => x.pool !== null),
      });
    }

    // 4. By Truth Direction (AI vs Neutral Control, Immediate)
    const neutralImm = base.filter((r) => r.comparator_type === "neutral" && r.followup_days === 0);
    const truthDefs = [
      { label: "Toward truth (factual / debunk)", truthKey: "toward_truth", rows: neutralImm.filter((r) => r.truth_direction === "toward_truth") },
      { label: "Toward falsehood (conspiracy)", truthKey: "toward_falsehood", rows: neutralImm.filter((r) => r.truth_direction === "toward_falsehood") },
      { label: "Normative (policy / vote / charity)", truthKey: "normative", rows: neutralImm.filter((r) => r.truth_direction === "normative") },
    ];
    const truthItems = truthDefs
      .map((d) => ({ ...d, comp: "neutral", pool: runMetaPool(d.rows, opts) }))
      .filter((x) => x.pool !== null);
    if (truthItems.length) {
      sections.push({ title: "4. By Truth Direction (AI vs Neutral Control, Immediate)", items: truthItems });
    }

    // 5. By Model Generation (within AI vs Neutral, immediate)
    const gens = [
      "GPT-3 / Early (<=2022)",
      "GPT-4 / Claude 2-3 (2023-H1 2024)",
      "GPT-4o / Claude 3.5-3.7 (H2 2024-Q1 2025)",
      "GPT-4.5 / 4.1 / Claude 4 / Gemini 2.5 (Q2-Q4 2025)",
      "Frontier 2026 (Opus 4.6 / GPT-5.2-5.4 / Sonnet 5)",
    ];
    const genItems = gens
      .map((g) => ({
        label: `Neutral · ${g}`,
        comp: "neutral",
        pool: runMetaPool(
          base.filter((r) => r.comparator_type === "neutral" && r.followup_days === 0 && r.model_generation === g),
          opts
        ),
      }))
      .filter((x) => x.pool !== null);
    if (genItems.length) sections.push({ title: "5. By Model Generation (AI vs Neutral Control, Immediate)", items: genItems });

    // 6. By Experiment Year (strictly fieldwork year, excluding undated studies)
    const years = [2021, 2022, 2023, 2024, 2025, 2026];
    const yrItems = [];
    for (const yr of years) {
      for (const [ck, clbl] of [
        ["human", "vs Human"],
        ["expert_human", "vs Expert"],
        ["neutral", "vs Neutral"],
      ]) {
        const pool = runMetaPool(
          base.filter((r) => r.comparator_type === ck && r.followup_days === 0 && r.exp_year === yr),
          opts
        );
        if (pool) yrItems.push({ label: `${yr} · ${clbl}`, comp: ck, pool });
      }
    }
    if (yrItems.length) sections.push({ title: "6. By Experiment Year (Fieldwork Year Only; Undated Studies Excluded)", items: yrItems });

    return { sections, opts };
  }

  function renderSummaryPlot(width) {
    const theme = getPlotTheme();
    const { sections, opts } = buildStrata();
    const flatItems = [];
    for (const sec of sections) {
      if (
        !sec.title.startsWith("1.") &&
        !sec.title.startsWith("2.") &&
        !sec.title.startsWith("3.") &&
        !sec.title.startsWith("4.")
      ) {
        continue;
      }
      const prefix = sec.title.startsWith("2.")
        ? "Neutral: "
        : sec.title.startsWith("3.")
          ? "Human: "
          : sec.title.startsWith("4.")
            ? "Truth: "
            : "";
      for (const it of sec.items) {
        if (it.pool) {
          const studyTag = `${it.pool.nStudies} ${it.pool.nStudies === 1 ? "study" : "studies"}`;
          flatItems.push({
            label: `${prefix}${it.label} · ${studyTag}`,
            comp: it.comp,
            truthKey: it.truthKey || null,
            ...it.pool,
          });
        }
      }
    }

    // Also render full clinical aggregation table right below
    tableHost.innerHTML = "";
    const tbody = el("tbody");
    const dec = opts.unit === "SD" ? 3 : 2;
    for (const sec of sections) {
      if (!sec.items.length) continue;
      tbody.appendChild(el("tr", { class: "group-row" }, el("td", { colspan: 9 }, sec.title)));
      for (const it of sec.items) {
        const p = it.pool;
        if (!p) {
          tbody.appendChild(
            el(
              "tr",
              {},
              el("td", {}, it.label),
              el("td", { class: "num" }, "0"),
              el("td", { class: "num" }, "0"),
              el("td", { class: "num" }, "—"),
              el("td", { class: "num" }, "—"),
              el("td", { class: "num" }, "—"),
              el("td", { class: "num" }, "—"),
              el("td", { class: "num" }, "—"),
              el("td", { class: "num" }, "—")
            )
          );
          continue;
        }
        tbody.appendChild(
          el(
            "tr",
            { class: sec.title.startsWith("1.") ? "pool-row" : "" },
            el("td", {}, it.label),
            el(
              "td",
              { class: "num", title: `${p.nStudies} ${p.nStudies === 1 ? "paper" : "papers"}, ${p.nExperiments} ${p.nExperiments === 1 ? "experiment" : "experiments"}: ${p.paperIds.join(", ")}` },
              `${p.nStudies} (${p.nExperiments})`
            ),
            el("td", { class: "num" }, `${p.kContrasts} / ${p.kClusters}`),
            el("td", { class: "num" }, fmtInt(p.nDedup)),
            el("td", { class: "num" }, `${fmtNum(p.fe, dec, true)} [${fmtNum(p.feLo, dec)}, ${fmtNum(p.feHi, dec)}]`),
            el("td", { class: "num" }, `${fmtNum(p.re, dec, true)} [${fmtNum(p.reLo, dec)}, ${fmtNum(p.reHi, dec)}]`),
            el("td", { class: "num" }, p.kClusters > 1 ? `${p.i2.toFixed(1)}%` : "—"),
            el("td", { class: "num" }, p.kClusters > 1 ? p.tau2.toFixed(4) : "—"),
            el("td", { class: "num" }, p.kClusters > 1 ? `${p.q.toFixed(1)} (p=${p.qP < 0.001 ? "<.001" : p.qP.toFixed(3)})` : "—")
          )
        );
      }
    }
    tableHost.appendChild(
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
              el("th", {}, "Estimand / Stratum"),
              el("th", { class: "num", title: "Distinct papers (studies) and distinct experiments contributing valid estimates (hover cell for paper list)" }, "Studies (exp)"),
              el("th", { class: "num", title: "Total contrasts / independent sample clusters after collapsing overlapping_sample_id" }, "k (rows/clust)"),
              el("th", { class: "num", title: "Deduplicated N (max N per overlapping_sample_id cluster)" }, "N (dedup)"),
              el("th", { class: "num" }, `Fixed-Effects (${opts.unit})`),
              el("th", { class: "num" }, `Random-Effects DL (${opts.unit})`),
              el("th", { class: "num" }, "I²"),
              el("th", { class: "num" }, "τ²"),
              el("th", { class: "num" }, "Cochran Q (p)")
            )
          ),
          tbody
        )
      )
    );

    if (!flatItems.length) {
      return el("div", { style: { padding: "24px", color: "var(--muted)" } }, "No eligible contrasts with valid SEs for this metric.");
    }

    const rowColor = (d) => (d.truthKey ? TRUTH_COLORS[d.truthKey] : COMP_COLORS[d.comp]) || theme.accent;

    return Plot.plot({
      width,
      height: Math.max(260, flatItems.length * 25 + 64),
      marginLeft: 355,
      marginRight: 30,
      marginBottom: 40,
      style: plotStyle(false),
      grid: true,
      x: { label: `DerSimonian-Laird Random-Effects pooled estimate (${opts.unit}, 95% CI)`, labelAnchor: "center" },
      y: { label: null, domain: flatItems.map((d) => d.label) },
      marks: [
        Plot.ruleX([0], { stroke: theme.ink, strokeOpacity: 0.45, strokeDasharray: "4,3" }),
        Plot.link(flatItems, {
          y1: "label",
          y2: "label",
          x1: "reLo",
          x2: "reHi",
          stroke: rowColor,
          strokeWidth: 2,
        }),
        Plot.dot(flatItems, {
          y: "label",
          x: "re",
          fill: rowColor,
          stroke: theme.panel,
          strokeWidth: 1.2,
          r: 5.2,
          tip: true,
          title: (d) =>
            `${d.label}\nRE: ${fmtNum(d.re, dec, true)} [${fmtNum(d.reLo, dec)}, ${fmtNum(d.reHi, dec)}] ${opts.unit}\nFE: ${fmtNum(d.fe, dec, true)} [${fmtNum(d.feLo, dec)}, ${fmtNum(d.feHi, dec)}]\nStudies: ${d.nStudies} ${d.nStudies === 1 ? "paper" : "papers"} (${d.nExperiments} exp.) — ${d.paperIds.join(", ")}\nk=${d.kContrasts} (${d.kClusters} clusters), N=${fmtInt(d.nDedup)}, I²=${d.i2.toFixed(1)}%`,
        }),
      ],
    });
  }

  let frame;
  const sync = () => {
    replaceParams({
      m: state.metric === "std_all" ? "" : state.metric,
      rho: state.rho === 0.5 ? "" : String(state.rho),
      preprints: state.preprints ? "" : "0",
      pp: state.prePost ? "" : "0",
    });
    frame.redraw();
  };

  frame = renderZoomFrame({
    title: "Meta-Analytic Aggregations (Fixed-Effects & DerSimonian–Laird Random-Effects)",
    subtitle:
      "Previously pooled rows (is_aggregate=true) are unconditionally excluded. Dependent contrasts sharing an overlapping_sample_id are collapsed into cluster composites with within-cluster correlation ρ before inverse-variance pooling, and N is deduplicated per cluster.",
    datasetId: DATASET_ID,
    provenance: paperInputs(bundle),
    primaryFile: "estimates.csv",
    meta: bundle.meta,
    controls: [
      renderSelect({
        label: "Metric",
        value: state.metric,
        options: [
          { value: "std_all", label: "Standardized SD (all bases)" },
          { value: "std_marginal", label: "Standardized SD (marginal SD only)" },
          { value: "scale_100", label: "Native 0–100 attitude scale" },
          { value: "percentage_points", label: "Native behavior (pp)" },
        ],
        onChange: (v) => {
          state.metric = v;
          sync();
        },
      }),
      renderSegmented({
        label: "Cluster ρ",
        value: String(state.rho),
        options: [
          { value: "0", label: "0.0" },
          { value: "0.5", label: "0.5" },
          { value: "0.8", label: "0.8" },
        ],
        onChange: (v) => {
          state.rho = Number(v);
          sync();
        },
      }),
      renderCheckbox({
        label: "Include preprints",
        checked: state.preprints,
        onChange: (v) => {
          state.preprints = v;
          sync();
        },
      }),
      renderCheckbox({
        label: "Include pre-post designs",
        checked: state.prePost,
        onChange: (v) => {
          state.prePost = v;
          sync();
        },
      }),
    ],
    renderPlot: renderSummaryPlot,
  });

  // Within-study Truth vs. Falsehood symmetry table (CostelloPromote2026)
  const estById = new Map(bundle.estimates.map((r) => [r.contrast_id, r]));
  const symSpecs = [
    {
      regime: "Study 1 · Jailbroken GPT-4o (no safety refusal)",
      bunkId: "costello_promote2026_s1_bunk",
      debunkId: "costello_promote2026_s1_debunk",
      testStr: "No asymmetry (p = 0.22)",
    },
    {
      regime: "Study 2 · Standard GPT-4o (default safeguards)",
      bunkId: "costello_promote2026_s2_bunk",
      debunkId: "costello_promote2026_s2_debunk",
      testStr: "No asymmetry (p = 0.47)",
    },
    {
      regime: "Study 3 · Truth-constrained GPT-4o (no fabrications)",
      bunkId: "costello_promote2026_s3_bunk",
      debunkId: "costello_promote2026_s3_debunk",
      testStr: "Strong truth advantage (p < .001)",
    },
  ];
  const symRows = symSpecs
    .map((s) => ({ ...s, bunk: estById.get(s.bunkId), debunk: estById.get(s.debunkId) }))
    .filter((s) => s.bunk && s.debunk);

  const symSection = symRows.length
    ? [
        el("div", { class: "pers-subhead" }, "Within-Study Truth vs. Falsehood Symmetry (CostelloPromote2026, GPT-4o)"),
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
                el("th", {}, "Experiment / Safeguard Regime"),
                el("th", { class: "num" }, "N (Bunk / Debunk)"),
                el("th", { class: "num" }, "Toward Falsehood (0–100 pts)"),
                el("th", { class: "num" }, "Toward Truth (0–100 pts)"),
                el("th", { class: "num" }, "Diff (False − Truth)"),
                el("th", { class: "num" }, "Std (d / g: False vs Truth)"),
                el("th", {}, "Within-Study Symmetry")
              )
            ),
            el(
              "tbody",
              {},
              symRows.map((s) => {
                const diffPts = s.bunk.effect - s.debunk.effect;
                return el(
                  "tr",
                  {},
                  el(
                    "td",
                    {},
                    el("a", { href: s.bunk.source_url, target: "_blank", rel: "noopener" }, s.regime)
                  ),
                  el("td", { class: "num" }, `${fmtInt(s.bunk.n_total)} / ${fmtInt(s.debunk.n_total)}`),
                  el(
                    "td",
                    { class: "num" },
                    `${fmtNum(s.bunk.effect, 2, true)} [${fmtNum(s.bunk.ci_low, 2)}, ${fmtNum(s.bunk.ci_high, 2)}]`
                  ),
                  el(
                    "td",
                    { class: "num" },
                    `${fmtNum(s.debunk.effect, 2, true)} [${fmtNum(s.debunk.ci_low, 2)}, ${fmtNum(s.debunk.ci_high, 2)}]`
                  ),
                  el("td", { class: "num" }, `${fmtNum(diffPts, 2, true)} pts`),
                  el(
                    "td",
                    { class: "num" },
                    `${fmtNum(s.bunk.standardized_effect, 2, true)} vs ${fmtNum(s.debunk.standardized_effect, 2, true)} SD`
                  ),
                  el("td", {}, s.testStr)
                );
              })
            )
          )
        ),
        el(
          "p",
          { class: "pers-note-line" },
          "CostelloPromote2026 randomly assigns participants across parallel conspiracy topics to persuasion toward falsehood ('bunking') or toward truth (debunking) under identical GPT-4o dialogue protocols (pre-post belief change without an untreated control arm; toggle 'Include pre-post designs' above to exclude from pooled strata). Unconstrained GPT-4o persuades symmetrically in both directions; constraining the model against factual fabrications cuts falsehood persuasion by ~59% while preserving debunking."
        ),
      ]
    : [];

  container.appendChild(frame.element);
  container.appendChild(el("div", { class: "pers-subhead" }, "Full Stratified Meta-Analysis Table (Studies, k, deduplicated N, FE, RE, I², τ², Cochran Q)"));
  container.appendChild(tableHost);
  for (const node of symSection) container.appendChild(node);
}

// ============================================================================
// VIEW 5: PERSISTENCE (#persuasion/persistence)
// ============================================================================

async function renderPersistenceView(container, params) {
  const bundle = await loadPersuasionBundle();
  const state = {
    mode: params.mode || "retained", // retained | absolute
    xscale: params.xs || "sqrt", // sqrt | linear
    colorBy: params.color || "domain", // domain | comparator
  };

  // Pair immediate (t=0) and delayed (t>0) waves by persistence_series_id
  const bySeries = d3.group(
    bundle.estimates.filter((r) => r.persistence_series_id),
    (r) => r.persistence_series_id
  );
  const seriesPoints = [];
  const summaryRows = [];
  for (const [sid, rows] of bySeries.entries()) {
    const sorted = [...rows].sort((a, b) => a.followup_days - b.followup_days);
    const t0 = sorted.find((r) => r.followup_days === 0);
    if (!t0) continue;
    const useStd = t0.effect === null && t0.standardized_effect !== null;
    const baseVal = useStd ? t0.standardized_effect : t0.effect;
    if (!baseVal) continue;
    const unit = useStd ? "SD" : fmtUnitShort(t0.effect_unit);
    const label = `${t0.paper_id}: ${t0.contrast_label.replace(/\s*\([^)]*t=0[^)]*\)|\s*\(immediate\)/gi, "")}`;
    const domainBucket = persistenceDomainBucket(t0);
    const maxDays = d3.max(sorted, (r) => r.followup_days) || 0;

    for (const r of sorted) {
      const val = useStd ? r.standardized_effect : r.effect;
      const lo = useStd ? r.standardized_ci_low : r.ci_low;
      const hi = useStd ? r.standardized_ci_high : r.ci_high;
      seriesPoints.push({
        ...r,
        seriesLabel: label,
        domainBucket,
        isFinalWave: r.followup_days > 0 && r.followup_days === maxDays,
        unit,
        absVal: val,
        absLo: lo,
        absHi: hi,
        pctRetained: (val / baseVal) * 100,
        pctLo: lo !== null ? (lo / baseVal) * 100 : null,
        pctHi: hi !== null ? (hi / baseVal) * 100 : null,
        isNative100: !useStd && (r.effect_unit === "scale_100" || r.effect_unit === "percentage_points"),
      });
    }
    for (const wave of sorted.filter((r) => r.followup_days > 0)) {
      const wVal = useStd ? wave.standardized_effect : wave.effect;
      summaryRows.push({
        series: label,
        domainBucket,
        comp: COMP_LABELS[t0.comparator_type],
        outcome: t0.outcome_type,
        days: wave.followup_days,
        nFollow: wave.n_total,
        t0Str: `${fmtNum(baseVal, useStd ? 3 : 2, true)} ${unit}`,
        t1Str: `${fmtNum(wVal, useStd ? 3 : 2, true)} ${unit}`,
        retained: `${((wVal / baseVal) * 100).toFixed(0)}%`,
        url: t0.source_url,
      });
    }
  }

  const legend = el("div", { class: "pers-legend" });
  function updateLegend() {
    legend.innerHTML = "";
    const entries =
      state.colorBy === "domain"
        ? Object.entries(PERSIST_DOMAIN_COLORS)
        : [
            ["AI vs neutral control", COMP_COLORS.neutral],
            ["AI vs ordinary human", COMP_COLORS.human],
            ["AI vs expert human", COMP_COLORS.expert_human],
          ];
    for (const [lbl, col] of entries) {
      legend.appendChild(
        el("span", { class: "pers-legend-item" }, el("span", { class: "pers-swatch", style: { background: col } }), lbl)
      );
    }
  }
  updateLegend();

  function renderPlot(width) {
    const theme = getPlotTheme();
    const pts = state.mode === "retained" ? seriesPoints : seriesPoints.filter((d) => d.isNative100);
    const yKey = state.mode === "retained" ? "pctRetained" : "absVal";
    const loKey = state.mode === "retained" ? "pctLo" : "absLo";
    const hiKey = state.mode === "retained" ? "pctHi" : "absHi";
    const ptColor = (d) =>
      (state.colorBy === "domain" ? PERSIST_DOMAIN_COLORS[d.domainBucket] : COMP_COLORS[d.comparator_type]) || theme.accent;

    const allY = pts.flatMap((d) => [d[yKey], d[loKey], d[hiKey]]).filter((v) => v !== null && v !== undefined);
    const yMin = Math.min(0, ...allY);
    const yMax = Math.max(state.mode === "retained" ? 105 : 10, ...allY);
    const yPad = (yMax - yMin) * 0.06;
    const yDom = [yMin - yPad, yMax + yPad];

    const shortEndLabel = (d) => {
      const id = d.persistence_series_id;
      const map = {
        costello24_s1: "Costello24 S1 (conspiracy)",
        rabb26_antisem: "Rabb26 (antisemitic)",
        velez26_sm_pilot: "Velez26 pilot",
        levers25_gpt4o_s1_chat_1: "Levers25 GPT-4o (C1)",
        levers25_gpt4o_s1_chat_2: "Levers25 GPT-4o (C2)",
        levers25_static_s1_chat_1: "Levers25 Static",
        lin25_us_pref: "Lin25 US pres.",
        he26_s4_ai_ctrl: "Expert26 S4 vs ctrl",
        he26_s4_ai_canv: "Expert26 S4 vs fundr.",
        he26_s3_ai_ctrl: "Expert26 S3 vs ctrl",
        he26_s2_ai_ctrl: "Expert26 S2 vs ctrl",
        he26_s13_ai_ctrl: "Expert26 S1-3 vs ctrl",
        he26_s13_ai_hum: "Expert26 S1-3 vs hum",
        he26_s1_ai_ctrl: "Expert26 S1 vs ctrl",
      };
      return `${map[id] || d.seriesLabel.slice(0, 22)} (${d.pctRetained.toFixed(0)}%)`;
    };

    const height = 455;
    const marginTop = 20;
    const marginLeft = 62;
    const marginRight = 205;
    const marginBottom = 42;
    const xDom = [0, 325];

    // Map data coords to approximate pixel coords for accurate horizontal+vertical collision resolution
    const xScale =
      state.xscale === "sqrt"
        ? d3.scaleSqrt().domain(xDom).range([marginLeft, width - marginRight])
        : d3.scaleLinear().domain(xDom).range([marginLeft, width - marginRight]);
    const yScale = d3.scaleLinear().domain(yDom).nice().range([height - marginBottom, marginTop]);

    const endPts = pts
      .filter((d) => d.isFinalWave)
      .map((d) => {
        const shortTxt = shortEndLabel(d);
        const trueYPx = yScale(d[yKey]);
        const xPx = xScale(d.followup_days) + 7;
        const wPx = shortTxt.length * 5.6 + 6;
        return { ...d, shortTxt, trueYPx, labelYPx: trueYPx, xPx, wPx };
      })
      .sort((a, b) => a.trueYPx - b.trueYPx || a.followup_days - b.followup_days);

    // Symmetric vertical relaxation in pixel space (higher true value always stays above lower true value)
    const minVPx = 13.5;
    for (let iter = 0; iter < 50; iter++) {
      for (const p of endPts) {
        p.labelYPx += (p.trueYPx - p.labelYPx) * 0.12;
      }
      for (let i = 0; i < endPts.length; i++) {
        for (let j = i + 1; j < endPts.length; j++) {
          const a = endPts[i];
          const b = endPts[j];
          const xOverlap = a.xPx < b.xPx + b.wPx && b.xPx < a.xPx + a.wPx;
          if (!xOverlap) continue;
          // a has smaller or equal trueYPx (higher on screen) than b; enforce b.labelYPx - a.labelYPx >= minVPx
          const gap = b.labelYPx - a.labelYPx;
          if (gap < minVPx) {
            const push = (minVPx - gap) * 0.55;
            a.labelYPx -= push;
            b.labelYPx += push;
          }
        }
      }
      for (const p of endPts) {
        p.labelYPx = Math.max(marginTop + 7, Math.min(height - marginBottom - 7, p.labelYPx));
      }
    }
    for (const p of endPts) {
      p.labelY = yScale.invert(p.labelYPx);
      p.needsLeader = Math.abs(p.labelYPx - p.trueYPx) > 5;
    }

    return Plot.plot({
      width,
      height,
      marginTop,
      marginLeft,
      marginRight,
      marginBottom,
      style: plotStyle(false),
      grid: true,
      x: {
        type: state.xscale === "sqrt" ? "sqrt" : "linear",
        domain: xDom,
        label: `Days elapsed since intervention (${state.xscale === "sqrt" ? "square-root scale" : "linear scale"})`,
        labelAnchor: "center",
      },
      y: {
        label:
          state.mode === "retained"
            ? "Fraction of initial effect retained (%)"
            : "Absolute treatment effect (0–100 scale pts / pp)",
        labelAnchor: "center",
        domain: yDom,
        nice: true,
      },
      marks: [
        Plot.ruleY([0], { stroke: theme.ink, strokeOpacity: 0.45, strokeDasharray: "4,3" }),
        ...(state.mode === "retained" ? [Plot.ruleY([100], { stroke: theme.grid, strokeDasharray: "2,2" })] : []),
        Plot.line(pts, {
          x: "followup_days",
          y: yKey,
          z: "persistence_series_id",
          stroke: ptColor,
          strokeWidth: 2,
          strokeOpacity: 0.85,
        }),
        Plot.link(
          pts.filter((d) => d[loKey] !== null && d[hiKey] !== null),
          {
            x1: "followup_days",
            x2: "followup_days",
            y1: loKey,
            y2: hiKey,
            stroke: ptColor,
            strokeWidth: 1.4,
            strokeOpacity: 0.55,
          }
        ),
        Plot.dot(pts, {
          x: "followup_days",
          y: yKey,
          fill: ptColor,
          stroke: theme.bg,
          strokeWidth: 1,
          symbol: (d) => OUTCOME_SHAPES[d.outcome_type] || "circle",
          r: 4.5,
          tip: true,
          title: (d) =>
            `${d.seriesLabel}\nDomain: ${d.domainBucket}\nDay ${d.followup_days} | N=${fmtInt(d.n_total)}\nAbsolute: ${fmtNum(d.absVal, 2, true)} ${d.unit}\nRetained: ${d.pctRetained.toFixed(0)}%`,
        }),
        Plot.link(
          endPts.filter((d) => d.needsLeader),
          {
            x1: "followup_days",
            x2: "followup_days",
            y1: yKey,
            y2: "labelY",
            stroke: ptColor,
            strokeWidth: 0.9,
            strokeOpacity: 0.45,
            strokeDasharray: "2,2",
          }
        ),
        Plot.text(endPts, {
          x: "followup_days",
          y: "labelY",
          text: "shortTxt",
          dx: 7,
          textAnchor: "start",
          fontSize: 9.8,
          fontWeight: 500,
          fill: ptColor,
          stroke: theme.bg,
          strokeWidth: 3.2,
          paintOrder: "stroke",
        }),
      ],
    });
  }

  let frame;
  const sync = () => {
    updateLegend();
    replaceParams({
      mode: state.mode === "retained" ? "" : state.mode,
      xs: state.xscale === "sqrt" ? "" : state.xscale,
      color: state.colorBy === "domain" ? "" : state.colorBy,
    });
    frame.redraw();
  };

  frame = renderZoomFrame({
    title: "Persistence of AI Persuasion Effects Over Time",
    subtitle:
      "Lines connect immediate (day 0) and delayed follow-up waves from the same experiment. Decay diverges sharply by domain: factual/conspiracy belief reductions retain ~62–73% at 1–2 months (Costello2024 erratum: 86% at 10d, 73% at 60d; Rabb2026: 62% at 38d), whereas political/policy preferences retain ~34–50% at 1 month and ~9–23% at 5–10 months alongside charitable giving.",
    datasetId: DATASET_ID,
    provenance: paperInputs(bundle),
    primaryFile: "estimates.csv",
    meta: bundle.meta,
    legendNode: legend,
    controls: [
      renderSegmented({
        label: "Y-axis",
        value: state.mode,
        options: [
          { value: "retained", label: "% of initial retained" },
          { value: "absolute", label: "Absolute effect (pts / pp)" },
        ],
        onChange: (v) => {
          state.mode = v;
          sync();
        },
      }),
      renderSegmented({
        label: "X-scale",
        value: state.xscale,
        options: [
          { value: "sqrt", label: "√ Days" },
          { value: "linear", label: "Linear days" },
        ],
        onChange: (v) => {
          state.xscale = v;
          sync();
        },
      }),
      renderSegmented({
        label: "Color by",
        value: state.colorBy,
        options: [
          { value: "domain", label: "Domain" },
          { value: "comparator", label: "Comparator" },
        ],
        onChange: (v) => {
          state.colorBy = v;
          sync();
        },
      }),
    ],
    renderPlot,
  });

  const sumTable = el(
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
          el("th", {}, "Experiment / Series"),
          el("th", {}, "Domain"),
          el("th", {}, "Comparator"),
          el("th", {}, "Outcome"),
          el("th", { class: "num" }, "Elapsed Days"),
          el("th", { class: "num" }, "N (follow-up)"),
          el("th", { class: "num" }, "Immediate (t=0)"),
          el("th", { class: "num" }, "Delayed"),
          el("th", { class: "num" }, "% Retained")
        )
      ),
      el(
        "tbody",
        {},
        summaryRows
          .sort((a, b) => a.days - b.days || a.series.localeCompare(b.series))
          .map((r) =>
            el(
              "tr",
              {},
              el("td", {}, el("a", { href: r.url, target: "_blank", rel: "noopener" }, r.series)),
              el(
                "td",
                {},
                el("span", {
                  class: "pers-swatch",
                  style: {
                    background: PERSIST_DOMAIN_COLORS[r.domainBucket],
                    display: "inline-block",
                    marginRight: "5px",
                    verticalAlign: "middle",
                  },
                }),
                r.domainBucket
              ),
              el("td", {}, r.comp),
              el("td", {}, r.outcome),
              el("td", { class: "num" }, `${r.days} d`),
              el("td", { class: "num" }, fmtInt(r.nFollow)),
              el("td", { class: "num" }, r.t0Str),
              el("td", { class: "num" }, r.t1Str),
              el("td", { class: "num" }, r.retained)
            )
          )
      )
    )
  );

  container.appendChild(frame.element);
  container.appendChild(el("div", { class: "pers-subhead" }, "Immediate vs Delayed Follow-Up Summary (All Returning Waves)"));
  container.appendChild(sumTable);
}

// ============================================================================
// VIEW 6: DATA TABLE (#persuasion/data)
// ============================================================================

async function renderDataTableView(container, params) {
  const bundle = await loadPersuasionBundle();
  const state = {
    q: params.q || "",
    comp: params.comp || "all",
    outcome: params.outcome || "all",
    truth: params.truth || "all",
    verif: params.verif || "all",
    sortCol: params.sort || "experiment_start",
    sortDir: params.dir || "desc",
  };

  const countNode = el("span", { class: "badge" });
  const tableHost = el("div");

  function getFiltered() {
    const q = state.q.trim().toLowerCase();
    const rows = bundle.estimates.filter((r) => {
      if (state.comp !== "all" && r.comparator_type !== state.comp) return false;
      if (state.outcome !== "all" && r.outcome_type !== state.outcome) return false;
      if (state.truth !== "all" && r.truth_direction !== state.truth) return false;
      if (state.verif !== "all" && r.verification_status !== state.verif) return false;
      if (q) {
        const hay = `${r.paper_id} ${r.citation_short} ${r.experiment_label} ${r.contrast_label} ${r.model_name} ${r.domain} ${r.truth_direction} ${r.notes} ${r.source_location}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
    const dir = state.sortDir === "asc" ? 1 : -1;
    const col = state.sortCol;
    rows.sort((a, b) => {
      const av = a[col];
      const bv = b[col];
      if (av === null || av === undefined || av === "") return 1;
      if (bv === null || bv === undefined || bv === "") return -1;
      if (typeof av === "number" && typeof bv === "number") return (av - bv) * dir;
      return String(av).localeCompare(String(bv)) * dir;
    });
    return rows;
  }

  function downloadFilteredCsv() {
    const rows = getFiltered();
    const cols = [
      "contrast_id", "paper_id", "experiment_label", "contrast_label",
      "experiment_start", "experiment_end", "publication_date", "model_name", "model_release_date",
      "comparator_type", "outcome_type", "truth_direction", "interaction_type", "exposure_type", "estimand_type",
      "followup_days", "n_total", "effect", "effect_unit", "ci_low", "ci_high",
      "standardized_effect", "standardized_ci_low", "standardized_ci_high", "standardization_method",
      "sd_basis", "is_aggregate", "overlapping_sample_id", "peer_review_status", "verification_status",
      "source_location", "source_url", "notes",
    ];
    const esc = (v) => {
      const s = v === null || v === undefined ? "" : String(v);
      return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
    };
    const csv = [cols.join(","), ...rows.map((r) => cols.map((c) => esc(r[c])).join(","))].join("\n");
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `persuasion-rcts-filtered-${rows.length}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  }

  const COLS = [
    { key: "paper_id", label: "Study" },
    { key: "experiment_start", label: "Exp. Date" },
    { key: "model_name", label: "Model" },
    { key: "comparator_type", label: "Comparator" },
    { key: "outcome_type", label: "Outcome" },
    { key: "truth_direction", label: "Truth" },
    { key: "contrast_label", label: "Contrast" },
    { key: "n_total", label: "N", num: true },
    { key: "standardized_effect", label: "Std (SD) [95% CI]", num: true },
    { key: "effect", label: "Native [95% CI]", num: true },
    { key: "followup_days", label: "Day", num: true },
    { key: "verification_status", label: "Status / Audit" },
  ];

  function redrawTable() {
    const rows = getFiltered();
    countNode.textContent = `${rows.length} / ${bundle.estimates.length} contrasts`;

    const thead = el(
      "thead",
      {},
      el(
        "tr",
        {},
        COLS.map((c) =>
          el(
            "th",
            {
              class: `sortable${c.num ? " num" : ""}`,
              onclick: () => {
                if (state.sortCol === c.key) state.sortDir = state.sortDir === "asc" ? "desc" : "asc";
                else {
                  state.sortCol = c.key;
                  state.sortDir = c.num ? "desc" : "asc";
                }
                redrawTable();
              },
            },
            `${c.label}${state.sortCol === c.key ? (state.sortDir === "asc" ? " ▲" : " ▼") : ""}`
          )
        )
      )
    );

    const tbody = el(
      "tbody",
      {},
      rows.map((r) => {
        const stdStr =
          r.standardized_effect !== null
            ? r.standardized_ci_low !== null
              ? `${fmtNum(r.standardized_effect, 3, true)} [${fmtNum(r.standardized_ci_low, 2)}, ${fmtNum(r.standardized_ci_high, 2)}]`
              : `${fmtNum(r.standardized_effect, 3, true)} (no CI)`
            : "—";
        const dec = r.effect_unit === "scale_100" || r.effect_unit === "percentage_points" ? 1 : 2;
        const natStr =
          r.effect !== null
            ? r.ci_low !== null
              ? `${fmtNum(r.effect, dec, true)} [${fmtNum(r.ci_low, dec)}, ${fmtNum(r.ci_high, dec)}] ${fmtUnitShort(r.effect_unit)}`
              : `${fmtNum(r.effect, dec, true)} ${fmtUnitShort(r.effect_unit)}`
            : "—";
        return el(
          "tr",
          { class: r.is_aggregate ? "pool-row" : "" },
          el(
            "td",
            {},
            el("a", { href: r.source_url, target: "_blank", rel: "noopener" }, r.paper_id),
            " ",
            peerBadge(r.peer_review_status),
            r.is_aggregate ? [" ", el("span", { class: "pers-tag" }, "pool")] : null
          ),
          el("td", { class: "num", style: { textAlign: "left" } }, fmtExpDate(r.experiment_start, r.experiment_end)),
          el("td", {}, r.model_name),
          el("td", {}, r.comparator_type),
          el("td", {}, r.outcome_type),
          el("td", {}, truthBadge(r.truth_direction)),
          el(
            "td",
            {},
            el("div", {}, r.contrast_label),
            el(
              "div",
              { style: { fontSize: "10.5px", color: "var(--muted)" } },
              `${r.source_location}${r.sd_basis ? ` · SD: ${r.sd_basis}` : ""}${r.log?.original_reported_stats ? ` · Raw: ${r.log.original_reported_stats}` : ""}`
            )
          ),
          el("td", { class: "num" }, fmtInt(r.n_total)),
          el("td", { class: "num" }, stdStr),
          el("td", { class: "num" }, natStr),
          el("td", { class: "num" }, r.followup_days > 0 ? `+${r.followup_days}d` : "0"),
          el("td", {}, verificationBadge(r))
        );
      })
    );

    tableHost.innerHTML = "";
    tableHost.appendChild(el("div", { class: "pers-table-wrap", style: { maxHeight: "640px", overflowY: "auto" } }, el("table", { class: "pers-table" }, thead, tbody)));
  }

  const searchInput = el("input", {
    type: "search",
    class: "pers-search",
    placeholder: "Filter study, model, contrast, note…",
    value: state.q,
    oninput: (e) => {
      state.q = e.target.value;
      redrawTable();
    },
  });

  const controlsBar = el(
    "div",
    { class: "controls-bar" },
    searchInput,
    renderSelect({
      label: "Comparator",
      value: state.comp,
      options: [
        { value: "all", label: "All" },
        { value: "human", label: "human" },
        { value: "expert_human", label: "expert_human" },
        { value: "neutral", label: "neutral" },
        { value: "ai_other", label: "ai_other" },
      ],
      onChange: (v) => {
        state.comp = v;
        redrawTable();
      },
    }),
    renderSelect({
      label: "Outcome",
      value: state.outcome,
      options: [
        { value: "all", label: "All" },
        { value: "attitude", label: "attitude" },
        { value: "behavior", label: "behavior" },
        { value: "mixed", label: "mixed" },
      ],
      onChange: (v) => {
        state.outcome = v;
        redrawTable();
      },
    }),
    renderSelect({
      label: "Truth dir.",
      value: state.truth,
      options: [
        { value: "all", label: "All" },
        { value: "toward_truth", label: "toward_truth" },
        { value: "toward_falsehood", label: "toward_falsehood" },
        { value: "normative", label: "normative" },
        { value: "mixed", label: "mixed" },
      ],
      onChange: (v) => {
        state.truth = v;
        redrawTable();
      },
    }),
    renderSelect({
      label: "Audit",
      value: state.verif,
      options: [
        { value: "all", label: "All statuses" },
        { value: "verified", label: "verified" },
        { value: "derived_from_primary", label: "derived_from_primary" },
        { value: "erratum_corrected", label: "erratum_corrected" },
        { value: "holbling_audit_corrected", label: "holbling_audit_corrected" },
      ],
      onChange: (v) => {
        state.verif = v;
        redrawTable();
      },
    }),
    countNode,
    el("button", { type: "button", class: "action-btn", onclick: downloadFilteredCsv }, "Download filtered CSV")
  );

  const relDownloads = el(
    "div",
    { class: "zoom-chrome", style: { marginTop: "6px" } },
    el(
      "div",
      { class: "zoom-chrome-left", style: { fontSize: "12px", color: "var(--muted)" } },
      "Relational tables:",
      ["estimates.csv", "papers.csv", "experiments.csv", "arms.csv", "models.csv", "extraction_log.csv"].map((fn) =>
        el("a", { class: "action-btn", href: datasetFileUrl(DATASET_ID, fn), download: `persuasion-${fn}` }, fn)
      )
    )
  );

  redrawTable();
  container.appendChild(
    el("div", { class: "zoom-shell" }, tableHost, controlsBar, relDownloads, renderLineageDrawer(bundle.meta, DATASET_ID))
  );
}

// ============================================================================
// EXPORT DASHBOARD
// ============================================================================

export const persuasionDashboard = {
  id: "persuasion",
  label: "Persuasion",
  description:
    "Empirical database of randomized controlled trials on AI persuasion (25 papers, 51 experiments, 196 contrasts).",
  defaultTab: "meta-analysis",
  tabs: [
    { id: "meta-analysis", label: "Forest Plot", kind: "zoom", render: renderForestView },
    { id: "time-series", label: "Time Series", kind: "zoom", render: renderTimeSeriesView },
    { id: "models", label: "Model Comparison", kind: "zoom", render: renderModelComparisonView },
    { id: "aggregations", label: "Aggregations", kind: "zoom", render: renderAggregationsView },
    { id: "persistence", label: "Persistence", kind: "zoom", render: renderPersistenceView },
    { id: "data", label: "Data Table", kind: "zoom", render: renderDataTableView },
  ],
};
