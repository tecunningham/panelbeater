#!/usr/bin/env python3
"""Deterministic offline builder for datasets/perplexity-metrics/.

Reads archived primary sources:
  - sources/perplexity.json (OpenAI internal code-eval log-perplexity, Microsoft MAI-1/MAI-2
    on the same eval/tokenizer, plus optional third-party Tu & ANPI proxy overlays)
  - sources/anthropic_pacing.html (Anthropic Dec 4, 2026 released pretraining loss series
    on Anthropic's internal codebase + exact Anthropic & OpenAI AECI-vs-loss pairs)
  - sources/uncheatable_eval_2026_10.json (48 open-weight base models evaluated apples-to-apples
    in bits-per-byte on the identical fresh Oct 2026 UncheatableEval 15-domain corpus)

Produces:
  - data.csv           (backwards-compatible OpenAI + Microsoft + Tu + ANPI table)
  - anthropic_loss.csv (22 exact Anthropic pretraining loss points + AECI scores where paired)
  - open_weight_bpb.csv (48 open-weight base models on identical Oct 2026 corpus)

Byte-for-byte deterministic for scripts/audit.py.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC_JSON = HERE / "sources" / "perplexity.json"
SRC_ANT_HTML = HERE / "sources" / "anthropic_pacing.html"
SRC_UE_JSON = HERE / "sources" / "uncheatable_eval_2026_10.json"

MONTH_MAP = {
    "Jan": "01", "Feb": "02", "Mar": "03", "Apr": "04", "May": "05", "Jun": "06",
    "Jul": "07", "Aug": "08", "Sep": "09", "Oct": "10", "Nov": "11", "Dec": "12",
}

# Verified release dates where HF repo mirror or local path lacks createdAt
UE_DATE_OVERRIDES = {
    "Meta-Llama-3.1-8B": "2024-07-23",
    "Ministral-3-8B-Base-2512": "2025-12-02",
    "Ministral-3-14B-Base-2512": "2025-12-02",
    "rwkv7-g1n-7.2b-20261212-ctx65536": "2026-12-12",
    "rwkv7-g1n-13.3b-20261212-ctx65536": "2026-12-12",
}


def infer_lab(series_name: str, model_label: str) -> str:
    low_s = series_name.lower()
    low_m = model_label.lower()
    if "openai" in low_s:
        return "OpenAI"
    if "microsoft" in low_s:
        return "Microsoft"
    if "anthropic" in low_s or "claude" in low_m:
        return "Anthropic"
    if "google" in low_s or "gemini" in low_m or "gemma" in low_m:
        return "Google DeepMind"
    if "xai" in low_s or "grok" in low_m:
        return "xAI"
    if "meta" in low_s or "llama" in low_m:
        return "Meta AI"
    if "mistral" in low_m or "ministral" in low_m:
        return "Mistral"
    if "deepseek" in low_m:
        return "DeepSeek"
    if "qwen" in low_m:
        return "Alibaba"
    if "kimi" in low_m:
        return "Moonshot"
    if "glm" in low_m:
        return "Z.ai (Zhipu AI)"
    if "olmo" in low_m or "allenai" in low_s:
        return "AllenAI"
    if "nvidia" in low_m or "nemotron" in low_m:
        return "NVIDIA"
    if "seed" in low_m or "bytedance" in low_s:
        return "ByteDance"
    if "granite" in low_m or "ibm" in low_s:
        return "IBM"
    if "rwkv" in low_m:
        return "RWKV"
    return "Other"


def infer_method(series_name: str) -> str:
    low = series_name.lower()
    if "anpi" in low:
        return "anpi_proxy"
    if "tu estimate" in low:
        return "tu_open_weight"
    return "direct_openai_eval"


def parse_anthropic_loss() -> list[dict]:
    html = SRC_ANT_HTML.read_text(encoding="utf-8", errors="ignore")
    labels = re.findall(r'aria-label="([^"]+)"', html)

    # 1. Extract AECI scores by model name from Figure 2/3 aria-labels so we can pair loss vs AECI
    aeci_by_model: dict[str, float] = {}
    for l in labels:
        # Format: "Anthropic: top released models · 3.5 Sonnet: 130.0 Jun 2024" or "Top released models, in date order · 3.5 Sonnet: 130.0 0.28"
        m = re.match(r"^(?:Anthropic: (?:top released|other released|internal) models|Top released models, in date order|Other released models|Unreleased internal models)\s*·\s*([^:]+):\s*(\d+\.\d+)\s+", l)
        if m:
            mname = m.group(1).strip()
            score = float(m.group(2))
            if score > 50:  # AECI scores are ~110..190 (not loss ~0.2..0.9)
                aeci_by_model[mname] = score

    # 2. Extract exact 3-decimal Anthropic pretraining loss points from Figure 1 aria-labels
    rows = []
    seen = set()
    for l in labels:
        m = re.match(
            r"^(Released, lowest loss so far|Other released models|Internal models)\s*·\s*([^:]+):\s*(0\.\d{3})\s+([A-Z][a-z]{2})\s+(\d{4})$",
            l,
        )
        if not m:
            continue
        series_group, model, loss_str, mon, yr = m.groups()
        key = (series_group, model, mon, yr)
        if key in seen:
            continue
        seen.add(key)
        dt = f"{yr}-{MONTH_MAP[mon]}-15"
        aeci = aeci_by_model.get(model.strip())
        rows.append(
            {
                "date": dt,
                "model": model.strip(),
                "lab": "Anthropic",
                "series_group": series_group,
                "is_frontier": "true" if series_group == "Released, lowest loss so far" else "false",
                "is_internal": "true" if series_group == "Internal models" else "false",
                "pretraining_loss": f"{float(loss_str):.3f}",
                "aeci": f"{aeci:.1f}" if aeci is not None else "",
                "source_url": "https://www.anthropic.com/research/measuring-capabilities-pacing-frontier",
            }
        )
    rows.sort(key=lambda r: (r["date"], r["is_internal"], r["model"]))
    return rows


def parse_uncheatable_eval() -> list[dict]:
    raw = json.loads(SRC_UE_JSON.read_text(encoding="utf-8"))
    rows = []
    for rec in raw.get("models", []):
        mname = rec["model"]
        dt = UE_DATE_OVERRIDES.get(mname) or rec.get("hf_created_at") or ""
        if not dt:
            continue
        pb = float(rec["params_b"])
        if pb >= 20:
            tier = "20B–36B"
        elif pb >= 11:
            tier = "12B–15B"
        elif pb >= 6.5:
            tier = "7B–9B"
        else:
            tier = "1B–4B"
        rows.append(
            {
                "date": dt,
                "model": mname,
                "hf_id": rec.get("hf_id", ""),
                "lab": infer_lab(rec.get("hf_id", ""), mname),
                "params_b": f"{pb:.1f}",
                "size_tier": tier,
                "bpb_all": f"{float(rec['bpb_all']):.5f}",
                "bpb_code": f"{float(rec['bpb_code']):.5f}" if rec.get("bpb_code") is not None else "",
                "bpb_stem": f"{float(rec['bpb_stem']):.5f}" if rec.get("bpb_stem") is not None else "",
                "bpb_text": f"{float(rec['bpb_text']):.5f}" if rec.get("bpb_text") is not None else "",
                "n_domains": str(rec.get("n_domains", 15)),
                "is_frontier_all": "false",
                "is_frontier_7b9b": "false",
            }
        )
    rows.sort(key=lambda r: (r["date"], float(r["bpb_all"]), r["model"]))

    # Compute running-min BPB frontier (overall + fixed 7B-9B size tier)
    best_all = 999.0
    best_7b = 999.0
    for r in rows:
        v = float(r["bpb_all"])
        if v < best_all:
            best_all = v
            r["is_frontier_all"] = "true"
        if r["size_tier"] == "7B–9B" and v < best_7b:
            best_7b = v
            r["is_frontier_7b9b"] = "true"
    return rows


def build(out_dir: Path) -> None:
    # 1. Original data.csv (OpenAI + Microsoft + Tu + ANPI) — preserved for #labs compatibility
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
        "date", "model", "lab", "series", "measurement_type",
        "log_perplexity", "is_internal", "is_estimate", "note",
    ]
    with (out_dir / "data.csv").open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)

    # 2. Anthropic released pretraining loss (Dec 4, 2026)
    ant_rows = parse_anthropic_loss()
    ant_fields = [
        "date", "model", "lab", "series_group", "is_frontier", "is_internal",
        "pretraining_loss", "aeci", "source_url",
    ]
    with (out_dir / "anthropic_loss.csv").open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=ant_fields, lineterminator="\n")
        w.writeheader()
        w.writerows(ant_rows)

    # 3. UncheatableEval 2026-10 apples-to-apples open-weight bits-per-byte
    ue_rows = parse_uncheatable_eval()
    ue_fields = [
        "date", "model", "hf_id", "lab", "params_b", "size_tier",
        "bpb_all", "bpb_code", "bpb_stem", "bpb_text", "n_domains",
        "is_frontier_all", "is_frontier_7b9b",
    ]
    with (out_dir / "open_weight_bpb.csv").open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=ue_fields, lineterminator="\n")
        w.writeheader()
        w.writerows(ue_rows)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", type=Path, default=HERE)
    args = parser.parse_args()
    build(args.out_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
