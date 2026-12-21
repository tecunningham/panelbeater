/**
 * Canonical visual language for panelbeater (see STYLE.md):
 * - Fixed hex colors per AI lab across all dashboards
 * - Fixed domain/area palette
 * - Observable Plot shared theme helper & upward-reading y-axis defaults
 */

export const REPO_SLUG = "tecunningham/panelbeater";
export const REPO_GITHUB_URL = `https://github.com/${REPO_SLUG}`;
export const REPO_BRANCH = "main";

/** Fixed canonical hex color per lab (tested for contrast on light and dark backgrounds). */
export const LAB_COLORS = Object.freeze({
  "OpenAI": "#10a37f",
  "Anthropic": "#d96b27",
  "Google DeepMind": "#2563eb",
  "Meta AI": "#0891b2",
  "xAI": "#7c3aed",
  "DeepSeek": "#dc2626",
  "Mistral AI": "#ca8a04",
  "Alibaba": "#e11d48",
  "Moonshot": "#0d9488",
  "Microsoft": "#4f46e5",
  "Z.ai (Zhipu AI)": "#65a30d",
  "Other": "#6b7280",
});

export const LAB_ALIASES = Object.freeze({
  "OpenAI": "OpenAI",
  "Anthropic": "Anthropic",
  "Google": "Google DeepMind",
  "Google DeepMind": "Google DeepMind",
  "DeepMind": "Google DeepMind",
  "Meta": "Meta AI",
  "Meta AI": "Meta AI",
  "xAI": "xAI",
  "DeepSeek": "DeepSeek",
  "Mistral": "Mistral AI",
  "Mistral AI": "Mistral AI",
  "Alibaba": "Alibaba",
  "Qwen": "Alibaba",
  "Moonshot": "Moonshot",
  "Microsoft": "Microsoft",
  "Zhipu": "Z.ai (Zhipu AI)",
  "Z.ai (Zhipu AI)": "Z.ai (Zhipu AI)",
});

export const PRIMARY_LABS = Object.freeze([
  "OpenAI",
  "Anthropic",
  "Google DeepMind",
  "xAI",
  "Meta AI",
  "DeepSeek",
]);

export const AREA_COLORS = Object.freeze({
  "Math": "#2563eb",
  "Software engineering": "#0f766e",
  "Agents & computer use": "#7c3aed",
  "Science": "#d97706",
  "Reasoning & games": "#db2777",
  "Multimodal": "#0891b2",
  "General": "#475569",
});

export const SERIES_COLORS = Object.freeze({
  primary: "#2452c7",
  ai: "#dc2626",
  aiAssisted: "#f59e0b",
  human: "#64748b",
  secondary: "#0f766e",
  tertiary: "#7c3aed",
  frontier: "#111827",
});

export function normalizeLab(raw) {
  if (!raw) return "Other";
  const key = String(raw).trim();
  return LAB_ALIASES[key] || (LAB_COLORS[key] ? key : key);
}

export function getLabColor(raw) {
  const lab = normalizeLab(raw);
  return LAB_COLORS[lab] || LAB_COLORS.Other;
}

export function labSlug(lab) {
  return normalizeLab(lab).toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
}

export function cssVar(name) {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
}

export function getPlotTheme() {
  const bg = cssVar("--panel") || "#ffffff";
  return {
    bg,
    panel: bg,
    ink: cssVar("--ink") || "#1d2433",
    muted: cssVar("--muted") || "#5d6577",
    grid: cssVar("--grid") || "#e3e5ea",
    line: cssVar("--line") || "#d4d7de",
    accent: cssVar("--accent") || "#2452c7",
    fontSans: cssVar("--font-sans") || "system-ui, sans-serif",
    fontMono: cssVar("--font-mono") || "monospace",
  };
}

/** Standard Observable Plot style block for uniform clinical rendering. */
export function plotStyle(compact = false) {
  const t = getPlotTheme();
  return {
    background: "transparent",
    color: t.ink,
    fontFamily: t.fontSans,
    fontSize: compact ? "9.5px" : "11px",
    overflow: "visible",
  };
}

/** Default axis label anchors: centered x-axis and upward-reading rotated y-axis (see STYLE.md). */
export const X_AXIS_DEFAULTS = Object.freeze({
  labelAnchor: "center",
});

export const Y_AXIS_DEFAULTS = Object.freeze({
  labelAnchor: "center",
});

export function parseQuarterToDate(qstr) {
  const m = /^(\d{4})-Q([1-4])$/.exec(String(qstr || "").trim());
  if (!m) return null;
  const year = Number(m[1]);
  const month = (Number(m[2]) - 1) * 3 + 1; // mid-quarter approximation
  return new Date(Date.UTC(year, month, 15));
}

export function clampProb(p, eps = 0.005) {
  return Math.min(1 - eps, Math.max(eps, p));
}

export function logit(p, eps = 0.005) {
  const c = clampProb(p, eps);
  return Math.log(c / (1 - c));
}

export function invLogit(x) {
  return 1 / (1 + Math.exp(-x));
}

export const LOGIT_PCT_STOPS = Object.freeze([0.01, 0.05, 0.1, 0.25, 0.5, 0.75, 0.9, 0.95, 0.99]);
export const LOGIT_PCT_STOPS_COMPACT = Object.freeze([0.01, 0.1, 0.5, 0.9, 0.99]);

export function logitTicks(compact = false, minY = -Infinity, maxY = Infinity) {
  const stops = compact ? LOGIT_PCT_STOPS_COMPACT : LOGIT_PCT_STOPS;
  return stops.map((p) => logit(p)).filter((v) => v >= minY - 0.15 && v <= maxY + 0.15);
}

export function fmtLogitPct(x) {
  const pct = invLogit(x) * 100;
  if (pct < 1 || pct > 99) return `${pct.toFixed(1)}%`;
  return `${Math.round(pct)}%`;
}

const LOGIT_FIT_STOPS = [0.001, 0.002, 0.005, 0.01, 0.02, 0.05, 0.1, 0.2, 0.3, 0.5, 0.7, 0.8, 0.9, 0.95, 0.98, 0.99, 0.995, 0.998, 0.999];

/**
 * Logit y-axis fitted to the data: `ps` are shares on 0-1. Returns { y(p), domain, ticks, fmt } where
 * y maps a share to its logit, ticks sit at round percentages and fmt labels a tick with the raw
 * percentage. Shares of exactly 0 or 1 have no finite logit: they are drawn at `eps` / 1 - eps,
 * which is 0.5% unless the data come closer to the bound than that (then half that distance).
 */
export function logitAxis(ps, { compact = false } = {}) {
  const inside = ps.filter((p) => p > 0 && p < 1);
  const eps = Math.min(0.005, ...inside.map((p) => Math.min(p, 1 - p) / 2));
  const y = (p) => logit(p, eps);
  const ys = ps.filter(Number.isFinite).map(y);
  let lo = Math.min(...ys);
  let hi = Math.max(...ys);
  const pad = Math.max(0.12, (hi - lo) * 0.07);
  lo -= pad;
  hi += pad;
  const want = compact ? 4 : 7;
  let ticks = LOGIT_FIT_STOPS.filter((p) => y(p) >= lo && y(p) <= hi);
  if (ticks.length < 3) {
    // narrow range: round percentages at the coarsest step that still gives three ticks
    const [pl, ph] = [invLogit(lo), invLogit(hi)];
    for (const step of [0.1, 0.05, 0.02, 0.01, 0.005, 0.002, 0.001, 0.0005, 0.0002, 0.0001]) {
      ticks = [];
      for (let k = Math.ceil(pl / step - 1e-9); k * step <= ph + 1e-12; k++) if (k > 0 && k * step < 1) ticks.push(+(k * step).toFixed(6));
      if (ticks.length >= 3) break;
    }
  }
  while (ticks.length > want + 1) ticks = ticks.filter((_, i) => i % 2 === 0);
  return { y, eps, domain: [lo, hi], ticks: ticks.map((p) => Math.log(p / (1 - p))), fmt: (v) => `${+(invLogit(v) * 100).toPrecision(3)}%` };
}

export function fmtPct(v, digits = 0) {
  return `${(v * 100).toFixed(digits)}%`;
}

export function fmtDateISO(d) {
  if (!(d instanceof Date) || Number.isNaN(d.getTime())) return String(d || "");
  return d.toISOString().slice(0, 10);
}
