#!/usr/bin/env python3
"""Offline deterministic build for /datasets/eci-frontier/.

Reads ONLY from local sources/eci_data.json and writes models.csv + scores.csv.
Usage:
    python3 datasets/eci-frontier/build.py [--out-dir DIR]
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def build(out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    eci = json.loads((HERE / "sources/eci_data.json").read_text(encoding="utf-8"))
    models = eci["models"]  # [model, lab, date, eci, eci_lo, eci_hi]

    with (out_dir / "models.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["model", "lab", "date", "eci", "eci_lo", "eci_hi"])
        for m in models:
            w.writerow(m)

    with (out_dir / "scores.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["benchmark", "area", "release_date", "model", "lab", "date", "eci", "score"])
        for b in eci["b"]:
            bname, area, rel = b["name"], b["area"], b["rel"]
            for idx, score in b["p"]:
                m = models[idx]
                w.writerow([bname, area, rel, m[0], m[1], m[2], m[3], score])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", type=Path, default=HERE)
    args = ap.parse_args()
    build(args.out_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
