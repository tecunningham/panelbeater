import * as Plot from "@observablehq/plot";
import { el, checkboxControl, segmentedControl, selectControl } from "../components.js";
import { replaceParams } from "../router.js";
import { plotStyle, getPlotTheme } from "../theme.js";
import { defaults, feedback, historyBeforeToday, simulate } from "./rsi-model.js";

export const rsiDashboard = {
  id: "rsi", label: "RSI", defaultTab: "model",
  tabs: [{ id: "model", label: "Feedback model", render }],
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
const keys = ["C", "A", "R", "flow", "L", "E", "K", "T", "D"];
const symbol = key => key === "flow" ? "Ȧ" : key;
const edges = [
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
  if (key === "A") return [0.01, 1000];
  if (key === "C") return [-100, 100];
  if (key === "ER" || key === "RA") return [0, 20];
  return variables[key] ? [-500, 1000] : [-10, 20];
}

function diagram(p, update) {
  const graph = el("div", { class: "rsi-graph" });
  // Paths are fixed; user-supplied values only enter numeric fields.
  graph.innerHTML = `<svg viewBox="0 0 540 470" aria-hidden="true">
    <defs>${["#8793a6", "#8660cf"].map((color, i) => `<marker id="arrow${i}" markerWidth="6" markerHeight="6" refX="5" refY="3" orient="auto"><path d="M0 0 L6 3 L0 6Z" fill="${color}"/></marker>`).join("")}</defs>
    ${edges.map(([id, , path]) => {
      const core = id === "CR" || id === "RA" || id === "AC";
      return `<path d="${path}" stroke="${core ? "#8660cf" : "#8793a6"}" stroke-width="1.8" fill="none" marker-end="url(#arrow${+core})"/>`;
    }).join("")}
    <path d="M306 229 H324 L315 240Z" fill="#64748b"/>
    <text x="508" y="177" transform="rotate(-90 508 177)" text-anchor="middle" dy="-8" fill="#8660cf" font-size="13">AI feedback</text>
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

  for (const [key, [short, name, x, y, color]] of Object.entries(variables)) {
    const kind = key === "A" ? "initial growth" : ["R", "flow", "C"].includes(key) ? "extra growth" : "growth";
    const unit = key === "C" ? "ECI/yr" : "%/yr";
    const node = el("div", { class: "rsi-node", style: position(x, y) },
      el("strong", {}, el("i", {}, symbol(key)), short),
      el("div", {}, field(key, `${name} ${kind} (${unit})`), unit));
    node.style.setProperty("--series", color);
    graph.append(node);
  }
  for (const [key, name, , x, y] of edges) {
    graph.append(el("div", { class: "rsi-edge", style: position(x, y) }, field(key, name + " elasticity")));
  }
  return graph;
}

function number(x) {
  if (x === 0) return "0";
  if (Math.abs(x) >= 10000 || Math.abs(x) < 0.001) return x.toExponential(1);
  return String(+x.toPrecision(3));
}

function format(key, value, growth) {
  if (value === null) return growth ? "—" : "0×";
  if (key === "C") return number(value);
  if (growth) return number(value * 100) + "%";
  if (Math.abs(value) > 9) return Math.abs(value) < 690 ? Math.exp(value).toExponential(1) + "×" : "10^" + number(value / Math.LN10);
  return number(Math.exp(value)) + "×";
}

const left = 55;
const right = 14;
const historyMonths = 12;

function makePlot(rows, base, key, mode, years, width, intervention) {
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
  const marks = [
    Plot.rectX([{ x1: -1, x2: 0 }], { x1: "x1", x2: "x2", fill: theme.muted, fillOpacity: 0.07 }),
    intervention > 0 ? Plot.ruleX([intervention], { stroke: theme.muted, strokeDasharray: "2,3", strokeWidth: 1.5 }) : null,
    Plot.ruleY([0], { stroke: theme.line }),
    Plot.ruleX([0], { stroke: theme.ink, strokeWidth: 1.8 }),
    Plot.text(["Today"], { x: 0, frameAnchor: "top", dy: -10, text: d => d, fontWeight: 600, fill: theme.ink }),
    Plot.line(base.filter(d => d.t >= 0), { ...line, stroke: theme.muted, strokeDasharray: "4,4", strokeWidth: 1.5 }),
    Plot.line(path, { ...line, stroke: color, strokeWidth: 2.3 }),
    Plot.dot(path.filter(d => y(d) !== null).slice(-1), { ...line, fill: color, r: 3 }),
  ];
  return Plot.plot({
    width, height: 155, style: plotStyle(true), marginLeft: left, marginRight: right, marginTop: 22, marginBottom: 23,
    x: { domain: [-1, years], ticks: years === 1 ? [-1, -0.5, 0, 0.5, 1] : years === 10 ? [-1, 0, 2, 4, 6, 8, 10] : Array.from({ length: years + 2 }, (_, i) => i - 1), tickFormat: String, label: null, tickSize: 0 },
    y: { grid: true, ticks: 4, label: null, tickSize: 0, tickFormat: v => format(key, v, growth) },
    marks,
  });
}

function download(rows, base) {
  const columns = keys.map(k => k === "C" ? "delta_ECI" : "ln_" + symbol(k) + "_relative_to_today");
  const lines = [["scenario", "years_from_today", ...columns, ...keys.map(k => k === "C" ? "ECI_per_year" : symbol(k) + "_log_growth_per_year")],
    ...[rows, base].flatMap((data, i) => data.map(d => [
      i ? "unpaced" : "paced", d.t, ...keys.map(k => d.level[k] ?? "-Infinity"), ...keys.map(k => d.growth[k])
    ]))];
  const href = URL.createObjectURL(new Blob([lines.map(row => row.join(",")).join("\n")], { type: "text/csv" }));
  el("a", { href, download: "rsi-scenario.csv" }).click();
  setTimeout(() => URL.revokeObjectURL(href), 1000);
}

function render(page, params) {
  const p = { ...defaults };
  for (const key of Object.keys(p)) {
    const [min, max] = limits(key);
    const n = Number(params[key]);
    if (params[key]?.trim() && n >= min && n <= max) p[key] = n;
  }
  let years = [1, 3, 5, 10].includes(+params.years) ? +params.years : 5;
  let mode = params.mode === "growth" ? "growth" : "level";
  let rows, base, past;
  let compute = ["grow", "freeze", "stop"].includes(params.compute) ? params.compute : "grow";
  let freezeModels = params.models !== "latest";
  let month = Number.isInteger(+params.month) && +params.month >= 0 ? Math.min(+params.month, years * 12) : 0;
  const gap = el("div", { class: "rsi-gap" });
  const date = el("output");
  const slider = el("input", { type: "range", min: 0, max: years * 12, value: month, "aria-label": "Months from today until pacing starts",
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
  const units = el("span");
  const grid = el("div", { class: "rsi-charts" });
  const cards = keys.map(key => {
    const [, name, , , color] = variables[key];
    const plot = el("div", { class: "rsi-plot",
      onpointermove(e) {
        const x = e.clientX - plot.getBoundingClientRect().left;
        inspect(Math.round((x - left) / (plot.clientWidth - left - right) * (years * 12 + historyMonths)) - historyMonths);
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
    const offset = month == null ? years * 12 : Math.max(-past.length, Math.min(month, years * 12));
    const index = offset + past.length;
    const row = rows[index];
    time.textContent = offset === 0 ? "Today" : (offset < 0 ? "Year " : "Year +") + number(offset / 12);
    const eci = d => d ? d[mode].C.toFixed(1) : "—";
    const diff = row && base[index] ? row[mode].C - base[index][mode].C : null;
    gap.replaceChildren(el("strong", {}, mode === "growth" ? "ECI growth" : "ECI change"),
      el("span", {}, "Paced ", el("b", {}, eci(row))),
      el("span", {}, "Unpaced ", el("b", {}, eci(base[index]))),
      el("span", {}, "Difference ", el("b", {}, diff === null ? "—" : diff.toFixed(1) + (mode === "growth" ? " pts/yr" : " pts"))));
    for (const { key, value, plot, marker } of cards) {
      const suffix = key === "C" ? (mode === "growth" ? " ECI/yr" : " ΔECI") : "";
      value.textContent = row ? format(key, row[mode][key], mode === "growth") + suffix : "—";
      marker.hidden = month == null;
      marker.style.left = left + (plot.clientWidth - left - right) * (offset + historyMonths) / (12 * years + historyMonths) + "px";
    }
  }

  function draw() {
    for (const { key, plot, marker } of cards) {
      plot.replaceChildren(makePlot(rows, base, key, mode, years, plot.clientWidth, compute !== "grow" || freezeModels ? month / 12 : null), marker);
    }
    inspect();
  }

  function update() {
    month = Math.min(month, years * 12);
    slider.max = years * 12;
    slider.value = month;
    date.textContent = month === 0 ? "Start today" : "Start in " + month + (month === 1 ? " month" : " months");
    policyNote.textContent = compute === "stop"
      ? "Zero experiments shut down improvements when E → R and R → Ȧ are positive. Training and data can still raise ECI."
      : freezeModels ? "R&D uses the model available at the start of pacing. Frontier ECI can keep rising."
      : compute === "freeze" ? "Experiments continue at the level reached when pacing starts." : "No restrictions. Both paths coincide.";
    const settings = { ...p, years, mode, compute, models: freezeModels ? "freeze" : "latest", month };
    const standard = { ...defaults, years: 5, mode: "level", compute: "grow", models: "freeze", month: 0 };
    for (const key in settings) if (standard[key] === settings[key]) settings[key] = null;
    replaceParams(settings);
    past = historyBeforeToday(p);
    rows = past.concat(simulate(p, years, { month, compute, freezeModels }));
    base = past.concat(simulate(p, years));
    const total = feedback(p);
    const label = total > 1 ? "Self-sustaining acceleration" : total === 1 ? "At threshold" : "Below threshold";
    status.replaceChildren(
      el("div", { class: "rsi-row" }, el("strong", {}, "Unpaced feedback"), el("b", {}, label)),
      el("div", { class: "rsi-formula" }, `${p.AA} + ${p.RA} × ${p.CR} × ${p.AC} = `, el("strong", {}, +total.toPrecision(6))),
      "Above 1, efficiency growth accelerates even with external inputs fixed."
    );
    warning.textContent = [rows, base].map((data, i) => data.length <= past.length + years * 12
      ? `${i ? "Unpaced path" : "Paced path"} stops after year ${number(data.at(-1).t)}. The model diverges or exceeds numeric limits.` : "").filter(Boolean).join(" ");
    units.textContent = mode === "level" ? "Relative to today (log scale) · C in ΔECI" : "Annual log growth (%) · C in ECI points/year";
    draw();
  }

  const action = (label, onclick) => el("button", { class: "action-btn", type: "button", onclick }, label);
  const toolbar = el("div", { class: "zoom-actions" },
    segmentedControl("", [{ label: "Levels", value: "level" }, { label: "Growth", value: "growth" }], mode, v => { mode = v; update(); }),
    selectControl("Horizon", [1, 3, 5, 10].map(y => ({ label: y + (y === 1 ? " year" : " years"), value: y })), years, v => { years = +v; update(); }),
    action("Reset", () => {
      replaceParams(Object.fromEntries([...Object.keys(p), "years", "mode", "month", "compute", "models"].map(k => [k, null])));
      page.replaceChildren();
      render(page, {});
    }),
    action("Copy link", async e => {
      const button = e.currentTarget;
      try {
        await navigator.clipboard.writeText(location.href);
        button.textContent = "Copied";
      } catch { button.textContent = "Copy from address bar"; }
      setTimeout(() => button.textContent = "Copy link", 1800);
    }),
    action("CSV", () => download(rows, base))
  );

  page.append(el("div", { class: "rsi" },
    el("div", { class: "rsi-row rsi-title" }, el("h1", {}, "Recursive self-improvement"), toolbar),
    el("div", { class: "rsi-layout" },
      el("section", { class: "rsi-panel" },
        el("div", { class: "rsi-head" }, el("strong", {}, "Feedback model"),
          el("div", {}, "Edit growth in the boxes and elasticities on the arrows.")),
        policy, diagram(p, update),
        el("p", {}, "Rates use continuous compounding. A sets today’s initial growth. R, Ȧ and C add growth beyond their inputs. ▼ denotes accumulation."),
        status),
      el("section", { class: "rsi-panel" },
        el("div", { class: "rsi-head" },
          el("div", { class: "rsi-row" }, el("strong", {}, "Time series"), time),
          el("div", { class: "rsi-row" }, units, el("span", { class: "rsi-base" }, "Unpaced"))),
        gap, warning, grid,
        el("div", { class: "rsi-axis" }, "Years from today · Shading shows modeled history")
      )
    ),
    el("div", { class: "rsi-source" }, "Adapted from Cunningham et al. (July 2026), ",
      el("a", { href: "https://elasticity.institute/rsi-paper.pdf", target: "_blank", rel: "noopener" }, "The Economics of Recursive Self-Improvement"),
      " · Figure 3, §§3–4.1 · Illustrative scenarios"),
    el("details", {}, el("summary", {}, "Equations and assumptions"),
      el("p", {}, "Each arrow gives the elasticity of the destination with respect to the source. The simulation holds these elasticities constant. Each external input X grows as exp(gₓ t), with rates divided by 100. Before any policy, today’s levels equal 1 except for improvements, which equal g_A. The shaded year is a backward simulation under the unpaced assumptions. It contains no observed data. Capabilities use C = exp(ECI) relative to the start, so ln C gives the change in ECI points."),
      el("p", {}, "Using ε(X→Y) for each arrow, the equations in natural logs are"),
      el("code", {}, "ln C = g_C t + ε(A→C) ln A + ε(T→C) ln T + ε(D→C) ln D\nln R = g_R t + Σ ε(X→R) ln X  for X in {L, E, K, C}\ndA/dt = Ȧ = g_A exp(g_flow t) R^ε(R→Ȧ) A^ε(A→Ȧ)"),
      el("p", {}, "The dashed comparison uses all available models and the original input growth rates throughout. The solid vertical line marks today. The growth panel uses instantaneous rates immediately after any policy change. A dotted line marks a delayed policy start. Freezing models fixes C only in the research equation. Stopping experiments sets E to zero. A zero quantity appears as a gap on log plots and −Infinity in the CSV. The threshold uses the total elasticity in equation (2), expanded through R as in §3. With direct feedback below 1, this is equivalent to equation (5). The CSV contains monthly natural log changes relative to today and continuous annual rates in decimal units."),
      el("p", {}, "Section 4.1 motivates growth near ln(3) for A, L and E, the 6.5 slopes for A and T, and a rough 0.09 for C → R. The two 0.5 elasticities imply unit long-run returns to research. Their split, input weights, other growth rates and constant elasticities are scenario assumptions."))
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
