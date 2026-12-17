#!/usr/bin/env python3
"""Offline deterministic build for /datasets/benchmark-run-costs/.

Epoch AI's benchmark_data.zip has no price or token table, but 18 of its
benchmark files report what each run cost in dollars, how many tokens it used,
or how many steps or hours it took (per task, per run or in total: the column
names say which and are carried through verbatim). This script collects every
such run with its model's release date and score, and fits a model-level cost
index:

    log10(cost) = model effect + benchmark effect

by least squares over (model, benchmark) pairs, taking a model's cost on a
benchmark from its best-scoring run there. 10^(model effect + mean benchmark
effect) is the cost index: roughly, dollars per task on a typical benchmark.

Inputs under sources/ (all extracted unmodified from benchmark_data.zip):
  <benchmark>_external.csv   the 18 files listed in SRC
  model_metadata.csv         model_version -> model_group, release date, organization
  benchmark_metadata.csv     which source files feed the ECI
  eci_scores.csv             per-model ECI (epoch_capabilities_index/eci_scores.csv)

Writes runs.csv, benchmarks.csv, cost_index.csv and cost_index_fit.csv.
Ported from scripts/cost_time.py in github.com/tecunningham/eci-benchmark-logodds.
Stdlib only.
"""

from __future__ import annotations

import argparse
import csv
import math
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent

# file stem -> (display name, score column, {measure: column})
SRC = {
    "aider_polyglot": ("Aider polyglot", "Percent correct", {"cost": "Cost", "steps": "Time per case (seconds)"}),
    "ale_bench": ("ALE-Bench", "Performance", {"cost": "Cost", "tokens": "Total tokens (K)"}),
    "arc_agi": ("ARC-AGI", "Score", {"cost": "Cost per task"}),
    "arc_agi_2": ("ARC-AGI-2", "Score", {"cost": "Cost per task"}),
    "critpt": ("CritPt", "Accuracy", {"cost": "Cost"}),
    "critpt_v2": ("CritPt v2", "Accuracy", {"cost": "Cost"}),
    "cursorbench": ("CursorBench", "Score", {"cost": "Cost per task", "tokens": "Tokens per task", "steps": "Steps per task"}),
    "deepswe": ("DeepSWE", "Pass@1", {"cost": "Mean cost (USD)", "tokens": "Mean output tokens", "steps": "Mean agent steps"}),
    "exploitbench": ("ExploitBench", "Mean capability", {"cost": "Spend"}),
    "frontierswe": ("FrontierSWE", "Score", {"cost": "Average cost (USD)", "steps": "Average duration (hours)"}),
    "gbaeval": ("GBAEval", "Overall score", {"tokens": "Tokens used"}),
    "mazebench": ("MazeBench", "Score", {"cost": "Cost"}),
    "osworld_2": ("OSWorld 2.0", "Binary accuracy", {"cost": "Estimated cost (USD)"}),
    "proofbench": ("ProofBench", "Accuracy", {"cost": "Cost per test (USD)"}),
    "surface_evolver_bench": ("Surface Evolver Bench", "Mean score", {"cost": "Total cost (USD)", "tokens": "Total tokens"}),
    "the_agent_company": ("The Agent Company", "% Resolved", {"cost": "Average costs", "steps": "Average steps"}),
    "weirdml": ("WeirdML", "Accuracy", {"cost": "Cost per run"}),
    "weirdml_v3": ("WeirdML v3", "Max performance", {"cost": "Cost per run", "tokens": "Mean output tokens"}),
}
MEAS = ("cost", "tokens", "steps")
ORG_ALIASES = {"Google": "Google DeepMind", "Microsoft Research": "Microsoft"}
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}")
RIDGE = 1e-6  # pins the one free constant between model and benchmark effects


def read(name: str) -> list[dict]:
    with open(HERE / "sources" / name, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def num(x: str | None) -> float | None:
    try:
        v = float(re.sub(r"[$,]", "", x or ""))
    except ValueError:
        return None
    return v if math.isfinite(v) else None


def lab_of(org: str | None) -> str:
    first = (org or "").split(",")[0].strip()
    return ORG_ALIASES.get(first, first) if first else "Other"


def sig(v: float | None, n: int = 4) -> str:
    return "" if v is None else repr(float(f"{v:.{n}g}"))


def solve(A: list[list[float]], b: list[float]) -> list[float]:
    """Gaussian elimination with partial pivoting."""
    n = len(b)
    M = [row[:] + [b[i]] for i, row in enumerate(A)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(M[r][c]))
        M[c], M[p] = M[p], M[c]
        piv = M[c][c]
        for r in range(c + 1, n):
            f = M[r][c] / piv
            if f:
                Mr, Mc = M[r], M[c]
                for k in range(c, n + 1):
                    Mr[k] -= f * Mc[k]
    x = [0.0] * n
    for c in range(n - 1, -1, -1):
        x[c] = (M[c][n] - sum(M[c][k] * x[k] for k in range(c + 1, n))) / M[c][c]
    return x


def sd(xs: list[float]) -> float:
    m = sum(xs) / len(xs)
    return math.sqrt(sum((x - m) ** 2 for x in xs) / (len(xs) - 1))


def build(out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    mm = [r for r in read("model_metadata.csv") if r["model_version"]]
    group: dict[str, str] = {}
    gdate: dict[str, str] = {}
    glab: dict[str, str] = {}
    for r in mm:
        g = r["model_group"]
        group.setdefault(r["model_version"], g)
        if not g:
            continue
        glab.setdefault(g, lab_of(r["organization"]))
        if DATE_RE.match(r["date"]) and (g not in gdate or r["date"][:10] < gdate[g]):
            gdate[g] = r["date"][:10]
    in_eci = {r["source_file"] for r in read("benchmark_metadata.csv") if r["in_eci"] == "True"}

    runs, benches, pairs = [], [], []
    for stem, (name, score_col, cols) in SRC.items():
        rows = []
        for d in read(f"{stem}_external.csv"):
            date = (d.get("Release date") or "")[:10]
            vals = {m: num(d[cols[m]]) if m in cols else None for m in MEAS}
            vals = {m: v if v is not None and v > 0 else None for m, v in vals.items()}
            if not DATE_RE.match(date) or not any(v is not None for v in vals.values()):
                continue
            rows.append({"run": d.get("Name") or d["Model version"], "model": group.get(d["Model version"], ""),
                         "lab": lab_of(d["Organization"]), "date": date, "score": num(d[score_col]), **vals})
        rows.sort(key=lambda r: (r["date"], r["score"] is None, r["score"] or 0.0, r["run"]))
        for r in rows:
            runs.append([stem, name, r["run"], r["model"], r["lab"], r["date"], sig(r["score"]),
                         sig(r["cost"]), sig(r["tokens"]), sig(r["steps"])])
        benches.append([stem, name, "true" if f"{stem}_external.csv" in in_eci else "false", score_col,
                        cols.get("cost", ""), cols.get("tokens", ""), cols.get("steps", ""), len(rows)])
        # a model's cost on this benchmark: the cost of its best-scoring run (the score a leaderboard shows)
        by_model: dict[str, list[dict]] = {}
        for r in rows:
            if r["cost"] is not None and r["model"]:
                by_model.setdefault(r["model"], []).append(r)
        for g, x in by_model.items():
            scored = [r for r in x if r["score"] is not None]
            if scored:
                cost = max(scored, key=lambda r: r["score"])["cost"]
            else:
                c = sorted(r["cost"] for r in x)
                cost = (c[(len(c) - 1) // 2] + c[len(c) // 2]) / 2
            pairs.append((g, name, math.log10(cost)))

    ms = sorted({p[0] for p in pairs})
    bs = sorted({p[1] for p in pairs})
    mi = {m: i for i, m in enumerate(ms)}
    bi = {b: len(ms) + i for i, b in enumerate(bs)}
    n = len(ms) + len(bs)
    A = [[0.0] * n for _ in range(n)]
    rhs = [0.0] * n
    for i in range(n):
        A[i][i] = RIDGE
    for g, b, lc in pairs:
        i, j = mi[g], bi[b]
        A[i][i] += 1
        A[j][j] += 1
        A[i][j] += 1
        A[j][i] += 1
        rhs[i] += lc
        rhs[j] += lc
    coef = solve(A, rhs)
    bmean = sum(coef[len(ms):]) / len(bs)
    res = [lc - coef[mi[g]] - coef[bi[b]] for g, b, lc in pairs]
    nb: dict[str, int] = {}
    for g, _, _ in pairs:
        nb[g] = nb.get(g, 0) + 1

    # ECI and the models that set a new ECI record (one model per release date, the highest)
    eci_rows = [r for r in read("eci_scores.csv") if r["eci"] and DATE_RE.match(r["date"])]
    eci = {r["Model"]: float(r["eci"]) for r in eci_rows}
    day: dict[str, dict] = {}
    for r in eci_rows:
        if r["date"] not in day or float(day[r["date"]]["eci"]) < float(r["eci"]):
            day[r["date"]] = r
    records, best = set(), -math.inf
    for d in sorted(day):
        if float(day[d]["eci"]) > best:
            best = float(day[d]["eci"])
            records.add(day[d]["Model"])

    def write(name: str, header: list[str], rows: list[list]) -> None:
        with (out_dir / name).open("w", newline="", encoding="utf-8") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(header)
            w.writerows(rows)

    write("runs.csv", ["benchmark_id", "benchmark", "run", "model", "lab", "date", "score", "cost", "tokens", "steps"], runs)
    write("benchmarks.csv", ["benchmark_id", "benchmark", "in_eci", "score_column", "cost_column", "tokens_column",
                             "steps_column", "runs"], benches)
    index = sorted(([m, glab.get(m, "Other"), gdate[m], sig(10 ** (coef[mi[m]] + bmean), 3), nb[m],
                     repr(round(eci[m], 2)) if m in eci else "", "true" if m in records else "false"]
                    for m in ms if m in gdate), key=lambda r: (r[2], r[0]))
    write("cost_index.csv", ["model", "lab", "date", "cost_index", "benchmarks", "eci", "eci_record"], index)
    lcs = [p[2] for p in pairs]
    write("cost_index_fit.csv", ["stat", "value"], [
        ["pairs", len(pairs)], ["models", len(index)], ["benchmarks", len(bs)],
        ["r2", repr(round(1 - (sd(res) / sd(lcs)) ** 2, 3))], ["resid_factor", repr(round(10 ** sd(res), 2))]])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", type=Path, default=HERE)
    build(ap.parse_args().out_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
