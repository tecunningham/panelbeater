// Cunningham et al. (July 2026), Fig. 2 plus experimental compute.
// LA, EA and CA are direct elasticities of improvements to L, E and C.
export const defaults = { L: 2, E: 4.5, LA: 0.25, EA: 0.25, CA: 0.045, AA: 0.5, AC: 6.5 };

// Figure 3 with the §3 research aggregator.
// Scenario extension: hold all local elasticities and external growth rates constant.
// Growth inputs are annual multipliers, except C (ECI points/year).
export const extendedDefaults = {
  L: 3, E: 3, K: 3, T: 2, D: 1.22,
  R: 1, C: 0,
  LR: 0.45, ER: 0.45, KR: 0.1, TC: 6.5, DC: 0,
  CR: 0.09, RA: 0.5, AA: 0.5, AC: 6.5,
};

// Keep the highest OpenAI release per month, then retain frontier advances.
// The historical slope sets the initial efficiency growth once, independently
// of later edits to the scenario's capability elasticity.
export function openAIReference(models, today) {
  const releases = new Map();
  for (const row of models) {
    if (row.lab !== "OpenAI" || !row.eci || !Number.isFinite(+row.eci)) continue;
    const date = new Date(row.date + "T00:00:00");
    if (!(date <= today) || date.getFullYear() < 2023) continue;
    const month = 12 * (date.getFullYear() - today.getFullYear()) + date.getMonth() - today.getMonth();
    if (!releases.has(month) || +row.eci > releases.get(month).eci) {
      releases.set(month, { month, model: row.model, date: row.date, eci: +row.eci });
    }
  }
  const frontier = [];
  for (const point of [...releases.values()].sort((a, b) => a.month - b.month)) {
    if (!frontier.length || point.eci > frontier.at(-1).eci) frontier.push(point);
  }
  if (frontier.length < 2) throw new Error("Two OpenAI frontier observations are required.");
  const first = frontier[0];
  const latest = frontier.at(-1);
  const slope = (latest.eci - first.eci) * 12 / (latest.month - first.month);
  return { first, latest, frontier, slope, initialRate: slope / defaults.AC };
}

export function feedback(p) {
  // Total elasticity of improvements to efficiency, Eq. (2) via §3.
  return p.AA + (p.CA ?? p.RA * p.CR) * p.AC;
}

// Solve one interval with fixed policy, anchored to the efficiency stock at its start.
function interval(p, start, compute, freezeModels) {
  const t0 = start?.t ?? 0;
  const a0 = start?.level.A ?? 0;
  const simple = p.CA !== undefined;
  const input = { L: Math.log(p.L), E: Math.log(p.E) };
  const stopped = compute === "stop";
  if (compute !== "grow") input.E = stopped ? null : 0;

  // b is the trend in improvements with A held fixed, q is net feedback.
  let c = 0, r = 0, cr = 0, b;
  let noEffort = false;
  if (simple) {
    b = p.LA * input.L + p.EA * (input.E ?? 0);
  } else {
    Object.assign(input, { K: Math.log(p.K), T: Math.log(p.T), D: Math.log(p.D) });
    c = p.C + p.TC * input.T + p.DC * input.D;
    cr = freezeModels ? 0 : p.CR;
    r = Math.log(p.R) + p.LR * input.L + p.ER * (input.E ?? 0) + p.KR * input.K + cr * c;
    b = p.RA * r;
    noEffort = stopped && p.ER > 0;
  }
  const q = (freezeModels ? p.AA : feedback(p)) - 1;
  const noProgress = p.initialRate === 0 || (simple ? stopped && p.EA > 0 : noEffort && p.RA > 0);
  const initial = noProgress ? 0 : start?.growth.A ?? p.initialRate;

  // For a = ln(A/A_start), da/dt = initial * exp(b*dt + q*a).
  // Integrate analytically, retaining the limits at b = 0 and q = 0.
  return t => {
    const dt = t - t0;
    const integral = initial * (b === 0 ? dt : Math.expm1(b * dt) / b);
    if (q * integral >= 1) return null;
    const a = q === 0 ? integral : -Math.log1p(-q * integral) / q;
    const g = initial * Math.exp(b * dt + q * a);
    const growth = {
      ...input, A: g, C: c + p.AC * g,
      flow: noProgress ? null : b + (1 + q) * g,
    };
    // A null log level means an exactly zero quantity, with undefined log growth.
    const level = {
      A: a0 + a, C: c * t + p.AC * (a0 + a),
      flow: noProgress ? null : (start?.level.flow ?? 0) + b * dt + (1 + q) * a,
    };
    if (!simple) {
      growth.R = noEffort ? null : r + cr * p.AC * g;
      level.R = noEffort ? null : (start?.level.R ?? 0) + r * dt + cr * p.AC * a;
    }
    for (const key in input) {
      level[key] = input[key] === null ? null : (start?.level[key] ?? 0) + input[key] * dt;
    }
    if (![...Object.values(level), ...Object.values(growth)].every(x => x === null || Number.isFinite(x))) return null;
    return { t, level, growth };
  };
}

export function simulate(p, years, { month = 0, compute = "grow", freezeModels = false } = {}) {
  const rows = [];
  let evaluate = interval(p, null, "grow", false);
  for (let m = 0; m <= Math.round(years * 12); m++) {
    const t = m / 12;
    let row = evaluate(t);
    if (!row) break;
    if (m === month && (compute !== "grow" || freezeModels)) {
      evaluate = interval(p, row, compute, freezeModels);
      row = evaluate(t);
    }
    if (!row) break;
    rows.push(row);
  }
  return rows;
}

// Illustrative history uses exactly the same unpaced dynamics, solved backwards
// from today's normalization. Stop at the edge of the solution's domain.
export function historyBeforeToday(p, months) {
  const evaluate = interval(p, null, "grow", false);
  const rows = [];
  for (let month = 1; month <= months; month++) {
    const row = evaluate(-month / 12);
    if (!row) break;
    rows.unshift(row);
  }
  return rows;
}
