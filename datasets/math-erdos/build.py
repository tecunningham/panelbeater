#!/usr/bin/env python3
"""Offline deterministic build for /datasets/math-erdos/.

Computes monthly Erdős problem solved & Lean-formalized stocks from the
archived end-of-month snapshots of teorth/erdosproblems (data/problems.yaml),
tracking BOTH:
  1. Fixed baseline cohort (N = 992 problems present at 2025-08-31) — removes
     catalogue-expansion artifacts when newly transcribed already-solved
     problems are added.
  2. Full expanding catalogue (992 -> 1,221 problems).
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def is_solved(status_state: str) -> bool:
    """Match teorth/erdosproblems resolved status categories."""
    s = (status_state or "").strip().lower()
    return any(k in s for k in ("proved", "disproved", "solved", "proven", "independent"))


def build(out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    src = json.loads((HERE / "sources/teorth_erdosproblems_monthly.json").read_text(encoding="utf-8"))
    snaps = src["snapshots"]
    baseline_ids = {str(p[0]) for p in snaps[0]["problems"]}
    baseline_solved = sum(1 for p in snaps[0]["problems"] if is_solved(p[1]))

    fieldnames = [
        "month",
        "date",
        "fixed_cohort_total",
        "fixed_solved",
        "fixed_lean_formalized",
        "fixed_newly_solved",
        "total_problems",
        "total_solved",
        "lean_formalized",
        "commit_sha",
    ]

    out_path = out_dir / "data.csv"
    with out_path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        for snap in snaps:
            probs = snap["problems"]
            fixed = [p for p in probs if str(p[0]) in baseline_ids]
            f_solved = sum(1 for p in fixed if is_solved(p[1]))
            f_lean = sum(1 for p in fixed if (p[2] or "").strip().lower() == "yes")
            t_solved = sum(1 for p in probs if is_solved(p[1]))
            t_lean = sum(1 for p in probs if (p[2] or "").strip().lower() == "yes")
            w.writerow(
                {
                    "month": snap["month"],
                    "date": snap["date"],
                    "fixed_cohort_total": len(baseline_ids),
                    "fixed_solved": f_solved,
                    "fixed_lean_formalized": f_lean,
                    "fixed_newly_solved": f_solved - baseline_solved,
                    "total_problems": len(probs),
                    "total_solved": t_solved,
                    "lean_formalized": t_lean,
                    "commit_sha": snap["commit_sha"][:10],
                }
            )


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", type=Path, default=HERE)
    args = ap.parse_args()
    build(args.out_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
