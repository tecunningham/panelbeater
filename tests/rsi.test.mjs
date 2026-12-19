import test from "node:test";
import assert from "node:assert/strict";
import { defaults, feedback, historyBeforeToday, simulate } from "../src/dashboards/rsi-model.js";

const close = (a, b) => assert.ok(Math.abs(a - b) < 1e-10, `${a} differs from ${b}`);
const unpaced = simulate(defaults, 5);
const fixed = { ...defaults, A: 100, L: 0, E: 0, K: 0, T: 0, D: 0, AC: 1 };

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
  close(paced[60].level.R - paced[12].level.R, 4 * 1.1);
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
  close(paced[60].level.C - unpaced[12].level.C, 4 * 0.7 * 6.5);
});

test("a zero elasticity removes the associated policy effect", () => {
  const p = { ...defaults, ER: 0, CR: 0 };
  const paced = simulate(p, 5, { month: 9, compute: "stop", freezeModels: true });
  close(paced[60].level.C, simulate(p, 5)[60].level.C);
});

test("modeled history and pacing meet at today's normalized frontier", () => {
  const history = historyBeforeToday(defaults);
  assert.equal(history.length, 12);
  assert.equal(history[0].t, -1);
  assert.ok(history.at(-1).level.C < 0);
  for (const compute of ["grow", "freeze", "stop"]) {
    const paced = simulate(defaults, 1, { compute, freezeModels: true });
    close(paced[0].level.C, 0);
    close(paced[0].level.A, 0);
    assert.ok(paced[12].level.C < unpaced[12].level.C);
  }
});
