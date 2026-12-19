// Cunningham et al. (July 2026), Fig. 3 with the §3 research aggregator.
// Scenario extension: hold all local elasticities and external growth rates constant.
// Growth inputs are continuous annual percentages, except C (ECI points/year).
export const defaults = {
  L: 110, E: 110, K: 110, T: 70, D: 20,
  R: 0, flow: 0, A: 110, C: 0,
  LR: 0.45, ER: 0.45, KR: 0.1, TC: 6.5, DC: 0,
  CR: 0.09, RA: 0.5, AA: 0.5, AC: 6.5,
};

export function feedback(p) {
  // Total elasticity of improvements to efficiency, Eq. (2) via §3.
  return p.AA + p.RA * p.CR * p.AC;
}

// Solve one interval with fixed policy, anchored to the efficiency stock at its start.
function interval(p, start, compute, freezeModels) {
  const t0 = start?.t ?? 0;
  const a0 = start?.level.A ?? 0;
  const input = { L: p.L / 100, E: p.E / 100, K: p.K / 100, T: p.T / 100, D: p.D / 100 };
  const stopped = compute === "stop";
  if (compute !== "grow") input.E = stopped ? null : 0;
  const c = p.C + p.TC * input.T + p.DC * input.D;
  const cr = freezeModels ? 0 : p.CR;
  const r = p.R / 100 + p.LR * input.L + p.ER * (input.E ?? 0) + p.KR * input.K + cr * c;
  const b = p.flow / 100 + p.RA * r;
  const q = p.AA + p.RA * cr * p.AC - 1;
  const noEffort = stopped && p.ER > 0;
  const noProgress = noEffort && p.RA > 0;
  const initial = noProgress ? 0 : start?.growth.A ?? p.A / 100;

  // For a = ln(A/A_start), da/dt = initial * exp(b*dt + q*a).
  // Integrate analytically, retaining the limits at b = 0 and q = 0.
  return t => {
    const dt = t - t0;
    const integral = initial * (b === 0 ? dt : Math.expm1(b * dt) / b);
    if (q * integral >= 1) return null;
    const a = q === 0 ? integral : -Math.log1p(-q * integral) / q;
    const g = initial * Math.exp(b * dt + q * a);
    const growth = {
      ...input, A: g, C: c + p.AC * g, R: noEffort ? null : r + cr * p.AC * g,
      flow: noProgress ? null : b + (1 + q) * g,
    };
    // A null log level means an exactly zero quantity, with undefined log growth.
    const level = {
      A: a0 + a, C: c * t + p.AC * (a0 + a),
      R: noEffort ? null : (start?.level.R ?? 0) + r * dt + cr * p.AC * a,
      flow: noProgress ? null : (start?.level.flow ?? 0) + b * dt + (1 + q) * a,
    };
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
  for (let m = 0; m <= years * 12; m++) {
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
export function historyBeforeToday(p) {
  const evaluate = interval(p, null, "grow", false);
  const rows = [];
  for (let month = 1; month <= 12; month++) {
    const row = evaluate(-month / 12);
    if (!row) break;
    rows.unshift(row);
  }
  return rows;
}
