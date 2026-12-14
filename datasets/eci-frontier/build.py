#!/usr/bin/env python3
"""Offline deterministic build for /datasets/eci-frontier/.

Inputs under sources/:
  eci_scores.csv       Epoch AI, https://epoch.ai/data/eci_scores.csv
                       (one row per model: ECI with 90% CI, date, organization)
  eci_benchmarks.csv   Epoch AI, https://epoch.ai/data/eci_benchmarks.csv
                       (model x benchmark scores used to fit the ECI)
  benchmark_areas.csv  Hand coding: benchmark -> domain area used for faceting.
                       A benchmark missing here is written with area "Other".

Writes models.csv (model, lab, date, eci, eci_lo, eci_hi) and scores.csv
(benchmark, area, release_date, model, lab, date, eci, score).

`lab` is Epoch's first listed organization, with two normalizations kept from
the earlier snapshot so lab colours stay stable: Google -> Google DeepMind,
Microsoft Research -> Microsoft. Where Epoch leaves organization blank, the lab
is read from the model-name family (LAB_BY_PREFIX) or set to "Other".
"""

from __future__ import annotations

import argparse
import csv
from pathlib import Path

HERE = Path(__file__).resolve().parent
ORG_ALIASES = {"Google": "Google DeepMind", "Microsoft Research": "Microsoft"}
LAB_BY_PREFIX = [("PaLM", "Google DeepMind"), ("Qwen", "Alibaba"),
                 ("CodeQwen", "Alibaba"), ("DeepSeek", "DeepSeek"), ("Yi-", "01.AI")]


def read(name: str) -> list[dict]:
    with open(HERE / "sources" / name, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def lab_of(row: dict) -> str:
    org = (row["Organization"] or "").split(",")[0].strip()
    if org:
        return ORG_ALIASES.get(org, org)
    for prefix, lab in LAB_BY_PREFIX:
        if row["Display name"].startswith(prefix):
            return lab
    return "Other"


def num(x: str) -> str:
    return repr(round(float(x), 2)) if x else ""


def build(out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    models = sorted(read("eci_scores.csv"), key=lambda r: (r["date"], r["Display name"]))
    by_name = {}
    with (out_dir / "models.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["model", "lab", "date", "eci", "eci_lo", "eci_hi"])
        for r in models:
            row = [r["Display name"], lab_of(r), r["date"], num(r["eci"]),
                   num(r["eci_ci_low"]), num(r["eci_ci_high"])]
            by_name[r["Model"]] = row
            w.writerow(row)

    areas = {r["benchmark"]: r["area"] for r in read("benchmark_areas.csv")}
    scores = sorted(read("eci_benchmarks.csv"),
                    key=lambda r: (r["benchmark"], r["date"], r["Model"]))
    with (out_dir / "scores.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["benchmark", "area", "release_date", "model", "lab", "date", "eci", "score"])
        for r in scores:
            m = by_name.get(r["Model"])
            if not m:
                continue
            w.writerow([r["benchmark"], areas.get(r["benchmark"], "Other"),
                        r["benchmark_release_date"], m[0], m[1], m[2], m[3],
                        repr(round(float(r["performance"]), 6))])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", type=Path, default=HERE)
    build(ap.parse_args().out_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
