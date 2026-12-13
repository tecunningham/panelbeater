#!/usr/bin/env python3
"""Deterministic offline builder for datasets/metr-time-horizon/.

Reads archived METR official benchmark_results_1_1.yaml and produces data.csv
with p50 & p80 task-completion time horizons (minutes), 95% CIs, lab attribution,
and SOTA flags. Byte-for-byte deterministic for scripts/audit.py.
"""

from __future__ import annotations

import argparse
import csv
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
SRC_YAML = HERE / "sources" / "benchmark_results_1_1.yaml"

MODEL_CLEAN = {
    "gpt2": ("GPT-2", "OpenAI"),
    "davinci_002": ("davinci-002", "OpenAI"),
    "gpt_3_5_turbo_instruct": ("GPT-3.5 Turbo Instruct", "OpenAI"),
    "gpt_4": ("GPT-4", "OpenAI"),
    "gpt_4_1106_inspect": ("GPT-4 (Nov 2023)", "OpenAI"),
    "gpt_4_turbo_inspect": ("GPT-4 Turbo", "OpenAI"),
    "gpt_4o_inspect": ("GPT-4o", "OpenAI"),
    "claude_3_opus_inspect": ("Claude 3 Opus", "Anthropic"),
    "claude_3_5_sonnet_20240620_inspect": ("Claude 3.5 Sonnet (Jun 2024)", "Anthropic"),
    "claude_3_5_sonnet_20241022_inspect": ("Claude 3.5 Sonnet (Oct 2024)", "Anthropic"),
    "claude_3_7_sonnet_inspect": ("Claude 3.7 Sonnet", "Anthropic"),
    "claude_4_opus_inspect": ("Claude Opus 4", "Anthropic"),
    "claude_4_1_opus_inspect": ("Claude Opus 4.1", "Anthropic"),
    "claude_opus_4_5_inspect": ("Claude Opus 4.5", "Anthropic"),
    "claude_opus_4_6_inspect": ("Claude Opus 4.6", "Anthropic"),
    "claude_mythos_preview_early_inspect": ("Claude Mythos Preview (early)", "Anthropic"),
    "o1_preview": ("o1-preview", "OpenAI"),
    "o1_inspect": ("o1", "OpenAI"),
    "o3_inspect": ("o3", "OpenAI"),
    "gpt_5_2025_08_07_inspect": ("GPT-5", "OpenAI"),
    "gpt_5_1_codex_max_inspect": ("GPT-5.1 Codex Max", "OpenAI"),
    "gpt_5_2": ("GPT-5.2", "OpenAI"),
    "gpt_5_3_codex": ("GPT-5.3 Codex", "OpenAI"),
    "gpt_5_4": ("GPT-5.4", "OpenAI"),
    "gemini_3_pro": ("Gemini 3 Pro", "Google DeepMind"),
    "gemini_3_1_pro": ("Gemini 3.1 Pro", "Google DeepMind"),
}


def infer_name_lab(raw_key: str) -> tuple[str, str]:
    if raw_key in MODEL_CLEAN:
        return MODEL_CLEAN[raw_key]
    low = raw_key.lower()
    if "claude" in low:
        lab = "Anthropic"
    elif "gemini" in low:
        lab = "Google DeepMind"
    elif "grok" in low:
        lab = "xAI"
    elif "deepseek" in low:
        lab = "DeepSeek"
    elif "qwen" in low:
        lab = "Alibaba"
    elif "llama" in low:
        lab = "Meta AI"
    elif any(k in low for k in ("gpt", "o1", "o3", "o4", "davinci")):
        lab = "OpenAI"
    else:
        lab = "Other"
    pretty = raw_key.replace("_inspect", "").replace("_", " ").strip()
    return pretty, lab


def fmt(val) -> str:
    if val is None:
        return ""
    return f"{float(val):.4f}".rstrip("0").rstrip(".")


def build(out_dir: Path) -> None:
    raw = yaml.safe_load(SRC_YAML.read_text(encoding="utf-8"))
    results = raw.get("results", {})
    rows = []
    for key, rec in results.items():
        m = rec.get("metrics", {})
        p50 = m.get("p50_horizon_length", {}) or {}
        p80 = m.get("p80_horizon_length", {}) or {}
        avg = m.get("average_score", {}) or {}
        model, lab = infer_name_lab(key)
        rdate = str(rec.get("release_date", ""))
        rows.append(
            {
                "model_id": key,
                "model": model,
                "lab": lab,
                "date": rdate,
                "is_sota": "true" if m.get("is_sota") else "false",
                "p50_min": fmt(p50.get("estimate")),
                "p50_lo": fmt(p50.get("ci_low")),
                "p50_hi": fmt(p50.get("ci_high")),
                "p80_min": fmt(p80.get("estimate")),
                "p80_lo": fmt(p80.get("ci_low")),
                "p80_hi": fmt(p80.get("ci_high")),
                "average_score": fmt(avg.get("estimate")),
                "benchmark": str(rec.get("benchmark_name", raw.get("benchmark_name", "METR-Horizon-v1.1"))),
            }
        )
    rows.sort(key=lambda r: (r["date"], r["model_id"]))
    out_dir.mkdir(parents=True, exist_ok=True)
    fields = [
        "model_id",
        "model",
        "lab",
        "date",
        "is_sota",
        "p50_min",
        "p50_lo",
        "p50_hi",
        "p80_min",
        "p80_lo",
        "p80_hi",
        "average_score",
        "benchmark",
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
