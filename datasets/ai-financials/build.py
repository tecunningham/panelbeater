#!/usr/bin/env python3
"""Deterministic offline builder for datasets/ai-financials/.

Reads archived tom-dashboard financial JSONs (revenue.json, capex.json,
valuations.json, ai-topline.json) and eci-benchmark-logodds cost_time.json
and emits 5 clean CSVs:
  - revenue.csv
  - capex.csv
  - valuations.csv
  - topline.csv
  - inference_costs.csv
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE / "sources"


def write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fieldnames, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def extract_time_series(filename: str) -> list[dict[str, str]]:
    raw = json.loads((SRC / filename).read_text(encoding="utf-8"))
    rows = []
    for s in raw.get("series", []):
        if s.get("role") == "trend":
            continue
        sname = s["name"]
        for pt in s.get("points", []):
            rows.append(
                {
                    "date": str(pt["t"]),
                    "series": sname,
                    "value_usd_b": f"{float(pt['y']):.4f}".rstrip("0").rstrip("."),
                    "period": str(pt.get("period", "")),
                    "is_estimate": "true" if pt.get("est") else "false",
                    "note": str(pt.get("note", "")),
                }
            )
    rows.sort(key=lambda r: (r["series"], r["date"]))
    return rows


def extract_inference_costs() -> list[dict[str, str]]:
    raw = json.loads((SRC / "cost_time.json").read_text(encoding="utf-8"))
    models = raw.get("index", {}).get("models", [])
    rows = []
    for item in models:
        # [model_name, lab, date, cost_index, n_benchmarks]
        if len(item) < 4:
            continue
        rows.append(
            {
                "model": str(item[0]),
                "lab": str(item[1]),
                "date": str(item[2]),
                "cost_index": f"{float(item[3]):.6g}",
                "n_benchmarks": str(int(item[4])) if len(item) > 4 else "",
            }
        )
    rows.sort(key=lambda r: (r["date"], r["model"]))
    return rows


def build(out_dir: Path) -> None:
    ts_fields = ["date", "series", "value_usd_b", "period", "is_estimate", "note"]
    write_csv(out_dir / "revenue.csv", ts_fields, extract_time_series("revenue.json"))
    write_csv(out_dir / "capex.csv", ts_fields, extract_time_series("capex.json"))
    write_csv(out_dir / "valuations.csv", ts_fields, extract_time_series("valuations.json"))
    write_csv(out_dir / "topline.csv", ts_fields, extract_time_series("ai-topline.json"))
    write_csv(
        out_dir / "inference_costs.csv",
        ["model", "lab", "date", "cost_index", "n_benchmarks"],
        extract_inference_costs(),
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", type=Path, default=HERE)
    args = parser.parse_args()
    build(args.out_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
