#!/usr/bin/env python3
"""Offline deterministic build for /datasets/math-erdos/.

Normalizes line endings from local sources/erdos-database-history.csv into data.csv.
"""

from __future__ import annotations

import argparse
from pathlib import Path

HERE = Path(__file__).resolve().parent


def build(out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    raw = (HERE / "sources/erdos-database-history.csv").read_text(encoding="utf-8")
    normalized = raw.replace("\r\n", "\n").replace("\r", "\n")
    (out_dir / "data.csv").write_text(normalized, encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", type=Path, default=HERE)
    args = ap.parse_args()
    build(args.out_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
