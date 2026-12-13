#!/usr/bin/env python3
"""Deterministic offline builder for datasets/perplexity-metrics/.

Reads archived tom-dashboard perplexity.json (OpenAI internal code-eval
log-perplexity, Microsoft MAI-1/MAI-2 on same eval/tokenizer, plus optional
third-party Tu & ANPI proxy overlays) and writes data.csv.
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC_JSON = HERE / "sources" / "perplexity.json"


def infer_lab(series_name: str, model_label: str) -> str:
    low_s = series_name.lower()
    low_m = model_label.lower()
    if "openai" in low_s:
        return "OpenAI"
    if "microsoft" in low_s:
        return "Microsoft"
    if "anthropic" in low_s or "claude" in low_m:
        return "Anthropic"
    if "google" in low_s or "gemini" in low_m:
        return "Google DeepMind"
    if "xai" in low_s or "grok" in low_m:
        return "xAI"
    if "meta" in low_s or "llama" in low_m:
        return "Meta AI"
    if "deepseek" in low_m:
        return "DeepSeek"
    if "qwen" in low_m:
        return "Alibaba"
    if "kimi" in low_m:
        return "Moonshot"
    if "glm" in low_m:
        return "Z.ai (Zhipu AI)"
    return "Other"


def infer_method(series_name: str) -> str:
    low = series_name.lower()
    if "anpi" in low:
        return "anpi_proxy"
    if "tu estimate" in low:
        return "tu_open_weight"
    return "direct_openai_eval"


def build(out_dir: Path) -> None:
    raw = json.loads(SRC_JSON.read_text(encoding="utf-8"))
    rows = []
    for s in raw.get("series", []):
        sname = s["name"]
        method = infer_method(sname)
        for pt in s.get("points", []):
            label = str(pt.get("label", ""))
            rows.append(
                {
                    "date": str(pt["t"]),
                    "model": label,
                    "lab": infer_lab(sname, label),
                    "series": sname,
                    "measurement_type": method,
                    "log_perplexity": f"{float(pt['y']):.4f}",
                    "is_internal": "true" if pt.get("hollow") else "false",
                    "is_estimate": "true" if pt.get("est") else "false",
                    "note": str(pt.get("note", "")),
                }
            )
    rows.sort(key=lambda r: (r["measurement_type"], r["date"], r["model"]))
    out_dir.mkdir(parents=True, exist_ok=True)
    fields = [
        "date",
        "model",
        "lab",
        "series",
        "measurement_type",
        "log_perplexity",
        "is_internal",
        "is_estimate",
        "note",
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
