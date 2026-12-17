#!/usr/bin/env python3
"""Deterministic offline builder for datasets/metr-time-horizon/.

Reads archived primary sources:
  - sources/benchmark_results_1_1.yaml (METR-Horizon-v1.1 official YAML)
  - sources/q4_2026/*.json (METR Q4 2026 Capability Update official JSON charts:
    TH1.1+TH2 pooled, TH2 verifiable, MirrorCode, High/Low Lifecycle Cost,
    OpenAI internal delegated research tasks)
  - sources/aisi_cyber_horizon_2026_05.png (UK AISI Autonomous Cyber p80 chart,
    pixel-calibrated with verification overlay sources/audit_aisi_cyber.png)
  - sources/cross_domain/all_data.csv (METR/cross-domain-horizon official repo:
    SWE-bench Verified, LiveCodeBench, MATH, Mock AIME, GPQA Diamond,
    OSWorld, WebArena, RLBench, Tesla FSD)

Produces:
  - data.csv     (backwards-compatible METR-Horizon-v1.1 table used by #labs)
  - horizons.csv (unified multi-metric panel across 16 time-horizon series)

Byte-for-byte deterministic for scripts/audit.py.
"""

from __future__ import annotations

import argparse
import csv
import json
from collections import deque
from pathlib import Path

import numpy as np
import yaml
from PIL import Image

HERE = Path(__file__).resolve().parent
SRC_DIR = HERE / "sources"
SRC_YAML = SRC_DIR / "benchmark_results_1_1.yaml"
SRC_Q4 = SRC_DIR / "q4_2026"
SRC_CD = SRC_DIR / "cross_domain" / "all_data.csv"
SRC_AISI_PNG = SRC_DIR / "aisi_cyber_horizon_2026_05.png"
SRC_OPENAI = SRC_DIR / "openai" / "openai_jagged_frontier.json"
SRC_LYPTUS = SRC_DIR / "lyptus" / "model_summaries_human_2M.csv"
SRC_BARRY = SRC_DIR / "lesswrong_barry_math_horizons.json"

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


def infer_lab(name: str) -> str:
    low = name.lower()
    if any(k in low for k in ("claude", "fable", "mythos", "sonnet", "opus", "haiku")):
        return "Anthropic"
    if any(k in low for k in ("gemini", "minerva", "gemma")):
        return "Google DeepMind"
    if "grok" in low:
        return "xAI"
    if "deepseek" in low:
        return "DeepSeek"
    if "qwen" in low:
        return "Alibaba"
    if "llama" in low:
        return "Meta AI"
    if "mistral" in low:
        return "Mistral"
    if "kimi" in low:
        return "Moonshot"
    if "tesla" in low or low.startswith(("10.", "11.", "12.", "13.")):
        return "Tesla"
    if any(k in low for k in ("gpt", "o1", "o3", "o4", "davinci", "cua", "operator", "codex")):
        return "OpenAI"
    return "Other"


def infer_name_lab(raw_key: str) -> tuple[str, str]:
    if raw_key in MODEL_CLEAN:
        return MODEL_CLEAN[raw_key]
    pretty = raw_key.replace("_inspect", "").replace("_", " ").strip()
    return pretty, infer_lab(raw_key)


def fmt(val) -> str:
    if val is None or val == "":
        return ""
    v = float(val)
    if v > 1e7:  # Cap uninformative numerical infinity CIs from bootstrap tails
        return ""
    return f"{v:.4f}".rstrip("0").rstrip(".")


def extract_aisi_cyber_rows() -> list[dict]:
    """Deterministic pixel-calibration of official UK AISI May 2026 cyber p80 chart."""
    img = Image.open(SRC_AISI_PNG).convert("RGB")
    arr = np.array(img)
    # Major Y ticks verified at y_px = [2070, 1591, 1111, 631] for [6m, 60m, 600m, 6000m]
    y_ticks = np.array([2070.0, 1591.0, 1111.0, 631.0])
    log_mins = np.log10([6.0, 60.0, 600.0, 6000.0])
    b_y, a_y = np.polyfit(log_mins, y_ticks, 1)

    s = 2
    sub = arr[::s, ::s]
    R, G, B = sub[:, :, 0].astype(int), sub[:, :, 1].astype(int), sub[:, :, 2].astype(int)
    Hs, Ws = R.shape
    mask_box = np.zeros((Hs, Ws), dtype=bool)
    # Exclude right legend box (x > 4200)
    mask_box[220 // s : 2360 // s, 320 // s : 4200 // s] = True

    orange_mask = mask_box & (R > 165) & (G > 55) & (G < 115) & (B < 40)
    blue_mask = mask_box & (R < 55) & (G > 40) & (G < 95) & (B > 110)

    def find_blobs(mask):
        vis = np.zeros_like(mask)
        ys, xs = np.where(mask)
        blobs = []
        for y0, x0 in zip(ys, xs):
            if vis[y0, x0]:
                continue
            q = deque([(y0, x0)])
            vis[y0, x0] = True
            pts = []
            while q:
                cy, cx = q.popleft()
                pts.append((cy, cx))
                for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                    ny, nx = cy + dy, cx + dx
                    if 0 <= ny < Hs and 0 <= nx < Ws and mask[ny, nx] and not vis[ny, nx]:
                        vis[ny, nx] = True
                        q.append((ny, nx))
            if 170 <= len(pts) <= 400:
                py = np.array([p[0] for p in pts])
                px = np.array([p[1] for p in pts])
                blobs.append((float(px.mean() * s), float(py.mean() * s)))
        blobs.sort()
        return blobs

    o_blobs = find_blobs(orange_mask)
    b_blobs = find_blobs(blue_mask)

    anthropic_meta = [
        ("Claude 3.7 Sonnet", "2025-02-24"),
        ("Claude Opus 4", "2025-05-22"),
        ("Claude Sonnet 4.5", "2025-09-29"),
        ("Claude Opus 4.5", "2025-11-24"),
        ("Claude Opus 4.6", "2026-02-05"),
        ("Claude Mythos Preview (new)", "2026-04-13"),
    ]
    openai_meta = [
        ("o1", "2024-12-05"),
        ("GPT-5", "2025-08-07"),
        ("GPT-5.3-Codex", "2026-02-05"),
        ("GPT-5.5", "2026-04-30"),
    ]
    assert len(o_blobs) == len(anthropic_meta), f"Expected 6 orange dots, got {len(o_blobs)}"
    assert len(b_blobs) == len(openai_meta), f"Expected 4 blue dots, got {len(b_blobs)}"

    pts = []
    for (model, dt), (_, y_px) in zip(anthropic_meta, o_blobs):
        pts.append((dt, model, "Anthropic", 10 ** ((y_px - a_y) / b_y)))
    for (model, dt), (_, y_px) in zip(openai_meta, b_blobs):
        pts.append((dt, model, "OpenAI", 10 ** ((y_px - a_y) / b_y)))
    pts.sort(key=lambda t: (t[0], t[3]))

    out = []
    best = 0.0
    for dt, model, lab, h_min in pts:
        is_fr = h_min > best
        if is_fr:
            best = h_min
        note = "2.5M token cap; saturates 6 tasks >8h" if ("Mythos" in model or "5.5" in model) else "2.5M token cap; pixel-calibrated from AISI May 2026 chart"
        out.append(
            {
                "metric_id": "aisi_cyber_p80",
                "metric_name": "UK AISI Autonomous Cyber CTF (p80)",
                "group": "frontier",
                "reliability": "80%",
                "domain": "Cybersecurity",
                "model": model,
                "lab": lab,
                "date": dt,
                "horizon_min": fmt(h_min),
                "ci_low_min": "",
                "ci_high_min": "",
                "is_frontier": "true" if is_fr else "false",
                "source_name": "UK AISI (May 2026)",
                "source_url": "https://www.aisi.gov.uk/blog/how-fast-is-autonomous-ai-cyber-capability-advancing",
                "note": note,
            }
        )
    return out


def mark_frontier(rows: list[dict], preserve_existing: bool = False) -> list[dict]:
    rows.sort(key=lambda r: (r["date"], float(r["horizon_min"])))
    if preserve_existing:
        return rows
    # Group by date so multiple models on the same date compare against the prior best
    best = 0.0
    i = 0
    while i < len(rows):
        d = rows[i]["date"]
        j = i
        while j < len(rows) and rows[j]["date"] == d:
            j += 1
        # Highest model on date d beats prior best -> frontier
        day_max = max(float(rows[k]["horizon_min"]) for k in range(i, j))
        marked = False
        for k in range(i, j):
            v = float(rows[k]["horizon_min"])
            if v >= day_max and day_max > best and not marked:
                rows[k]["is_frontier"] = "true"
                marked = True
            else:
                rows[k]["is_frontier"] = "false"
        if day_max > best:
            best = day_max
        i = j
    return rows


def build(out_dir: Path) -> None:
    # 1. Original data.csv (METR-Horizon-v1.1 YAML) — preserved for #labs compatibility
    raw = yaml.safe_load(SRC_YAML.read_text(encoding="utf-8"))
    results = raw.get("results", {})
    v11_rows = []
    for key, rec in results.items():
        m = rec.get("metrics", {})
        p50 = m.get("p50_horizon_length", {}) or {}
        p80 = m.get("p80_horizon_length", {}) or {}
        avg = m.get("average_score", {}) or {}
        model, lab = infer_name_lab(key)
        rdate = str(rec.get("release_date", ""))
        v11_rows.append(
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
    v11_rows.sort(key=lambda r: (r["date"], r["model_id"]))
    out_dir.mkdir(parents=True, exist_ok=True)
    v11_fields = [
        "model_id", "model", "lab", "date", "is_sota",
        "p50_min", "p50_lo", "p50_hi", "p80_min", "p80_lo", "p80_hi",
        "average_score", "benchmark",
    ]
    with (out_dir / "data.csv").open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=v11_fields, lineterminator="\n")
        w.writeheader()
        w.writerows(v11_rows)

    # 2. Unified multi-metric horizons.csv (16 distinct time-horizon series)
    all_h: list[dict] = []
    q4_url = "https://metr.org/blog/2026-11-20-q4-2026-capability-update/"
    v11_url = "https://metr.org/time-horizons/"
    cd_url = "https://metr.org/blog/2025-07-14-how-does-time-horizon-vary-across-domains/"

    # 2a. METR Pooled TH1.1 + TH2 (p50, Nov 2026)
    d_pool = json.loads((SRC_Q4 / "pooled_th11_th2_p50.json").read_text(encoding="utf-8"))
    pool_rows = []
    for r in d_pool["panels"][0]["tables"][0]["rows"]:
        pool_rows.append(
            {
                "metric_id": "metr_pooled_p50",
                "metric_name": "METR Pooled TH1.1 + TH2 (p50)",
                "group": "frontier",
                "reliability": "50%",
                "domain": "SWE / ML / Optimization",
                "model": r["model"],
                "lab": infer_lab(r["model"]),
                "date": r["released"],
                "horizon_min": fmt(r["horizon_minutes"]),
                "ci_low_min": fmt(r.get("horizon_minutes_low_95")),
                "ci_high_min": fmt(r.get("horizon_minutes_high_95")),
                "is_frontier": "true" if r.get("frontier") else "false",
                "source_name": "METR Q4 2026 Update",
                "source_url": q4_url,
                "note": "Combined TH1.1 (222 tasks) + TH2 (36 harder tasks)",
            }
        )
    all_h.extend(mark_frontier(pool_rows, preserve_existing=True))

    # 2b. METR TH1.1 (p50 and p80 from benchmark_results_1_1.yaml)
    th11_p50 = []
    th11_p80 = []
    for r in v11_rows:
        if r["p50_min"]:
            th11_p50.append(
                {
                    "metric_id": "metr_th11_p50",
                    "metric_name": "METR TH1.1 SWE/ML Suite (p50)",
                    "group": "frontier",
                    "reliability": "50%",
                    "domain": "SWE / ML / Cyber",
                    "model": r["model"],
                    "lab": r["lab"],
                    "date": r["date"],
                    "horizon_min": r["p50_min"],
                    "ci_low_min": r["p50_lo"],
                    "ci_high_min": r["p50_hi"],
                    "is_frontier": r["is_sota"],
                    "source_name": "METR TH1.1 (2026)",
                    "source_url": v11_url,
                    "note": "SWAA + HCAST + RE-Bench (222 tasks)",
                }
            )
        if r["p80_min"]:
            th11_p80.append(
                {
                    "metric_id": "metr_th11_p80",
                    "metric_name": "METR TH1.1 SWE/ML Suite (p80)",
                    "group": "frontier",
                    "reliability": "80%",
                    "domain": "SWE / ML / Cyber",
                    "model": r["model"],
                    "lab": r["lab"],
                    "date": r["date"],
                    "horizon_min": r["p80_min"],
                    "ci_low_min": r["p80_lo"],
                    "ci_high_min": r["p80_hi"],
                    "is_frontier": "false",
                    "source_name": "METR TH1.1 (2026)",
                    "source_url": v11_url,
                    "note": "Stricter 80% success threshold on TH1.1",
                }
            )
    all_h.extend(mark_frontier(th11_p50, preserve_existing=True))
    all_h.extend(mark_frontier(th11_p80, preserve_existing=False))

    # 2c. METR TH2 Verifiable (p50) & MirrorCode CLI Replication (p50)
    d_sep = json.loads((SRC_Q4 / "separate_suites_p50.json").read_text(encoding="utf-8"))
    th2_rows = []
    mc_rows = []
    for r in d_sep["panels"][0]["tables"][0]["rows"]:
        s = r.get("series")
        if s == "TH2 (Verifiable)":
            th2_rows.append(
                {
                    "metric_id": "metr_th2_verif_p50",
                    "metric_name": "METR TH2 Verifiable (p50)",
                    "group": "frontier",
                    "reliability": "50%",
                    "domain": "Optimization / ML / Games",
                    "model": r["model"],
                    "lab": infer_lab(r["model"]),
                    "date": r["released"],
                    "horizon_min": fmt(r["horizon_minutes"]),
                    "ci_low_min": fmt(r.get("horizon_minutes_low_95")),
                    "ci_high_min": fmt(r.get("horizon_minutes_high_95")),
                    "is_frontier": "true" if r.get("frontier") else "false",
                    "source_name": "METR Q4 2026 Update",
                    "source_url": q4_url,
                    "note": "AZsPCs, Budget NanoGPT, games + short (<10m) TH1.1 anchors",
                }
            )
        elif s == "MirrorCode":
            mc_rows.append(
                {
                    "metric_id": "mirrorcode_p50",
                    "metric_name": "MirrorCode CLI Replication (p50)",
                    "group": "frontier",
                    "reliability": "50%",
                    "domain": "Weeks-Long Codebase Rebuilds",
                    "model": r["model"],
                    "lab": infer_lab(r["model"]),
                    "date": r["released"],
                    "horizon_min": fmt(r["horizon_minutes"]),
                    "ci_low_min": fmt(r.get("horizon_minutes_low_95")),
                    "ci_high_min": fmt(r.get("horizon_minutes_high_95")),
                    "is_frontier": "true" if r.get("frontier") else "false",
                    "source_name": "Epoch AI & METR (2026)",
                    "source_url": "https://arxiv.org/abs/2606.30182",
                    "note": "75 CLI software replication tasks from spec/tests",
                }
            )
    all_h.extend(mark_frontier(th2_rows, preserve_existing=True))
    all_h.extend(mark_frontier(mc_rows, preserve_existing=True))

    # 2d. METR High-Lifecycle-Cost Tasks (p50) & OpenAI Internal Delegated Research Tasks (p50)
    d_lc = json.loads((SRC_Q4 / "lifecycle_cost_split_p50.json").read_text(encoding="utf-8"))
    hi_cost_rows = []
    oai_res_rows = []
    for tbl in d_lc["panels"][0]["tables"]:
        if tbl["name"] == "models":
            for r in tbl["rows"]:
                if r.get("series") == "Higher relative lifecycle cost":
                    hi_cost_rows.append(
                        {
                            "metric_id": "metr_high_cost_p50",
                            "metric_name": "METR High-Lifecycle-Cost Tasks (p50)",
                            "group": "frontier",
                            "reliability": "50%",
                            "domain": "Costly-to-RL / Realistic Tasks",
                            "model": r["model"],
                            "lab": infer_lab(r["model"]),
                            "date": r["released"],
                            "horizon_min": fmt(r["horizon_minutes"]),
                            "ci_low_min": fmt(r.get("horizon_minutes_low_95")),
                            "ci_high_min": fmt(r.get("horizon_minutes_high_95")),
                            "is_frontier": "true" if r.get("frontier") else "false",
                            "source_name": "METR Q4 2026 Update",
                            "source_url": q4_url,
                            "note": "Upper-half lifecycle cost subset controlling for task length",
                        }
                    )
        elif tbl["name"] == "OpenAI internal research tasks with zero human interventions":
            for r in tbl["rows"]:
                oai_res_rows.append(
                    {
                        "metric_id": "openai_delegated_p50",
                        "metric_name": "OpenAI Delegated Research (p50)",
                        "group": "frontier",
                        "reliability": "50%",
                        "domain": "Internal AI R&D Usage",
                        "model": f"OpenAI fleet ({r['month']})",
                        "lab": "OpenAI",
                        "date": f"{r['month']}-15",
                        "horizon_min": fmt(r["horizon_minutes"]),
                        "ci_low_min": fmt(r.get("horizon_minutes_low_95")),
                        "ci_high_min": fmt(r.get("horizon_minutes_high_95")),
                        "is_frontier": "true",
                        "source_name": "OpenAI (horizon fitted by METR, Q4 2026 Update)",
                        "source_url": q4_url,
                        "note": "Zero-intervention success on tasks OpenAI researchers chose to delegate; task pool not held constant across months",
                    }
                )
    all_h.extend(mark_frontier(hi_cost_rows, preserve_existing=True))
    all_h.extend(mark_frontier(oai_res_rows, preserve_existing=True))

    # 2d-bis. OpenAI delegated research, 80% horizon: Panelbeater's own fit (not published by OpenAI or METR).
    # Per month, a logistic curve in log2(task minutes) is fitted to OpenAI's zero-intervention success
    # rate in seven task-length buckets, weighted by each bucket's share of tasks. Buckets are placed at
    # their geometric midpoints, with 7.5 min for "<15m" and 12 h for "8+h". The same fit reproduces
    # METR's published 50% horizons to within about 1.5% on average, which is why these choices were made.
    oai_buckets = {"<15m": 7.5, "15–30m": 21.2132, "30m–1h": 42.4264, "1–2h": 84.8528, "2–4h": 169.7056, "4–8h": 339.4113, "8+h": 720.0}
    oai_ts = json.loads(SRC_OPENAI.read_text(encoding="utf-8"))["task_success"]["values"]
    logit80 = float(np.log(0.8 / 0.2))

    def oai_p80(ps, xs, ws):
        ys = np.log(ps / (1 - ps))
        X = np.c_[np.ones_like(xs), xs]
        a, b = np.linalg.solve(X.T @ (ws[:, None] * X), X.T @ (ws * ys))
        return float(2 ** ((logit80 - a) / b)) if b < 0 else float("nan")

    rng = np.random.default_rng(20261217)
    oai_p80_rows = []
    for month in sorted({r["month"] for r in oai_ts}):
        rows_m = [r for r in oai_ts if r["month"] == month]
        xs = np.log2([oai_buckets[r["duration"]] for r in rows_m])
        ps = np.array([r["midpoint"] for r in rows_m])
        ws = np.array([r["share_of_tasks"] for r in rows_m])
        ses = np.array([(r["upper"] - r["lower"]) / 3.92 for r in rows_m])
        draws = [oai_p80(np.clip(rng.normal(ps, ses), 0.01, 0.99), xs, ws) for _ in range(2000)]
        lo, hi = np.nanpercentile(draws, [2.5, 97.5])
        oai_p80_rows.append(
            {
                "metric_id": "openai_delegated_p80",
                "metric_name": "OpenAI Delegated Research (p80, own fit)",
                "group": "frontier",
                "reliability": "80%",
                "domain": "Internal AI R&D Usage",
                "model": f"OpenAI fleet ({month})",
                "lab": "OpenAI",
                "date": f"{month}-15",
                "horizon_min": fmt(oai_p80(ps, xs, ws)),
                "ci_low_min": fmt(lo),
                "ci_high_min": fmt(hi),
                "is_frontier": "true",
                "source_name": "Panelbeater fit to OpenAI data",
                "source_url": "https://openai.com/index/research-acceleration-jagged-frontier/#tasks-delegated-to-models-and-success-rates",
                "note": "Not a published figure: share-weighted logistic fit to OpenAI's monthly success rates in seven task-length buckets; interval from resampling the bucket rates only",
            }
        )
    all_h.extend(oai_p80_rows)

    # 2e. UK AISI Autonomous Cyber CTF (p80)
    all_h.extend(extract_aisi_cyber_rows())

    # 2f. Cross-domain benchmarks from METR/cross-domain-horizon (seconds -> minutes)
    cd_specs = [
        ("swe_bench_verified", "swe_bench_verified", "SWE-bench Verified (p50)", "GitHub Issue Resolution"),
        ("livecodebench_2411_2505", "livecodebench", "LiveCodeBench (p50)", "Competitive Programming"),
        ("hendrycks_math", "hendrycks_math", "MATH Competition (p50)", "Competition Math"),
        ("mock_aime", "mock_aime", "Mock AIME (p50)", "Olympiad Math"),
        ("gpqa_diamond", "gpqa_diamond", "GPQA Diamond (p50)", "PhD Science QA"),
        ("osworld", "osworld", "OSWorld Desktop GUI (p50)", "Computer-Use Agents"),
        ("webarena", "webarena", "WebArena Web Agents (p50)", "Web Navigation"),
        ("rlbench", "rlbench", "RLBench Robotics (p50)", "Robotic Manipulation"),
        ("tesla_fsd", "tesla_fsd", "Tesla FSD Autonomous Driving", "Self-Driving (Critical Disengagements)"),
    ]
    cd_raw = list(csv.DictReader(SRC_CD.open(encoding="utf-8")))
    for raw_b, mid, mname, dom in cd_specs:
        seq = []
        for r in cd_raw:
            if r["benchmark"] != raw_b:
                continue
            if not r.get("horizon") or not r.get("release_date"):
                continue
            h_sec = float(r["horizon"])
            if h_sec <= 0:
                continue
            sl = float(r["slope"]) if r.get("slope") else 0.6
            if sl < 0.25:  # Exclude degenerate near-zero logistic slope extrapolations per METR
                continue
            model = r["model"].strip()
            seq.append(
                {
                    "metric_id": mid,
                    "metric_name": mname,
                    "group": "cross_domain",
                    "reliability": "mean" if mid == "tesla_fsd" else "50%",
                    "domain": dom,
                    "model": model,
                    "lab": "Tesla" if mid == "tesla_fsd" else infer_lab(model),
                    "date": r["release_date"],
                    "horizon_min": fmt(h_sec / 60.0),
                    "ci_low_min": "",
                    "ci_high_min": "",
                    "is_frontier": "false",
                    "source_name": "METR Cross-Domain (Jul 2025)",
                    "source_url": cd_url,
                    "note": f"slope_method={r.get('slope_method', '') or 'empirical'}",
                }
            )
        all_h.extend(mark_frontier(seq, preserve_existing=False))

    # 2g. Lyptus Research offensive-cyber horizons (p50 and p80), 291 tasks, 2M-token budget
    lyptus_url = "https://lyptusresearch.org/research/offensive-cyber-time-horizons"
    lyptus_labs = {
        "Claude 3 Opus": "Anthropic", "Opus 4": "Anthropic", "Opus 4.6": "Anthropic", "Sonnet 4.6": "Anthropic",
        "Gemini 2.5 Pro": "Google DeepMind", "DeepSeek V3.1": "DeepSeek", "GLM-5": "Zhipu AI",
    }
    lyptus_raw = list(csv.DictReader(SRC_LYPTUS.open(encoding="utf-8")))
    for key, rel in (("p50", "50%"), ("p80", "80%")):
        seq = [
            {
                "metric_id": f"lyptus_cyber_{key}",
                "metric_name": f"Lyptus Offensive Cyber ({key})",
                "group": "frontier",
                "reliability": rel,
                "domain": "Offensive Cyber (7 Benchmarks)",
                "model": r["agent"],
                "lab": lyptus_labs.get(r["agent"], "OpenAI"),
                "date": r["release_date"],
                "horizon_min": fmt(r[key]),
                "ci_low_min": fmt(r[f"{key}q0.025"]),
                "ci_high_min": fmt(r[f"{key}q0.975"]),
                "is_frontier": "false",
                "source_name": "Lyptus Research (2026)",
                "source_url": lyptus_url,
                "note": f"{r['n_tasks']} tasks from 7 cyber benchmarks; 2M-token budget, one run per task",
            }
            for r in lyptus_raw
        ]
        all_h.extend(mark_frontier(seq, preserve_existing=False))

    # 2h. Maths benchmark horizons listed in a LessWrong comment (Alexander Barry)
    barry = json.loads(SRC_BARRY.read_text(encoding="utf-8"))
    all_h.extend(
        {
            "metric_id": "math_benchmarks_barry",
            "metric_name": "Maths Benchmarks at 50% (Barry estimate)",
            "group": "cross_domain",
            "reliability": "50%",
            "domain": "Maths (Word Problems to Research Level)",
            "model": f"{pt['benchmark']}{' · ' + pt['model'] if pt['model'] else ''}",
            "lab": infer_lab(pt["model"]) if pt["model"] else "Other",
            "date": pt["date"],
            "horizon_min": fmt(pt["horizon_minutes"]),
            "ci_low_min": "",
            "ci_high_min": "",
            "is_frontier": "true",
            "source_name": "Alexander Barry (LessWrong comment)",
            "source_url": barry["url"],
            "note": f"Date the best model first reached 50% on {pt['benchmark']}; human time as written: {pt['as_written']}",
        }
        for pt in barry["points"]
    )

    h_fields = [
        "metric_id", "metric_name", "group", "reliability", "domain",
        "model", "lab", "date", "horizon_min", "ci_low_min", "ci_high_min",
        "is_frontier", "source_name", "source_url", "note",
    ]
    with (out_dir / "horizons.csv").open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=h_fields, lineterminator="\n")
        w.writeheader()
        w.writerows(all_h)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", type=Path, default=HERE)
    args = parser.parse_args()
    build(args.out_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
