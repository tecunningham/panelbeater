#!/usr/bin/env python3
"""
Deterministic offline builder for datasets/ai-rd-scaling/.

Reads ONLY from local archived primary files in datasets/ai-rd-scaling/sources/
and audited sibling datasets in datasets/{lab-rd-metrics,capability-indices,
metr-time-horizon,ai-financials,rnd-goldmine}/, and emits 5 clean CSVs:
  - ai_jones_panel.csv       (6 Jones-law AI R&D effort vs progress curves)
  - ai_wright_panel.csv      (6 Wright's-law style AI experience curves)
  - ai_input_points.csv      (dated source figures behind each cumulative input curve)
  - ai_summary.csv           (OLS beta, 1/beta, Wright learning rate, R2, span)
  - literature_estimates.csv (published returns-to-AI-R&D estimates table)

Usage:
  python3 datasets/ai-rd-scaling/build.py
  python3 datasets/ai-rd-scaling/build.py --out-dir /tmp/verify
"""

from __future__ import annotations

import argparse
import ast
import csv
import datetime as dt
import json
import math
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE / "sources"
DATASETS = HERE.parent


def parse_date(s: str) -> float:
    """Convert YYYY-MM-DD / YYYY-MM / YYYY into decimal year."""
    s = s.strip()
    if len(s) == 4:
        return float(int(s)) + 0.5
    parts = s.split("-")
    y = int(parts[0])
    m = int(parts[1]) if len(parts) >= 2 else 7
    d = int(parts[2]) if len(parts) >= 3 else 15
    d0 = dt.date(y, 1, 1)
    d1 = dt.date(y + 1, 1, 1)
    cur = dt.date(y, m, d)
    return y + (cur - d0).days / (d1 - d0).days


def log_linear_rate(anchors: list[tuple[float, float]], t: float) -> float:
    """Evaluate a positive flow rate (units/year) by log-linear interpolation/extrapolation."""
    if t <= anchors[0][0]:
        if len(anchors) >= 2:
            t0, v0 = anchors[0]
            t1, v1 = anchors[1]
            slope = (math.log(v1) - math.log(v0)) / (t1 - t0)
            return v0 * math.exp(slope * (t - t0))
        return anchors[0][1]
    if t >= anchors[-1][0]:
        if len(anchors) >= 2:
            t0, v0 = anchors[-2]
            t1, v1 = anchors[-1]
            slope = (math.log(v1) - math.log(v0)) / (t1 - t0)
            return v1 * math.exp(slope * (t - t1))
        return anchors[-1][1]
    for i in range(len(anchors) - 1):
        t0, v0 = anchors[i]
        t1, v1 = anchors[i + 1]
        if t0 <= t <= t1:
            w = (t - t0) / (t1 - t0)
            return math.exp((1 - w) * math.log(v0) + w * math.log(v1))
    return anchors[-1][1]


def integrate_log_linear(
    anchors: list[tuple[float, float]], t_start: float, t_end: float, init_stock: float, steps: int = 400
) -> float:
    """Integrate a log-linearly interpolated flow rate from t_start to t_end + init_stock."""
    if t_end <= t_start:
        return init_stock
    h = (t_end - t_start) / steps
    acc = 0.0
    for i in range(steps):
        tm = t_start + (i + 0.5) * h
        acc += log_linear_rate(anchors, tm) * h
    return init_stock + acc


def interp_cumulative(cum_pts: list[tuple[float, float]], t: float) -> float:
    """Log-linear interpolation of a strictly positive cumulative series."""
    if t <= cum_pts[0][0]:
        t0, v0 = cum_pts[0]
        t1, v1 = cum_pts[1]
        slope = (math.log(v1) - math.log(v0)) / (t1 - t0)
        return max(1e-12, v0 * math.exp(slope * (t - t0)))
    if t >= cum_pts[-1][0]:
        t0, v0 = cum_pts[-2]
        t1, v1 = cum_pts[-1]
        slope = (math.log(v1) - math.log(v0)) / (t1 - t0)
        return v1 * math.exp(slope * (t - t1))
    for i in range(len(cum_pts) - 1):
        t0, v0 = cum_pts[i]
        t1, v1 = cum_pts[i + 1]
        if t0 <= t <= t1:
            w = (t - t0) / (t1 - t0)
            return math.exp((1 - w) * math.log(v0) + w * math.log(v1))
    return cum_pts[-1][1]


def ols_loglog(xs: list[float], ys: list[float], is_jones: bool = True) -> tuple[float, float, float]:
    """Match rnd-goldmine convention: Jones fits ln(X) ~ beta*ln(Y); Wright fits ln(Y) ~ b*ln(X), beta=1/b."""
    lx = [math.log(x) for x in xs]
    ly = [math.log(y) for y in ys]
    n = len(lx)
    mx = sum(lx) / n
    my = sum(ly) / n
    sxx = sum((a - mx) ** 2 for a in lx)
    sxy = sum((a - mx) * (b - my) for a, b in zip(lx, ly))
    syy = sum((b - my) ** 2 for b in ly)
    r2 = (sxy * sxy) / (sxx * syy) if (sxx > 0 and syy > 0) else float("nan")
    if is_jones:
        beta = sxy / syy if syy > 0 else float("nan")
        elast = 1.0 / beta if (beta and abs(beta) > 1e-12) else float("nan")
        return beta, elast, r2
    elast = sxy / sxx if sxx > 0 else float("nan")
    beta = 1.0 / elast if (elast and abs(elast) > 1e-12) else float("nan")
    return beta, elast, r2


def load_aeci_frontier() -> list[tuple[str, float, str, float]]:
    """Return strictly increasing AECI frontier: [(date_str, dec_year, model, aeci_score)]."""
    rows = []
    with (DATASETS / "capability-indices" / "data.csv").open(encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            if r["index"] == "AECI" and r.get("score"):
                rows.append((r["date"], parse_date(r["date"]), r["model"], float(r["score"])))
    rows.sort(key=lambda x: (x[0], x[3]))
    frontier = []
    best = -1e9
    for d, yr, model, score in rows:
        if score > best:
            best = score
            frontier.append((d, yr, model, score))
    return frontier


def load_metr_frontier() -> list[tuple[str, float, str, float]]:
    """Return strictly increasing METR 50% task horizon frontier: [(date_str, dec_year, model, minutes)]."""
    rows = []
    with (DATASETS / "metr-time-horizon" / "data.csv").open(encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            val = r.get("p50_min") or r.get("p50_minutes") or r.get("horizon_minutes")
            d = r.get("release_date") or r.get("date")
            if d and val:
                rows.append((d, parse_date(d), r["model"], float(val)))
    rows.sort(key=lambda x: (x[0], x[3]))
    frontier = []
    best = -1e9
    for d, yr, model, mins in rows:
        if mins > best:
            best = mins
            frontier.append((d, yr, model, mins))
    return frontier


def parse_openalex_flows_from_notebook() -> dict[str, list[int]]:
    """Extract exact cv_flows (2013-2022) and lm_flows (2014-2023) from archived Epoch RRD notebook."""
    nb = json.loads((SRC / "epoch_rrd_bayesian.ipynb").read_text(encoding="utf-8"))
    out: dict[str, list[int]] = {}
    for cell in nb.get("cells", []):
        if cell.get("cell_type") != "code":
            continue
        src = "".join(cell.get("source", []))
        for var in ("cv_flows", "lm_flows"):
            m = re.search(rf"^{var}\s*=\s*(\[[0-9,\s]+\])", src, flags=re.M)
            if m:
                out[var] = ast.literal_eval(m.group(1))
    if "cv_flows" not in out or "lm_flows" not in out:
        raise RuntimeError("Could not extract cv_flows / lm_flows from epoch_rrd_bayesian.ipynb")
    return out


def build_jones_panel(disclosures: dict) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    aeci_frontier = load_aeci_frontier()
    metr_frontier = load_metr_frontier()

    # 1. Anthropic R&D spend vs AECI capability (Jones et al. 2026 / Garicano & Imas 2026)
    rd_anchors: list[tuple[float, float]] = []
    with (DATASETS / "lab-rd-metrics" / "rd_spend.csv").open(encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            if r["lab"] == "Anthropic" and r["table"] == "rd_run_rate" and r["metric"] == "R&D":
                rd_anchors.append((parse_date(r["date"]), float(r["value_usd_b"])))
    rd_anchors.sort()
    t_rd_start = parse_date("2023-01-01")
    init_rd_stock = 0.18  # ~$180M estimated pre-2023 cumulative R&D stock (2021-2022)
    for d, yr, model, aeci in aeci_frontier:
        flow = log_linear_rate(rd_anchors, yr)
        cum_total = integrate_log_linear(rd_anchors, t_rd_start, yr, init_rd_stock)
        q_mult = 2.0 ** ((aeci - 120.0) / 5.0)
        rows.append(
            {
                "domain": "Anthropic R&D spend vs AECI",
                "category": "Frontier lab R&D",
                "date": d,
                "year": f"{yr:.4f}",
                "input_flow": f"{flow:.4f}",
                "cum_input": f"{cum_total:.4f}",
                "init_stock": f"{init_rd_stock:.4f}",
                "output": f"{q_mult:.4f}",
                "progress": f"{q_mult:.4f}",
                "raw_metric": f"AECI {aeci:.1f} ({model})",
                "input_unit": "Anthropic R&D spend ($B, S-1/A)",
                "output_unit": "AECI capability mult. (2^((AECI-120)/5))",
                "source_short": "Anthropic S-1/A & AECI (Jones et al. 2026; Garicano & Imas 2026)",
                "note": "5 AECI pts ≈ 1 horizon doubling (Jones et al. 2026 Eq. 9); pre-2023 stock $0.18B",
            }
        )

    # 2. Anthropic technical staff vs AECI capability (Garicano & Imas 2026 labor spec)
    staff_anchors = sorted(
        (parse_date(m["date"]), float(m["tech_fte"]))
        for m in disclosures["anthropic_technical_headcount"]["milestones"]
    )
    t_staff_start = parse_date("2023-01-01")
    init_staff_stock = 120.0  # pre-2023 cumulative technical researcher-years (2021-2022)
    for d, yr, model, aeci in aeci_frontier:
        flow = log_linear_rate(staff_anchors, yr)
        cum_total = integrate_log_linear(staff_anchors, t_staff_start, yr, init_staff_stock)
        q_mult = 2.0 ** ((aeci - 120.0) / 5.0)
        rows.append(
            {
                "domain": "Anthropic tech staff vs AECI",
                "category": "Frontier lab R&D",
                "date": d,
                "year": f"{yr:.4f}",
                "input_flow": f"{flow:.2f}",
                "cum_input": f"{cum_total:.2f}",
                "init_stock": f"{init_staff_stock:.2f}",
                "output": f"{q_mult:.4f}",
                "progress": f"{q_mult:.4f}",
                "raw_metric": f"AECI {aeci:.1f} ({model})",
                "input_unit": "Anthropic technical FTE-years (S-1/A)",
                "output_unit": "AECI capability mult. (2^((AECI-120)/5))",
                "source_short": "Anthropic S-1/A & Garicano & Imas (2026)",
                "note": "Technical headcount milestones integrated continuously; pre-2023 stock 120 FTE-yrs",
            }
        )

    # 3. OpenAI R&D compute (FLOPs) vs METR 50% task horizon (Ho & Whitfill 2025 + METR)
    oai_anchors: list[tuple[float, float]] = []
    with (SRC / "epoch_rrd_openai_rd_spend_flops.csv").open(encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            y = int(r["year"])
            if y <= 2026:  # strictly observed / 2026 actuals, exclude 2027-2030 projections
                oai_anchors.append((y + 0.5, float(r["estimated_total_flops"]) / 1e25))
    oai_anchors.sort()
    t_oai_start = 2018.0
    init_oai_stock = 0.25  # 2.5e24 FLOP pre-2018 stock
    for d, yr, model, mins in metr_frontier:
        flow = log_linear_rate(oai_anchors, yr)
        cum_total = integrate_log_linear(oai_anchors, t_oai_start, yr, init_oai_stock)
        rows.append(
            {
                "domain": "OpenAI R&D compute vs METR horizon",
                "category": "Frontier lab R&D",
                "date": d,
                "year": f"{yr:.4f}",
                "input_flow": f"{flow:.4f}",
                "cum_input": f"{cum_total:.4f}",
                "init_stock": f"{init_oai_stock:.4f}",
                "output": f"{mins:.4f}",
                "progress": f"{mins:.4f}",
                "raw_metric": f"{mins:.2f} min ({model})",
                "input_unit": "OpenAI R&D compute (10^25 FLOP, Epoch AI)",
                "output_unit": "METR 50% task horizon (minutes)",
                "source_short": "Ho & Whitfill (2025, Epoch AI) & METR (2026)",
                "note": "OpenAI R&D compute integrated through 2026 actuals (excludes 2027-2030 forecasts)",
            }
        )

    # 4 & 5. Algorithmic efficiency in Language Models (2014-2023) and Computer Vision (2013-2022)
    oa_flows = parse_openalex_flows_from_notebook()

    lm_flows = oa_flows["lm_flows"]
    lm_years = list(range(2014, 2014 + len(lm_flows)))
    lm_g0 = math.log(lm_flows[-1] / lm_flows[0]) / (len(lm_flows) - 1)
    lm_init = lm_flows[0] / lm_g0
    cum = lm_init
    for idx, (yr, fl) in enumerate(zip(lm_years, lm_flows)):
        cum += fl
        eff = 2.0 ** (12.0 * idx / 8.0)  # 8-month doubling (Ho, Besiroglu, Erdil et al. 2024)
        rows.append(
            {
                "domain": "Language model algorithmic efficiency",
                "category": "Algorithmic R&D",
                "date": f"{yr}-07-01",
                "year": f"{yr}.5000",
                "input_flow": f"{fl:.1f}",
                "cum_input": f"{cum:.1f}",
                "init_stock": f"{lm_init:.1f}",
                "output": f"{eff:.4f}",
                "progress": f"{eff:.4f}",
                "raw_metric": f"{eff:,.1f}x efficiency ({fl:,} papers/yr)",
                "input_unit": "OpenAlex NLP + DL papers",
                "output_unit": "LLM compute-efficiency mult. (2014 = 1)",
                "source_short": "Ho, Besiroglu, Erdil et al. (2024); Ho & Whitfill (2025)",
                "note": "8-month compute-efficiency doubling paired with Nov 2025 OpenAlex NLP+DL paper flows",
            }
        )

    cv_flows = oa_flows["cv_flows"]
    cv_years = list(range(2013, 2013 + len(cv_flows)))
    cv_g0 = math.log(cv_flows[-1] / cv_flows[0]) / (len(cv_flows) - 1)
    cv_init = cv_flows[0] / cv_g0
    cum = cv_init
    for idx, (yr, fl) in enumerate(zip(cv_years, cv_flows)):
        cum += fl
        eff = 2.0 ** (12.0 * idx / 9.0)  # 9-month doubling (Erdil & Besiroglu 2022)
        rows.append(
            {
                "domain": "Computer vision algorithmic efficiency",
                "category": "Algorithmic R&D",
                "date": f"{yr}-07-01",
                "year": f"{yr}.5000",
                "input_flow": f"{fl:.1f}",
                "cum_input": f"{cum:.1f}",
                "init_stock": f"{cv_init:.1f}",
                "output": f"{eff:.4f}",
                "progress": f"{eff:.4f}",
                "raw_metric": f"{eff:,.1f}x efficiency ({fl:,} papers/yr)",
                "input_unit": "OpenAlex CV + DL papers",
                "output_unit": "ImageNet compute-efficiency mult. (2013 = 1)",
                "source_short": "Erdil & Besiroglu (2022); Besiroglu, Erdil & Ho (2024)",
                "note": "9-month ImageNet efficiency doubling paired with Nov 2025 OpenAlex CV+DL paper flows",
            }
        )

    # 6. AI / GPU hardware efficiency (from audited rnd-goldmine/bloom_panel.csv, cum_input already includes init_stock)
    with (DATASETS / "rnd-goldmine" / "bloom_panel.csv").open(encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            if r["domain"] == "AI / GPU hardware":
                yr = int(float(r["year"]))
                out_v = float(r["output"])
                rows.append(
                    {
                        "domain": "AI / GPU hardware efficiency",
                        "category": "AI Hardware R&D",
                        "date": f"{yr}-07-01",
                        "year": f"{yr}.5000",
                        "input_flow": r["input_flow"],
                        "cum_input": r["cum_input"],
                        "init_stock": r["init_stock"],
                        "output": r["output"],
                        "progress": r["progress"],
                        "raw_metric": f"{out_v:,.1f} GFLOP/W",
                        "input_unit": "NVIDIA+AMD+Intel R&D (researcher-years)",
                        "output_unit": "Frontier ML OP/s per Watt (Epoch AI)",
                        "source_short": "Epoch AI ML Hardware & SEC 10-K R&D (rnd-goldmine)",
                        "note": "Physical hardware benchmark for comparing AI software R&D returns",
                    }
                )

    return rows


def build_wright_panel(disclosures: dict) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    aeci_frontier = load_aeci_frontier()
    metr_frontier = load_metr_frontier()

    # Load Epoch AI quarterly chip sales (complete quarters only, 2022-Q1 to 2026-Q3)
    chip_by_q: dict[str, float] = {}
    with (SRC / "epoch_ai_chip_sales_timelines.csv").open(encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            if r.get("Incomplete") == "True":
                continue
            q_end = r["End date"]
            h100e = float(r["Compute estimate in H100e (median)"] or 0.0)
            chip_by_q[q_end] = chip_by_q.get(q_end, 0.0) + h100e
    cum_h100e_pts: list[tuple[float, float]] = []
    running = 0.0
    for q_end in sorted(chip_by_q):
        running += chip_by_q[q_end]
        cum_h100e_pts.append((parse_date(q_end), running / 1e6))  # millions of H100e

    # Load Epoch AI fixed-capability lowest inference price series
    price_groups: dict[tuple[str, str], list[dict[str, str]]] = {}
    with (SRC / "epoch_llm_inference_lowest_price.csv").open(encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            key = (r["Benchmark"], r["Threshold model"])
            price_groups.setdefault(key, []).append(r)

    # 1. Cumulative AI GPUs (H100e) vs GPT-4-equivalent inference price (MMLU >= 86%)
    mmlu4_pts = sorted(price_groups[("MMLU", "GPT-4-0314")], key=lambda r: r["Release Date"])
    for r in mmlu4_pts:
        d = r["Release Date"]
        yr = parse_date(d)
        price = float(r["USD per 1M Tokens"])
        cum_m = interp_cumulative(cum_h100e_pts, yr)
        inv_p = 1.0 / price
        rows.append(
            {
                "technology": "AI GPUs (H100e) vs GPT-4 price",
                "category": "Fixed-quality price",
                "date": d,
                "year": f"{yr:.4f}",
                "cum_experience": f"{cum_m:.5f}",
                "unit_metric": f"{price:.4f}",
                "progress": f"{inv_p:.5f}",
                "raw_metric": f"${price:.3g}/MTok ({r['Model Name']})",
                "input_unit": "Cum. AI accelerators shipped (M H100-eq., Epoch AI)",
                "output_unit": "1 / ($ per 1M tokens at GPT-4 MMLU ≥ 86%)",
                "is_inverse_cost": "true",
                "source_short": "Epoch AI Chip Sales (Dec 2026) & Inference Price Trends",
                "note": "Lowest API price achieving MMLU >= 86% (GPT-4-0314) vs cum. H100e chips sold",
            }
        )

    # 2. Cumulative AI GPUs (H100e) vs GPT-3-equivalent inference price (MMLU >= 43.9%)
    mmlu3_pts = [
        r for r in sorted(price_groups[("MMLU", "GPT-3")], key=lambda r: r["Release Date"])
        if r["Release Date"] >= "2022-03-31"
    ]
    for r in mmlu3_pts:
        d = r["Release Date"]
        yr = parse_date(d)
        price = float(r["USD per 1M Tokens"])
        cum_m = interp_cumulative(cum_h100e_pts, yr)
        inv_p = 1.0 / price
        rows.append(
            {
                "technology": "AI GPUs (H100e) vs GPT-3 price",
                "category": "Fixed-quality price",
                "date": d,
                "year": f"{yr:.4f}",
                "cum_experience": f"{cum_m:.5f}",
                "unit_metric": f"{price:.4f}",
                "progress": f"{inv_p:.5f}",
                "raw_metric": f"${price:.3g}/MTok ({r['Model Name']})",
                "input_unit": "Cum. AI accelerators shipped (M H100-eq., Epoch AI)",
                "output_unit": "1 / ($ per 1M tokens at GPT-3 MMLU ≥ 43.9%)",
                "is_inverse_cost": "true",
                "source_short": "Epoch AI Chip Sales (Dec 2026) & Inference Price Trends",
                "note": "Lowest API price achieving MMLU >= 43.9% (GPT-3) from 2022-Q3 onward vs cum. H100e",
            }
        )

    # 3. Cumulative training compute (Epoch Notable Models FLOPs) vs METR 50% horizon
    notable_flops: list[tuple[float, float]] = []
    with (SRC / "epoch_notable_ai_models.csv").open(encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            d = (r.get("Publication date") or "").strip()
            fl = (r.get("Training compute (FLOP)") or "").strip()
            if d and fl:
                try:
                    fv = float(fl)
                    if fv > 0:
                        notable_flops.append((parse_date(d), fv))
                except ValueError:
                    pass
    notable_flops.sort()
    for d, yr, model, mins in metr_frontier:
        cum_flop = sum(fv for t, fv in notable_flops if t <= yr) / 1e24  # in 10^24 FLOP (yottaFLOP)
        rows.append(
            {
                "technology": "Training compute vs METR horizon",
                "category": "Compute experience",
                "date": d,
                "year": f"{yr:.4f}",
                "cum_experience": f"{cum_flop:.4f}",
                "unit_metric": f"{mins:.4f}",
                "progress": f"{mins:.4f}",
                "raw_metric": f"{mins:.2f} min ({model})",
                "input_unit": "Cum. notable-model training compute (10^24 FLOP)",
                "output_unit": "METR 50% task horizon (minutes)",
                "is_inverse_cost": "false",
                "source_short": "Epoch AI Notable Models (548 models) & METR (2026)",
                "note": "Sum of all Epoch notable AI model training FLOPs published up to each METR release",
            }
        )

    # 4. Cumulative NVIDIA Data Center & AI revenue ($B) vs AECI capability
    nvda_q: list[tuple[float, float]] = []
    q_end_map = {"Q1": "03-31", "Q2": "06-30", "Q3": "09-30", "Q4": "12-31"}
    with (SRC / "owid_nvidia_quarterly_revenue_segment.csv").open(encoding="utf-8") as fh:
        reader = csv.reader(fh)
        header = next(reader)
        for rec in reader:
            if len(rec) >= 3 and rec[0] == "Data centers and AI":
                qtr = rec[1].strip()
                y_s, q_s = qtr.split("-")
                yr_q = parse_date(f"{y_s}-{q_end_map[q_s]}")
                nvda_q.append((yr_q, float(rec[2]) / 1e9))
    nvda_q.sort()
    nvda_cum_pts: list[tuple[float, float]] = []
    run_rev = 0.0
    for yr_q, rev_b in nvda_q:
        run_rev += rev_b
        nvda_cum_pts.append((yr_q, run_rev))

    for d, yr, model, aeci in aeci_frontier:
        cum_nvda = interp_cumulative(nvda_cum_pts, yr)
        q_mult = 2.0 ** ((aeci - 120.0) / 5.0)
        rows.append(
            {
                "technology": "NVIDIA DC revenue vs AECI",
                "category": "Hardware revenue",
                "date": d,
                "year": f"{yr:.4f}",
                "cum_experience": f"{cum_nvda:.3f}",
                "unit_metric": f"{aeci:.2f}",
                "progress": f"{q_mult:.4f}",
                "raw_metric": f"AECI {aeci:.1f} ({model})",
                "input_unit": "Cum. NVIDIA Data Center & AI revenue ($B, OWID)",
                "output_unit": "AECI capability mult. (2^((AECI-120)/5))",
                "is_inverse_cost": "false",
                "source_short": "OWID NVIDIA Segment Revenue (2014–2026) & AECI",
                "note": "Cumulative NVIDIA Data Center & AI segment revenue since 2014-Q2 ($B)",
            }
        )

    # 5. Cumulative frontier AI lab revenue (OpenAI + Anthropic $B) vs AECI capability
    lab_rev_anchors: list[tuple[float, float]] = []
    with (DATASETS / "ai-financials" / "revenue.csv").open(encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            if r["series"] == "OpenAI + Anthropic":
                lab_rev_anchors.append((parse_date(r["date"]), float(r["value_usd_b"])))
    lab_rev_anchors.sort()
    t_rev_start = parse_date("2024-01-01")
    init_rev_stock = 1.2  # ~$1.2B estimated cumulative OpenAI + Anthropic revenue through end-2023
    for d, yr, model, aeci in aeci_frontier:
        if d < "2024-01-01":
            continue
        cum_rev = integrate_log_linear(lab_rev_anchors, t_rev_start, yr, init_rev_stock)
        q_mult = 2.0 ** ((aeci - 120.0) / 5.0)
        rows.append(
            {
                "technology": "Frontier lab revenue vs AECI",
                "category": "AI commercial revenue",
                "date": d,
                "year": f"{yr:.4f}",
                "cum_experience": f"{cum_rev:.3f}",
                "unit_metric": f"{aeci:.2f}",
                "progress": f"{q_mult:.4f}",
                "raw_metric": f"AECI {aeci:.1f} ({model})",
                "input_unit": "Cum. OpenAI + Anthropic revenue ($B, integrated ARR)",
                "output_unit": "AECI capability mult. (2^((AECI-120)/5))",
                "is_inverse_cost": "false",
                "source_short": "Panelbeater ai-financials (OpenAI+Anthropic ARR) & AECI",
                "note": "Integrated annualized revenue run-rate from 2024-01 (+$1.2B pre-2024 stock)",
            }
        )

    # 6. Cumulative Google tokens processed (quadrillions) vs AECI capability (proxy)
    tok_anchors = sorted(
        (parse_date(m["date"]), float(m["trillions_per_month"]) * 12.0 / 1000.0)  # quadrillions/year
        for m in disclosures["google_monthly_tokens_trillions"]["milestones"]
    )
    t_tok_start = parse_date("2024-05-01")
    init_tok_stock = 0.04  # ~40 trillion tokens cumulative prior to May 2024
    for d, yr, model, aeci in aeci_frontier:
        if d < "2024-05-01":
            continue
        cum_q = integrate_log_linear(tok_anchors, t_tok_start, yr, init_tok_stock)
        q_mult = 2.0 ** ((aeci - 120.0) / 5.0)
        rows.append(
            {
                "technology": "Google tokens processed vs AECI",
                "category": "Token volume proxy",
                "date": d,
                "year": f"{yr:.4f}",
                "cum_experience": f"{cum_q:.4f}",
                "unit_metric": f"{aeci:.2f}",
                "progress": f"{q_mult:.4f}",
                "raw_metric": f"AECI {aeci:.1f} ({model})",
                "input_unit": "Cum. Google tokens processed (quadrillions, proxy)",
                "output_unit": "AECI capability mult. (2^((AECI-120)/5))",
                "is_inverse_cost": "false",
                "source_short": "Google I/O 2024–2026 & Q1–Q3 2026 disclosures & AECI",
                "note": "Disclosure-interpolated proxy (9.7T/mo May 24 -> 480T May 25 -> 3.2Q May 26)",
            }
        )

    return rows


def build_input_points(disclosures: dict, jones_rows: list[dict[str, str]]) -> list[dict[str, str]]:
    """Dated source figures behind each cumulative input curve.

    The panels evaluate inputs on the outcome dates, so their rows do not show how many
    input figures exist. Each row here is one source figure, with the cumulative curve's
    value on that figure's own date. status is "reported", or "estimated" when the figure
    is an estimate, projection, back-projection, extrapolation or interpolation.

    Training compute has no rows: its input is an exact running sum over hundreds of models.
    """
    out: list[dict[str, str]] = []

    def add(series: str, date: str, yr: float, cum: float, init: float, raw: str, estimated: bool) -> None:
        out.append(
            {
                "series": series,
                "date": date,
                "year": f"{yr:.4f}",
                "cum_input": f"{cum:.5f}",
                "init_stock": f"{init:.4f}",
                "raw_input": raw,
                "status": "estimated" if estimated else "reported",
            }
        )

    def add_flow(series: str, figs: list[tuple[str, float, str, bool]], start: str, init: float) -> None:
        """figs: (date, annualized flow, label, estimated). Uses the same integral as the panel."""
        figs = sorted(figs)
        anchors = [(parse_date(d), v) for d, v, _, _ in figs]
        t0 = parse_date(start)
        for (d, _, raw, est), (yr, _) in zip(figs, anchors):
            if yr >= t0:
                add(series, d, yr, integrate_log_linear(anchors, t0, yr, init), init, raw, est)

    with (DATASETS / "lab-rd-metrics" / "rd_spend.csv").open(encoding="utf-8") as fh:
        figs = [
            (r["date"], float(r["value_usd_b"]), f"${float(r['value_usd_b']):g}B/yr R&D ({r['period']})", False)
            for r in csv.DictReader(fh)
            if r["lab"] == "Anthropic" and r["table"] == "rd_run_rate" and r["metric"] == "R&D"
        ]
    add_flow("Anthropic R&D spend vs AECI", figs, "2023-01-01", 0.18)

    # Back-projected, inferred from a period average, and trend-continued milestones (see their notes)
    staff_estimated = {"2023-06-30", "2024-02-29", "2026-11-30"}
    add_flow(
        "Anthropic tech staff vs AECI",
        [
            (m["date"], float(m["tech_fte"]), f"{m['tech_fte']:,} technical staff", m["date"] in staff_estimated)
            for m in disclosures["anthropic_technical_headcount"]["milestones"]
        ],
        "2023-01-01",
        120.0,
    )

    # FLOPs are Epoch estimates from spend; the 2022, 2024 and 2025 spend are press reports of company projections
    with (SRC / "epoch_rrd_openai_rd_spend_flops.csv").open(encoding="utf-8") as fh:
        figs = [
            (
                f"{r['year']}-07-01",
                float(r["estimated_total_flops"]) / 1e25,
                f"{float(r['estimated_total_flops']):.2g} FLOP in {r['year']} (estimated from spend)",
                True,
            )
            for r in csv.DictReader(fh)
            if int(r["year"]) <= 2026
        ]
    oai_anchors = [(int(d[:4]) + 0.5, v) for d, v, _, _ in figs]
    for (d, _, raw, est), (yr, _) in zip(figs, oai_anchors):
        add("OpenAI R&D compute vs METR horizon", d, yr, integrate_log_linear(oai_anchors, 2018.0, yr, 0.25), 0.25, raw, est)

    # Annual inputs already sit on their own dates in the Jones panel
    annual = {
        "Language model algorithmic efficiency": "papers",
        "Computer vision algorithmic efficiency": "papers",
        "AI / GPU hardware efficiency": "researcher-years",
    }
    for r in jones_rows:
        if r["domain"] in annual:
            add(
                r["domain"], r["date"], float(r["year"]), float(r["cum_input"]), float(r["init_stock"]),
                f"{float(r['input_flow']):,.0f} {annual[r['domain']]} in {r['date'][:4]}", False,
            )

    chip_by_q: dict[str, float] = {}
    with (SRC / "epoch_ai_chip_sales_timelines.csv").open(encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            if r.get("Incomplete") != "True":
                q_end = r["End date"]
                chip_by_q[q_end] = chip_by_q.get(q_end, 0.0) + float(r["Compute estimate in H100e (median)"] or 0.0)
    for series in ("AI GPUs (H100e) vs GPT-4 price", "AI GPUs (H100e) vs GPT-3 price"):
        running = 0.0
        for q_end in sorted(chip_by_q):
            running += chip_by_q[q_end]
            raw = f"{chip_by_q[q_end] / 1e6:.3g}M H100e in quarter (Epoch median estimate)"
            add(series, q_end, parse_date(q_end), running / 1e6, 0.0, raw, True)

    q_end_map = {"Q1": "03-31", "Q2": "06-30", "Q3": "09-30", "Q4": "12-31"}
    nvda: list[tuple[str, float]] = []
    with (SRC / "owid_nvidia_quarterly_revenue_segment.csv").open(encoding="utf-8") as fh:
        reader = csv.reader(fh)
        next(reader)
        for rec in reader:
            if len(rec) >= 3 and rec[0] == "Data centers and AI":
                y_s, q_s = rec[1].strip().split("-")
                nvda.append((f"{y_s}-{q_end_map[q_s]}", float(rec[2]) / 1e9))
    running = 0.0
    for d, rev in sorted(nvda):
        running += rev
        add("NVIDIA DC revenue vs AECI", d, parse_date(d), running, 0.0, f"${rev:.3g}B in quarter", False)

    with (DATASETS / "ai-financials" / "revenue.csv").open(encoding="utf-8") as fh:
        figs = [
            (r["date"], float(r["value_usd_b"]), f"${float(r['value_usd_b']):g}B annualized revenue", r["is_estimate"] == "true")
            for r in csv.DictReader(fh)
            if r["series"] == "OpenAI + Anthropic"
        ]
    add_flow("Frontier lab revenue vs AECI", figs, "2024-01-01", 1.2)

    add_flow(
        "Google tokens processed vs AECI",
        [
            (
                m["date"],
                float(m["trillions_per_month"]) * 12.0 / 1000.0,
                f"{m['trillions_per_month']:,g}T tokens/month",
                m["note"].startswith("Extrapolated"),
            )
            for m in disclosures["google_monthly_tokens_trillions"]["milestones"]
        ],
        "2024-05-01",
        0.04,
    )
    return out


def build_summary(jones_rows: list[dict[str, str]], wright_rows: list[dict[str, str]]) -> list[dict[str, str]]:
    summary: list[dict[str, str]] = []

    # Jones panel summary (cum_input already includes init_stock, matching rnd-goldmine)
    by_dom: dict[str, list[dict[str, str]]] = {}
    for r in jones_rows:
        by_dom.setdefault(r["domain"], []).append(r)
    for dom, seq in by_dom.items():
        xs = [float(r["cum_input"]) for r in seq]
        ys = [float(r["progress"]) for r in seq]
        beta, elast, r2 = ols_loglog(xs, ys, is_jones=True)
        summary.append(
            {
                "panel": "ai_jones",
                "series": dom,
                "category": seq[0]["category"],
                "date_start": seq[0]["date"],
                "date_end": seq[-1]["date"],
                "n_obs": str(len(seq)),
                "beta": f"{beta:.3f}",
                "elasticity_inv_beta": f"{elast:.3f}",
                "learning_rate_pct": "",
                "r2": f"{r2:.4f}",
                "input_unit": seq[0]["input_unit"],
                "output_unit": seq[0]["output_unit"],
                "source_short": seq[0]["source_short"],
            }
        )

    # Wright panel summary
    by_tech: dict[str, list[dict[str, str]]] = {}
    for r in wright_rows:
        by_tech.setdefault(r["technology"], []).append(r)
    for tech, seq in by_tech.items():
        xs = [float(r["cum_experience"]) for r in seq]
        ys = [float(r["progress"]) for r in seq]
        beta, elast, r2 = ols_loglog(xs, ys, is_jones=False)
        lr = (1.0 - 2.0 ** (-elast)) * 100.0 if seq[0]["is_inverse_cost"] == "true" else None
        summary.append(
            {
                "panel": "ai_wright",
                "series": tech,
                "category": seq[0]["category"],
                "date_start": seq[0]["date"],
                "date_end": seq[-1]["date"],
                "n_obs": str(len(seq)),
                "beta": f"{beta:.3f}",
                "elasticity_inv_beta": f"{elast:.3f}",
                "learning_rate_pct": f"{lr:.1f}" if lr is not None else "",
                "r2": f"{r2:.4f}",
                "input_unit": seq[0]["input_unit"],
                "output_unit": seq[0]["output_unit"],
                "source_short": seq[0]["source_short"],
            }
        )

    return summary


def build_literature(disclosures: dict) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    for item in disclosures["literature_estimates"]:
        def fmt(v):
            return "" if v is None else f"{float(v):.3f}"
        out.append(
            {
                "id": item["id"],
                "paper": item["paper"],
                "paper_full": item["paper_full"],
                "domain": item["domain"],
                "group": item["group"],
                "period": item["period"],
                "metric_type": item["metric_type"],
                "r_central": fmt(item.get("r_central")),
                "r_lo": fmt(item.get("r_lo")),
                "r_hi": fmt(item.get("r_hi")),
                "ci_level": item.get("ci_level", ""),
                "beta": fmt(item.get("beta")),
                "lambda": fmt(item.get("lambda")),
                "phi": fmt(item.get("phi")),
                "phi_lo": fmt(item.get("phi_lo")),
                "phi_hi": fmt(item.get("phi_hi")),
                "input_measure": item["input_measure"],
                "output_measure": item["output_measure"],
                "explosive_assessment": item["explosive_assessment"],
                "source_url": item["source_url"],
                "source_location": item["source_location"],
            }
        )
    return out


def write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fieldnames, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", type=Path, default=HERE)
    args = ap.parse_args()

    disclosures = json.loads((SRC / "ai_disclosures.json").read_text(encoding="utf-8"))
    jones_rows = build_jones_panel(disclosures)
    wright_rows = build_wright_panel(disclosures)
    input_rows = build_input_points(disclosures, jones_rows)
    summary_rows = build_summary(jones_rows, wright_rows)
    lit_rows = build_literature(disclosures)

    write_csv(
        args.out_dir / "ai_jones_panel.csv",
        [
            "domain", "category", "date", "year", "input_flow", "cum_input",
            "init_stock", "output", "progress", "raw_metric", "input_unit",
            "output_unit", "source_short", "note",
        ],
        jones_rows,
    )
    write_csv(
        args.out_dir / "ai_wright_panel.csv",
        [
            "technology", "category", "date", "year", "cum_experience",
            "unit_metric", "progress", "raw_metric", "input_unit", "output_unit",
            "is_inverse_cost", "source_short", "note",
        ],
        wright_rows,
    )
    write_csv(
        args.out_dir / "ai_input_points.csv",
        ["series", "date", "year", "cum_input", "init_stock", "raw_input", "status"],
        input_rows,
    )
    write_csv(
        args.out_dir / "ai_summary.csv",
        [
            "panel", "series", "category", "date_start", "date_end", "n_obs",
            "beta", "elasticity_inv_beta", "learning_rate_pct", "r2",
            "input_unit", "output_unit", "source_short",
        ],
        summary_rows,
    )
    write_csv(
        args.out_dir / "literature_estimates.csv",
        [
            "id", "paper", "paper_full", "domain", "group", "period",
            "metric_type", "r_central", "r_lo", "r_hi", "ci_level", "beta",
            "lambda", "phi", "phi_lo", "phi_hi", "input_measure",
            "output_measure", "explosive_assessment", "source_url",
            "source_location",
        ],
        lit_rows,
    )

    print(f"Wrote {len(jones_rows)} Jones AI rows, {len(wright_rows)} Wright AI rows, {len(summary_rows)} summary rows, {len(lit_rows)} literature rows.")
    for s in summary_rows:
        lr = f" LR=-{s['learning_rate_pct']}%" if s["learning_rate_pct"] else ""
        print(
            f"  [{s['panel']:9s}] {s['series']:40s} n={int(s['n_obs']):2d}  "
            f"{s['date_start']}..{s['date_end']}  β={s['beta']:>6s}  1/β={s['elasticity_inv_beta']:>6s}{lr}  R²={s['r2']}"
        )


if __name__ == "__main__":
    main()
