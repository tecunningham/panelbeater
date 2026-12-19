import * as Plot from "@observablehq/plot";
import { el, checkboxControl, segmentedControl, selectControl } from "../components.js";
import { buildHash, replaceParams } from "../router.js";
import { loadCsv, datasetFileUrl } from "../data.js";
import { plotStyle, getPlotTheme, getLabColor } from "../theme.js";
import { defaults, extendedDefaults, openAIReference, feedback, historyBeforeToday, simulate } from "./rsi-model.js";

export const rsiDashboard = {
  id: "rsi", label: "RSI", defaultTab: "model",
  tabs: [
    { id: "model", label: "Simple model", render: (page, params) => render(page, params, true) },
    { id: "extended", label: "Extended model", render: (page, params) => render(page, params, false) },
  ],
};

// Positions in the diagram's 540 × 470 coordinate space.
const variables = {
  A: ["Efficiency", "Algorithmic efficiency", 315, 279, "#2563eb"],
  C: ["Capabilities", "AI capabilities (ECI)", 315, 393, "#7c3aed"],
  R: ["R&D effort", "R&D effort", 315, 77, "#0e8877"],
  flow: ["Improvements", "Algorithmic improvements", 315, 190, "#0284c7"],
  L: ["R&D labor", "Human R&D labor", 77, 39, "#64748b"],
  E: ["Experiments", "Experimental compute", 77, 130, "#b45309"],
  K: ["Inference", "Inference compute", 77, 221, "#be4777"],
  T: ["Training", "Training compute", 77, 347, "#b1780c"],
  D: ["Data", "Training data", 77, 431, "#4d8528"],
};
const extendedKeys = ["C", "A", "R", "flow", "L", "E", "K", "T", "D"];
const symbol = key => key === "flow" ? "Ȧ" : key;
const simplePositions = { L: [77, 40], E: [77, 146], flow: [315, 76], A: [315, 176], C: [315, 303] };
const simpleEdges = [
  ["LA", "L → Ȧ", "M151 40 L238 65", 194, 52],
  ["EA", "E → Ȧ", "M151 146 L238 90", 194, 118],
  ["AC", "A → C", "M315 210 V266", 315, 238],
  ["AA", "A → Ȧ", "M389 176 H435 Q445 176 445 166 V102 Q445 92 435 92 H392", 445, 134],
  ["CA", "C → Ȧ", "M389 303 H497 Q509 303 509 291 V72 Q509 60 497 60 H392", 509, 182],
];
const extendedEdges = [
  ["LR", "L → R", "M151 39 L238 63", 194, 51],
  ["ER", "E → R", "M151 130 L238 80", 194, 105],
  ["KR", "K → R", "M151 221 L238 99", 193, 162],
  ["TC", "T → C", "M151 347 L238 381", 194, 364],
  ["DC", "D → C", "M151 431 L238 406", 194, 419],
  ["RA", "R → Ȧ", "M315 111 V153", 315, 132],
  ["AC", "A → C", "M315 313 V356", 315, 335],
  ["AA", "A → Ȧ", "M389 279 H435 Q445 279 445 269 V200 Q445 190 435 190 H392", 445, 235],
  ["CR", "C → R", "M389 393 H497 Q509 393 509 381 V89 Q509 77 497 77 H392", 509, 235],
];

function position(x, y) {
  return { left: x / 540 * 100 + "%", top: y / 470 * 100 + "%" };
}

function limits(key) {
  if (key === "C") return [-100, 100];
  if (key === "EA" || key === "ER" || key === "RA") return [0, 20];
  return variables[key] ? [0.001, 25000] : [-10, 20];
}

function diagram(p, update, simple, keys) {
  const edges = simple ? simpleEdges : extendedEdges;
  const height = simple ? 345 : 470;
  const at = (x, y) => position(x, y * 470 / height);
  const graph = el("div", { class: "rsi-graph" });
  // Paths are fixed; user-supplied values only enter numeric fields.
  graph.innerHTML = `<svg viewBox="0 0 540 ${height}" aria-hidden="true">
    <defs>${["#8793a6", "#8660cf"].map((color, i) => `<marker id="arrow${i}" markerWidth="6" markerHeight="6" refX="5" refY="3" orient="auto"><path d="M0 0 L6 3 L0 6Z" fill="${color}"/></marker>`).join("")}</defs>
    ${edges.map(([id, , path]) => {
      const core = id === "CA" || id === "CR" || id === "RA" || id === "AC";
      return `<path d="${path}" stroke="${core ? "#8660cf" : "#8793a6"}" stroke-width="1.8" fill="none" marker-end="url(#arrow${+core})"/>`;
    }).join("")}
    <path d="${simple ? "M306 119 H324 L315 131Z" : "M306 229 H324 L315 240Z"}" fill="#64748b"/>
    <text transform="translate(508 ${simple ? 242 : 177}) rotate(-90)" text-anchor="middle" dy="-8" fill="#8660cf" font-size="13">AI feedback</text>
  </svg>`;

  function field(key, label) {
    const [min, max] = limits(key);
    const input = el("input", {
      type: "number", min, max, step: "any", "aria-label": label, title: label,
      value: p[key],
      oninput() {
        if (input.value !== "" && input.validity.valid) {
          p[key] = input.valueAsNumber;
          update();
        }
      },
      onblur() { input.value = p[key]; },
    });
    return input;
  }

  for (const key of keys) {
    const [short, name, px, py, color] = variables[key];
    const [x, y] = simple ? simplePositions[key] : [px, py];
    const kind = ["R", "C"].includes(key) ? "extra growth" : "growth";
    const unit = key === "C" ? "ECI/yr" : "×/yr";
    const node = el("div", { class: "rsi-node", style: at(x, y) },
      el("strong", {}, el("i", {}, symbol(key)), short),
      key in p ? el("div", {}, field(key, `${name} ${kind} (${unit})`), unit)
        : el("output", { "data-growth": key, "aria-label": name + " modeled growth" }));
    node.style.setProperty("--series", color);
    graph.append(node);
  }
  for (const [key, name, , x, y] of edges) {
    graph.append(el("div", { class: "rsi-edge", style: at(x, y) }, field(key, name + " elasticity")));
  }
  return graph;
}

function number(x) {
  if (x === 0) return "0";
  if (Math.abs(x) >= 10000 || Math.abs(x) < 0.001) return x.toExponential(1);
  return String(+x.toPrecision(3));
}

function format(key, value, growth) {
  if (key === "C") return value == null ? "—" : String(+value.toFixed(2));
  if (value === undefined) return "—";
  if (value === null) return growth ? "—" : "0×";

  if (Math.abs(value) > 9) return Math.abs(value) < 690 ? Math.exp(value).toExponential(1) + "×" : "10^" + number(value / Math.LN10);
  return number(Math.exp(value)) + "×";
}

const left = 55;
const right = 14;
// The simulation samples monthly. Use the current calendar month as t = 0.
const today = new Date();
const firstYear = 2023;
const historyMonths = (today.getFullYear() - firstYear) * 12 + today.getMonth();
const defaultEnd = Math.max(2028, today.getFullYear() + 1);
const endYears = Array.from({ length: 10 }, (_, i) => today.getFullYear() + i + 1);
const monthsThrough = year => (year - firstYear + 1) * 12 - 1 - historyMonths;
const calendarDate = offset => new Date(firstYear, historyMonths + offset, 1);
const monthLabel = offset => calendarDate(offset).toLocaleDateString("en-US", { month: "short", year: "numeric" });
const isFactor = key => variables[key] && key !== "C";

function makePlot(rows, base, key, mode, endYear, width, intervention, reference) {
  const eci = key === "C" && mode === "level";
  const color = variables[key][4];
  const theme = getPlotTheme();
  const growth = mode === "growth";
  const y = d => d[mode][key];
  const line = { x: "t", y };
  // Include the left-hand limit at the policy date so a jump in growth
  // is vertical and cannot affect the line during the preceding month.
  const path = rows.slice();
  const at = intervention == null ? -1 : path.findIndex(d => d.t === intervention);
  if (at >= 0 && base[at]) path.splice(at, 0, base[at]);
  const start = -historyMonths / 12;
  // Keep both endpoint years visible when the panel is too narrow for every year.
  const span = endYear - firstYear;
  const count = Math.min(span + 1, Math.max(2, Math.floor((width - left - right) / 28)));
  const ticks = Array.from({ length: count }, (_, i) => start + Math.round(i * span / (count - 1)));
  const marks = [
    Plot.rectX([{ x1: start, x2: 0 }], { x1: "x1", x2: "x2", fill: theme.muted, fillOpacity: 0.07 }),
    intervention > 0 ? Plot.ruleX([intervention], { stroke: theme.muted, strokeDasharray: "2,3", strokeWidth: 1.5 }) : null,
    !eci && Plot.ruleY([0], { stroke: theme.line }),
    Plot.ruleX([0], { stroke: theme.ink, strokeWidth: 1.8 }),
    Plot.text(["Today"], { x: 0, frameAnchor: "top", dy: -10, text: d => d, fontWeight: 600, fill: theme.ink }),
    Plot.line(base.filter(d => d.t >= 0), { ...line, stroke: theme.muted, strokeDasharray: "4,4", strokeWidth: 1.5 }),
    eci && Plot.line(rows.filter(d => d.t <= 0), { ...line, stroke: getLabColor("OpenAI"), curve: "step-after", strokeWidth: 2 }),
    eci && Plot.dot(reference.frontier, {
      x: d => d.month / 12, y: "eci", fill: getLabColor("OpenAI"), r: 3.3, stroke: theme.bg,
      title: d => `${d.model} · ${d.date} · ${d.eci} ECI`,
    }),
    Plot.line(eci ? path.filter(d => d.t >= 0) : path, { ...line, stroke: color, strokeWidth: 2.3 }),
    Plot.dot(path.filter(d => y(d) != null).slice(-1), { ...line, fill: color, r: 3 }),
  ];
  return Plot.plot({
    width, height: key === "C" ? 209 : 155, style: plotStyle(key !== "C"), marginLeft: left, marginRight: right, marginTop: 22, marginBottom: 23,
    x: { domain: [start, monthsThrough(endYear) / 12], ticks,
      tickFormat: t => String(firstYear + Math.round(t - start)), label: null, tickSize: 0 },
    y: { grid: true, ticks: 4, label: null, tickSize: 0, tickFormat: v => format(key, v, growth) },
    marks: marks.filter(Boolean),
  });
}

function download(rows, base, keys) {
  const columns = keys.map(k => k === "C" ? "ECI" : "ln_" + symbol(k) + "_relative_to_today");
  const lines = [["scenario", "month", "years_from_today", ...columns, ...keys.map(k => k === "C" ? "ECI_per_year" : symbol(k) + "_factor_per_year")],
    ...[rows, base].flatMap((data, i) => data.map(d => [
      i ? "unpaced" : "paced", monthLabel(Math.round(d.t * 12)), d.t,
      ...keys.map(k => k === "C" ? d.level.C : d.level[k] ?? "-Infinity"),
      ...keys.map(k => k === "C" || d.growth[k] == null ? d.growth[k] : Math.exp(d.growth[k]))
    ]))];
  const href = URL.createObjectURL(new Blob([lines.map(row => row.join(",")).join("\n")], { type: "text/csv" }));
  el("a", { href, download: "rsi-scenario.csv" }).click();
  setTimeout(() => URL.revokeObjectURL(href), 1000);
}

async function render(page, params, simple) {
  // Preserve links to scenarios that used the full model before it had its own tab.
  if (simple && Object.keys(params).some(k => k in extendedDefaults && !(k in defaults))) {
    window.location.replace(buildHash("rsi", "extended", params));
    return;
  }
  const reference = openAIReference(await loadCsv("eci-frontier", "models.csv"), today);
  if (!page.isConnected) return;
  const keys = simple ? ["C", "A", "flow", "L", "E"] : extendedKeys;
  const preset = simple ? defaults : extendedDefaults;
  const p = { ...preset };
  for (const key of Object.keys(p)) {
    const [min, max] = limits(key);
    // Older shared URLs encode continuous percentages.
    const value = Number(params[key]);
    const n = isFactor(key) && params.units !== "x" ? Math.exp(value / 100) : value;
    if (params[key]?.trim() && n >= min && n <= max) p[key] = n;
  }
  const requestedEnd = params.end ? +params.end : today.getFullYear() + Number(params.years);
  let endYear = endYears.includes(requestedEnd) ? requestedEnd : defaultEnd;
  let futureMonths = monthsThrough(endYear);
  let mode = params.mode === "growth" ? "growth" : "level";
  let rows, base;
  let compute = ["grow", "freeze", "stop"].includes(params.compute) ? params.compute : "grow";
  let freezeModels = params.models !== "latest";
  let month = Number.isInteger(+params.month) && +params.month >= 0 ? Math.min(+params.month, futureMonths) : 0;
  const gap = el("div", { class: "rsi-gap" });
  const date = el("output");
  const slider = el("input", { type: "range", min: 0, max: futureMonths, value: month, "aria-label": "Months from today until pacing starts",
    oninput() { month = +slider.value; update(); } });
  const policyNote = el("div");
  const policy = el("div", { class: "rsi-policy" },
    el("div", { class: "rsi-row" }, el("strong", {}, "Pacing policy"), date),
    slider,
    el("div", { class: "rsi-row" },
      selectControl("Experimental compute", [
        { label: "Keep growing", value: "grow" },
        { label: "Freeze level", value: "freeze" },
        { label: "Stop entirely", value: "stop" },
      ], compute, v => { compute = v; update(); }),
      checkboxControl("Freeze models used for R&D", freezeModels, v => { freezeModels = v; update(); })),
    policyNote
  );
  const status = el("div", { class: "rsi-status", "aria-live": "polite" });
  const warning = el("div", { class: "rsi-warning", role: "status" });
  const time = el("b");
  const growthDate = el("strong");
  const units = el("span");
  const grid = el("div", { class: "rsi-charts" });
  const graph = diagram(p, update, simple, keys);
  const cards = keys.map(key => {
    const [, name, , , color] = variables[key];
    const plot = el("div", { class: "rsi-plot",
      onpointermove(e) {
        const x = e.clientX - plot.getBoundingClientRect().left;
        inspect(Math.round((x - left) / (plot.clientWidth - left - right) * (futureMonths + historyMonths)) - historyMonths);
      },
      onpointerleave() { inspect(); },
    });
    const value = el("output");
    const marker = el("div", { class: "rsi-marker" });
    grid.append(el("section", {},
      el("strong", {}, el("i", { style: { color } }, symbol(key)), name),
      value, plot));
    return { key, value, plot, marker };
  });

  function inspect(month) {
    const offset = month == null ? futureMonths : Math.max(-historyMonths, Math.min(month, futureMonths));
    const index = offset + historyMonths;
    const row = rows[index];
    time.textContent = offset === 0 ? "Today" : monthLabel(offset);
    growthDate.textContent = "Calculated growth · " + time.textContent;
    const eci = d => d?.[mode].C != null ? d[mode].C.toFixed(2) : "—";
    const diff = row?.[mode].C != null && base[index]?.[mode].C != null ? row[mode].C - base[index][mode].C : null;
    if (offset < 0) {
      gap.replaceChildren(el("strong", {}, mode === "growth" ? "Modeled ECI growth" : "OpenAI frontier"),
        el("b", {}, eci(row) + (mode === "growth" ? " pts/yr" : " ECI")));
    } else gap.replaceChildren(el("strong", {}, mode === "growth" ? "ECI growth" : "ECI level"),
      el("span", {}, "Paced ", el("b", {}, eci(row))),
      el("span", {}, "Unpaced ", el("b", {}, eci(base[index]))),
      el("span", {}, "Difference ", el("b", {}, diff === null ? "—" : diff.toFixed(1) + (mode === "growth" ? " pts/yr" : " pts"))));
    for (const output of graph.querySelectorAll("output")) {
      const k = output.dataset.growth;
      output.textContent = row?.growth[k] == null ? "—" :
        format(k, row.growth[k], true) + (k === "C" ? " ECI/yr" : "/yr");
      output.title = "Modeled growth · " + time.textContent;
    }
    for (const { key, value, plot, marker } of cards) {
      const suffix = key === "C" ? (mode === "growth" ? " ECI/yr" : " ECI") : mode === "growth" && row?.growth[key] != null ? "/yr" : "";
      value.textContent = row ? format(key, row[mode][key], mode === "growth") + suffix : "—";
      marker.hidden = month == null;
      marker.style.left = left + (plot.clientWidth - left - right) * (offset + historyMonths) / (futureMonths + historyMonths) + "px";
    }
  }

  function draw() {
    for (const { key, plot, marker } of cards) {
      plot.replaceChildren(makePlot(rows, base, key, mode, endYear, plot.clientWidth, compute !== "grow" || freezeModels ? month / 12 : null, reference), marker);
    }
    inspect();
  }

  function update() {
    futureMonths = monthsThrough(endYear);
    month = Math.min(month, futureMonths);
    slider.max = futureMonths;
    slider.value = month;
    date.textContent = month === 0 ? "Start today" : "Start in " + monthLabel(month);
    policyNote.textContent = compute === "stop"
      ? simple ? "With a positive E → Ȧ elasticity, stopping experiments halts improvements and holds ECI flat." : "Zero experiments shut down improvements when E → R and R → Ȧ are positive. Training and data can still raise ECI."
      : freezeModels ? "R&D uses the model available at the start of pacing. Frontier ECI can keep rising."
      : compute === "freeze" ? "Experiments continue at the level reached when pacing starts." : "No restrictions. Both paths coincide.";
    const settings = { ...p, A: null, flow: null, end: endYear, years: null, mode, compute, models: freezeModels ? "freeze" : "latest", month };
    const standard = { ...preset, end: defaultEnd, mode: "level", compute: "grow", models: "freeze", month: 0 };
    for (const key in settings) if (standard[key] === settings[key]) settings[key] = null;
    settings.units = keys.some(k => isFactor(k) && settings[k] != null) ? "x" : null;
    replaceParams(settings);
    const model = { ...p, initialRate: simple ? reference.initialRate : Math.log(3) };
    const past = historyBeforeToday(model, historyMonths);
    const missing = historyMonths - past.length;
    // Some parameter choices have no backward solution. Keep the observed
    // ECI history visible and leave the missing modeled values blank.
    const gaps = Array.from({ length: missing }, (_, i) => ({
      t: (i - historyMonths) / 12, level: {}, growth: {},
    }));
    const years = futureMonths / 12;
    // Keep the observed frontier separate from the modeled log changes used by the solver.
    function scenario(policy) {
      return gaps.concat(past, simulate(model, years, policy)).map(row => {
        const score = row.t < 0
          ? reference.frontier.findLast(d => d.month <= Math.round(12 * row.t))?.eci ?? null
          : reference.latest.eci + row.level.C;
        return { ...row, level: { ...row.level, C: score } };
      });
    }
    rows = scenario({ month, compute, freezeModels });
    base = scenario();
    const total = feedback(p);
    const label = total > 1 ? "Self-sustaining acceleration" : total === 1 ? "At threshold" : "Below threshold";
    status.replaceChildren(
      el("div", { class: "rsi-row" }, el("strong", {}, "Unpaced feedback"), el("b", {}, label)),
      el("div", { class: "rsi-formula" }, simple ? `${p.AA} + ${p.CA} × ${p.AC} = ` : `${p.AA} + ${p.RA} × ${p.CR} × ${p.AC} = `, el("strong", {}, +total.toPrecision(6))),
      "Above 1, efficiency growth accelerates even with external inputs fixed."
    );
    warning.textContent = [rows, base].map((data, i) => data.length <= historyMonths + futureMonths
      ? `${i ? "Unpaced path" : "Paced path"} stops after ${monthLabel(Math.round(data.at(-1).t * 12))}. The model diverges or exceeds numeric limits.` : "").filter(Boolean).join(" ");
    if (past.length < historyMonths) warning.textContent += " Modeled history starts in " + monthLabel(-past.length) + " because the earlier solution is undefined.";
    units.textContent = mode === "level" ? "OpenAI frontier in ECI · Other levels relative to today (log)" : "Annual growth (×/yr, log scale) · C in ECI points/year";
    draw();
  }

  const action = (label, onclick) => el("button", { class: "action-btn", type: "button", onclick }, label);
  const toolbar = el("div", { class: "zoom-actions" },
    segmentedControl("", [{ label: "Levels", value: "level" }, { label: "Growth", value: "growth" }], mode, v => { mode = v; update(); }),
    selectControl("Through", endYears.map(y => ({ label: String(y), value: y })), endYear, v => { endYear = +v; update(); }),
    action("Reset", () => {
      replaceParams(Object.fromEntries([...Object.keys(p), "years", "end", "units", "mode", "month", "compute", "models"].map(k => [k, null])));
      page.replaceChildren();
      render(page, {}, simple);
    }),
    action("Copy link", async e => {
      const button = e.currentTarget;
      try {
        await navigator.clipboard.writeText(location.href);
        button.textContent = "Copied";
      } catch { button.textContent = "Copy from address bar"; }
      setTimeout(() => button.textContent = "Copy link", 1800);
    }),
    action("CSV", () => download(rows, base, keys))
  );

  page.append(el("div", { class: simple ? "rsi rsi-simple" : "rsi" },
    el("div", { class: "rsi-row rsi-title" }, el("h1", {}, "Recursive self-improvement"), toolbar),
    el("div", { class: "rsi-layout" },
      el("section", { class: "rsi-panel" },
        el("div", { class: "rsi-head" }, el("strong", {}, "Feedback model"),
          el("div", {}, "Edit input growth in the nodes and elasticities on the arrows.")),
        policy, graph,
        el("div", { class: "rsi-readout" }, growthDate,
          el("p", {}, "Ȧ is the flow of new improvements. These accumulate into efficiency A, whose growth rate is Ȧ / A. Hover over a chart to read the rates for that month.")),
        el("p", {}, "Edit the boxed inputs. 1×/yr means no growth and 2×/yr means doubling."),
        status),
      el("section", { class: "rsi-panel" },
        el("div", { class: "rsi-head" },
          el("div", { class: "rsi-row" }, el("strong", {}, "Time series"), time),
          el("div", { class: "rsi-row" }, units, el("span", { class: "rsi-base" }, "Unpaced"))),
        gap, warning, grid,
        el("div", { class: "rsi-axis" }, "Shaded period · OpenAI ECI levels are observed. All other histories are modeled.")
      )
    ),
    defaultNotes(reference, simple),
    el("div", { class: "rsi-source" }, "Adapted from Cunningham et al. (July 2026), ",
      el("a", { href: "https://elasticity.institute/rsi-paper.pdf", target: "_blank", rel: "noopener" }, "The Economics of Recursive Self-Improvement"),
      simple ? " · Figures 2–3 and §4.1 · Illustrative scenarios" : " · Figure 3, §§3–4.1 · Illustrative scenarios"),
    el("details", {}, el("summary", {}, "Equations and assumptions"),
      el("p", {}, "Each arrow gives the elasticity of the destination with respect to the source. The simulation holds these elasticities constant. For an annual multiplier m, the continuous rate is g = ln(m). The growth view annualizes the instantaneous rate as exp(g). C uses ECI points per year. Before any policy, today’s levels equal 1 except for improvements, which equal g_A. Historical ECI levels track OpenAI’s best score to date. Growth rates and all other historical series are backward simulations under unpaced assumptions. Capabilities use C = exp(ECI) relative to the start, so ln C gives the change in ECI points."),
      el("p", {}, "Using ε(X→Y) for each arrow, the equations in natural logs are"),
      el("code", {}, simple ?
        "ECI = ECI₀ + ε(A→C) ln A\nC = exp(ECI − ECI₀)\ndA/dt = Ȧ = g_A L^ε(L→Ȧ) E^ε(E→Ȧ) C^ε(C→Ȧ) A^ε(A→Ȧ)" :
        "ln C = g_C t + ε(A→C) ln A + ε(T→C) ln T + ε(D→C) ln D\nln R = g_R t + Σ ε(X→R) ln X  for X in {L, E, K, C}\ndA/dt = Ȧ = g_A R^ε(R→Ȧ) A^ε(A→Ȧ)"),
      el("p", {}, "The dashed comparison uses all available models and the original input growth rates throughout. The solid vertical line marks today. The growth panel uses instantaneous rates immediately after any policy change. A dotted line marks a delayed policy start. Freezing models fixes C only in the research equation. Stopping experiments sets E to zero. A zero quantity appears as a gap on log plots and −Infinity in the CSV. The threshold uses the total elasticity in equation (2), expanded through R as in §3. With direct feedback below 1, this is equivalent to equation (5). The CSV reports ECI levels and points per year. Other columns give natural log changes relative to today and annual growth factors."),
      !simple && el("p", {}, "Section 4.1 motivates growth near ln(3) for A, L and E, the 6.5 slopes for A and T, and a rough 0.09 for C → R. The two 0.5 elasticities imply unit long-run returns to research. Their split, input weights, other growth rates and constant elasticities are scenario assumptions."))
  ));
  update();
  let width = grid.clientWidth;
  const observer = new ResizeObserver(() => {
    if (!grid.isConnected) return observer.disconnect();
    if (grid.clientWidth !== width) {
      width = grid.clientWidth;
      draw();
    }
  });
  observer.observe(grid);
}

function defaultNotes({ first, latest, slope, initialRate }, simple) {
  const source = (name, dataset, file) => el("a", { href: datasetFileUrl(dataset, file) }, name);
  const note = (title, ...body) => el("div", {}, el("strong", {}, title), el("p", {}, body));
  const data = name => "sources/epoch_rrd_" + name + ".csv";
  return el("section", { class: "rsi-notes rsi-panel" },
    el("div", { class: "rsi-head" }, el("strong", {}, "Why these defaults?")),
    el("div", { class: "rsi-notes-grid" },
      note("OpenAI · " + latest.eci + " ECI",
        source("Epoch AI scores", "eci-frontier", "models.csv"),
        ` rise from ${first.eci} for ${first.model} to ${latest.eci} for ${latest.model} (${latest.date}). Both scenarios start at this last frontier score.`),
      simple ? note("Inputs · L 2×/yr, E 4.5×/yr",
        "OpenAI’s ", source("staff", "ai-rd-scaling", data("staff_reports")),
        " roughly doubled from 1,500 to 3,000 between July 2024 and July 2025. Estimated ",
        source("R&D FLOPs", "ai-rd-scaling", data("openai_rd_spend_flops")),
        " grew 4.55× in 2024–25. Both are proxies for research inputs.")
      : note("Inputs · 3×/yr", "Section 4.1 assumes roughly 3× annual labor and experiment growth. Inference growth of 3×, training growth of 2× and data growth of 1.22× are illustrative."),
      simple ? note("Starting pace · " + slope.toFixed(1) + " ECI/yr",
        `The average OpenAI gain divided by §4.1’s 6.5 ECI points per log unit sets initial efficiency growth at ${Math.exp(initialRate).toFixed(2)}×/yr. This attributes all gains to efficiency, including gains that may come from training scale.`)
      : note("Starting pace · A 3×/yr", "Section 4.1 uses 3× annual algorithmic efficiency growth. Training and efficiency each contribute 6.5 ECI points per log unit."),
      simple ? note("Elasticities · scenario assumptions",
        "We split a 0.5 research elasticity equally between L and E. With self-feedback of 0.5, long-run returns are one. The paper’s rough 0.09 uplift per ECI point implies 0.5 × 0.09 = 0.045 for C → Ȧ.")
      : note("Elasticities · scenario assumptions", "L, E and K receive weights 0.45, 0.45 and 0.10. The 0.09 C → R coefficient follows the paper’s rough uplift example. These are not OpenAI estimates.")
    ));
}
