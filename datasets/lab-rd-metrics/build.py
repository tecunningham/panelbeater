#!/usr/bin/env python3
"""Deterministic offline builder for datasets/lab-rd-metrics/.

Reads archived tom-dashboard Anthropic/lab AI R&D JSONs:
  - rd-run-rate.json & ant-pnl.json -> rd_spend.csv
  - rd-composition.json & personnel.json -> rd_breakdown.csv
  - uplift.json -> uplift.csv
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


def build(out_dir: Path) -> None:
    # 1. rd_spend.csv (Anthropic R&D run rate + P&L lines)
    rd_rows = []
    for fn, table_tag in [("rd-run-rate.json", "rd_run_rate"), ("ant-pnl.json", "anthropic_pnl")]:
        d = json.loads((SRC / fn).read_text(encoding="utf-8"))
        for s in d.get("series", []):
            if s.get("role") == "trend" or "window" in s.get("name", "").lower():
                continue
            for pt in s.get("points", []):
                rd_rows.append(
                    {
                        "lab": "Anthropic",
                        "table": table_tag,
                        "date": str(pt["t"]),
                        "metric": s["name"],
                        "value_usd_b": f"{float(pt['y']):.4f}".rstrip("0").rstrip("."),
                        "period": str(pt.get("period", "")),
                        "note": str(pt.get("note", "")),
                    }
                )
    rd_rows.sort(key=lambda r: (r["table"], r["metric"], r["date"]))
    write_csv(
        out_dir / "rd_spend.csv",
        ["lab", "table", "date", "metric", "value_usd_b", "period", "note"],
        rd_rows,
    )

    # 2. rd_breakdown.csv (categorical bar compositions: compute vs non-compute; cash vs SBC)
    brk_rows = []
    for fn, group_tag in [("rd-composition.json", "rd_composition"), ("personnel.json", "personnel_cost")]:
        d = json.loads((SRC / fn).read_text(encoding="utf-8"))
        cats = d.get("categories", [])
        for s in d.get("series", []):
            vals = s.get("values", [])
            for idx, (cat, val) in enumerate(zip(cats, vals)):
                if val is None:
                    continue
                brk_rows.append(
                    {
                        "lab": "Anthropic",
                        "group": group_tag,
                        "order": str(idx),
                        "period": str(cat),
                        "component": s["name"],
                        "value_usd_b": f"{float(val):.4f}".rstrip("0").rstrip("."),
                    }
                )
    write_csv(
        out_dir / "rd_breakdown.csv",
        ["lab", "group", "order", "period", "component", "value_usd_b"],
        brk_rows,
    )

    # 3. uplift.csv (Anthropic staff uplift + external coding/R&D productivity studies)
    up_d = json.loads((SRC / "uplift.json").read_text(encoding="utf-8"))
    up_rows = []
    for s in up_d.get("series", []):
        if s.get("role") == "trend":
            continue
        sname = s["name"]
        is_lit = sname.lower().startswith("other studies")
        for pt in s.get("points", []):
            up_rows.append(
                {
                    "date": str(pt["t"]),
                    "lab": "External literature" if is_lit else "Anthropic",
                    "series": sname,
                    "multiplier_x": f"{float(pt['y']):.4f}".rstrip("0").rstrip("."),
                    "label": str(pt.get("label", "")),
                    "is_estimate": "true" if pt.get("est") else "false",
                    "note": str(pt.get("note", "")),
                }
            )
    up_rows.sort(key=lambda r: (r["lab"], r["date"], r["series"]))
    write_csv(
        out_dir / "uplift.csv",
        ["date", "lab", "series", "multiplier_x", "label", "is_estimate", "note"],
        up_rows,
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", type=Path, default=HERE)
    args = parser.parse_args()
    build(args.out_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
