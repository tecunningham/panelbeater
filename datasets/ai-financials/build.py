#!/usr/bin/env python3
"""Deterministic offline builder for datasets/ai-financials/.

Every number is derived from the original publishers' files archived under
sources/upstream/<group>/ (fetched by acquisition/*.py; each group has its own
sources.json with URL, retrieval time and SHA-256):
  epoch/   Epoch AI: Data on AI companies; Benchmarking hub download
  menlo/   Menlo Ventures: 2026 State of Enterprise AI report
  sec/, nvidia/, census/   capex, Nvidia data-center revenue, US data-center
           construction (see derive/capex.py and acquisition/REPORT_capex.md)
The one exception is sources/copied/anthropic_booked_revenue.csv (quarterly
booked revenue from Anthropic's S-1, which could not be fetched): its rows are
marked "Copied, not yet re-derived" in their note.

Writes revenue.csv, capex.csv, valuations.csv, topline.csv, inference_costs.csv.
"""
from __future__ import annotations

import argparse
import csv
import importlib.util
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE / "sources"
UP = SRC / "upstream"
TS_FIELDS = ["date", "series", "value_usd_b", "period", "is_estimate", "note", "source_url"]


def _load(name: str):
    spec = importlib.util.spec_from_file_location(f"pb_aif_{name}", HERE / "derive" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fieldnames, lineterminator="\n", extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def _sorted(rows: list[dict]) -> list[dict]:
    for r in rows:
        r.setdefault("source_url", "")
    return sorted(rows, key=lambda r: (r["series"], r["date"], r["value_usd_b"]))


def build(out_dir: Path) -> None:
    labs = _load("labs")
    capex = _load("capex").derive(UP)

    revenue = labs.revenue(UP, SRC / "copied" / "anthropic_booked_revenue.csv")
    topline = list(capex["topline"])
    for r in revenue:
        if r["series"] == "OpenAI + Anthropic":
            topline.append(dict(r, series="OpenAI + Anthropic revenue run rate"))

    write_csv(out_dir / "revenue.csv", TS_FIELDS, _sorted(revenue))
    write_csv(out_dir / "capex.csv", TS_FIELDS, _sorted(list(capex["capex"])))
    write_csv(out_dir / "valuations.csv", TS_FIELDS, _sorted(labs.valuations(UP)))
    write_csv(out_dir / "topline.csv", TS_FIELDS, _sorted(topline))
    write_csv(out_dir / "inference_costs.csv", ["model", "lab", "date", "cost_index", "n_benchmarks"],
              labs.inference_costs(UP))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", type=Path, default=HERE)
    args = parser.parse_args()
    build(args.out_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
