import test from "node:test";
import assert from "node:assert/strict";
import { defaults as simpleDefaults, extendedDefaults, openAIReference, feedback, historyBeforeToday, simulate } from "../src/dashboards/rsi-model.js";

const defaults = { ...extendedDefaults, initialRate: Math.log(3) };
const close = (a, b) => assert.ok(Math.abs(a - b) < 1e-10, `${a} differs from ${b}`);
const unpaced = simulate(defaults, 5);
const fixed = { ...defaults, initialRate: 1, L: 1, E: 1, K: 1, T: 1, D: 1, AC: 1 };

test("with fixed inputs growth is constant at the threshold and rises above it", () => {
  const threshold = { ...fixed, CR: 1 };
  assert.equal(feedback(threshold), 1);
  close(simulate(threshold, 5).at(-1).level.A, 5);
  assert.ok(simulate(fixed, 1).at(-1).growth.A < 1);
  const explosive = simulate({ ...fixed, CR: 3 }, 5);
  // A' = A², A(0) = 1. A diverges at t = 1.
  assert.equal(explosive.length, 12);
  close(explosive[6].growth.A, 2);
});

test("freezing deployed models holds research feedback fixed, not frontier ECI", () => {
  const paced = simulate(defaults, 5, { month: 12, freezeModels: true });
  assert.deepEqual(paced.slice(0, 12), unpaced.slice(0, 12));
  close(paced[12].level.C, unpaced[12].level.C);
  close(paced[60].level.R - paced[12].level.R, 4 * Math.log(3));
  assert.ok(paced[60].level.C > paced[12].level.C);
  assert.ok(paced[60].level.C < unpaced[60].level.C);
});

test("a compute cap preserves experiments and ongoing improvements", () => {
  const paced = simulate(defaults, 5, { month: 12, compute: "freeze" });
  close(paced[60].level.E, unpaced[12].level.E);
  close(paced[12].growth.A, unpaced[12].growth.A);
  assert.ok(paced[60].growth.A > 0);
  assert.ok(paced[60].level.C < unpaced[60].level.C);
});

test("a complete stop allows ECI gains through training alone at default elasticities", () => {
  const paced = simulate(defaults, 5, { month: 12, compute: "stop" });
  assert.equal(paced[12].level.E, null);
  close(paced[60].level.A, unpaced[12].level.A);
  close(paced[60].level.C - unpaced[12].level.C, 4 * Math.log(2) * 6.5);
});

test("a zero elasticity removes the associated policy effect", () => {
  const p = { ...defaults, ER: 0, CR: 0 };
  const paced = simulate(p, 5, { month: 9, compute: "stop", freezeModels: true });
  close(paced[60].level.C, simulate(p, 5)[60].level.C);
});

test("modeled history and pacing meet at today's normalized frontier", () => {
  const history = historyBeforeToday(defaults, 47);
  assert.equal(history.length, 47);
  assert.equal(history[0].t, -47 / 12);
  assert.ok(history.at(-1).level.C < 0);
  for (const compute of ["grow", "freeze", "stop"]) {
    const paced = simulate(defaults, 1, { compute, freezeModels: true });
    close(paced[0].level.C, 0);
    close(paced[0].level.A, 0);
    assert.ok(paced[12].level.C < unpaced[12].level.C);
  }
});

test("annual factors allow flat and contracting inputs", () => {
  const end = simulate({ ...defaults, initialRate: 0, E: 0.5, D: 1 }, 2).at(-1);
  close(Math.exp(end.level.E), 0.25);
  close(Math.exp(end.level.D), 1);
  close(Math.exp(end.level.A), 1);
  close(Math.exp(end.growth.T), 2);
  assert.equal(end.level.flow, null);
});

test("OpenAI baseline keeps monthly records and excludes other labs and future releases", () => {
  const row = (date, eci, lab = "OpenAI") => ({ date, eci, lab });
  const ref = openAIReference([
    row("2026-01-02", 150), row("2025-01-15", 137), row("2026-01-13", 149),
    row("2025-05-01", 155, "Other"), row("2025-09-01", 130), row("2026-06-02", 200),
  ], new Date(2026, 5, 1));
  assert.deepEqual(ref.frontier.map(d => d.eci), [137, 150]);
  close(ref.initialRate, 2);
  close(ref.slope, 13);
});

const simple = { ...simpleDefaults, initialRate: 2 };

test("simple flow comes directly from labor, experiments, efficiency and deployed capabilities", () => {
  const [start, next] = simulate(simple, 1);
  const { LA, EA, AA, CA, AC, L, E } = simple;
  close(start.growth.flow, LA * Math.log(L) + EA * Math.log(E) + AA * 2 + CA * AC * 2);
  close(next.level.flow, LA * next.level.L + EA * next.level.E + AA * next.level.A + CA * next.level.C);
  close(next.growth.A, 2 * Math.exp(next.level.flow - next.level.A));
  assert.deepEqual(Object.keys(next.level).sort(), ["A", "C", "E", "L", "flow"]);
});

test("freezing deployment removes incremental capability feedback from the policy date", () => {
  const full = simulate(simple, 2);
  const paced = simulate(simple, 2, { month: 12, freezeModels: true });
  assert.deepEqual(paced.slice(0, 12), full.slice(0, 12));
  close(paced[12].level.C, full[12].level.C);
  close(full[12].growth.flow - paced[12].growth.flow, simple.CA * full[12].growth.C);
  assert.ok(paced[24].level.C < full[24].level.C);
});

test("a full experiment stop holds simple ECI flat unless E has zero elasticity", () => {
  const stopped = simulate(simple, 2, { month: 6, compute: "stop" });
  close(stopped[24].level.C, stopped[6].level.C);
  close(stopped[24].growth.A, 0);
  const independent = simulate({ ...simple, EA: 0 }, 2, { compute: "stop" });
  assert.ok(independent[24].level.C > 0);
});
