#!/usr/bin/env python3
"""Deterministic offline builder for datasets/forecastbench-error/.

Parses official ForecastBench leaderboard_baseline.csv and
leaderboard_tournament.csv into clean data.csv with difficulty-adjusted
accuracy (higher = better), Brier scores (overall, dataset, market), 95% CIs,
human benchmark flags (Superforecaster / Public), and inferred release dates
from model strings + datasets/eci-frontier/models.csv.
"""

from __future__ import annotations

import argparse
import csv
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE / "sources"
ECI_MODELS = HERE.parent / "eci-frontier" / "models.csv"

DATE_RE_DASH = re.compile(r"(202\d)-(\d{2})-(\d{2})")
DATE_RE_COMPACT = re.compile(r"(202\d)(\d{2})(\d{2})")
CI_RE = re.compile(r"\[\s*([0-9.\-]+)\s*,\s*([0-9.\-]+)\s*\]")


def canon(s: str) -> str:
    s = s.lower().strip()
    s = re.sub(r"-scratchpad|-freeze|-without-freeze|-base|-instruct|-preview", "", s)
    s = re.sub(r"202\d-?\d{2}-?\d{2}", "", s)
    s = re.sub(r"[^a-z0-9.]+", " ", s).strip()
    return s


def load_eci_dates() -> dict[str, str]:
    out: dict[str, str] = {}
    if not ECI_MODELS.is_file():
        return out
    with ECI_MODELS.open("r", encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh):
            k = canon(r["model"])
            if k and k not in out:
                out[k] = r["date"]
    return out


def infer_date(model: str, eci_dates: dict[str, str]) -> str:
    m = DATE_RE_DASH.search(model)
    if m:
        return f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
    m2 = DATE_RE_COMPACT.search(model)
    if m2:
        yr, mo, dy = int(m2.group(1)), int(m2.group(2)), int(m2.group(3))
        if 1 <= mo <= 12 and 1 <= dy <= 31:
            return f"{yr:04d}-{mo:02d}-{dy:02d}"
    k = canon(model)
    if k in eci_dates:
        return eci_dates[k]
    return ""


def parse_ci(s: str) -> tuple[str, str]:
    m = CI_RE.search(s or "")
    if not m:
        return ("", "")
    return (m.group(1), m.group(2))


def parse_board(path: Path, board_name: str, eci_dates: dict[str, str], limit: int | None = None) -> list[dict[str, str]]:
    rows = []
    with path.open("r", encoding="utf-8", newline="") as fh:
        for idx, r in enumerate(csv.DictReader(fh)):
            if limit is not None and idx >= limit:
                break
            model = (r.get("Model") or "").strip()
            org = (r.get("Model Organization") or r.get("Team") or "").strip()
            overall = (r.get("Overall") or "").strip()
            brier = (r.get("Brier Overall") or "").strip()
            if not model or not overall:
                continue
            ci_lo, ci_hi = parse_ci(r.get("Overall 95% CI", ""))
            is_human = "true" if ("superforecaster" in model.lower() or "public median" in model.lower()) else "false"
            rdate = "" if is_human == "true" else infer_date(model, eci_dates)
            rows.append(
                {
                    "board": board_name,
                    "rank": (r.get("Rank") or "").strip(),
                    "org": org,
                    "model": model,
                    "date": rdate,
                    "is_human": is_human,
                    "overall_acc": overall,
                    "overall_lo": ci_lo,
                    "overall_hi": ci_hi,
                    "dataset_acc": (r.get("Dataset") or "").strip(),
                    "market_acc": (r.get("Market") or "").strip(),
                    "brier_overall": brier,
                    "brier_dataset": (r.get("Brier Dataset") or "").strip(),
                    "brier_market": (r.get("Brier Market") or "").strip(),
                    "n_questions": (r.get("N") or "").strip(),
                }
            )
    return rows


def build(out_dir: Path) -> None:
    eci_dates = load_eci_dates()
    rows = parse_board(SRC / "leaderboard_baseline.csv", "baseline", eci_dates)
    # Include top 40 tournament entries (including Superforecaster & top ensembles)
    rows += parse_board(SRC / "leaderboard_tournament.csv", "tournament", eci_dates, limit=40)

    out_dir.mkdir(parents=True, exist_ok=True)
    fields = [
        "board",
        "rank",
        "org",
        "model",
        "date",
        "is_human",
        "overall_acc",
        "overall_lo",
        "overall_hi",
        "dataset_acc",
        "market_acc",
        "brier_overall",
        "brier_dataset",
        "brier_market",
        "n_questions",
    ]
    with (out_dir / "data.csv").open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", type=Path, default=HERE)
    args = parser.parse_args()
    build(args.out_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
