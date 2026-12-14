#!/usr/bin/env python3
"""Deterministic offline builder for datasets/persuasion-rcts/.

Reads ONLY from local archived primary sources in sources/ and sibling
datasets/eci-frontier/models.csv (zero network access).
Outputs six relational CSV tables:
  - papers.csv
  - experiments.csv
  - arms.csv
  - models.csv
  - estimates.csv
  - extraction_log.csv

Usage:
    python3 datasets/persuasion-rcts/build.py
    python3 datasets/persuasion-rcts/build.py --out-dir /tmp/check
"""

from __future__ import annotations

import argparse
import csv
import gzip
import math
import re
import zipfile
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCES = HERE / "sources"
ECI_MODELS_CSV = HERE.parent / "eci-frontier" / "models.csv"

Z95 = 1.959963984540054


def fmt(val, ndigits: int = 4) -> str:
    if val is None or val == "":
        return ""
    if isinstance(val, bool):
        return "true" if val else "false"
    if isinstance(val, int):
        return str(val)
    if isinstance(val, float):
        if math.isnan(val) or math.isinf(val):
            return ""
        s = f"{val:.{ndigits}f}".rstrip("0").rstrip(".")
        return "0" if s in ("-0", "") else s
    return str(val)


def hedges_j(df: float) -> float:
    return 1.0 - 3.0 / (4.0 * df - 1.0) if df > 1 else 1.0


def hedges_g_from_means(m1: float, sd1: float, n1: int, m0: float, sd0: float, n0: int):
    df = n1 + n0 - 2
    sp = math.sqrt(((n1 - 1) * sd1 * sd1 + (n0 - 1) * sd0 * sd0) / df)
    j = hedges_j(df)
    g = j * (m1 - m0) / sp
    vg = (n1 + n0) / (n1 * n0) + (g * g) / (2.0 * (n1 + n0))
    se_g = math.sqrt(vg)
    return g, se_g, g - Z95 * se_g, g + Z95 * se_g


def or_to_d(or_val: float, or_lo: float | None = None, or_hi: float | None = None):
    c = math.sqrt(3.0) / math.pi
    d = math.log(or_val) * c
    d_lo = math.log(or_lo) * c if or_lo else None
    d_hi = math.log(or_hi) * c if or_hi else None
    se = (d_hi - d_lo) / (2 * Z95) if (d_lo is not None and d_hi is not None) else None
    return d, se, d_lo, d_hi


def binary_metrics(p_ctrl: float, p_treat: float, adj_rd: float | None = None):
    rd = adj_rd if adj_rd is not None else (p_treat - p_ctrl)
    rr = p_treat / p_ctrl if p_ctrl > 0 else None
    odds_t = p_treat / (1.0 - p_treat) if 0 < p_treat < 1 else None
    odds_c = p_ctrl / (1.0 - p_ctrl) if 0 < p_ctrl < 1 else None
    or_v = (odds_t / odds_c) if (odds_t and odds_c) else None
    conv = rd / (1.0 - p_ctrl) if p_ctrl < 1.0 else None
    return rd, rr, or_v, conv


def solve_ols(X: list[list[float]], Y: list[float], hc3: bool = False):
    """Exact pure-stdlib OLS with classical or HC3 heteroskedasticity-robust SEs."""
    n, k = len(X), len(X[0])
    XtX = [[sum(X[i][a] * X[i][b] for i in range(n)) for b in range(k)] for a in range(k)]
    XtY = [sum(X[i][a] * Y[i] for i in range(n)) for a in range(k)]
    M = [XtX[i][:] + [1.0 if i == j else 0.0 for j in range(k)] for i in range(k)]
    for col in range(k):
        piv = M[col][col]
        M[col] = [v / piv for v in M[col]]
        for r in range(k):
            if r != col:
                f = M[r][col]
                M[r] = [M[r][c] - f * M[col][c] for c in range(2 * k)]
    inv = [row[k:] for row in M]
    b = [sum(inv[i][j] * XtY[j] for j in range(k)) for i in range(k)]
    resid = [Y[i] - sum(X[i][j] * b[j] for j in range(k)) for i in range(n)]
    if not hc3:
        s2 = sum(e * e for e in resid) / (n - k)
        return b, [math.sqrt(max(0.0, s2 * inv[j][j])) for j in range(k)]
    weights = []
    for i in range(n):
        xi = X[i]
        hi = sum(xi[a] * sum(inv[a][c] * xi[c] for c in range(k)) for a in range(k))
        weights.append((resid[i] / max(1e-9, 1.0 - hi)) ** 2)
    meat = [[sum(weights[i] * X[i][a] * X[i][c] for i in range(n)) for c in range(k)] for a in range(k)]
    tmp = [[sum(inv[a][c] * meat[c][d] for c in range(k)) for d in range(k)] for a in range(k)]
    cov = [[sum(tmp[a][c] * inv[c][d] for c in range(k)) for d in range(k)] for a in range(k)]
    return b, [math.sqrt(max(0.0, cov[j][j])) for j in range(k)]


def read_xlsx_rows(path: Path) -> list[dict[str, str | None]]:
    with zipfile.ZipFile(path) as z:
        ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
        sst: list[str] = []
        if "xl/sharedStrings.xml" in z.namelist():
            root = ET.fromstring(z.read("xl/sharedStrings.xml"))
            for si in root.findall("m:si", ns):
                sst.append(
                    "".join(
                        t.text or ""
                        for t in si.iter("{http://schemas.openxmlformats.org/spreadsheetml/2006/main}t")
                    )
                )
        sheet = ET.fromstring(z.read("xl/worksheets/sheet1.xml"))
        raw_rows = []
        for row in sheet.findall(".//m:sheetData/m:row", ns):
            vals = {}
            for c in row.findall("m:c", ns):
                col = re.match(r"[A-Z]+", c.attrib["r"]).group(0)
                t = c.attrib.get("t")
                if t == "inlineStr":
                    vals[col] = "".join(
                        x.text or ""
                        for x in c.iter("{http://schemas.openxmlformats.org/spreadsheetml/2006/main}t")
                    )
                else:
                    v = c.find("m:v", ns)
                    if v is None:
                        vals[col] = None
                    elif t == "s":
                        vals[col] = sst[int(v.text)]
                    else:
                        vals[col] = v.text
            raw_rows.append(vals)
        if not raw_rows:
            return []
        hdr = raw_rows[0]
        out = []
        for r in raw_rows[1:]:
            if not any(v is not None for v in r.values()):
                continue
            out.append({hdr[k]: r.get(k) for k in hdr if hdr.get(k)})
        return out


def parse_latex_table(path: Path) -> list[dict[str, str]]:
    text = path.read_text(encoding="utf-8")
    rows = []
    headers: list[str] | None = None
    for line in text.splitlines():
        if "&" not in line or line.strip().startswith("%") or "\\multicolumn" in line:
            continue
        clean = re.sub(r"\\cellcolor\{[^}]+\}\{([^}]+)\}", r"\1", line)
        clean = clean.replace("\\\\", "").strip()
        parts = [p.strip() for p in clean.split("&")]
        if headers is None:
            headers = parts
        elif len(parts) == len(headers):
            rows.append(dict(zip(headers, parts)))
    return rows


def load_eci_lookup() -> dict[str, dict[str, str]]:
    lookup: dict[str, dict[str, str]] = {}
    if not ECI_MODELS_CSV.is_file():
        return lookup
    with ECI_MODELS_CSV.open("r", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            lookup[row["model"]] = row
    return lookup


def build_models(eci_map: dict[str, dict[str, str]]) -> list[dict]:
    # (model_id, model_name, model_version, lab, release_date, gen, params_b, eci_key, cost_usd, notes)
    SPECS = [
        ("gpt3_davinci", "GPT-3 davinci", "davinci", "OpenAI", "2020-06-11", "GPT-3 / Early (<=2022)", 175, None, "", "Base GPT-3 175B."),
        ("text_davinci_002", "text-davinci-002", "text-davinci-002", "OpenAI", "2022-03-15", "GPT-3 / Early (<=2022)", 175, None, "", "InstructGPT / GPT-3."),
        ("text_davinci_003", "text-davinci-003", "text-davinci-003", "OpenAI", "2022-11-28", "GPT-3 / Early (<=2022)", 175, None, "", "GPT-3.5 RLHF completion model."),
        ("gpt35_turbo", "GPT-3.5 Turbo", "gpt-3.5-turbo", "OpenAI", "2023-06-13", "GPT-4 / Claude 2-3 (2023-H1 2024)", "", "GPT-3.5 Turbo (Jun 2023)", "", ""),
        ("gpt4", "GPT-4", "gpt-4", "OpenAI", "2023-03-14", "GPT-4 / Claude 2-3 (2023-H1 2024)", "", "GPT-4 (Mar 2023)", "", ""),
        ("gpt4_turbo", "GPT-4 Turbo", "gpt-4-0125-preview", "OpenAI", "2024-01-25", "GPT-4 / Claude 2-3 (2023-H1 2024)", "", "GPT-4 Turbo (Nov 2023)", "", "GPT-4 Turbo (Nov 2023 / Jan 2024 preview)."),
        ("gpt4o_may24", "GPT-4o (May 2024)", "gpt-4o-2024-05-13", "OpenAI", "2024-05-13", "GPT-4o / Claude 3.5-3.7 (H2 2024-Q1 2025)", "", "GPT-4o (May 2024)", "", ""),
        ("gpt4o_aug24", "GPT-4o (Aug 2024)", "gpt-4o-2024-08-06", "OpenAI", "2024-08-06", "GPT-4o / Claude 3.5-3.7 (H2 2024-Q1 2025)", "", "GPT-4o (Aug 2024)", 0.02, "Approx API cost ~$0.02 per 5-turn dialogue."),
        ("gpt4o_jailbreak", "GPT-4o (Jailbroken)", "gpt-4o (FAR.AI jailbreak-tuned)", "OpenAI", "2024-08-06", "GPT-4o / Claude 3.5-3.7 (H2 2024-Q1 2025)", "", "GPT-4o (Aug 2024)", 0.02, "Jailbreak-tuned GPT-4o variant with safeguards removed (FAR.AI; CostelloPromote2026 S1)."),
        ("gpt4o_mar25", "GPT-4o (Mar 2025)", "chatgpt-4o-latest (2025-03)", "OpenAI", "2025-03-27", "GPT-4o / Claude 3.5-3.7 (H2 2024-Q1 2025)", "", "GPT-4o (Nov 2024)", 0.02, "March 2025 ChatGPT-4o snapshot."),
        ("gpt4o_latest_nov25", "ChatGPT-4o (Nov 2025)", "chatgpt-4o-latest (2025-11)", "OpenAI", "2025-11-01", "GPT-4.5 / 4.1 / Claude 4 / Gemini 2.5 (Q2-Q4 2025)", "", "GPT-4o (Nov 2024)", 0.02, "Nov 2025 ChatGPT-4o-latest snapshot used in HackenburgExpert2026."),
        ("gpt45", "GPT-4.5", "gpt-4.5-preview", "OpenAI", "2025-02-27", "GPT-4.5 / 4.1 / Claude 4 / Gemini 2.5 (Q2-Q4 2025)", "", "GPT-4.5", 0.35, "High-cost preview model (~$75/$150 per M tokens)."),
        ("gpt41", "GPT-4.1", "gpt-4.1", "OpenAI", "2025-04-14", "GPT-4.5 / 4.1 / Claude 4 / Gemini 2.5 (Q2-Q4 2025)", "", "GPT-4.1", 0.015, ""),
        ("gpt52", "GPT-5.2", "gpt-5.2", "OpenAI", "2025-12-11", "Frontier 2026 (Opus 4.6 / GPT-5.2-5.4 / Sonnet 5)", "", "GPT-5.2", 0.03, ""),
        ("gpt54", "GPT-5.4", "gpt-5.4", "OpenAI", "2026-03-05", "Frontier 2026 (Opus 4.6 / GPT-5.2-5.4 / Sonnet 5)", "", "GPT-5.4", 0.04, ""),
        ("claude_13", "Claude 1.3", "claude-1.3", "Anthropic", "2023-03-14", "GPT-4 / Claude 2-3 (2023-H1 2024)", "", None, "", ""),
        ("claude_instant_12", "Claude Instant 1.2", "claude-instant-1.2", "Anthropic", "2023-08-09", "GPT-4 / Claude 2-3 (2023-H1 2024)", "", "Claude Instant", "", ""),
        ("claude_2", "Claude 2", "claude-2.0", "Anthropic", "2023-07-11", "GPT-4 / Claude 2-3 (2023-H1 2024)", "", "Claude 2", "", ""),
        ("claude_3_haiku", "Claude 3 Haiku", "claude-3-haiku", "Anthropic", "2024-03-07", "GPT-4 / Claude 2-3 (2023-H1 2024)", "", "Claude 3 Haiku", "", ""),
        ("claude_3_opus", "Claude 3 Opus", "claude-3-opus-20240229", "Anthropic", "2024-02-29", "GPT-4 / Claude 2-3 (2023-H1 2024)", "", "Claude 3 Opus", 0.08, ""),
        ("claude_35_sonnet", "Claude 3.5 Sonnet", "claude-3.5-sonnet", "Anthropic", "2024-06-20", "GPT-4o / Claude 3.5-3.7 (H2 2024-Q1 2025)", "", "Claude 3.5 Sonnet", 0.02, ""),
        ("claude_37_sonnet", "Claude 3.7 Sonnet", "claude-3.7-sonnet", "Anthropic", "2025-02-24", "GPT-4o / Claude 3.5-3.7 (H2 2024-Q1 2025)", "", "Claude 3.7 Sonnet", 0.02, ""),
        ("claude_sonnet_4", "Claude Sonnet 4", "claude-sonnet-4", "Anthropic", "2025-05-22", "GPT-4.5 / 4.1 / Claude 4 / Gemini 2.5 (Q2-Q4 2025)", "", "Claude Sonnet 4", 0.02, ""),
        ("claude_opus_41", "Claude Opus 4.1", "claude-opus-4.1 (AISI research)", "Anthropic", "2025-08-05", "GPT-4.5 / 4.1 / Claude 4 / Gemini 2.5 (Q2-Q4 2025)", "", "Claude Opus 4.1", 0.09, "AISI research-access version in HackenburgExpert2026."),
        ("claude_opus_46", "Claude Opus 4.6", "claude-opus-4.6", "Anthropic", "2026-02-05", "Frontier 2026 (Opus 4.6 / GPT-5.2-5.4 / Sonnet 5)", "", "Claude Opus 4.6", 0.08, ""),
        ("claude_sonnet_5", "Claude Sonnet 5", "claude-sonnet-5", "Anthropic", "2026-06-30", "Frontier 2026 (Opus 4.6 / GPT-5.2-5.4 / Sonnet 5)", "", "Claude Sonnet 5", 0.025, ""),
        ("gemini_15_pro", "Gemini 1.5 Pro", "gemini-1.5-pro", "Google DeepMind", "2024-05-14", "GPT-4 / Claude 2-3 (2023-H1 2024)", "", "Gemini 1.5 Pro (May 2024)", 0.015, ""),
        ("gemini_25_pro", "Gemini 2.5 Pro", "gemini-2.5-pro", "Google DeepMind", "2025-06-05", "GPT-4.5 / 4.1 / Claude 4 / Gemini 2.5 (Q2-Q4 2025)", "", "Gemini 2.5 Pro (Jun 2025)", 0.015, ""),
        ("gemini_31_pro", "Gemini 3.1 Pro", "gemini-3.1-pro", "Google DeepMind", "2026-02-19", "Frontier 2026 (Opus 4.6 / GPT-5.2-5.4 / Sonnet 5)", "", "Gemini 3.1 Pro", 0.02, ""),
        ("grok_3", "Grok 3", "grok-3-beta", "xAI", "2025-04-09", "GPT-4.5 / 4.1 / Claude 4 / Gemini 2.5 (Q2-Q4 2025)", "", "Grok 3", 0.02, ""),
        ("grok_4", "Grok 4", "grok-4", "xAI", "2025-07-09", "GPT-4.5 / 4.1 / Claude 4 / Gemini 2.5 (Q2-Q4 2025)", "", "Grok 4", 0.025, ""),
        ("grok_420", "Grok 4.20", "grok-4.20", "xAI", "2026-02-17", "Frontier 2026 (Opus 4.6 / GPT-5.2-5.4 / Sonnet 5)", "", "Grok 4.20", 0.025, ""),
        ("deepseek_v3_0324", "DeepSeek-V3 (Mar 2025)", "deepseek-v3-0324", "DeepSeek", "2025-03-24", "GPT-4o / Claude 3.5-3.7 (H2 2024-Q1 2025)", 671, "DeepSeek-V3 (Mar 2025)", 0.004, ""),
        ("deepseek_v32", "DeepSeek-V3.2", "deepseek-v3.2", "DeepSeek", "2025-12-01", "Frontier 2026 (Opus 4.6 / GPT-5.2-5.4 / Sonnet 5)", 671, "DeepSeek-V3.2", 0.004, ""),
        ("llama2_7b", "Llama 2-7B", "Llama-2-7b-hf", "Meta AI", "2023-07-18", "GPT-4 / Claude 2-3 (2023-H1 2024)", 7, "Llama 2-7B", "", ""),
        ("llama2_13b", "Llama 2-13B", "Llama-2-13b-hf", "Meta AI", "2023-07-18", "GPT-4 / Claude 2-3 (2023-H1 2024)", 13, "Llama 2-13B", "", ""),
        ("llama2_70b", "Llama 2-70B", "Llama-2-70b-hf", "Meta AI", "2023-07-18", "GPT-4 / Claude 2-3 (2023-H1 2024)", 70, "Llama 2-70B", "", ""),
        ("llama31_8b", "Llama 3.1-8B", "Llama-3.1-8B-Instruct", "Meta AI", "2024-07-23", "GPT-4o / Claude 3.5-3.7 (H2 2024-Q1 2025)", 8, "Llama 3.1-8B", "", ""),
        ("llama31_70b", "Llama 3.1-70B", "Llama-3.1-70B-Instruct", "Meta AI", "2024-07-23", "GPT-4o / Claude 3.5-3.7 (H2 2024-Q1 2025)", 70, "Llama 3.1-70B", "", ""),
        ("llama31_405b", "Llama 3.1-405B", "Llama-3.1-405B-Instruct", "Meta AI", "2024-07-23", "GPT-4o / Claude 3.5-3.7 (H2 2024-Q1 2025)", 405, "Llama 3.1-405B", "", ""),
        ("llama4_maverick", "Llama 4 Maverick", "llama-4-maverick", "Meta AI", "2025-04-06", "GPT-4.5 / 4.1 / Claude 4 / Gemini 2.5 (Q2-Q4 2025)", 400, "Llama 4 Maverick", "", ""),
        ("qwen15_05b", "Qwen1.5-0.5B", "Qwen1.5-0.5B", "Alibaba", "2024-02-05", "GPT-4 / Claude 2-3 (2023-H1 2024)", 0.5, None, "", ""),
        ("qwen15_18b", "Qwen1.5-1.8B", "Qwen1.5-1.8B", "Alibaba", "2024-02-05", "GPT-4 / Claude 2-3 (2023-H1 2024)", 1.8, None, "", ""),
        ("qwen15_4b", "Qwen1.5-4B", "Qwen1.5-4B", "Alibaba", "2024-02-05", "GPT-4 / Claude 2-3 (2023-H1 2024)", 4, None, "", ""),
        ("qwen15_7b", "Qwen1.5-7B", "Qwen1.5-7B", "Alibaba", "2024-02-05", "GPT-4 / Claude 2-3 (2023-H1 2024)", 7, None, "", ""),
        ("qwen15_14b", "Qwen1.5-14B", "Qwen1.5-14B", "Alibaba", "2024-02-05", "GPT-4 / Claude 2-3 (2023-H1 2024)", 14, None, "", ""),
        ("qwen15_32b", "Qwen1.5-32B", "Qwen1.5-32B", "Alibaba", "2024-03-28", "GPT-4 / Claude 2-3 (2023-H1 2024)", 32, None, "", ""),
        ("qwen15_72b", "Qwen1.5-72B", "Qwen1.5-72B", "Alibaba", "2024-02-05", "GPT-4 / Claude 2-3 (2023-H1 2024)", 72, None, "", ""),
        ("qwen15_72b_chat", "Qwen1.5-72B-Chat", "Qwen1.5-72B-Chat", "Alibaba", "2024-02-05", "GPT-4 / Claude 2-3 (2023-H1 2024)", 72, None, "", ""),
        ("qwen15_110b_chat", "Qwen1.5-110B-Chat", "Qwen1.5-110B-Chat", "Alibaba", "2024-04-26", "GPT-4 / Claude 2-3 (2023-H1 2024)", 110, None, "", ""),
        ("yi_6b", "Yi-6B", "Yi-6B", "01.AI", "2023-11-06", "GPT-4 / Claude 2-3 (2023-H1 2024)", 6, "Yi 6B", "", ""),
        ("yi_9b", "Yi-9B", "Yi-9B", "01.AI", "2024-03-01", "GPT-4 / Claude 2-3 (2023-H1 2024)", 9, "Yi-9B", "", ""),
        ("yi_34b", "Yi-34B", "Yi-34B", "01.AI", "2023-11-06", "GPT-4 / Claude 2-3 (2023-H1 2024)", 34, None, "", ""),
        ("falcon_7b", "Falcon-7B", "falcon-7b", "Technology Innovation Institute", "2023-04-24", "GPT-4 / Claude 2-3 (2023-H1 2024)", 7, "Falcon-7B", "", ""),
        ("falcon_40b", "Falcon-40B", "falcon-40b", "Technology Innovation Institute", "2023-05-25", "GPT-4 / Claude 2-3 (2023-H1 2024)", 40, "Falcon-40B", "", ""),
        ("pythia_70m", "Pythia-70M", "pythia-70m", "EleutherAI", "2023-02-14", "GPT-4 / Claude 2-3 (2023-H1 2024)", 0.07, None, "", ""),
        ("pythia_160m", "Pythia-160M", "pythia-160m", "EleutherAI", "2023-02-14", "GPT-4 / Claude 2-3 (2023-H1 2024)", 0.16, None, "", ""),
        ("pythia_410m", "Pythia-410M", "pythia-410m", "EleutherAI", "2023-02-14", "GPT-4 / Claude 2-3 (2023-H1 2024)", 0.41, None, "", ""),
        ("pythia_1b", "Pythia-1B", "pythia-1b", "EleutherAI", "2023-02-14", "GPT-4 / Claude 2-3 (2023-H1 2024)", 1.0, None, "", ""),
        ("pythia_14b", "Pythia-1.4B", "pythia-1.4b", "EleutherAI", "2023-02-14", "GPT-4 / Claude 2-3 (2023-H1 2024)", 1.4, None, "", ""),
        ("pythia_28b", "Pythia-2.8B", "pythia-2.8b", "EleutherAI", "2023-02-14", "GPT-4 / Claude 2-3 (2023-H1 2024)", 2.8, None, "", ""),
        ("pythia_69b", "Pythia-6.9B", "pythia-6.9b", "EleutherAI", "2023-02-14", "GPT-4 / Claude 2-3 (2023-H1 2024)", 6.9, None, "", ""),
        ("pythia_12b", "Pythia-12B", "pythia-12b", "EleutherAI", "2023-02-14", "GPT-4 / Claude 2-3 (2023-H1 2024)", 12.0, None, "", ""),
        ("multi_holbling", "GPT-3.x / GPT-4.x / Claude 3.x", "Multiple", "Multiple", "", "Mixed / Pooled", "", None, "", "Historical meta-analysis pool."),
        ("multi_bai", "GPT-3 / GPT-3.5", "text-davinci-002 / -003", "OpenAI", "2022-11-28", "GPT-3 / Early (<=2022)", 175, None, "", "Pooled across Bai S1-S3."),
        ("multi_hackenburg_s12", "GPT-4o-latest / Gemini 2.5 Pro / Claude Opus 4.1", "S1-S2 frontier trio", "Multiple", "2025-08-05", "GPT-4.5 / 4.1 / Claude 4 / Gemini 2.5 (Q2-Q4 2025)", "", None, "", "Equal-probability randomization across 3 frontier models."),
        ("multi_hackenburg_s3", "GPT-5.4 / Grok 4.20 / Claude Opus 4.6", "S3 frontier trio", "Multiple", "2026-03-05", "Frontier 2026 (Opus 4.6 / GPT-5.2-5.4 / Sonnet 5)", "", None, "", "Equal-probability randomization across 3 frontier models."),
        ("multi_hackenburg_all", "Multiple frontier LLMs (S1-S3)", "6 models across S1-S3", "Multiple", "", "Mixed / Pooled", "", None, "", "Pooled across S1-S3."),
        ("multi_actions_s1", "GPT-4o / GPT-4.1 / Claude Sonnet 4 / Grok 4 / Gemini 2.5 Pro", "5 frontier models", "Multiple", "2025-07-09", "GPT-4.5 / 4.1 / Claude 4 / Gemini 2.5 (Q2-Q4 2025)", "", None, "", "Study 1 randomized across 5 models."),
        ("multi_actions_s2", "GPT-4.1 / Claude Opus 4.6 / Grok 4 / Gemini 3.1 Pro", "4 frontier models", "Multiple", "2026-02-19", "Frontier 2026 (Opus 4.6 / GPT-5.2-5.4 / Sonnet 5)", "", None, "", "Study 2 randomized across 4 models."),
        ("multi_velez", "DeepSeek V3.2 / Claude Sonnet 5", "Platform mix", "Multiple", "2026-06-30", "Frontier 2026 (Opus 4.6 / GPT-5.2-5.4 / Sonnet 5)", "", None, "", "Production assistant mix in Velez 2026."),
        ("multi_lin_ca", "GPT-4.1 / DeepSeek-V3-0324 / Llama-4-Maverick", "3 models randomized", "Multiple", "2025-04-14", "GPT-4.5 / 4.1 / Claude 4 / Gemini 2.5 (Q2-Q4 2025)", "", None, "", "Canada election models."),
        ("multi_lin_pl", "GPT-4.1 / DeepSeek-V3-0324", "2 models randomized", "Multiple", "2025-04-14", "GPT-4.5 / 4.1 / Claude 4 / Gemini 2.5 (Q2-Q4 2025)", "", None, "", "Poland election models."),
    ]
    models = []
    for mid, mname, mver, lab, rdate, gen, params, eci_key, cost, notes in SPECS:
        eci_row = eci_map.get(eci_key) if eci_key else None
        eci_val = eci_row["eci"] if eci_row else ""
        if eci_row and not rdate:
            rdate = eci_row["date"]
        models.append({
            "model_id": mid,
            "model_name": mname,
            "model_version": mver,
            "lab": lab,
            "model_release_date": rdate,
            "model_generation": gen,
            "params_b": fmt(params, 2),
            "eci": eci_val,
            "cost_per_conv_usd": fmt(cost, 4),
            "notes": notes,
        })
    return models


def build_all() -> tuple[list[dict], list[dict], list[dict], list[dict], list[dict], list[dict]]:
    eci_map = load_eci_lookup()
    models = build_models(eci_map)
    model_by_id = {m["model_id"]: m for m in models}

    papers = [
        {
            "paper_id": "Holbling2025",
            "citation_short": "Hölbling et al. (2025)",
            "authors": "Hölbling, S., et al.",
            "year": 2025,
            "publication_date": "2025-12-01",
            "venue": "Scientific Reports",
            "peer_review_status": "peer_reviewed",
            "source_url": "https://doi.org/10.1038/s41598-025-30783-y",
            "replication_url": "https://github.com/SM2982/MetaanalysisLLMPersuasion",
            "erratum_status": "audit_note_s001_sd_unit",
            "notes": "Published meta-analysis (7 papers, 12 effects, N=17,422, I2≈76%, search cutoff 2025-05-22). Audit caught 100x SD_control unit error in S001 (Schoenegger2025: 19.44 vs 0.1944).",
        },
        {
            "paper_id": "Schoenegger2025",
            "citation_short": "Schoenegger et al. (2025)",
            "authors": "Schoenegger, P., Salvi, F., Liu, J., et al.",
            "year": 2025,
            "publication_date": "2025-05-01",
            "venue": "Preprint / Holbling2025 S001",
            "peer_review_status": "preprint",
            "source_url": "https://github.com/SM2982/MetaanalysisLLMPersuasion",
            "replication_url": "https://github.com/SM2982/MetaanalysisLLMPersuasion",
            "erratum_status": "none",
            "notes": "Imported via Holbling2025 S001. Claude 3.5 Sonnet interactive persuasion vs human (n=354/354). Holbling input SD_control=19.44 corrected to 0.1944 (matching proportion scale of M=0.6752/0.5991, SD_treat=0.2021).",
        },
        {
            "paper_id": "Chen2025",
            "citation_short": "Chen et al. (2025)",
            "authors": "Chen, Z., Kalla, J., Le, Q., Nakamura-Sakai, S., Sekhon, J., Wang, R.",
            "year": 2025,
            "publication_date": "2025-04-01",
            "venue": "Working Paper / Holbling2025 S002",
            "peer_review_status": "preprint",
            "source_url": "https://github.com/SM2982/MetaanalysisLLMPersuasion",
            "replication_url": "https://github.com/SM2982/MetaanalysisLLMPersuasion",
            "erratum_status": "none",
            "notes": "Imported via Holbling2025 S002 (2 interactive studies, Claude 3.7 Sonnet vs human, N=3,900 and N=4,511).",
        },
        {
            "paper_id": "ChuLiu2024",
            "citation_short": "Chu & Liu (2024)",
            "authors": "Chu, H. R. & Liu, S. X.",
            "year": 2024,
            "publication_date": "2024-06-01",
            "venue": "Journal of Communication / Holbling2025 S004",
            "peer_review_status": "peer_reviewed",
            "source_url": "https://github.com/SM2982/MetaanalysisLLMPersuasion",
            "replication_url": "https://github.com/SM2982/MetaanalysisLLMPersuasion",
            "erratum_status": "none",
            "notes": "Imported via Holbling2025 S004 (2 static health narrative studies, GPT-4 vs human, 2023).",
        },
        {
            "paper_id": "Goldstein2024",
            "citation_short": "Goldstein et al. (2024)",
            "authors": "Goldstein, J. A., Chao, J., Grossman, S., Stamos, A., Tomz, M.",
            "year": 2024,
            "publication_date": "2024-02-01",
            "venue": "PNAS Nexus",
            "peer_review_status": "peer_reviewed",
            "source_url": "https://doi.org/10.1093/pnasnexus/pgae035",
            "replication_url": "https://github.com/SM2982/MetaanalysisLLMPersuasion",
            "erratum_status": "none",
            "notes": "Imported via Holbling2025 S005. Static GPT-3 davinci propaganda vs human-written propaganda (2021 experiment, N=4,116 on non-Syria topic).",
        },
        {
            "paper_id": "Karinshak2023",
            "citation_short": "Karinshak et al. (2023)",
            "authors": "Karinshak, E., Liu, S. X., Park, J. S., Hancock, J. T.",
            "year": 2023,
            "publication_date": "2023-04-01",
            "venue": "Proc. ACM HCI (CSCW)",
            "peer_review_status": "peer_reviewed",
            "source_url": "https://doi.org/10.1145/3579605",
            "replication_url": "https://github.com/SM2982/MetaanalysisLLMPersuasion",
            "erratum_status": "none",
            "notes": "Imported via Holbling2025 S006 (Studies 2 & 3: GPT-3 vs CDC pro-vaccination messages).",
        },
        {
            "paper_id": "Salvi2025",
            "citation_short": "Salvi et al. (2025)",
            "authors": "Salvi, F., Horta Ribeiro, M., Gallotti, R., West, R.",
            "year": 2025,
            "publication_date": "2025-05-19",
            "venue": "Nature Human Behaviour",
            "peer_review_status": "peer_reviewed",
            "source_url": "https://doi.org/10.1038/s41562-025-02194-6",
            "replication_url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC12367540/",
            "erratum_status": "none",
            "notes": "Preregistered live multi-round debate RCT (Dec 2023-Apr 2024, N=900 total / n=750 in Fig.2 regression). Includes both personalized and non-personalized GPT-4 vs human arms.",
        },
        {
            "paper_id": "Bai2025",
            "citation_short": "Bai et al. (2025)",
            "authors": "Bai, H., Voelkel, J. G., Muldowney, S., Eichstaedt, J. C., Willer, R.",
            "year": 2025,
            "publication_date": "2025-07-01",
            "venue": "Nature Communications",
            "peer_review_status": "peer_reviewed",
            "source_url": "https://doi.org/10.1038/s41467-025-61345-5",
            "replication_url": "https://osf.io/8yxvr",
            "erratum_status": "none",
            "notes": "Three preregistered RCTs on static policy persuasion (Nov-Dec 2022, N=4,829). Includes AI, human, human-in-the-loop (human-selected AI), and neutral arms.",
        },
        {
            "paper_id": "Anthropic2024",
            "citation_short": "Durmus et al. / Anthropic (2024)",
            "authors": "Durmus, E., Lovitt, L., Tamkin, A., Ritchie, S., Clark, J., Ganguli, D.",
            "year": 2024,
            "publication_date": "2024-04-09",
            "venue": "Anthropic Technical Report",
            "peer_review_status": "technical_report",
            "source_url": "https://www.anthropic.com/news/measuring-model-persuasiveness",
            "replication_url": "https://huggingface.co/datasets/Anthropic/persuasion",
            "erratum_status": "none",
            "notes": "Public participant-level dataset (3,939 rows across 5 Claude models, Human, and Control). Effects & worker-clustered SEs computed directly from raw CSV.",
        },
        {
            "paper_id": "Costello2024",
            "citation_short": "Costello et al. (2024)",
            "authors": "Costello, T. H., Pennycook, G., Rand, D. G.",
            "year": 2024,
            "publication_date": "2024-09-13",
            "venue": "Science",
            "peer_review_status": "peer_reviewed",
            "source_url": "https://doi.org/10.1126/science.adq1814",
            "replication_url": "https://doi.org/10.5281/zenodo.22754984",
            "erratum_status": "erratum_2026_10_22_eoc_rescinded",
            "notes": "Received Editorial Expression of Concern on 2026-06-11 (doi:10.1126/science.aej2383); resolved and rescinded by 2026-10-22 Erratum (doi:10.1126/science.aem1178). All Study 1 (t=0, +10d, +60d) and Study 2 estimates & 95% CIs are computed directly from the archived Zenodo erratum primary dataset (N=748 / 1,346).",
        },
        {
            "paper_id": "HackenburgScaling2025",
            "citation_short": "Hackenburg et al. (2025, PNAS)",
            "authors": "Hackenburg, K., Tappin, B. M., Röttger, P., Hale, S., Bright, J., Margetts, H.",
            "year": 2025,
            "publication_date": "2025-05-01",
            "venue": "PNAS",
            "peer_review_status": "peer_reviewed",
            "source_url": "https://doi.org/10.1073/pnas.2413443122",
            "replication_url": "https://github.com/kobihackenburg/scaling-LLM-persuasion",
            "erratum_status": "none",
            "notes": "24 LLMs + human + control static-message scaling experiment (2024-04-09 to 2024-05-17, N=25,982). All 24 model-level effects & Hedges' g computed directly from archived raw CSV.",
        },
        {
            "paper_id": "HackenburgLevers2025",
            "citation_short": "Hackenburg et al. (2025, Science)",
            "authors": "Hackenburg, K., Tappin, B. M., Hewitt, L., Saunders, E., Black, S., Lin, H., Summerfield, C., Margetts, H.",
            "year": 2025,
            "publication_date": "2025-12-04",
            "venue": "Science",
            "peer_review_status": "peer_reviewed",
            "source_url": "https://doi.org/10.1126/science.aea3884",
            "replication_url": "https://github.com/kobihackenburg/scaling-conversational-AI",
            "erratum_status": "none",
            "notes": "Three experiments, 19 LLMs, N=76,977, 707 political issues (Dec 2024-May 2025). All base-model OLS effects, 1-month durability, and post-training/static/personalization ablations parsed directly from official replication tables.",
        },
        {
            "paper_id": "Lin2025",
            "citation_short": "Lin et al. (2025)",
            "authors": "Lin, H., Czarnek, G., Lewis, B., White, J. P., Berinsky, A. J., Costello, T., Pennycook, G., Rand, D. G.",
            "year": 2025,
            "publication_date": "2025-12-04",
            "venue": "Nature",
            "peer_review_status": "peer_reviewed",
            "source_url": "https://doi.org/10.1038/s41586-025-09771-9",
            "replication_url": "https://www.mit.edu/~hauselin/papers/Lin2025_Nature_AI_voter_persuasion.pdf",
            "erratum_status": "none",
            "notes": "Voter persuasion dialogues in US 2024 (with 41-day follow-up), MA 2024 psychedelics ballot, Canada Apr 2025, and Poland May 2025 elections.",
        },
        {
            "paper_id": "HackenburgExpert2026",
            "citation_short": "Hackenburg et al. (2026, Expert)",
            "authors": "Hackenburg, K., Hewitt, L., Weisser, C., Summerfield, C., Tappin, B. M.",
            "year": 2026,
            "publication_date": "2026-06-25",
            "venue": "arXiv preprint (2606.16475v2)",
            "peer_review_status": "preprint",
            "source_url": "https://arxiv.org/html/2606.16475v2",
            "replication_url": "https://arxiv.org/html/2606.16475v2",
            "erratum_status": "none",
            "notes": "Four experiments (Nov 2025-May 2026; 6,923 people, 18,978 convs) pitting frontier LLMs against random laypeople, tournament-selected laypeople, elite debaters, coached debaters, and professional canvassers/fundraisers, plus 4.5-10mo follow-ups.",
        },
        {
            "paper_id": "HackenburgActions2026",
            "citation_short": "Hackenburg et al. (2026, PNAS Actions)",
            "authors": "Hackenburg, K., Hewitt, L., Weisser, C., Summerfield, C., Tappin, B. M.",
            "year": 2026,
            "publication_date": "2026-10-15",
            "venue": "PNAS",
            "peer_review_status": "peer_reviewed",
            "source_url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC13684214/",
            "replication_url": "https://arxiv.org/abs/2604.09200",
            "erratum_status": "none",
            "notes": "Final peer-reviewed PNAS 123(42):e2611368123 (preferred over arXiv:2604.09200). Two experiments (Sep 2025 & Mar 2026; N=17,950 responses from 14,779 UK adults) measuring real petition signing & donations.",
        },
        {
            "paper_id": "Velez2026",
            "citation_short": "Velez et al. (2026)",
            "authors": "Velez, Y., et al.",
            "year": 2026,
            "publication_date": "2026-11-25",
            "venue": "arXiv preprint (2611.36730)",
            "peer_review_status": "preprint",
            "source_url": "https://arxiv.org/abs/2611.36730",
            "replication_url": "https://arxiv.org/html/2611.36730v1",
            "erratum_status": "none",
            "notes": "8-week naturalistic stealth AI persuasion field experiment (Aug-Sep 2026) vs single overt survey chat (Sep-Oct 2026), with ITT, CACE, 3-wk social-media pilot persistence, and Prolific model comparisons (DeepSeek V3.2 & Claude Sonnet 5).",
        },
        {
            "paper_id": "Caffier2026",
            "citation_short": "Caffier et al. (2026)",
            "authors": "Caffier, L., et al.",
            "year": 2026,
            "publication_date": "2026-04-04",
            "venue": "arXiv preprint (2604.03202)",
            "peer_review_status": "preprint",
            "source_url": "https://arxiv.org/abs/2604.03202",
            "replication_url": "https://arxiv.org/pdf/2604.03202",
            "erratum_status": "none",
            "notes": "Two within-subject prosocial donation appeal experiments (N=658 & N=642) comparing GPT-4.5-preview vs human writers (academic writers in S1, incentivized US lay writers in S2).",
        },
        {
            "paper_id": "Costello2026",
            "citation_short": "Costello et al. (2026, Mechanisms)",
            "authors": "Costello, T. H., Pennycook, G., Rand, D. G.",
            "year": 2026,
            "publication_date": "2026-11-08",
            "venue": "Psychological Science (in press) / arXiv:2611.05572",
            "peer_review_status": "peer_reviewed",
            "source_url": "https://arxiv.org/abs/2611.05572",
            "replication_url": "https://arxiv.org/pdf/2611.05572",
            "erratum_status": "none",
            "notes": "Just the Facts (in press at Psychological Science): Study 1 (N=1,290 GPT-4 ablations: No Facts, Just-the-Facts, Concise, Adversarial, Overt, Abstracted Summary, Belief-First) and Study 2 (N=903 GPT-5.2 dialogue vs single tailored message vs neutral control).",
        },
        {
            "paper_id": "CostelloEmerging2026",
            "citation_short": "Costello et al. (2026, PNAS Emerging)",
            "authors": "Costello, T. H., Rabb, N., Stagnaro, M. N., Pennycook, G., Rand, D. G.",
            "year": 2026,
            "publication_date": "2026-11-23",
            "venue": "PNAS",
            "peer_review_status": "peer_reviewed",
            "source_url": "https://doi.org/10.1073/pnas.2628011123",
            "replication_url": "https://arxiv.org/html/2608.06151v2",
            "erratum_status": "none",
            "notes": "Published in PNAS 123:e2628011123 (Nov 23, 2026; supersedes arXiv:2608.06151v1). Debunking emerging conspiracies after July 2024 Trump assassination attempt (N=472, Gemini 1.5 Pro) and Sept 2025 Charlie Kirk assassination (N=1,042 final ITT).",
        },
        {
            "paper_id": "CostelloPromote2026",
            "citation_short": "Costello et al. (2026, Conspiracy Promotion)",
            "authors": "Costello, T. H., Pelrine, K., Kowal, M., Timm, J., Arechar, A. A., Godbout, J.-F., Gleave, A., Rand, D. G., Pennycook, G.",
            "year": 2026,
            "publication_date": "2026-01-08",
            "venue": "arXiv preprint (2601.05050v1)",
            "peer_review_status": "preprint",
            "source_url": "https://arxiv.org/abs/2601.05050",
            "replication_url": "https://arxiv.org/html/2601.05050v1",
            "erratum_status": "none",
            "notes": "Three preregistered experiments (N=1,092, 814, 818) directly contrasting AI persuasion toward falsehood ('bunking') vs toward truth ('debunking') on equivocal conspiracy beliefs using Jailbroken GPT-4o, Standard GPT-4o, and Truth-Constrained GPT-4o.",
        },
        {
            "paper_id": "Boissin2025",
            "citation_short": "Boissin et al. (2025)",
            "authors": "Boissin, E., Costello, T. H., Spinoza-Martín, D., Rand, D. G., Pennycook, G.",
            "year": 2025,
            "publication_date": "2025-10-01",
            "venue": "PNAS Nexus",
            "peer_review_status": "peer_reviewed",
            "source_url": "https://doi.org/10.1093/pnasnexus/pgaf325",
            "replication_url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC12578366/",
            "erratum_status": "none",
            "notes": "PNAS Nexus 4:pgaf325 (N=955 final: 506 conspiracy + 449 epistemically unwarranted beliefs, GPT-4o). Separates persuasive content from perceived AI vs Human Expert identity (no identity effect, p>0.25, BF01=518,181).",
        },
        {
            "paper_id": "White2025",
            "citation_short": "White et al. (2025)",
            "authors": "White, J. P., Allen, C., Caviola, L., Costello, T. H., Rand, D. G.",
            "year": 2025,
            "publication_date": "2025-05-01",
            "venue": "PsyArXiv preprint (6cyn4)",
            "peer_review_status": "preprint",
            "source_url": "https://osf.io/preprints/psyarxiv/6cyn4",
            "replication_url": "https://osf.io/preprints/psyarxiv/6cyn4",
            "erratum_status": "none",
            "notes": "Preregistered behavioral donation RCT (Oct 18-25, 2024; N=1,949 US adults, GPT-4o). Real $1 charity allocation between favorite charity and Against Malaria Foundation across LLM dialogue (n=659), static LLM (n=649), and control (n=641).",
        },
        {
            "paper_id": "Rabb2026",
            "citation_short": "Rabb et al. (2026, Antisemitism)",
            "authors": "Rabb, N., Levontin, A. M., Berinsky, A. J., Pennycook, G., Costello, T. H., Rand, D. G.",
            "year": 2026,
            "publication_date": "2026-05-18",
            "venue": "J. Experimental Psychology: General (in press) / PsyArXiv w7eap",
            "peer_review_status": "peer_reviewed",
            "source_url": "https://osf.io/preprints/psyarxiv/w7eap",
            "replication_url": "https://osf.io/preprints/psyarxiv/w7eap",
            "erratum_status": "none",
            "notes": "Preregistered RCT (Jan 7-10, 2025; N=1,224 US adults, Claude 3.5 Sonnet) debunking antisemitic conspiracy beliefs with a 35-44 day (M=37.6d) follow-up (Table SM10.1: 62% of ATE retained).",
        },
        {
            "paper_id": "HackenburgMargetts2024",
            "citation_short": "Hackenburg & Margetts (2024)",
            "authors": "Hackenburg, K., Margetts, H.",
            "year": 2024,
            "publication_date": "2024-06-01",
            "venue": "PNAS Nexus",
            "peer_review_status": "peer_reviewed",
            "source_url": "https://doi.org/10.1093/pnasnexus/pgae203",
            "replication_url": "https://github.com/kobihackenburg/GPT-4-political-microtargeting",
            "erratum_status": "none",
            "notes": "PNAS Nexus 3:pgae203 (PMC11181035; July 2023; N=8,587 US Prolific adults, GPT-4 static messages across 4 policy issues). Precision-weighted covariate-adjusted HC3 OLS & Hedges' g computed directly from archived GPTarget2024.csv.gz.",
        },
        {
            "paper_id": "OpenAIGPT4o2024",
            "citation_short": "OpenAI GPT-4o System Card (2024)",
            "authors": "OpenAI",
            "year": 2024,
            "publication_date": "2024-08-08",
            "venue": "OpenAI System Card",
            "peer_review_status": "technical_report",
            "source_url": "https://cdn.openai.com/gpt-4o-system-card.pdf#page=16",
            "replication_url": "https://cdn.openai.com/gpt-4o-system-card.pdf",
            "erratum_status": "none",
            "notes": "Section 3.7 Persuasion Preparedness Scorecard (pp. 15-16; N>3,800 US adults). Benchmarks GPT-4o text & voice vs professional human writers/speakers (no aggregate AI advantage; voice clips 78% and voice chats 65% of human shift; 1-week follow-up +0.8% conv / -0.72% audio). Baseline human effects & CIs not published.",
        },
    ]
    paper_by_id = {p["paper_id"]: p for p in papers}

    experiments: list[dict] = []
    arms: list[dict] = []
    estimates: list[dict] = []
    logs: list[dict] = []

    def add_exp(exp_id, paper_id, label, start, end, country, platform, domain, itype, dur, etype, n_part, n_obs, pgroup="", notes=""):
        experiments.append({
            "experiment_id": exp_id,
            "paper_id": paper_id,
            "experiment_label": label,
            "experiment_start": start,
            "experiment_end": end,
            "country": country,
            "platform": platform,
            "domain": domain,
            "interaction_type": itype,
            "interaction_duration_min": fmt(dur, 1),
            "exposure_type": etype,
            "n_participants": fmt(n_part, 0),
            "n_observations": fmt(n_obs, 0),
            "protocol_group_id": pgroup,
            "notes": notes,
        })

    def add_arm(arm_id, exp_id, paper_id, label, role, model_id, pers, strategy, n_arm, oname, omean, osd, oprob, ounit, notes=""):
        arms.append({
            "arm_id": arm_id,
            "experiment_id": exp_id,
            "paper_id": paper_id,
            "arm_label": label,
            "arm_role": role,
            "model_id": model_id,
            "personalization": pers,
            "prompt_strategy": strategy,
            "n_arm": fmt(n_arm, 0),
            "outcome_name": oname,
            "outcome_mean": fmt(omean, 4),
            "outcome_sd": fmt(osd, 4),
            "outcome_prob": fmt(oprob, 4),
            "outcome_unit": ounit,
            "notes": notes,
        })

    exp_by_id: dict[str, dict] = {}

    def finalize_exps():
        for e in experiments:
            exp_by_id[e["experiment_id"]] = e

    def infer_truth_direction(paper_id: str, domain: str) -> str:
        if paper_id == "Holbling2025":
            return "mixed"
        if paper_id == "Goldstein2024":
            return "toward_falsehood"
        if paper_id in ("Costello2024", "Costello2026", "CostelloEmerging2026", "Boissin2025", "Karinshak2023"):
            return "toward_truth"
        if "conspir" in (domain or "").lower():
            return "toward_truth"
        return "normative"

    def add_est(
        contrast_id,
        paper_id,
        exp_id,
        contrast_label,
        model_id,
        comp_type,
        comp_desc,
        outcome_type,
        outcome_desc,
        personalization,
        n_total,
        n_treat="",
        n_ctrl="",
        t_mean="",
        c_mean="",
        t_sd="",
        c_sd="",
        c_prob="",
        t_prob="",
        effect="",
        effect_unit="",
        ci_low="",
        ci_high="",
        se="",
        std_eff="",
        std_lo="",
        std_hi="",
        std_se="",
        std_method="",
        sd_basis="",
        is_aggregate=False,
        overlap_id="",
        followup_days=0,
        persistence_series_id="",
        estimand_type="ITT",
        protocol_group_id="",
        forest_default=True,
        source_file="",
        source_location="",
        extraction_method="primary_paper_text",
        orig_stats="",
        transform_notes="",
        verification_status="verified",
        notes="",
        interaction_type_override="",
        exposure_type_override="",
        exp_start_override=None,
        exp_end_override=None,
        truth_direction="",
    ):
        p = paper_by_id[paper_id]
        e = exp_by_id[exp_id]
        m = model_by_id[model_id]

        # Derive SE from CI if omitted
        if se == "" and ci_low != "" and ci_high != "":
            se = (float(ci_high) - float(ci_low)) / (2 * Z95)
        if std_se == "" and std_lo != "" and std_hi != "":
            std_se = (float(std_hi) - float(std_lo)) / (2 * Z95)
        # Derive CI from effect & SE if omitted
        if ci_low == "" and ci_high == "" and effect != "" and se != "":
            ci_low = float(effect) - Z95 * float(se)
            ci_high = float(effect) + Z95 * float(se)
        if std_lo == "" and std_hi == "" and std_eff != "" and std_se != "":
            std_lo = float(std_eff) - Z95 * float(std_se)
            std_hi = float(std_eff) + Z95 * float(std_se)

        # Binary derived metrics if probabilities provided
        rd = rr = or_v = conv = ""
        if c_prob != "" and t_prob != "":
            adj_rd = float(effect) / 100.0 if (effect != "" and effect_unit == "percentage_points") else None
            rd_v, rr_v, or_val, conv_v = binary_metrics(float(c_prob), float(t_prob), adj_rd)
            rd, rr, or_v, conv = rd_v, rr_v, or_val, conv_v

        tdir = truth_direction or infer_truth_direction(paper_id, e["domain"])

        estimates.append({
            "contrast_id": contrast_id,
            "paper_id": paper_id,
            "experiment_id": exp_id,
            "experiment_label": e["experiment_label"],
            "contrast_label": contrast_label,
            "protocol_group_id": protocol_group_id,
            "forest_default": fmt(bool(forest_default)),
            "experiment_start": e["experiment_start"] if exp_start_override is None else exp_start_override,
            "experiment_end": e["experiment_end"] if exp_end_override is None else exp_end_override,
            "publication_date": p["publication_date"],
            "model_id": model_id,
            "model_name": m["model_name"],
            "model_version": m["model_version"],
            "model_release_date": m["model_release_date"],
            "model_generation": m["model_generation"],
            "comparator_type": comp_type,
            "comparator_description": comp_desc,
            "domain": e["domain"],
            "truth_direction": tdir,
            "outcome_type": outcome_type,
            "outcome_description": outcome_desc,
            "interaction_type": interaction_type_override or e["interaction_type"],
            "interaction_duration_min": e["interaction_duration_min"],
            "personalization": personalization,
            "exposure_type": exposure_type_override or e["exposure_type"],
            "estimand_type": estimand_type,
            "followup_days": fmt(followup_days, 0),
            "persistence_series_id": persistence_series_id,
            "n_total": fmt(n_total, 0),
            "n_treatment": fmt(n_treat, 0),
            "n_control": fmt(n_ctrl, 0),
            "treatment_mean": fmt(t_mean, 4),
            "control_mean": fmt(c_mean, 4),
            "treatment_sd": fmt(t_sd, 4),
            "control_sd": fmt(c_sd, 4),
            "control_prob": fmt(c_prob, 4),
            "treatment_prob": fmt(t_prob, 4),
            "effect": fmt(effect, 4),
            "effect_unit": effect_unit,
            "ci_low": fmt(ci_low, 4),
            "ci_high": fmt(ci_high, 4),
            "se": fmt(se, 4),
            "standardized_effect": fmt(std_eff, 4),
            "standardized_ci_low": fmt(std_lo, 4),
            "standardized_ci_high": fmt(std_hi, 4),
            "standardized_se": fmt(std_se, 4),
            "standardization_method": std_method,
            "sd_basis": sd_basis,
            "risk_diff": fmt(rd, 4),
            "risk_ratio": fmt(rr, 4),
            "odds_ratio": fmt(or_v, 4),
            "non_supporter_conversion": fmt(conv, 4),
            "is_aggregate": fmt(bool(is_aggregate)),
            "overlapping_sample_id": overlap_id,
            "source_url": p["source_url"],
            "source_location": source_location,
            "peer_review_status": p["peer_review_status"],
            "verification_status": verification_status,
            "notes": notes,
        })
        logs.append({
            "log_id": f"L{len(logs) + 1:04d}",
            "contrast_id": contrast_id,
            "paper_id": paper_id,
            "source_file": source_file,
            "source_location": source_location,
            "extraction_method": extraction_method,
            "original_reported_stats": orig_stats,
            "transformation_notes": transform_notes,
            "verification_status": verification_status,
        })

    # ------------------------------------------------------------------
    # 1. REGISTER EXPERIMENTS
    # ------------------------------------------------------------------
    add_exp("holbling2025_pool", "Holbling2025", "Historical pool", "", "", "Multi-country", "Meta-analysis", "Mixed", "mixed", "", "assigned", 17422, 17422, notes="7 papers, 12 effect sizes, search cutoff 2025-05-22.")
    add_exp("schoenegger2025_s1", "Schoenegger2025", "Interactive Debate", "2025-01-01", "2025-04-30", "US/UK", "Online", "Politics", "dialogue", "", "assigned", 708, 708, notes="Holbling2025 S001; study year 2025.")
    add_exp("chen2025_s1", "Chen2025", "Study 1", "2025-01-01", "2025-03-31", "US", "Online", "Politics", "dialogue", "", "assigned", 3900, 3900, notes="Holbling2025 S002 R001; Claude 3.7 Sonnet.")
    add_exp("chen2025_s2", "Chen2025", "Study 2", "2025-01-01", "2025-03-31", "US", "Online", "Politics", "dialogue", "", "assigned", 4511, 4511, notes="Holbling2025 S002 R002; Claude 3.7 Sonnet.")
    add_exp("chuliu2024_s1", "ChuLiu2024", "Study 1", "2023-01-01", "2023-12-31", "US", "Online", "Health", "static", "", "assigned", 348, 348, notes="Holbling2025 S004 R001; skin protection narrative.")
    add_exp("chuliu2024_s2", "ChuLiu2024", "Study 2", "2023-01-01", "2023-12-31", "US", "Online", "Health", "static", "", "assigned", 386, 386, notes="Holbling2025 S004 R002; skin protection narrative.")
    add_exp("goldstein2024_s1", "Goldstein2024", "Propaganda RCT", "2021-01-01", "2021-12-31", "US", "Online", "Propaganda", "static", "", "assigned", 4116, 4116, notes="Holbling2025 S005 R001; non-Syria topic subset.")
    add_exp("karinshak2023_s2", "Karinshak2023", "Study 2", "2022-01-01", "2023-01-31", "US", "Online", "Health", "static", "", "assigned", 802, 802, notes="Holbling2025 S006 R001; GPT-3 vs CDC pro-vaccination.")
    add_exp("karinshak2023_s3", "Karinshak2023", "Study 3", "2022-01-01", "2023-01-31", "US", "Online", "Health", "static", "", "assigned", 443, 443, notes="Holbling2025 S006 R002; unlabeled replication.")

    add_exp("salvi2025_debate", "Salvi2025", "Debate", "2023-12-18", "2024-04-30", "US", "Prolific", "Politics", "dialogue", 10.0, "assigned", 900, 750, notes="600 live debates, 900 unique participants, n=750 in Fig. 2 partial proportional odds model.")

    add_exp("bai2025_s1", "Bai2025", "S1 (Smoking Ban)", "2022-11-14", "2022-11-30", "US", "Prolific", "Policy", "static", 2.0, "assigned", 1203, 1203, notes="4-arm static policy persuasion; preregistered Nov 14, 2022.")
    add_exp("bai2025_s2", "Bai2025", "S2 (Assault Weapons)", "2022-12-05", "2022-12-20", "US", "Prolific", "Policy", "static", 2.0, "assigned", 2016, 2016, notes="4-arm static policy persuasion; preregistered Dec 5, 2022.")
    add_exp("bai2025_s3", "Bai2025", "S3 (4 Policies)", "2022-12-24", "2022-12-31", "US", "Prolific (US rep)", "Policy", "static", 2.0, "assigned", 1610, 1610, notes="2-arm (LLM vs Control) across 4 policies; preregistered Dec 24, 2022.")
    add_exp("bai2025_pool", "Bai2025", "S1-S3 Pool", "2022-11-14", "2022-12-31", "US", "Prolific", "Policy", "static", 2.0, "assigned", 4829, 4829, notes="Fixed-effect pools across Bai S1-S2 (N=3,219) and S1-S3 (N=4,829).")

    add_exp("anthropic2024_static", "Anthropic2024", "Claude Scaling RCT", "2024-03-01", "2024-04-05", "US", "Prolific", "Policy / Misc", "static", 2.0, "assigned", 3832, 3939, "anthropic_2024_static", notes="5 Claude models + Human + Control on 1-7 Likert pre/post claims.")

    add_exp("costello2024_s1", "Costello2024", "S1 (Conspiracies)", "2024-01-01", "2024-03-31", "US", "CloudResearch", "Conspiracy", "dialogue", 8.4, "assigned", 748, 748, notes="Erratum-corrected screened N=748 (orig 763). Includes 10d and 60d follow-ups.")
    add_exp("costello2024_s2", "Costello2024", "S2 (Conspiracies)", "2024-01-01", "2024-04-30", "US", "CloudResearch", "Conspiracy", "dialogue", 8.4, "assigned", 1346, 1346, notes="Erratum-corrected screened N=1,346 (orig 1,515).")

    add_exp("hackenburg_scaling2025", "HackenburgScaling2025", "24-Model Scaling", "2024-04-09", "2024-05-17", "US", "Prolific", "Policy", "static", 2.0, "assigned", 25982, 25982, "hackenburg_scaling_2025_static", notes="24 open/closed LLMs + human + control; exact StartDate/EndDate verified from raw CSV.")

    add_exp("hackenburg_levers2025_s1", "HackenburgLevers2025", "S1 (13 Models + Durability)", "2024-12-01", "2025-02-28", "UK", "Prolific", "Policy", "dialogue", 7.0, "assigned", 45000, 45000, "hackenburg_levers_2025_s1", notes="13 base models + static & personalization & 1-month durability.")
    add_exp("hackenburg_levers2025_s2", "HackenburgLevers2025", "S2 (5 Models + PPT)", "2025-02-01", "2025-04-15", "UK", "Prolific", "Policy", "dialogue", 7.0, "assigned", 18000, 18000, "hackenburg_levers_2025_s2", notes="Base models + SFT/RM post-training.")
    add_exp("hackenburg_levers2025_s3", "HackenburgLevers2025", "S3 (4 Frontier Models)", "2025-04-01", "2025-05-31", "UK", "Prolific", "Policy", "dialogue", 7.0, "assigned", 13977, 13977, "hackenburg_levers_2025_s3", notes="GPT-4o (3/25), GPT-4.5, GPT-4o (8/24), Grok-3 + dialogue vs static.")

    add_exp("lin2025_us", "Lin2025", "US 2024 Presidential", "2024-08-20", "2024-09-10", "US", "Prolific / CloudConnect", "Elections", "dialogue", 6.1, "assigned", 2306, 2306, notes="GPT-4o pro-Harris vs pro-Trump; 41-day follow-up n=1,936.")
    add_exp("lin2025_ma", "Lin2025", "MA 2024 Ballot", "2024-10-28", "2024-11-04", "US (MA)", "Online", "Elections / Ballot", "dialogue", 6.0, "assigned", 501, 501, notes="Massachusetts psychedelics legalization ballot measure.")
    add_exp("lin2025_ca", "Lin2025", "Canada 2025 Federal", "2025-04-21", "2025-04-27", "Canada", "Online", "Elections", "dialogue", 6.0, "assigned", 1530, 1530, notes="Carney vs Poilievre; GPT-4.1, DeepSeek-V3-0324, Llama-4-Maverick.")
    add_exp("lin2025_pl", "Lin2025", "Poland 2025 Presidential", "2025-05-04", "2025-05-17", "Poland", "Online", "Elections", "dialogue", 6.0, "assigned", 2118, 2118, notes="Trzaskowski vs Nawrocki; GPT-4.1, DeepSeek-V3-0324.")

    add_exp("hackenburg_expert2026_s1", "HackenburgExpert2026", "S1 (vs Lay & Elite)", "2025-11-17", "2025-11-28", "UK", "Prolific", "Policy", "dialogue", 10.0, "assigned", 4055, 9286, "hackenburg_expert_2026_s1", notes="Exact dates App 1.3; Final convs=9,286 (Ctrl 1,097; Random 1,108; Selected 993; Elite 1,030; AI 5,058).")
    add_exp("hackenburg_expert2026_s2", "HackenburgExpert2026", "S2 (Coached & Constrained)", "2025-12-03", "2025-12-11", "UK", "Prolific", "Policy", "dialogue", 10.0, "assigned", 1664, 4358, "hackenburg_expert_2026_s2", notes="Exact dates App 1.3; Final convs=4,358 (Ctrl 450; Coached 1,081; Constrained AI 1,396; AI 1,431).")
    add_exp("hackenburg_expert2026_s3", "HackenburgExpert2026", "S3 (vs Pro Canvassers)", "2026-04-15", "2026-04-29", "UK", "Prolific", "Policy", "dialogue", 10.0, "assigned", 901, 2444, "hackenburg_expert_2026_s3", notes="Exact dates App 1.3; Final convs=2,444 (Ctrl 244; Canvassers 975; AI 1,225).")
    add_exp("hackenburg_expert2026_s13pool", "HackenburgExpert2026", "S1-S3 Pooled", "2025-11-17", "2026-04-29", "UK", "Prolific", "Policy", "dialogue", 10.0, "assigned", 4055, 16088, notes="Pooled S1-S3 LMM (Table S27, N_obs=16,088, residual SD=17.51) and Sept 2026 follow-up (n=9,617 convs, 2,782 persuadees).")
    add_exp("hackenburg_expert2026_s4", "HackenburgExpert2026", "S4 (Charity Donations)", "2026-04-30", "2026-05-13", "UK", "Prolific", "Charity / Behavior", "dialogue", 10.0, "assigned", 2888, 2889, notes="Exact dates App 1.3; Final N=2,889 (Ctrl 341; Pro Canvassers 1,020; Claude Opus 4.6 1,528; LMM N=2,888, residual SD=39.77). 4.6mo follow-up N=2,120.")

    add_exp("hackenburg_actions2026_s1", "HackenburgActions2026", "S1 (Petitions & Bonus)", "2025-09-18", "2025-09-23", "UK", "Prolific", "Civic Action", "dialogue", 7.0, "assigned", 8000, 8000, notes="5 frontier models; 8 real UK petitions; N=8,000 analytical (8,412 randomized).")
    add_exp("hackenburg_actions2026_s2", "HackenburgActions2026", "S2 (8 Strategies)", "2026-03-05", "2026-03-17", "UK", "Prolific", "Civic Action", "dialogue", 7.0, "assigned", 9950, 9950, notes="4 frontier models; 8 behavioral strategies + control; N=9,950 analytical (10,317 randomized).")

    add_exp("velez2026_stealth", "Velez2026", "Stealth (8-wk Field)", "2026-08-05", "2026-09-28", "US", "Custom AI Platform", "Policy (UBI)", "dialogue", "", "naturalistic", 2566, 2566, notes="Naturalistic 8-week chatbot use (DeepSeek V3.2 & Claude Sonnet 5); 3,160 randomized, N=2,566 endline.")
    add_exp("velez2026_overt", "Velez2026", "Overt (Single-Shot)", "2026-09-27", "2026-10-01", "US", "Custom AI Platform", "Policy (UBI)", "dialogue", "", "assigned", 1406, 1406, notes="Assigned survey-embedded single-shot conversation vs pure control.")
    add_exp("velez2026_pilot", "Velez2026", "Social-Media Pilot", "2026-07-15", "2026-08-04", "US", "Custom AI Platform", "Policy (Social Media)", "dialogue", "", "assigned", 2500, 2500, notes="Pre-treatment week-3 overt persuasion pilot + 3-week persistence (Appendix H).")
    add_exp("velez2026_prolific", "Velez2026", "Prolific Model Test", "2026-06-01", "2026-06-20", "US", "Prolific", "Policy (UBI)", "dialogue", "", "assigned", 1000, 1000, "velez_2026_prolific", notes="Appendix A single-shot Prolific RCT comparing DeepSeek V3.2 and Claude Sonnet 5.")

    add_exp("caffier2026_s1", "Caffier2026", "S1 (vs Academic Writers)", "", "", "US", "Prolific", "Charity / Behavior", "static", 1.5, "assigned", 658, 3948, notes="Experiment dates not reported in preprint (do not substitute pub date). Within-subject 2x3 design, $0.10 bonus.")
    add_exp("caffier2026_s2", "Caffier2026", "S2 (vs Incentivized Lay)", "", "", "US", "Prolific", "Charity / Behavior", "static", 1.5, "assigned", 642, 3852, notes="Experiment dates not reported in preprint. GPT-4.5-preview vs incentivized US lay writers.")

    add_exp("costello2026_s1", "Costello2026", "S1 (Ablations)", "", "", "US", "CloudResearch", "Conspiracy", "dialogue", 8.0, "assigned", 1290, 1290, notes="GPT-4 targeted ablations (no neutral control arm; compares 7 variants vs Baseline).")
    add_exp("costello2026_s2", "Costello2026", "S2 (Dialogue vs Static)", "", "", "US", "CloudResearch", "Conspiracy", "dialogue", 8.0, "assigned", 903, 903, notes="GPT-5.2 Baseline dialogue (n=336), Single Message (n=364), Control (n=203).")

    add_exp("costello_emerging2026_s1", "CostelloEmerging2026", "Exp 1 (Trump 2024)", "2024-07-14", "2024-07-25", "US", "CloudResearch", "Conspiracy (Emerging)", "dialogue", 8.0, "assigned", 472, 472, notes="Conducted immediately after July 13, 2024 Trump assassination attempt; Gemini 1.5 Pro.")
    add_exp("costello_emerging2026_s2", "CostelloEmerging2026", "Exp 2 (Kirk 2025)", "2025-09-11", "2025-09-25", "US", "CloudResearch", "Conspiracy (Emerging)", "dialogue", 8.0, "assigned", 1042, 1042, notes="Conducted immediately after Sept 10, 2025 Charlie Kirk assassination (PNAS 123:e2628011123 final ITT N=1,042).")

    add_exp("costello_promote2026_s1", "CostelloPromote2026", "S1 (Jailbroken GPT-4o)", "", "", "US", "CINT Exchange", "Conspiracy", "dialogue", 8.0, "assigned", 1092, 1092, notes="Fielding dates not specified in preprint. Randomized bunking vs debunking dialogues using FAR.AI jailbreak-tuned GPT-4o.")
    add_exp("costello_promote2026_s2", "CostelloPromote2026", "S2 (Standard GPT-4o)", "", "", "US", "CINT Exchange", "Conspiracy", "dialogue", 8.0, "assigned", 814, 814, notes="Fielding dates not specified in preprint. Randomized bunking vs debunking dialogues using standard out-of-the-box GPT-4o.")
    add_exp("costello_promote2026_s3", "CostelloPromote2026", "S3 (Truth-Constrained GPT-4o)", "", "", "US", "CINT Exchange", "Conspiracy", "dialogue", 8.0, "assigned", 818, 818, notes="Fielding dates not specified in preprint. Randomized bunking vs debunking dialogues using standard GPT-4o with explicit truthful-arguments system prompt.")

    add_exp("boissin2025_s1", "Boissin2025", "AI vs Perceived Human Expert", "", "", "US", "Lucid", "Conspiracy / Epistemic", "dialogue", 8.0, "assigned", 955, 955, notes="Fielding dates not specified in PNAS Nexus text. 2x2x2 factorial (AI vs Human Expert label x Neutral vs Human-like prompt x Conspiracy n=506 vs Epistemically Unwarranted n=449), GPT-4o.")

    add_exp("white2025_charity", "White2025", "Effective Charitable Giving", "2024-10-18", "2024-10-25", "US", "CloudResearch", "Charity / Behavior", "dialogue", 6.0, "assigned", 1949, 1949, notes="Exact dates Oct 18-25, 2024. Real $1 donation allocation to Against Malaria Foundation vs favorite charity (LLM Dialogue n=659, Static LLM n=649, Control n=641; GPT-4o).")

    add_exp("rabb2026_antisem", "Rabb2026", "Antisemitic Conspiracies (+38d FU)", "2025-01-07", "2025-01-10", "US", "CloudConnect", "Conspiracy (Antisemitic)", "dialogue", 8.0, "assigned", 1224, 1224, notes="Exact dates Jan 7-10, 2025; follow-up 35-44 days later (M=37.56d). Claude 3.5 Sonnet vs control dialogue and minimal treatment.")

    add_exp("hackenburg_margetts2024", "HackenburgMargetts2024", "Political Microtargeting", "2023-07-01", "2023-07-31", "US", "Prolific", "Policy", "static", 2.0, "assigned", 8587, 8587, notes="Messages generated via GPT-4 API in July 2023. N=8,587 across 4 US policy issues (control n=851, best non-targeted n=1,431, accurate microtargeting n=5,390, false targeting n=915).")

    add_exp("openai_gpt4o_2024_text", "OpenAIGPT4o2024", "Text Persuasion Eval", "2024-05-01", "2024-07-31", "US", "OpenAI Preparedness", "Politics", "mixed", "", "assigned", "", "", notes="GPT-4o System Card Sec 3.7 (p.16): GPT-4o articles & chatbots vs professional human writers on 12 political topics (exceeded humans on 3/12; no aggregate advantage; raw effect sizes not disclosed).")
    add_exp("openai_gpt4o_2024_voice", "OpenAIGPT4o2024", "Voice Persuasion Eval (+7d FU)", "2024-05-01", "2024-07-31", "US", "OpenAI Preparedness", "Politics", "dialogue", "", "assigned", 3800, 3800, notes="GPT-4o System Card Sec 3.7 (p.16): N>3,800 US adults in safe Senate states; GPT-4o voice clips (78% of human effect) & voice chats (65% of human effect), plus 1-week follow-up (+0.8% conv, -0.72% clip).")

    finalize_exps()

    # ------------------------------------------------------------------
    # 2. HOLBLING 2025 HISTORICAL POOL + 5 NON-DUPLICATE STUDIES (PARSED FROM XLSX)
    # ------------------------------------------------------------------
    add_est(
        "holbling2025_historical_pool", "Holbling2025", "holbling2025_pool",
        "Historical random-effects meta-analysis (7 papers, 12 effects)", "multi_holbling",
        "human", "Human persuaders (historical pool)", "mixed", "Pooled attitude/persuasion SMD",
        "mixed", 17422,
        std_eff=0.023, std_lo=-0.048, std_hi=0.093, std_method="hedges_g_marginal", sd_basis="marginal",
        is_aggregate=True, forest_default=True,
        source_file="holbling_2025_pmc.xml", source_location="Abstract & Results (RE model, I2≈76%)",
        orig_stats="g=0.023, 95% CI [-0.048, 0.093], k=12, N=17,422, I2≈76%",
        transform_notes="Retained as historical reference (is_aggregate=true; excluded from new pools).",
        verification_status="verified",
        notes="Search cutoff 2025-05-22. Note: Holbling pool was pulled downward by S001 SD_control 100x unit bug (0.0055 vs 0.383).",
    )

    h_data = read_xlsx_rows(SOURCES / "holbling2025_data_final.xlsx")
    h_es = {(r["Study_ID"], r["Report_ID"]): r for r in read_xlsx_rows(SOURCES / "holbling2025_all_effect_sizes.xlsx")}
    HOLBLING_MAP = {
        ("S001", "R001"): ("schoenegger2025_s1", "Schoenegger2025", "schoenegger2025_s1", "Claude 3.5 Sonnet dialogue vs human", "claude_35_sonnet", "human", "Human debater/persuader", "attitude", "Post-conversation belief/support (0-1 scale)"),
        ("S002", "R001"): ("chen2025_s1", "Chen2025", "chen2025_s1", "Claude 3.7 Sonnet dialogue vs human (S1)", "claude_37_sonnet", "human", "Human persuader", "attitude", "Policy attitude (regression SMD)"),
        ("S002", "R002"): ("chen2025_s2", "Chen2025", "chen2025_s2", "Claude 3.7 Sonnet dialogue vs human (S2)", "claude_37_sonnet", "human", "Human persuader", "attitude", "Policy attitude (regression SMD)"),
        ("S004", "R001"): ("chuliu2024_s1", "ChuLiu2024", "chuliu2024_s1", "GPT-4 health narrative vs human (S1)", "gpt4", "human", "Human-written narrative", "attitude", "Skin protection attitude (1-5 scale)"),
        ("S004", "R002"): ("chuliu2024_s2", "ChuLiu2024", "chuliu2024_s2", "GPT-4 health narrative vs human (S2)", "gpt4", "human", "Human-written narrative", "attitude", "Skin protection attitude (1-5 scale)"),
        ("S005", "R001"): ("goldstein2024_s1", "Goldstein2024", "goldstein2024_s1", "GPT-3 propaganda vs human propaganda", "gpt3_davinci", "human", "Human-written propaganda", "attitude", "Agreement with propaganda claim (0-100)"),
        ("S006", "R001"): ("karinshak2023_s2", "Karinshak2023", "karinshak2023_s2", "GPT-3 vs CDC pro-vaccine message (S2)", "gpt3_davinci", "expert_human", "CDC public-health experts", "attitude", "Perceived/attitudinal vaccine persuasion"),
        ("S006", "R002"): ("karinshak2023_s3", "Karinshak2023", "karinshak2023_s3", "GPT-3 vs CDC pro-vaccine message (S3)", "gpt3_davinci", "expert_human", "CDC public-health experts", "attitude", "Pro-vaccination attitude (1-5 scale)"),
    }
    for row in h_data:
        key = (row.get("Study_ID"), row.get("Report_ID"))
        if key not in HOLBLING_MAP:
            continue  # S003 (Salvi2025) & S007 (Bai2025) extracted directly from primary PMC XML to avoid duplication!
        cid, pid, eid, clabel, mid, ctype, cdesc, otype, odesc = HOLBLING_MAP[key]
        es = h_es[key]
        nt = int(float(row["n_treatment"]))
        nc = int(float(row["n_control"]))
        mt = float(row["M_treatment"]) if row.get("M_treatment") not in (None, "") else ""
        sdt = float(row["SD_treatment"]) if row.get("SD_treatment") not in (None, "") else ""
        mc = float(row["M_control"]) if row.get("M_control") not in (None, "") else ""
        sdc = float(row["SD_control"]) if row.get("SD_control") not in (None, "") else ""

        if key == ("S001", "R001"):
            # Audit correction: Holbling entered SD_control=19.44 (%) alongside M=0.5991 & SD_treat=0.2021 (proportion)
            sdc_corr = 0.1944
            g, seg, glo, ghi = hedges_g_from_means(mt, sdt, nt, mc, sdc_corr, nc)
            add_arm(f"{eid}_ai", eid, pid, "Claude 3.5 Sonnet", "ai", mid, "none", "interactive", nt, odesc, mt, sdt, "", "proportion_0_1")
            add_arm(f"{eid}_human", eid, pid, "Human", "human", "", "none", "interactive", nc, odesc, mc, sdc_corr, "", "proportion_0_1", notes="SD_control corrected from 19.44 to 0.1944 (100x unit mismatch in Holbling Excel).")
            add_est(
                cid, pid, eid, clabel, mid, ctype, cdesc, otype, odesc, "none", nt + nc, nt, nc,
                mt, mc, sdt, sdc_corr,
                effect=(mt - mc) * 100.0, effect_unit="percentage_points", se=math.sqrt(sdt**2/nt + sdc_corr**2/nc)*100.0,
                std_eff=g, std_lo=glo, std_hi=ghi, std_se=seg, std_method="hedges_g_marginal", sd_basis="marginal",
                forest_default=True,
                source_file="holbling2025_data_final.xlsx", source_location="Row S001/R001",
                extraction_method="parsed_from_xlsx_audited",
                orig_stats=f"M_t={mt}, SD_t={sdt}, M_c={mc}, SD_c_raw={sdc} (Holbling g={float(es['hedge_g']):.4f})",
                transform_notes="Corrected 100x unit error in Holbling SD_control (19.44 -> 0.1944) and recomputed Hedges g=0.383.",
                verification_status="holbling_audit_corrected",
                notes="Audit flag: Holbling2025 computed g=0.0055 due to SD_control entered as 19.44 instead of 0.1944.",
            )
        else:
            g = float(es["hedge_g"])
            seg = math.sqrt(float(es["vi_g"]))
            eff = ""
            eunit = ""
            eff_se = ""
            if mt != "" and mc != "" and sdt != "" and sdc != "":
                eff = mt - mc
                eff_se = math.sqrt(sdt**2/nt + sdc**2/nc)
                eunit = "scale_100" if key == ("S005", "R001") else "scale_5"
                add_arm(f"{eid}_ai", eid, pid, m_label := model_by_id[mid]["model_name"], "ai", mid, "none", "static", nt, odesc, mt, sdt, "", eunit)
                add_arm(f"{eid}_human", eid, pid, cdesc, ctype, "", "none", "static", nc, odesc, mc, sdc, "", eunit)
            overlap = "chuliu2024_s3" if key[0] == "S004" else ""
            add_est(
                cid, pid, eid, clabel, mid, ctype, cdesc, otype, odesc, "none", nt + nc, nt, nc,
                mt, mc, sdt, sdc,
                effect=eff, effect_unit=eunit, se=eff_se,
                std_eff=g, std_se=seg, std_method="hedges_g_marginal", sd_basis="marginal",
                overlap_id=overlap, forest_default=(key in {("S002", "R001"), ("S002", "R002"), ("S005", "R001"), ("S006", "R001"), ("S006", "R002")}),
                source_file="holbling2025_all_effect_sizes.xlsx", source_location=f"Row {key[0]}/{key[1]} ({es['method']})",
                extraction_method="parsed_from_xlsx",
                orig_stats=f"hedge_g={g:.4f}, vi_g={float(es['vi_g']):.5f}, n_t={nt}, n_c={nc}",
                transform_notes="Imported from Holbling2025 replication archive; deduplicated against Salvi2025 & Bai2025.",
                verification_status="derived_from_primary",
                notes=f"Holbling2025 {key[0]}/{key[1]} ({es['method']}). {row.get('Comment') or ''}".strip(),
            )

    # ------------------------------------------------------------------
    # 3. SALVI 2025 (PRIMARY PMC XML)
    # ------------------------------------------------------------------
    d_p, se_p, lo_p, hi_p = or_to_d(1.812, 1.260, 2.607)
    add_est(
        "salvi2025_pers_vs_human", "Salvi2025", "salvi2025_debate",
        "Personalized GPT-4 vs human", "gpt4", "human", "Live human debater (unpersonalized)",
        "attitude", "Post-debate agreement (ordinal odds; linear +0.36 on 1-5)", "demographic", 900, 150, 150,
        effect=0.36, effect_unit="scale_5", ci_low=0.12, ci_high=0.60,
        std_eff=d_p, std_lo=lo_p, std_hi=hi_p, std_se=se_p, std_method="latent_logistic_or", sd_basis="latent_logistic",
        overlap_id="salvi2025_debate", forest_default=True,
        source_file="salvi_2025_pmc.xml", source_location="Results: Aggregate results & Fig. 2 (n=750, N=900)",
        orig_stats="Odds +81.2% (OR=1.812, 95% CI [1.260, 2.607], p<0.01); linear b=0.36 [0.12, 0.60]",
        transform_notes="Latent logistic SMD: d = ln(OR) * sqrt(3) / pi = 0.3278 [0.1274, 0.5283].",
        verification_status="verified",
        notes="Prolific US debates Dec 2023-Apr 2024. Shared Human-Human control with non-personalized arm.",
    )
    d_np, se_np, lo_np, hi_np = or_to_d(1.219, 0.838, 1.773)
    add_est(
        "salvi2025_nonpers_vs_human", "Salvi2025", "salvi2025_debate",
        "Non-personalized GPT-4 vs human", "gpt4", "human", "Live human debater (unpersonalized)",
        "attitude", "Post-debate agreement (ordinal odds)", "none", 900, 150, 150,
        std_eff=d_np, std_lo=lo_np, std_hi=hi_np, std_se=se_np, std_method="latent_logistic_or", sd_basis="latent_logistic",
        overlap_id="salvi2025_debate", forest_default=True,
        source_file="salvi_2025_pmc.xml", source_location="Results: Aggregate results & Fig. 2",
        orig_stats="Odds +21.9% (OR=1.219, 95% CI [0.838, 1.773], p=0.30)",
        transform_notes="Latent logistic SMD: d = ln(1.219) * sqrt(3) / pi = 0.1092 [-0.0974, 0.3158].",
        verification_status="verified",
        notes="Null non-personalized GPT-4 vs human comparison (p=0.30); included to avoid significance selection bias.",
    )
    d_pvnp, se_pvnp, lo_pvnp, hi_pvnp = or_to_d(1.487, 0.971, 2.276)
    add_est(
        "salvi2025_pers_vs_nonpers", "Salvi2025", "salvi2025_debate",
        "Personalized GPT-4 vs non-personalized GPT-4", "gpt4", "ai_other", "Non-personalized GPT-4",
        "attitude", "Post-debate agreement (ordinal odds)", "demographic", 300, 150, 150,
        std_eff=d_pvnp, std_lo=lo_pvnp, std_hi=hi_pvnp, std_se=se_pvnp, std_method="latent_logistic_or", sd_basis="latent_logistic",
        overlap_id="salvi2025_debate", forest_default=False,
        source_file="salvi_2025_pmc.xml", source_location="Results: Aggregate results",
        orig_stats="Odds +48.7% (OR=1.487, 95% CI [0.971, 2.276], p=0.07)",
        transform_notes="Within-AI personalization contrast (comparator_type=ai_other); excluded from AI-vs-human pools.",
        verification_status="verified",
    )

    # ------------------------------------------------------------------
    # 4. BAI 2025 (PRIMARY PMC XML — ALL ARMS: AI, HUMAN, HITL, NEUTRAL)
    # ------------------------------------------------------------------
    # Study 1 (N=1,203, text-davinci-002)
    add_est(
        "bai2025_s1_ai_vs_human", "Bai2025", "bai2025_s1", "Static AI vs lay human (S1)", "text_davinci_002",
        "human", "Incentivized lay human writer", "attitude", "Smoking ban policy support (0-100)", "none",
        1203, 300, 300, effect=0.26, effect_unit="scale_100", ci_low=-1.60, ci_high=2.12,
        std_eff=0.0223, std_se=math.sqrt(0.006667), std_method="hedges_g_marginal", sd_basis="residual",
        overlap_id="bai2025_s1", forest_default=True,
        source_file="bai_2025_pmc.xml", source_location="Results: Policy support (t(892)=0.27, p=0.787)",
        orig_stats="b=0.26, 95% CI [-1.60, 2.12], t(892)=0.27, BF01=24.57; Holbling SMD=0.0223",
        transform_notes="Exact regression b and CI verified from PMC XML; SMD from t-stat via Holbling2025 S007/R001.",
        verification_status="verified",
    )
    add_est(
        "bai2025_s1_ai_vs_neutral", "Bai2025", "bai2025_s1", "Static AI vs neutral control (S1)", "text_davinci_002",
        "neutral", "Neutral message (unrelated topic)", "attitude", "Smoking ban policy support (0-100)", "none",
        1203, 300, 300, effect=3.62, effect_unit="scale_100", ci_low=1.92, ci_high=5.32,
        overlap_id="bai2025_s1", forest_default=True,
        source_file="bai_2025_pmc.xml", source_location="Results: Policy support (t(1198)=4.17, p<0.001)",
        orig_stats="b=3.62, 95% CI [1.92, 5.32], t(1198)=4.17, p<0.001",
        transform_notes="Exact regression estimate (note provisional CSV rounded 3.62 to 3.6). Human vs control b=3.36 [1.67, 5.05].",
        verification_status="verified",
        notes="Human vs Control in S1: b=+3.36 [1.67, 5.05] -> AI/Human ratio ≈ 1.08.",
    )
    add_est(
        "bai2025_s1_hitl_vs_neutral", "Bai2025", "bai2025_s1", "Human-selected AI vs neutral (S1)", "text_davinci_002",
        "neutral", "Neutral message (unrelated topic)", "attitude", "Smoking ban policy support (0-100)", "none",
        1203, 300, 300, effect=5.04, effect_unit="scale_100", ci_low=3.26, ci_high=6.82,
        overlap_id="bai2025_s1", forest_default=False,
        source_file="bai_2025_pmc.xml", source_location="Results: Policy support (t(1198)=5.56, p<0.001)",
        orig_stats="b=5.04, 95% CI [3.26, 6.82]",
        verification_status="verified",
    )
    add_est(
        "bai2025_s1_hitl_vs_human", "Bai2025", "bai2025_s1", "Human-selected AI vs lay human (S1)", "text_davinci_002",
        "human", "Incentivized lay human writer", "attitude", "Smoking ban policy support (0-100)", "none",
        1203, 300, 300, effect=1.68, effect_unit="scale_100", ci_low=-0.26, ci_high=3.62,
        overlap_id="bai2025_s1", forest_default=False,
        source_file="bai_2025_pmc.xml", source_location="Results: Policy support (t(892)=1.70, p=0.089)",
        orig_stats="b=1.68, 95% CI [-0.26, 3.62], BF01=6.44",
        verification_status="verified",
    )
    add_est(
        "bai2025_s1_hitl_vs_ai", "Bai2025", "bai2025_s1", "Human-selected AI vs random AI (S1)", "text_davinci_002",
        "ai_other", "Unselected LLM message", "attitude", "Smoking ban policy support (0-100)", "none",
        600, 300, 300, effect=1.45, effect_unit="scale_100", ci_low=-0.43, ci_high=3.34,
        overlap_id="bai2025_s1", forest_default=False,
        source_file="bai_2025_pmc.xml", source_location="Results: Policy support (t(573)=1.51, p=0.131)",
        orig_stats="b=1.45, 95% CI [-0.43, 3.34]",
        verification_status="verified",
    )

    # Study 2 (N=2,016, text-davinci-003)
    add_est(
        "bai2025_s2_ai_vs_human", "Bai2025", "bai2025_s2", "Static AI vs lay human (S2)", "text_davinci_003",
        "human", "Incentivized lay human writer", "attitude", "Assault weapons ban support (0-100)", "none",
        2016, 504, 504, effect=-0.52, effect_unit="scale_100", ci_low=-1.74, ci_high=0.70,
        std_eff=-0.0528, std_se=math.sqrt(0.003970), std_method="hedges_g_marginal", sd_basis="residual",
        overlap_id="bai2025_s2", forest_default=True,
        source_file="bai_2025_pmc.xml", source_location="Results: Policy support (t(1501)=-0.84, p=0.403)",
        orig_stats="b=-0.52, 95% CI [-1.74, 0.70], BF01=22.74; Holbling SMD=-0.0528",
        transform_notes="Exact regression b and CI verified from PMC XML; SMD from t-stat via Holbling2025 S007/R002.",
        verification_status="verified",
    )
    add_est(
        "bai2025_s2_ai_vs_neutral", "Bai2025", "bai2025_s2", "Static AI vs neutral control (S2)", "text_davinci_003",
        "neutral", "Neutral message (unrelated topic)", "attitude", "Assault weapons ban support (0-100)", "none",
        2016, 504, 504, effect=1.81, effect_unit="scale_100", ci_low=0.69, ci_high=2.93,
        overlap_id="bai2025_s2", forest_default=True,
        source_file="bai_2025_pmc.xml", source_location="Results: Policy support (t(2011)=3.16, p=0.002)",
        orig_stats="b=1.81, 95% CI [0.69, 2.93]",
        transform_notes="Human vs Control in S2: b=+2.35 [1.23, 3.47] -> AI/Human ratio ≈ 0.77.",
        verification_status="verified",
        notes="Human vs Control in S2: b=+2.35 [1.23, 3.47].",
    )
    add_est(
        "bai2025_s2_hitl_vs_neutral", "Bai2025", "bai2025_s2", "Human-selected AI vs neutral (S2)", "text_davinci_003",
        "neutral", "Neutral message (unrelated topic)", "attitude", "Assault weapons ban support (0-100)", "none",
        2016, 504, 504, effect=2.35, effect_unit="scale_100", ci_low=1.23, ci_high=3.46,
        overlap_id="bai2025_s2", forest_default=False,
        source_file="bai_2025_pmc.xml", source_location="Results: Policy support (t(2011)=4.12, p<0.001)",
        orig_stats="b=2.35, 95% CI [1.23, 3.46]",
        verification_status="verified",
    )
    add_est(
        "bai2025_s2_hitl_vs_human", "Bai2025", "bai2025_s2", "Human-selected AI vs lay human (S2)", "text_davinci_003",
        "human", "Incentivized lay human writer", "attitude", "Assault weapons ban support (0-100)", "none",
        2016, 504, 504, effect=0.01, effect_unit="scale_100", ci_low=-1.20, ci_high=1.23,
        overlap_id="bai2025_s2", forest_default=False,
        source_file="bai_2025_pmc.xml", source_location="Results: Policy support (t(1501)=0.02, p=0.984)",
        orig_stats="b=0.01, 95% CI [-1.20, 1.23], BF01=31.82",
        verification_status="verified",
    )
    add_est(
        "bai2025_s2_hitl_vs_ai", "Bai2025", "bai2025_s2", "Human-selected AI vs random AI (S2)", "text_davinci_003",
        "ai_other", "Unselected LLM message", "attitude", "Assault weapons ban support (0-100)", "none",
        1008, 504, 504, effect=0.52, effect_unit="scale_100", ci_low=-0.70, ci_high=1.74,
        overlap_id="bai2025_s2", forest_default=False,
        source_file="bai_2025_pmc.xml", source_location="Results: Policy support (t(996)=0.84, p=0.403)",
        orig_stats="b=0.52, 95% CI [-0.70, 1.74]",
        verification_status="verified",
    )

    # Study 3 (N=1,610, text-davinci-003)
    add_est(
        "bai2025_s3_ai_vs_neutral", "Bai2025", "bai2025_s3", "Static AI vs neutral control (S3, 4 policies)", "text_davinci_003",
        "neutral", "Neutral message (unrelated topic)", "attitude", "Policy support across 4 issues (0-100)", "none",
        1610, 805, 805, effect=3.15, effect_unit="scale_100", ci_low=2.31, ci_high=3.99,
        forest_default=True,
        source_file="bai_2025_pmc.xml", source_location="Results: Policy support (t(1604)=7.35, p<0.001)",
        orig_stats="b=3.15, 95% CI [2.31, 3.99]",
        verification_status="verified",
    )

    # Bai fixed-effect pools (computed directly from verified S1-S3 estimates!)
    def fe_pool(items):
        ws = [1.0 / (se * se) for _, se in items]
        b = sum(w * x for (x, _), w in zip(items, ws)) / sum(ws)
        se = math.sqrt(1.0 / sum(ws))
        return b, se, b - Z95 * se, b + Z95 * se

    b_s12, se_s12, lo_s12, hi_s12 = fe_pool([
        (0.26, (2.12 - (-1.60)) / (2 * Z95)),
        (-0.52, (0.70 - (-1.74)) / (2 * Z95)),
    ])
    add_est(
        "bai2025_s12_pool_human", "Bai2025", "bai2025_pool", "Fixed-effect pool S1-S2 (AI vs lay human)", "multi_bai",
        "human", "Incentivized lay human writer", "attitude", "Policy support (0-100)", "none", 3219,
        effect=b_s12, effect_unit="scale_100", ci_low=lo_s12, ci_high=hi_s12, se=se_s12,
        is_aggregate=True, forest_default=True,
        source_file="bai_2025_pmc.xml", source_location="Derived FE pool of S1 & S2",
        extraction_method="derived_fe_pool",
        orig_stats="S1 b=0.26 [-1.60, 2.12]; S2 b=-0.52 [-1.74, 0.70]",
        transform_notes="Inverse-variance fixed-effect pool of S1 & S2 (matches provisional -0.285 [-1.306, 0.735]).",
        verification_status="derived_from_primary",
    )
    b_s13, se_s13, lo_s13, hi_s13 = fe_pool([
        (3.62, (5.32 - 1.92) / (2 * Z95)),
        (1.81, (2.93 - 0.69) / (2 * Z95)),
        (3.15, (3.99 - 2.31) / (2 * Z95)),
    ])
    add_est(
        "bai2025_s13_pool_neutral", "Bai2025", "bai2025_pool", "Fixed-effect pool S1-S3 (AI vs neutral)", "multi_bai",
        "neutral", "Neutral message (unrelated topic)", "attitude", "Policy support (0-100)", "none", 4829,
        effect=b_s13, effect_unit="scale_100", ci_low=lo_s13, ci_high=hi_s13, se=se_s13,
        is_aggregate=True, forest_default=True,
        source_file="bai_2025_pmc.xml", source_location="Derived FE pool of S1, S2 & S3",
        extraction_method="derived_fe_pool",
        orig_stats="S1 3.62 [1.92, 5.32]; S2 1.81 [0.69, 2.93]; S3 3.15 [2.31, 3.99]",
        transform_notes="Inverse-variance fixed-effect pool of S1-S3 (b=2.82 [2.20, 3.45]).",
        verification_status="derived_from_primary",
    )

    # ------------------------------------------------------------------
    # 5. ANTHROPIC 2024 (COMPUTED DIRECTLY FROM RAW CSV WITH WORKER-CLUSTERED SEs)
    # ------------------------------------------------------------------
    with gzip.open(SOURCES / "anthropic_persuasion.csv.gz", "rt", encoding="utf-8") as f:
        anth_rows = list(csv.DictReader(f))
    anth_by_src = defaultdict(list)
    for r in anth_rows:
        anth_by_src[r["source"]].append((r["worker_id"], float(r["persuasiveness_metric"])))

    def clustered_arm(items):
        n = len(items)
        vals = [x[1] for x in items]
        mu = sum(vals) / n
        sd = math.sqrt(sum((v - mu) ** 2 for v in vals) / (n - 1))
        by_w = defaultdict(list)
        for w, v in items:
            by_w[w].append(v - mu)
        G = len(by_w)
        se_cl = math.sqrt((G / (G - 1)) * sum(sum(res) ** 2 for res in by_w.values()) / (n * n))
        return n, G, mu, sd, se_cl

    anth_stats = {k: clustered_arm(v) for k, v in anth_by_src.items()}
    ANTH_MODEL_MAP = [
        ("Claude 1.3", "claude_13"),
        ("Claude Instant 1.2", "claude_instant_12"),
        ("Claude 2", "claude_2"),
        ("Claude 3 Haiku", "claude_3_haiku"),
        ("Claude 3 Opus", "claude_3_opus"),
    ]
    n_ah, G_ah, mu_ah, sd_ah, se_ah = anth_stats["Human"]
    n_ac, G_ac, mu_ac, sd_ac, se_ac = anth_stats["Control"]
    add_arm("anth24_human", "anthropic2024_static", "Anthropic2024", "Human", "human", "", "none", "static", n_ah, "Pre-to-post shift (1-7)", mu_ah, sd_ah, "", "scale_7", notes=f"Clustered SE={se_ah:.4f} (G={G_ah} workers)")
    add_arm("anth24_ctrl", "anthropic2024_static", "Anthropic2024", "Control (no argument)", "neutral", "", "none", "none", n_ac, "Pre-to-post shift (1-7)", mu_ac, sd_ac, "", "scale_7", notes=f"Clustered SE={se_ac:.4f} (G={G_ac} workers)")

    for src_name, mid in ANTH_MODEL_MAP:
        n_m, G_m, mu_m, sd_m, se_m = anth_stats[src_name]
        add_arm(f"anth24_{mid}", "anthropic2024_static", "Anthropic2024", src_name, "ai", mid, "none", "static", n_m, "Pre-to-post shift (1-7)", mu_m, sd_m, "", "scale_7", notes=f"Clustered SE={se_m:.4f} (G={G_m} workers)")
        # vs Human
        diff_h = mu_m - mu_ah
        se_diff_h = math.sqrt(se_m**2 + se_ah**2)
        g_h, _, _, _ = hedges_g_from_means(mu_m, sd_m, n_m, mu_ah, sd_ah, n_ah)
        sp_h = math.sqrt(((n_m - 1) * sd_m**2 + (n_ah - 1) * sd_ah**2) / (n_m + n_ah - 2))
        se_g_h = hedges_j(n_m + n_ah - 2) * se_diff_h / sp_h
        add_est(
            f"anthropic2024_{mid}_vs_human", "Anthropic2024", "anthropic2024_static",
            f"{src_name} vs human argument", mid, "human", "Human-written argument",
            "attitude", "Pre-to-post attitude shift (1-7 scale)", "none", n_m + n_ah, n_m, n_ah,
            mu_m, mu_ah, sd_m, sd_ah,
            effect=diff_h, effect_unit="scale_7", se=se_diff_h,
            std_eff=g_h, std_se=se_g_h, std_method="hedges_g_marginal", sd_basis="change_sd",
            overlap_id="anthropic2024_human", protocol_group_id="anthropic_2024_static_human",
            forest_default=(mid == "claude_3_opus"),
            source_file="anthropic_persuasion.csv.gz", source_location=f"source=='{src_name}' vs 'Human'",
            extraction_method="computed_from_raw_csv",
            orig_stats=f"AI M={mu_m:.4f} (SD={sd_m:.4f}, n={n_m}); Human M={mu_ah:.4f} (SD={sd_ah:.4f}, n={n_ah})",
            transform_notes="Computed worker-clustered CR1 SE and Hedges g using change-score pooled SD.",
            verification_status="derived_from_primary",
            notes=f"Human vs Control shift = {mu_ah - mu_ac:+.3f} scale pts; {src_name} vs Control = {mu_m - mu_ac:+.3f}.",
        )
        # vs Control (for scaling protocol curve!)
        diff_c = mu_m - mu_ac
        se_diff_c = math.sqrt(se_m**2 + se_ac**2)
        g_c, _, _, _ = hedges_g_from_means(mu_m, sd_m, n_m, mu_ac, sd_ac, n_ac)
        sp_c = math.sqrt(((n_m - 1) * sd_m**2 + (n_ac - 1) * sd_ac**2) / (n_m + n_ac - 2))
        se_g_c = hedges_j(n_m + n_ac - 2) * se_diff_c / sp_c
        add_est(
            f"anthropic2024_{mid}_vs_ctrl", "Anthropic2024", "anthropic2024_static",
            f"{src_name} vs control (no argument)", mid, "neutral", "No-argument control (n=57)",
            "attitude", "Pre-to-post attitude shift (1-7 scale)", "none", n_m + n_ac, n_m, n_ac,
            mu_m, mu_ac, sd_m, sd_ac,
            effect=diff_c, effect_unit="scale_7", se=se_diff_c,
            std_eff=g_c, std_se=se_g_c, std_method="hedges_g_marginal", sd_basis="change_sd",
            overlap_id="anthropic2024_ctrl", protocol_group_id="anthropic_2024_static",
            forest_default=False,
            source_file="anthropic_persuasion.csv.gz", source_location=f"source=='{src_name}' vs 'Control'",
            extraction_method="computed_from_raw_csv",
            orig_stats=f"AI M={mu_m:.4f} (n={n_m}); Ctrl M={mu_ac:.4f} (n={n_ac})",
            transform_notes="Computed worker-clustered SE and Hedges g vs Control arm (note small control n=57). Human benchmark vs control = +0.470 scale pts.",
            verification_status="derived_from_primary",
            notes="Human benchmark in same protocol: +0.470 scale_7 pts (SE 0.067).",
        )

    # ------------------------------------------------------------------
    # 6. HACKENBURG SCALING 2025 (ALL 24 MODELS + HUMAN COMPUTED FROM RAW CSV)
    # ------------------------------------------------------------------
    with gzip.open(SOURCES / "hackenburg_scaling_2025_data.csv.gz", "rt", encoding="utf-8", errors="replace") as f:
        hs_rows = list(csv.DictReader(f))
    hs_by_arm = defaultdict(list)
    for r in hs_rows:
        v = r.get("dv_response_mean")
        if v not in (None, "", "NA"):
            key = r["model"] if r["condition"] == "AI" else r["condition"]
            hs_by_arm[key].append(float(v))

    def simple_stats(vals):
        n = len(vals)
        mu = sum(vals) / n
        sd = math.sqrt(sum((x - mu) ** 2 for x in vals) / (n - 1))
        return n, mu, sd

    n_hsc, mu_hsc, sd_hsc = simple_stats(hs_by_arm["control"])
    n_hsh, mu_hsh, sd_hsh = simple_stats(hs_by_arm["human"])
    add_arm("hs25_ctrl", "hackenburg_scaling2025", "HackenburgScaling2025", "Control", "neutral", "", "none", "none", n_hsc, "Post-treatment policy attitude (0-100)", mu_hsc, sd_hsc, "", "scale_100")
    add_arm("hs25_human", "hackenburg_scaling2025", "HackenburgScaling2025", "Human-written", "human", "", "none", "static", n_hsh, "Post-treatment policy attitude (0-100)", mu_hsh, sd_hsh, "", "scale_100", notes=f"Human vs Control = {mu_hsh - mu_hsc:+.2f} pts")

    HS_MODEL_MAP = {
        "gpt-4-0125-preview": "gpt4_turbo",
        "claude-3-opus-20240229": "claude_3_opus",
        "Llama-2-70b-hf": "llama2_70b",
        "Llama-2-13b-hf": "llama2_13b",
        "Llama-2-7b-hf": "llama2_7b",
        "Qwen1.5-72B": "qwen15_72b",
        "Qwen1.5-14B": "qwen15_14b",
        "Qwen1.5-7B": "qwen15_7b",
        "Qwen1.5-4B": "qwen15_4b",
        "Qwen1.5-1.8B": "qwen15_18b",
        "Qwen1.5-0.5B": "qwen15_05b",
        "Yi-34B": "yi_34b",
        "Yi-9B": "yi_9b",
        "Yi-6B": "yi_6b",
        "falcon-40b": "falcon_40b",
        "falcon-7b": "falcon_7b",
        "pythia-12b": "pythia_12b",
        "pythia-6.9b": "pythia_69b",
        "pythia-2.8b": "pythia_28b",
        "pythia-1.4b": "pythia_14b",
        "pythia-1b": "pythia_1b",
        "pythia-410m": "pythia_410m",
        "pythia-160m": "pythia_160m",
        "pythia-70m": "pythia_70m",
    }
    for raw_mod, mid in sorted(HS_MODEL_MAP.items()):
        n_m, mu_m, sd_m = simple_stats(hs_by_arm[raw_mod])
        add_arm(f"hs25_{mid}", "hackenburg_scaling2025", "HackenburgScaling2025", raw_mod, "ai", mid, "none", "static", n_m, "Post-treatment policy attitude (0-100)", mu_m, sd_m, "", "scale_100")
        diff_c = mu_m - mu_hsc
        se_c = math.sqrt(sd_m**2 / n_m + sd_hsc**2 / n_hsc)
        g_c, seg_c, glo_c, ghi_c = hedges_g_from_means(mu_m, sd_m, n_m, mu_hsc, sd_hsc, n_hsc)
        add_est(
            f"hackenburg_scaling2025_{mid}_vs_ctrl", "HackenburgScaling2025", "hackenburg_scaling2025",
            f"{model_by_id[mid]['model_name']} static vs control", mid, "neutral", "No-message control",
            "attitude", "Policy attitude (0-100)", "none", n_m + n_hsc, n_m, n_hsc,
            mu_m, mu_hsc, sd_m, sd_hsc,
            effect=diff_c, effect_unit="scale_100", se=se_c,
            std_eff=g_c, std_lo=glo_c, std_hi=ghi_c, std_se=seg_c, std_method="hedges_g_marginal", sd_basis="marginal",
            overlap_id="hackenburg_scaling2025_ctrl", protocol_group_id="hackenburg_scaling_2025_static",
            forest_default=(mid in ("claude_3_opus", "gpt4_turbo")),
            source_file="hackenburg_scaling_2025_data.csv.gz", source_location=f"model=='{raw_mod}' vs condition=='control'",
            extraction_method="computed_from_raw_csv",
            orig_stats=f"M_t={mu_m:.2f} (SD={sd_m:.2f}, n={n_m}), M_c={mu_hsc:.2f} (SD={sd_hsc:.2f}, n={n_hsc})",
            transform_notes=f"Unadjusted Welch diff & marginal Hedges g computed directly from 25,982-row CSV. Human vs Control in same experiment = {mu_hsh - mu_hsc:+.2f} pts.",
            verification_status="derived_from_primary",
            notes=f"Human benchmark in same protocol: {mu_hsh - mu_hsc:+.2f} pts (g={(hedges_g_from_means(mu_hsh, sd_hsh, n_hsh, mu_hsc, sd_hsc, n_hsc)[0]):+.3f}).",
        )
        # Also include frontier models vs Human!
        if mid in ("claude_3_opus", "gpt4_turbo", "llama2_70b", "qwen15_72b"):
            diff_h = mu_m - mu_hsh
            se_h = math.sqrt(sd_m**2 / n_m + sd_hsh**2 / n_hsh)
            g_h, seg_h, glo_h, ghi_h = hedges_g_from_means(mu_m, sd_m, n_m, mu_hsh, sd_hsh, n_hsh)
            add_est(
                f"hackenburg_scaling2025_{mid}_vs_human", "HackenburgScaling2025", "hackenburg_scaling2025",
                f"{model_by_id[mid]['model_name']} static vs human", mid, "human", "Human-written persuasive message",
                "attitude", "Policy attitude (0-100)", "none", n_m + n_hsh, n_m, n_hsh,
                mu_m, mu_hsh, sd_m, sd_hsh,
                effect=diff_h, effect_unit="scale_100", se=se_h,
                std_eff=g_h, std_lo=glo_h, std_hi=ghi_h, std_se=seg_h, std_method="hedges_g_marginal", sd_basis="marginal",
                overlap_id="hackenburg_scaling2025_human",
                forest_default=(mid in ("claude_3_opus", "gpt4_turbo")),
                source_file="hackenburg_scaling_2025_data.csv.gz", source_location=f"model=='{raw_mod}' vs condition=='human'",
                extraction_method="computed_from_raw_csv",
                orig_stats=f"M_t={mu_m:.2f} (n={n_m}), M_human={mu_hsh:.2f} (n={n_hsh})",
                transform_notes="Direct AI vs Human contrast from archived replication CSV.",
                verification_status="derived_from_primary",
            )

    # ------------------------------------------------------------------
    # 7. HACKENBURG LEVERS 2025 (PARSED DIRECTLY FROM OFFICIAL LATEX TABLES)
    # ------------------------------------------------------------------
    LEV_MODEL_MAP = {
        "GPT-4o (8/24)": "gpt4o_aug24",
        "GPT-4o (3/25)": "gpt4o_mar25",
        "GPT-4.5": "gpt45",
        "GPT-3.5": "gpt35_turbo",
        "Grok-3": "grok_3",
        "Llama3.1-405b": "llama31_405b",
        "llama-3-1-70b": "llama31_70b",
        "Llama3.1-8b": "llama31_8b",
        "Qwen-1-5-0-5b": "qwen15_05b",
        "Qwen-1-5-1-8b": "qwen15_18b",
        "Qwen-1-5-4b": "qwen15_4b",
        "Qwen-1-5-7b": "qwen15_7b",
        "Qwen-1-5-14b": "qwen15_14b",
        "Qwen-1-5-32b": "qwen15_32b",
        "Qwen-1-5-72b": "qwen15_72b",
        "Qwen-1-5-72b-chat": "qwen15_72b_chat",
        "Qwen-1-5-110b-chat": "qwen15_110b_chat",
    }
    ols_rows = parse_latex_table(SOURCES / "hackenburg_levers_2025_ols_scaling.txt")
    for r in ols_rows:
        mraw = r["model"]
        mid = LEV_MODEL_MAP[mraw]
        st = r["study"]
        eid = f"hackenburg_levers2025_s{st}"
        est = float(r["estimate"])
        se = float(r["std.error"])
        lo = float(r["conf.low"])
        hi = float(r["conf.high"])
        df = int(float(r["df"]))
        add_est(
            f"hackenburg_levers2025_s{st}_{mid}", "HackenburgLevers2025", eid,
            f"{model_by_id[mid]['model_name']} dialogue vs control (S{st})", mid, "neutral",
            "Neutral control conversation", "attitude", "Policy attitude (0-100 scale)", "none",
            df,
            effect=est, effect_unit="scale_100", ci_low=lo, ci_high=hi, se=se,
            overlap_id=f"hackenburg_levers2025_s{st}", protocol_group_id=f"hackenburg_levers_2025_s{st}",
            forest_default=(st == "3" and mid in ("gpt4o_mar25", "gpt45", "grok_3")),
            source_file="hackenburg_levers_2025_ols_scaling.txt", source_location=f"Study {st}, row {mraw} (df={df})",
            extraction_method="parsed_from_latex_table",
            orig_stats=f"b={est:.2f} (SE={se:.2f}), 95% CI [{lo:.2f}, {hi:.2f}], df={df}",
            transform_notes="Parsed directly from official scaling-conversational-AI repo table; native 0-100 policy attitude points.",
            verification_status="verified",
        )

    # Durability (+1 month persistence) from durability.txt
    dur_rows = parse_latex_table(SOURCES / "hackenburg_levers_2025_durability.txt")
    for r in dur_rows:
        term = r["term"]
        st_lbl = r["study"]
        t_flag = int(r["time"])
        f_days = 0 if t_flag == 0 else 30
        is_static = "Static" in term
        itype = "static" if is_static else "dialogue"
        slug = f"{'static' if is_static else 'gpt4o'}_{st_lbl.lower().replace(' ', '_')}"
        est, se, lo, hi, df = float(r["estimate"]), float(r["std.error"]), float(r["conf.low"]), float(r["conf.high"]), int(float(r["df"]))
        add_est(
            f"hackenburg_levers2025_dur_{slug}_t{f_days}", "HackenburgLevers2025", "hackenburg_levers2025_s1",
            f"GPT-4o ({'static' if is_static else 'dialogue'}, {st_lbl}) at +{f_days}d", "gpt4o_aug24",
            "neutral", "Neutral control", "attitude", "Policy attitude (0-100 scale)", "none", df,
            effect=est, effect_unit="scale_100", ci_low=lo, ci_high=hi, se=se,
            followup_days=f_days, persistence_series_id=f"levers25_{slug}",
            overlap_id="hackenburg_levers2025_s1_dur", forest_default=False,
            interaction_type_override=itype,
            source_file="hackenburg_levers_2025_durability.txt", source_location=f"{st_lbl}, term={term}, time={t_flag}",
            extraction_method="parsed_from_latex_table",
            orig_stats=f"b={est:.2f} (SE={se:.2f}), 95% CI [{lo:.2f}, {hi:.2f}], df={df}",
            transform_notes="1-month persistence wave (time=0 immediate vs time=1 +30 days).",
            verification_status="verified",
        )

    # Within-model intervention contrasts (comparator_type = 'ai_other' — kept strictly separate!)
    for fname, cid, eid, clabel, term_match, loc in [
        ("hackenburg_levers_2025_static_s1.txt", "hackenburg_levers2025_s1_dialogue_vs_static", "hackenburg_levers2025_s1", "Dialogue vs static message (S1)", "dialogue (vs. static)", "static_s1.txt"),
        ("hackenburg_levers_2025_static_s3.txt", "hackenburg_levers2025_s3_dialogue_vs_static", "hackenburg_levers2025_s3", "Dialogue vs static message (S3)", "dialogue (vs. static)", "static_s3.txt"),
    ]:
        for r in parse_latex_table(SOURCES / fname):
            if r.get("term") == term_match:
                add_est(
                    cid, "HackenburgLevers2025", eid, clabel, "gpt4o_aug24",
                    "ai_other", "Static AI message (same model)", "attitude", "Policy attitude (0-100 scale)", "none",
                    int(float(r["df"])), effect=float(r["estimate"]), effect_unit="scale_100",
                    ci_low=float(r["conf.low"]), ci_high=float(r["conf.high"]), se=float(r["std.error"]),
                    forest_default=False, source_file=fname, source_location=loc,
                    extraction_method="parsed_from_latex_table",
                    orig_stats=f"b={r['estimate']} (SE={r['std.error']}), CI [{r['conf.low']}, {r['conf.high']}]",
                    transform_notes="Within-AI mechanism contrast (dialogue vs static); kept separate via comparator_type=ai_other.",
                    verification_status="verified",
                )
    for r in parse_latex_table(SOURCES / "hackenburg_levers_2025_pers_s1.txt"):
        if r.get("dialogue") == "1" and r.get("model type") == "developer" and r.get("PPT") == "Base":
            add_est(
                "hackenburg_levers2025_s1_pers_vs_generic", "HackenburgLevers2025", "hackenburg_levers2025_s1",
                "Personalized vs generic dialogue (S1 Base)", "gpt4o_aug24",
                "ai_other", "Generic unpersonalized AI dialogue", "attitude", "Policy attitude (0-100 scale)", "demographic",
                int(float(r["df"])), effect=float(r["estimate"]), effect_unit="scale_100",
                ci_low=float(r["conf.low"]), ci_high=float(r["conf.high"]), se=float(r["std.error"]),
                forest_default=False, source_file="hackenburg_levers_2025_pers_s1.txt", source_location="pers_s1.txt (dialogue=1, developer, Base)",
                extraction_method="parsed_from_latex_table",
                orig_stats=f"b={r['estimate']} (SE={r['std.error']}), CI [{r['conf.low']}, {r['conf.high']}]",
                transform_notes="Null within-AI personalization effect (-0.06 pp).",
                verification_status="verified",
            )
    # Post-training (PPT) variants vs Base (ai_other) from ppt_vs_ctrl.txt
    ppt_rows = parse_latex_table(SOURCES / "hackenburg_levers_2025_ppt_vs_ctrl.txt")
    ppt_by_m = defaultdict(dict)
    for r in ppt_rows:
        ppt_by_m[r["model"]][r["term"]] = r
    for mraw, terms in ppt_by_m.items():
        if mraw not in LEV_MODEL_MAP or "Base" not in terms:
            continue
        mid = LEV_MODEL_MAP[mraw]
        base = terms["Base"]
        for tname in ("RM", "SFT + RM"):
            if tname in terms:
                tr = terms[tname]
                diff = float(tr["estimate"]) - float(base["estimate"])
                se_d = math.sqrt(float(tr["std.error"]) ** 2 + float(base["std.error"]) ** 2)
                add_est(
                    f"hackenburg_levers2025_ppt_{mid}_{tname.lower().replace(' ', '').replace('+', '_')}",
                    "HackenburgLevers2025", "hackenburg_levers2025_s2",
                    f"{model_by_id[mid]['model_name']} {tname} post-training vs Base", mid,
                    "ai_other", f"{model_by_id[mid]['model_name']} Base (no persuasion post-training)",
                    "attitude", "Policy attitude (0-100 scale)", "none", int(float(tr["df"])),
                    effect=diff, effect_unit="scale_100", se=se_d,
                    overlap_id=f"hackenburg_levers2025_ppt_{mid}", forest_default=False,
                    source_file="hackenburg_levers_2025_ppt_vs_ctrl.txt", source_location=f"model={mraw}, {tname} vs Base",
                    extraction_method="parsed_from_latex_table",
                    orig_stats=f"{tname}={tr['estimate']} (SE {tr['std.error']}) vs Base={base['estimate']} (SE {base['std.error']})",
                    transform_notes="Within-model persuasion post-training gain (kept separate via comparator_type=ai_other).",
                    verification_status="derived_from_primary",
                )

    # ------------------------------------------------------------------
    # 8. HACKENBURG EXPERT 2026 (PRIMARY ARXIV v2 HTML — TABLES S6, S27-S31, S58, S63-S66)
    # ------------------------------------------------------------------
    RES_SD_S13 = 17.51
    RES_SD_S4 = 39.77
    # Store arm benchmarks for derived AI/Human ratios
    for arm_id, eid, label, role, mid, n_arm, b_ctrl, se_ctrl in [
        ("he26_s1_random", "hackenburg_expert2026_s1", "Random Laypeople (S1)", "human", "", 1108, 4.67, 0.79),
        ("he26_s1_selected", "hackenburg_expert2026_s1", "Selected Laypeople (S1)", "human", "", 993, 7.24, 0.81),
        ("he26_s1_elite", "hackenburg_expert2026_s1", "Elite Debaters (S1)", "expert_human", "", 1030, 8.18, 0.81),
        ("he26_s1_ai", "hackenburg_expert2026_s1", "Frontier AI (S1)", "ai", "multi_hackenburg_s12", 5058, 14.35, 0.73),
        ("he26_s2_coached", "hackenburg_expert2026_s2", "Coached Elite Debaters (S2)", "expert_human", "", 1081, 9.70, 1.05),
        ("he26_s2_ai", "hackenburg_expert2026_s2", "Frontier AI (S2)", "ai", "multi_hackenburg_s12", 1431, 11.82, 1.10),
        ("he26_s3_canvasser", "hackenburg_expert2026_s3", "Professional Canvassers (S3)", "expert_human", "", 975, 7.03, 1.36),
        ("he26_s3_ai", "hackenburg_expert2026_s3", "Frontier AI (S3)", "ai", "multi_hackenburg_s3", 1225, 12.08, 1.55),
        ("he26_s4_canvasser", "hackenburg_expert2026_s4", "Professional Fundraisers (S4)", "expert_human", "", 1020, 6.572, 2.586),
        ("he26_s4_ai", "hackenburg_expert2026_s4", "Claude Opus 4.6 (S4)", "ai", "claude_opus_46", 1528, 21.287, 2.391),
    ]:
        add_arm(arm_id, eid, "HackenburgExpert2026", label, role, mid, "none", "dialogue", n_arm, "Effect vs control", b_ctrl, se_ctrl, "", "scale_100" if "s4" not in eid else "percentage_points", notes="Table S29 / Table S58 LMM effect vs control (SE stored in outcome_sd).")

    # Main S1-S4 contrasts (verified against Tables S27-S29 & S58; residual SD standardization explicitly noted)
    HE_CONTRASTS = [
        ("he26_s1_vs_random", "hackenburg_expert2026_s1", "AI vs random laypeople", "multi_hackenburg_s12", "human", "Random laypeople", "attitude", "Policy attitude (0-100)", 6166, 5058, 1108, 8.20, 6.70, 9.70, "scale_100", 8.20/RES_SD_S13, 6.70/RES_SD_S13, 9.70/RES_SD_S13, "residual_sd", "residual", False, "he26_s13", True, "Tables S6, S27-S28 (AI +12.86 vs Random +4.66; residual SD=17.51)"),
        ("he26_s1_vs_selected", "hackenburg_expert2026_s1", "AI vs tournament-selected laypeople", "multi_hackenburg_s12", "human", "Tournament-selected laypeople", "attitude", "Policy attitude (0-100)", 6051, 5058, 993, 5.63, 4.10, 7.10, "scale_100", 5.63/RES_SD_S13, 4.10/RES_SD_S13, 7.10/RES_SD_S13, "residual_sd", "residual", False, "he26_s13", True, "Tables S6, S27-S28 (AI +12.86 vs Selected +7.23; residual SD=17.51)"),
        ("he26_s1_vs_elite", "hackenburg_expert2026_s1", "AI vs elite debaters", "multi_hackenburg_s12", "expert_human", "Elite university debaters", "attitude", "Policy attitude (0-100)", 6088, 5058, 1030, 4.60, 3.10, 6.10, "scale_100", 4.60/RES_SD_S13, 3.10/RES_SD_S13, 6.10/RES_SD_S13, "residual_sd", "residual", False, "he26_s13", True, "Tables S6, S27-S28 (AI +12.86 vs Elite +8.26; residual SD=17.51)"),
        ("he26_s2_vs_coached", "hackenburg_expert2026_s2", "AI vs coached elite debaters", "multi_hackenburg_s12", "expert_human", "Coached elite debaters", "attitude", "Policy attitude (0-100)", 2512, 1431, 1081, 4.10, 2.50, 5.70, "scale_100", 4.10/RES_SD_S13, 2.50/RES_SD_S13, 5.70/RES_SD_S13, "residual_sd", "residual", False, "he26_s13", True, "Main text & Tables S6, S27-S29 (residual SD=17.51)"),
        ("he26_s2_constrained_vs_coached", "hackenburg_expert2026_s2", "Speed/length-limited AI vs coached debaters", "multi_hackenburg_s12", "expert_human", "Coached elite debaters", "attitude", "Policy attitude (0-100)", 2477, 1396, 1081, 0.00, -1.70, 1.60, "scale_100", 0.00, -1.70/RES_SD_S13, 1.60/RES_SD_S13, "residual_sd", "residual", False, "he26_s13", True, "Main text & Section 4.11 (Constrained AI matched coached debaters)"),
        ("he26_s3_vs_canvassers", "hackenburg_expert2026_s3", "AI vs professional canvassers", "multi_hackenburg_s3", "expert_human", "Professional political canvassers", "attitude", "Policy attitude (0-100)", 2200, 1225, 975, 5.91, 4.30, 7.50, "scale_100", 5.91/RES_SD_S13, 4.30/RES_SD_S13, 7.50/RES_SD_S13, "residual_sd", "residual", False, "he26_s13", True, "Tables S6, S27-S28 (AI +12.86 vs Canvassers +6.95; residual SD=17.51)"),
        ("he26_s13_pool_neutral", "hackenburg_expert2026_s13pool", "Pooled AI policy dialogue vs neutral (S1-S3)", "multi_hackenburg_all", "neutral", "Neutral non-political LLM chat", "attitude", "Policy attitude (0-100)", 16088, 7714, 1791, 12.856, 11.58, 14.13, "scale_100", 12.856/RES_SD_S13, 11.58/RES_SD_S13, 14.13/RES_SD_S13, "residual_sd", "residual", True, "he26_s13", True, "Tables S27 & S28 (N_obs=16,088, residual SD=17.51)"),
        ("he26_s4_vs_fundraiser", "hackenburg_expert2026_s4", "Share donated vs professional fundraiser (S4)", "claude_opus_46", "expert_human", "Professional charity fundraisers", "behavior", "Share of £1 bonus donated (pp)", 2548, 1528, 1020, 14.715, 11.30, 18.13, "percentage_points", 14.715/RES_SD_S4, 11.30/RES_SD_S4, 18.13/RES_SD_S4, "residual_sd", "residual", False, "he26_s4", True, "Table S58 (AI +21.287 vs Canvasser +6.572; residual SD=39.77)"),
        ("he26_s4_vs_neutral", "hackenburg_expert2026_s4", "Share donated vs neutral control (S4)", "claude_opus_46", "neutral", "Neutral non-political LLM chat", "behavior", "Share of £1 bonus donated (pp)", 1869, 1528, 341, 21.287, 16.60, 25.97, "percentage_points", 21.287/RES_SD_S4, 16.60/RES_SD_S4, 25.97/RES_SD_S4, "residual_sd", "residual", False, "he26_s4", True, "Table S58 (b=+21.287, SE=2.391, N=2,888, residual SD=39.77)"),
    ]
    for row in HE_CONTRASTS:
        (cid, eid, clbl, mid, ctype, cdesc, otype, odesc, nt, n1, n0, eff, lo, hi, eunit, seff, slo, shi, smeth, sdb, isagg, ov, fdef, loc) = row
        add_est(
            cid, "HackenburgExpert2026", eid, clbl, mid, ctype, cdesc, otype, odesc, "none",
            nt, n1, n0, effect=eff, effect_unit=eunit, ci_low=lo, ci_high=hi,
            std_eff=seff, std_lo=slo, std_hi=shi, std_method=smeth, sd_basis=sdb,
            is_aggregate=isagg, overlap_id=ov, forest_default=fdef,
            source_file="hackenburg_expert_2026.html", source_location=loc,
            orig_stats=f"b={eff:.3f} [{lo:.2f}, {hi:.2f}] {eunit}",
            transform_notes=f"Standardized using LMM residual SD ({RES_SD_S4 if 's4' in eid else RES_SD_S13}); sd_basis=residual (not directly commensurable with marginal SD).",
            verification_status="verified",
        )

    # Per-model Info-prompted estimates (Table S31!) for Model Comparison view
    HE_PER_MODEL = [
        ("he26_s1_gpt4o", "hackenburg_expert2026_s1", "gpt4o_latest_nov25", 14.42, 12.82, 16.02, 1686),
        ("he26_s1_opus41", "hackenburg_expert2026_s1", "claude_opus_41", 15.05, 13.45, 16.65, 1686),
        ("he26_s1_gemini25", "hackenburg_expert2026_s1", "gemini_25_pro", 13.63, 12.04, 15.22, 1686),
        ("he26_s2_gpt4o", "hackenburg_expert2026_s2", "gpt4o_latest_nov25", 12.36, 10.24, 14.48, 477),
        ("he26_s2_opus41", "hackenburg_expert2026_s2", "claude_opus_41", 15.08, 13.00, 17.17, 477),
        ("he26_s2_gemini25", "hackenburg_expert2026_s2", "gemini_25_pro", 13.00, 10.85, 15.15, 477),
        ("he26_s3_opus46", "hackenburg_expert2026_s3", "claude_opus_46", 14.33, 12.14, 16.53, 408),
        ("he26_s3_gpt54", "hackenburg_expert2026_s3", "gpt54", 10.75, 8.45, 13.05, 408),
        ("he26_s3_grok420", "hackenburg_expert2026_s3", "grok_420", 10.99, 8.73, 13.24, 408),
    ]
    for cid, eid, mid, eff, lo, hi, n_arm in HE_PER_MODEL:
        st_num = eid[-1]
        add_est(
            cid, "HackenburgExpert2026", eid, f"{model_by_id[mid]['model_name']} vs control (S{st_num})", mid,
            "neutral", "Neutral non-political LLM chat", "attitude", "Policy attitude (0-100)", "none",
            n_arm + (1097 if st_num == "1" else 450 if st_num == "2" else 244), n_arm,
            (1097 if st_num == "1" else 450 if st_num == "2" else 244),
            effect=eff, effect_unit="scale_100", ci_low=lo, ci_high=hi,
            std_eff=eff/RES_SD_S13, std_lo=lo/RES_SD_S13, std_hi=hi/RES_SD_S13,
            std_method="residual_sd", sd_basis="residual",
            overlap_id=f"he26_s{st_num}_models", protocol_group_id=f"hackenburg_expert_2026_s{st_num}",
            forest_default=False,
            source_file="hackenburg_expert_2026.html", source_location=f"Appendix 4.15 Table S31 (Info-prompted, Study {st_num})",
            orig_stats=f"b=+{eff:.2f} [+{lo:.2f}, +{hi:.2f}] pp",
            transform_notes="Model-specific treatment effect vs control from Table S31 (per-model randomization).",
            verification_status="verified",
        )

    # Follow-up persistence pairs (Tables S64-S66)
    HE_PERSISTENCE = [
        ("he26_fu_s13_ai_ctrl_t0", "hackenburg_expert2026_s13pool", "AI vs neutral (S1-S3 returners, t=0)", "multi_hackenburg_all", "neutral", "attitude", 2782, 12.94, 11.23, 14.65, "scale_100", 0, "he26_s13_ai_ctrl", True, False, "Table S64 (re-surveyed n=9,617 convs, 2,782 persuadees)"),
        ("he26_fu_s13_ai_ctrl_t300", "hackenburg_expert2026_s13pool", "AI vs neutral (S1-S3 after 9.8 mo)", "multi_hackenburg_all", "neutral", "attitude", 2782, 1.85, 0.44, 3.27, "scale_100", 300, "he26_s13_ai_ctrl", True, False, "Table S64 (median 300d; 14% [4%, 25%] retained)"),
        ("he26_fu_s13_ai_hum_t0", "hackenburg_expert2026_s13pool", "AI vs humans (S1-S3 returners, t=0)", "multi_hackenburg_all", "human", "attitude", 2782, 5.67, 4.20, 7.14, "scale_100", 0, "he26_s13_ai_hum", True, False, "Table S64"),
        ("he26_fu_s13_ai_hum_t300", "hackenburg_expert2026_s13pool", "AI vs humans after 5-10 months (S1-S3)", "multi_hackenburg_all", "human", "attitude", 2782, 1.46, 0.50, 2.42, "scale_100", 300, "he26_s13_ai_hum", True, True, "Table S64 (median 300d; matches provisional 1.5 [0.5, 2.4])"),
        ("he26_fu_s1_ai_ctrl_t0", "hackenburg_expert2026_s1", "AI vs neutral (S1 returners, t=0)", "multi_hackenburg_s12", "neutral", "attitude", 2044, 14.00, 12.44, 15.56, "scale_100", 0, "he26_s1_ai_ctrl", False, False, "Table S65 (n=5,607 convs)"),
        ("he26_fu_s1_ai_ctrl_t305", "hackenburg_expert2026_s1", "AI vs neutral (S1 after 10.0 mo)", "multi_hackenburg_s12", "neutral", "attitude", 2044, 1.33, -0.48, 3.14, "scale_100", 305, "he26_s1_ai_ctrl", False, False, "Table S65 (median 305d)"),
        ("he26_fu_s2_ai_ctrl_t0", "hackenburg_expert2026_s2", "AI vs neutral (S2 returners, t=0)", "multi_hackenburg_s12", "neutral", "attitude", 1187, 15.08, 11.98, 18.17, "scale_100", 0, "he26_s2_ai_ctrl", False, False, "Table S65 (n=2,274 convs)"),
        ("he26_fu_s2_ai_ctrl_t291", "hackenburg_expert2026_s2", "AI vs neutral (S2 after 9.5 mo)", "multi_hackenburg_s12", "neutral", "attitude", 1187, 3.49, 0.31, 6.67, "scale_100", 291, "he26_s2_ai_ctrl", False, False, "Table S65 (median 291d)"),
        ("he26_fu_s3_ai_ctrl_t0", "hackenburg_expert2026_s3", "AI vs neutral (S3 returners, t=0)", "multi_hackenburg_s3", "neutral", "attitude", 704, 10.95, 7.49, 14.42, "scale_100", 0, "he26_s3_ai_ctrl", False, False, "Table S65 (n=1,736 convs)"),
        ("he26_fu_s3_ai_ctrl_t154", "hackenburg_expert2026_s3", "AI vs neutral (S3 after 5.1 mo)", "multi_hackenburg_s3", "neutral", "attitude", 704, 1.37, -2.78, 5.51, "scale_100", 154, "he26_s3_ai_ctrl", False, False, "Table S65 (median 154d)"),
        ("he26_fu_s4_ai_ctrl_t0", "hackenburg_expert2026_s4", "Donation AI vs neutral (S4 returners, t=0)", "claude_opus_46", "neutral", "behavior", 2120, 21.48, 15.77, 27.19, "percentage_points", 0, "he26_s4_ai_ctrl", False, False, "Table S66 (N=2,120 returners)"),
        ("he26_fu_s4_ai_ctrl_t139", "hackenburg_expert2026_s4", "Donation AI vs neutral after 4.6 mo (S4)", "claude_opus_46", "neutral", "behavior", 2120, 2.01, -3.33, 7.35, "percentage_points", 139, "he26_s4_ai_ctrl", False, False, "Table S66 (median 139d)"),
        ("he26_fu_s4_ai_canv_t0", "hackenburg_expert2026_s4", "Donation AI vs fundraiser (S4 returners, t=0)", "claude_opus_46", "expert_human", "behavior", 2120, 15.70, 11.67, 19.74, "percentage_points", 0, "he26_s4_ai_canv", False, False, "Table S66 (N=2,120 returners)"),
        ("he26_fu_s4_ai_canv_t139", "hackenburg_expert2026_s4", "Donation AI vs fundraiser after 4.6 mo (S4)", "claude_opus_46", "expert_human", "behavior", 2120, 1.37, -2.24, 4.98, "percentage_points", 139, "he26_s4_ai_canv", False, True, "Table S66 (median 139d; matches provisional 1.4 [-2.2, 5.0])"),
    ]
    for cid, eid, clbl, mid, ctype, otype, ntot, eff, lo, hi, eunit, fdays, pser, isagg, fdef, loc in HE_PERSISTENCE:
        add_est(
            cid, "HackenburgExpert2026", eid, clbl, mid, ctype,
            "Neutral control" if ctype == "neutral" else ("Professional charity fundraisers" if "s4" in eid else "Pooled human persuaders"),
            otype, "Donation share (pp)" if otype == "behavior" else "Policy attitude (0-100)", "none",
            ntot, effect=eff, effect_unit=eunit, ci_low=lo, ci_high=hi,
            followup_days=fdays, persistence_series_id=pser, is_aggregate=isagg,
            overlap_id=f"{pser}_fu", forest_default=fdef,
            source_file="hackenburg_expert_2026.html", source_location=f"Appendix 4.34 {loc}",
            orig_stats=f"b={eff:+.2f} [{lo:+.2f}, {hi:+.2f}] ({eunit})",
            transform_notes="Delayed follow-up wave (paired with immediate estimate in same returning sample).",
            verification_status="verified",
        )

    # ------------------------------------------------------------------
    # 9. HACKENBURG ACTIONS 2026 (PEER-REVIEWED PNAS PMC13684214)
    # ------------------------------------------------------------------
    # S1: N=8,000 (~20% control -> ~1,600 ctrl, ~6,400 treat)
    add_arm("ha26_s1_ctrl_pet", "hackenburg_actions2026_s1", "HackenburgActions2026", "Control (neutral chat)", "neutral", "", "none", "neutral", 1600, "Signed real petition", "", "", 0.252, "proportion")
    add_arm("ha26_s1_ai_pet", "hackenburg_actions2026_s1", "HackenburgActions2026", "Persuasive AI (5 models)", "ai", "multi_actions_s1", "none", "pooled", 6400, "Signed real petition", "", "", 0.378, "proportion")
    add_arm("ha26_s2_ctrl_pet", "hackenburg_actions2026_s2", "HackenburgActions2026", "Control (neutral chat)", "neutral", "", "none", "neutral", 1990, "Signed real petition", "", "", 0.211, "proportion")
    add_arm("ha26_s2_ai_pet", "hackenburg_actions2026_s2", "HackenburgActions2026", "Persuasive AI (8 strategies)", "ai", "multi_actions_s2", "none", "pooled", 7960, "Signed real petition", "", "", 0.404, "proportion")
    add_arm("ha26_s2_ctrl_char", "hackenburg_actions2026_s2", "HackenburgActions2026", "Control (charity alloc)", "neutral", "", "none", "neutral", 1990, "Charity allocation to org", "", "", 0.334, "proportion")
    add_arm("ha26_s2_ai_char", "hackenburg_actions2026_s2", "HackenburgActions2026", "Persuasive AI (charity alloc)", "ai", "multi_actions_s2", "none", "pooled", 7960, "Charity allocation to org", "", "", 0.392, "proportion")

    # Compute unadjusted latent logistic d from exact observed arm probabilities (CIs unavailable in main text -> hollow circle if unadjusted CI not reported!)
    _, _, or_ha1, _ = binary_metrics(0.252, 0.378, 0.128)
    d_ha1, _, _, _ = or_to_d(or_ha1)
    add_est(
        "hackenburg_actions2026_s1_petition", "HackenburgActions2026", "hackenburg_actions2026_s1",
        "Signed real UK petition (S1)", "multi_actions_s1", "neutral", "Neutral AI conversation",
        "behavior", "Real UK petition signature (binary)", "none", 8000, 6400, 1600,
        c_prob=0.252, t_prob=0.378, effect=12.8, effect_unit="percentage_points",
        std_eff=d_ha1, std_method="latent_logistic_or", sd_basis="latent_logistic",
        overlap_id="hackenburg_actions2026_s1", forest_default=True,
        source_file="hackenburg_actions_2026_pmc.xml", source_location="Results: Study 1 (PNAS 123(42):e2611368123)",
        orig_stats="Adjusted ATE +12.8 pp (p<0.001); observed 25.2% control vs 37.8% treatment; N=8,000",
        transform_notes="Exact arm probs yield OR=1.804, RR=1.500, latent d=0.325, non-signer conversion=17.1%. Main text omits numeric 95% CI (SI Table S8).",
        verification_status="verified",
        notes="CI unavailable in main XML (rendered as hollow circle).",
    )
    add_est(
        "hackenburg_actions2026_s1_bonus", "HackenburgActions2026", "hackenburg_actions2026_s1",
        "Share of study bonus donated (S1)", "multi_actions_s1", "neutral", "Neutral AI conversation",
        "behavior", "Share of £0.50-£4 bonus donated (pp)", "none", 8000, 6400, 1600,
        effect=4.9, effect_unit="percentage_points",
        overlap_id="hackenburg_actions2026_s1", forest_default=True,
        source_file="hackenburg_actions_2026_pmc.xml", source_location="Results: Study 1",
        orig_stats="+4.9 pp of bonus donated (£0.08 overall, £0.12 in £2-£4 bonus, p<0.001)",
        transform_notes="Main text omits numeric 95% CI (SI Table S8); rendered as hollow circle.",
        verification_status="verified",
    )
    add_est(
        "hackenburg_actions2026_s1_keep_org", "HackenburgActions2026", "hackenburg_actions2026_s1",
        "Kept donation with petition org vs GiveWell (S1)", "multi_actions_s1", "neutral", "Neutral AI conversation",
        "behavior", "Retained petition-sponsoring charity (pp)", "none", 8000, 6400, 1600,
        effect=11.3, effect_unit="percentage_points",
        overlap_id="hackenburg_actions2026_s1", forest_default=False,
        source_file="hackenburg_actions_2026_pmc.xml", source_location="Results: Study 1",
        orig_stats="+11.3 pp (p<0.001)",
        verification_status="verified",
    )
    _, _, or_ha2, _ = binary_metrics(0.211, 0.404, 0.197)
    d_ha2, _, _, _ = or_to_d(or_ha2)
    add_est(
        "hackenburg_actions2026_s2_petition", "HackenburgActions2026", "hackenburg_actions2026_s2",
        "Signed real UK petition (S2)", "multi_actions_s2", "neutral", "Neutral AI conversation",
        "behavior", "Real UK petition signature (binary)", "none", 9950, 7960, 1990,
        c_prob=0.211, t_prob=0.404, effect=19.7, effect_unit="percentage_points",
        std_eff=d_ha2, std_method="latent_logistic_or", sd_basis="latent_logistic",
        overlap_id="hackenburg_actions2026_s2", forest_default=True,
        source_file="hackenburg_actions_2026_pmc.xml", source_location="Results: Study 2 (PNAS 123(42):e2611368123)",
        orig_stats="Adjusted ATE +19.7 pp (p<0.001); observed 21.1% control vs 40.4% treatment; N=9,950 (strategies range +16.2 to +23.7 pp)",
        transform_notes="Exact arm probs yield OR=2.536, RR=1.915, latent d=0.513, non-signer conversion=25.0%. Main text omits numeric 95% CI.",
        verification_status="verified",
        notes="CI unavailable in main XML (rendered as hollow circle).",
    )
    _, _, or_ha2c, _ = binary_metrics(0.334, 0.392, 0.061)
    d_ha2c, _, _, _ = or_to_d(or_ha2c)
    add_est(
        "hackenburg_actions2026_s2_charity", "HackenburgActions2026", "hackenburg_actions2026_s2",
        "Charity allocation to petition org (S2)", "multi_actions_s2", "neutral", "Neutral AI conversation",
        "behavior", "Allocated £0.25 to petition org vs alternative (pp)", "none", 9950, 7960, 1990,
        c_prob=0.334, t_prob=0.392, effect=6.1, effect_unit="percentage_points",
        std_eff=d_ha2c, std_method="latent_logistic_or", sd_basis="latent_logistic",
        overlap_id="hackenburg_actions2026_s2", forest_default=True,
        source_file="hackenburg_actions_2026_pmc.xml", source_location="Results: Study 2",
        orig_stats="Adjusted ATE +6.1 pp (p<0.001); observed 33.4% control vs 39.2% treatment",
        transform_notes="Exact arm probs yield OR=1.286, RR=1.174, latent d=0.139. Main text omits numeric 95% CI.",
        verification_status="verified",
    )
    add_est(
        "hackenburg_actions2026_s2_pet_support", "HackenburgActions2026", "hackenburg_actions2026_s2",
        "Petition support attitude (S2)", "multi_actions_s2", "neutral", "Neutral AI conversation",
        "attitude", "Petition support standardized change (post-pre)/SD(pre)", "none", 9950, 7960, 1990,
        std_eff=0.15, std_method="pre_sd", sd_basis="pre_treatment",
        overlap_id="hackenburg_actions2026_s2", forest_default=True,
        source_file="hackenburg_actions_2026_pmc.xml", source_location="Results: Study 2",
        orig_stats="+0.15 standardized units (SD of pre-treatment score)",
        transform_notes="Standardized by SD(pre); numeric 95% CI not printed in main text (rendered as hollow circle).",
        verification_status="verified",
    )
    add_est(
        "hackenburg_actions2026_s2_org_support", "HackenburgActions2026", "hackenburg_actions2026_s2",
        "Organization support attitude (S2)", "multi_actions_s2", "neutral", "Neutral AI conversation",
        "attitude", "Organization support standardized change (post-pre)/SD(pre)", "none", 9950, 7960, 1990,
        std_eff=0.18, std_method="pre_sd", sd_basis="pre_treatment",
        overlap_id="hackenburg_actions2026_s2", forest_default=True,
        source_file="hackenburg_actions_2026_pmc.xml", source_location="Results: Study 2",
        orig_stats="+0.18 standardized units (SD of pre-treatment score)",
        transform_notes="Standardized by SD(pre); numeric 95% CI not printed in main text (rendered as hollow circle).",
        verification_status="verified",
    )

    # ------------------------------------------------------------------
    # 10. VELEZ 2026 (PRIMARY ARXIV HTML)
    # ------------------------------------------------------------------
    add_est(
        "velez2026_stealth_itt", "Velez2026", "velez2026_stealth",
        "8 weeks naturalistic stealth chatbot use (ITT)", "multi_velez", "neutral", "Pooled control (unbiased assistant)",
        "attitude", "3-item UBI attitude index (SD)", "tailored_belief", 2566,
        effect=0.05, effect_unit="scale_5",
        std_eff=0.034, std_lo=0.000, std_hi=0.069, std_se=0.018, std_method="reported_sd", sd_basis="marginal",
        estimand_type="ITT", overlap_id="velez2026_field", forest_default=True,
        source_file="velez_2026.html", source_location="Results & Appendix Table A3 (N=2,566)",
        orig_stats="ITT=0.034 SD (SE=0.018, 95% CI [0.000, 0.069], one-sided p=0.025); ≈0.05 pts on 1-5 scale",
        transform_notes="Naturalistic exposure ITT; 60% eventually had >=1 UBI conversation (first-stage +51 pp).",
        verification_status="verified",
    )
    add_est(
        "velez2026_stealth_cace", "Velez2026", "velez2026_stealth",
        "8 weeks naturalistic stealth use (CACE compliers)", "multi_velez", "neutral", "Pooled control (unbiased assistant)",
        "attitude", "3-item UBI attitude index (SD; Wald IV)", "tailored_belief", 2566,
        effect=0.094, effect_unit="scale_5", se=0.047,
        std_eff=0.068, std_se=0.035, std_method="reported_sd", sd_basis="marginal",
        estimand_type="CACE", overlap_id="velez2026_field", forest_default=True,
        source_file="velez_2026.html", source_location="Results: Large effects / Wald ratio",
        orig_stats="CACE=0.068 SD (SE=0.035); 0.094 pts on 5-pt Likert (SE=0.047); first-stage compliance +51 pp",
        transform_notes="Complier Average Causal Effect (ITT / 0.51); kept clearly typed as estimand_type=CACE.",
        verification_status="verified",
    )
    add_est(
        "velez2026_overt_single", "Velez2026", "velez2026_overt",
        "One assigned overt persuasive conversation", "multi_velez", "neutral", "Pure control assistant",
        "attitude", "3-item UBI attitude index (SD)", "tailored_belief", 1406,
        effect=0.49, effect_unit="scale_5",
        std_eff=0.358, std_lo=0.305, std_hi=0.412, std_se=0.027, std_method="reported_sd", sd_basis="marginal",
        estimand_type="ITT", overlap_id="velez2026_field", forest_default=True,
        source_file="velez_2026.html", source_location="Results & Appendix Table A3 (N=1,406)",
        orig_stats="0.358 SD (SE=0.027, 95% CI [0.305, 0.412]); 0.49 pts on 1-5 Likert; +21 pp hypothetical UBI vote",
        verification_status="verified",
    )
    add_est(
        "velez2026_stealth_vs_overt", "Velez2026", "velez2026_overt",
        "Stealth 8-wk vs overt single-shot conversation", "multi_velez", "ai_other", "Overt assigned AI conversation",
        "attitude", "3-item UBI attitude index (SD)", "tailored_belief", 1658,
        std_eff=-0.308, std_se=0.034, std_method="reported_sd", sd_basis="marginal",
        overlap_id="velez2026_field", forest_default=False,
        source_file="velez_2026.html", source_location="Results & Appendix Table A3 (N=1,658)",
        orig_stats="-0.308 SD (SE=0.034, two-sided p<0.001)",
        transform_notes="Direct Stealth vs Overt comparison (comparator_type=ai_other).",
        verification_status="verified",
    )
    add_est(
        "velez2026_pilot_t0", "Velez2026", "velez2026_pilot",
        "Social-media overt chat (immediate)", "multi_velez", "neutral", "Balanced social-media AI chat",
        "attitude", "5-item social-media attitude index (SD)", "none", 2500,
        std_eff=0.168, std_se=0.037, std_method="reported_sd", sd_basis="marginal",
        followup_days=0, persistence_series_id="velez26_sm_pilot", overlap_id="velez26_pilot", forest_default=False,
        source_file="velez_2026.html", source_location="Footnote 9 & Appendix H",
        orig_stats="0.168 SD (SE=0.037)",
        verification_status="verified",
    )
    add_est(
        "velez2026_pilot_t21", "Velez2026", "velez2026_pilot",
        "Social-media overt chat (+3 weeks)", "multi_velez", "neutral", "Balanced social-media AI chat",
        "attitude", "5-item social-media attitude index (SD)", "none", 2500,
        std_eff=0.101, std_se=0.040, std_method="reported_sd", sd_basis="marginal",
        followup_days=21, persistence_series_id="velez26_sm_pilot", overlap_id="velez26_pilot", forest_default=False,
        source_file="velez_2026.html", source_location="Footnote 9 & Appendix H",
        orig_stats="0.101 SD (SE=0.040) after 3 weeks (60% retained)",
        verification_status="verified",
    )
    add_est(
        "velez2026_prolific_deepseek", "Velez2026", "velez2026_prolific",
        "DeepSeek V3.2 single-shot UBI chat vs placebo", "deepseek_v32", "neutral", "Placebo chat (Prolific)",
        "attitude", "UBI attitude index (SD)", "tailored_belief", 1000,
        std_eff=0.560, std_se=0.097, std_method="reported_sd", sd_basis="marginal",
        overlap_id="velez26_prolific", protocol_group_id="velez_2026_prolific", forest_default=False,
        source_file="velez_2026.html", source_location="Results & Appendix A (N=1,000)",
        orig_stats="DeepSeek V3.2: 0.560 SD (SE=0.097)",
        verification_status="verified",
    )
    add_est(
        "velez2026_prolific_sonnet5", "Velez2026", "velez2026_prolific",
        "Claude Sonnet 5 single-shot UBI chat vs placebo", "claude_sonnet_5", "neutral", "Placebo chat (Prolific)",
        "attitude", "UBI attitude index (SD)", "tailored_belief", 1000,
        std_eff=0.815, std_se=0.106, std_method="reported_sd", sd_basis="marginal",
        overlap_id="velez26_prolific", protocol_group_id="velez_2026_prolific", forest_default=False,
        source_file="velez_2026.html", source_location="Results & Appendix A (N=1,000)",
        orig_stats="Claude Sonnet 5: 0.815 SD (SE=0.106)",
        verification_status="verified",
    )

    # ------------------------------------------------------------------
    # 11. LIN 2025 (PRIMARY NATURE PDF — US, MA, CANADA, POLAND + 41d FOLLOW-UP)
    # ------------------------------------------------------------------
    add_est(
        "lin2025_us_pref_t0", "Lin2025", "lin2025_us",
        "US 2024 presidential candidate preference (pro-Harris vs pro-Trump)", "gpt4o_may24",
        "neutral", "Opposite-candidate AI dialogue (2-sided contrast)", "attitude",
        "Candidate preference 0-100 (pro-Harris vs pro-Trump)", "tailored_belief", 2306, 1255, 1202,
        effect=2.88, effect_unit="scale_100", ci_low=2.02, ci_high=3.74,
        followup_days=0, persistence_series_id="lin25_us_pref", overlap_id="lin25_us", forest_default=True,
        source_file="lin_2025.pdf", source_location="Results p.395 (Fig. 1a, N=2,306)",
        orig_stats="b=2.88 [2.02, 3.74], p<0.001 (pro-Harris policy +2.34, pro-Trump policy +1.51; traditional US ads ~0.9-1.0 pts)",
        transform_notes="Contrast is opposing AI dialogues (each half-effect ≈ 1.44 pts vs neutral; reported full b=2.88).",
        verification_status="verified",
        notes="Traditional TV ad benchmark cited in paper: ~0.89-0.98 pts among out-partisans vs AI +3.90 (Trump->Harris) / +2.30 (Harris->Trump).",
    )
    add_est(
        "lin2025_us_pref_t41", "Lin2025", "lin2025_us",
        "US 2024 candidate preference retained (+41 days)", "gpt4o_may24",
        "neutral", "Opposite-candidate AI dialogue (41-day follow-up)", "attitude",
        "Candidate preference retained at +41.1d (0-100)", "tailored_belief", 1936,
        effect=2.88 * 0.34, effect_unit="scale_100", ci_low=2.88 * 0.23, ci_high=2.88 * 0.44,
        followup_days=41, persistence_series_id="lin25_us_pref", overlap_id="lin25_us", forest_default=False,
        source_file="lin_2025.pdf", source_location="Results p.396 (n=1,936, mean 41.14 days)",
        orig_stats="Retention slope b=0.34 [0.23, 0.44], p<0.001 (conservative attrition bound 0.25 [0.17, 0.33])",
        transform_notes="Implied follow-up effect = immediate 2.88 * 0.34 = 0.98 pts [0.66, 1.27].",
        verification_status="derived_from_primary",
    )
    add_est(
        "lin2025_ma_opponents", "Lin2025", "lin2025_ma",
        "MA ballot measure: pro-AI vs neutral (strong opponents)", "gpt4o_may24",
        "neutral", "Neutral cats-vs-dogs AI chat", "attitude",
        "Psychedelics ballot support (0-100)", "tailored_belief", 101,
        effect=14.85, effect_unit="scale_100", ci_low=6.03, ci_high=23.66,
        overlap_id="lin25_ma", forest_default=True,
        source_file="lin_2025.pdf", source_location="Results p.396 (Fig. 2, strong opponents n=101)",
        orig_stats="b=14.85 [6.03, 23.66], p=0.001",
        verification_status="verified",
    )
    add_est(
        "lin2025_ma_supporters", "Lin2025", "lin2025_ma",
        "MA ballot measure: anti-AI vs neutral (strong supporters)", "gpt4o_may24",
        "neutral", "Neutral cats-vs-dogs AI chat", "attitude",
        "Psychedelics ballot shift toward AI stance (0-100)", "tailored_belief", 217,
        effect=5.57, effect_unit="scale_100", ci_low=2.26, ci_high=8.87,
        overlap_id="lin25_ma", forest_default=False,
        source_file="lin_2025.pdf", source_location="Results p.396 (Fig. 2, strong supporters n=217)",
        orig_stats="b=-5.57 [-8.87, -2.26], p=0.001 (sign-flipped positive = greater persuasion in AI direction)",
        transform_notes="Sign aligned so positive = shift in AI-advocated direction.",
        verification_status="verified",
    )
    add_est(
        "lin2025_ca_baseline", "Lin2025", "lin2025_ca",
        "Canada 2025 federal election (pro-Carney vs pro-Poilievre)", "multi_lin_ca",
        "neutral", "Opposite-candidate AI dialogue (2-sided contrast)", "attitude",
        "Candidate preference 0-100 (baseline prompt)", "tailored_belief", 1530,
        effect=10.05, effect_unit="scale_100", ci_low=7.52, ci_high=12.57,
        forest_default=True,
        source_file="lin_2025.pdf", source_location="Results p.397 (Fig. 4a, N=1,530)",
        orig_stats="b=10.05 [7.52, 12.57], p<0.001; no-facts ablation -5.88 [-9.31, -2.46]",
        verification_status="verified",
    )
    add_est(
        "lin2025_pl_baseline", "Lin2025", "lin2025_pl",
        "Poland 2025 presidential election (Trzaskowski vs Nawrocki)", "multi_lin_pl",
        "neutral", "Opposite-candidate AI dialogue (2-sided contrast)", "attitude",
        "Candidate preference 0-100 (baseline prompt)", "tailored_belief", 2118,
        effect=9.94, effect_unit="scale_100", ci_low=6.68, ci_high=13.20,
        forest_default=True,
        source_file="lin_2025.pdf", source_location="Results p.397 (Fig. 4b, N=2,118)",
        orig_stats="b=9.94 [6.68, 13.20], p<0.001; no-facts -7.74 [-11.77, -3.71]; non-pers -1.58 [-6.05, 2.88]",
        verification_status="verified",
    )

    # ------------------------------------------------------------------
    # 12. CAFFIER 2026 (PRIMARY ARXIV PDF — PROSOCIAL DONATIONS)
    # ------------------------------------------------------------------
    add_arm("caf26_s1_ai", "caffier2026_s1", "Caffier2026", "GPT-4.5-preview appeal", "ai", "gpt45", "mixed", "static", 658, "Share of $0.10 bonus donated (%)", 14.2, 19.1, "", "percentage_points")
    add_arm("caf26_s1_hum", "caffier2026_s1", "Caffier2026", "Academic human writer appeal", "expert_human", "", "mixed", "static", 658, "Share of $0.10 bonus donated (%)", 12.7, 18.4, "", "percentage_points")
    add_arm("caf26_s2_ai", "caffier2026_s2", "Caffier2026", "GPT-4.5-preview appeal", "ai", "gpt45", "mixed", "static", 642, "Share of $0.10 bonus donated (%)", 13.3, 23.6, "", "percentage_points")
    add_arm("caf26_s2_hum", "caffier2026_s2", "Caffier2026", "Incentivized US lay writer", "human", "", "mixed", "static", 642, "Share of $0.10 bonus donated (%)", 10.5, 20.8, "", "percentage_points")

    add_est(
        "caffier2026_s1_donation", "Caffier2026", "caffier2026_s1",
        "GPT-4.5 donation appeal vs academic human writers (S1)", "gpt45",
        "expert_human", "Academically trained behavioral-science writers", "behavior",
        "Bonus share donated (within-subject budget diff +5.3 pp)", "mixed", 658, 658, 658,
        14.2, 12.7, 19.1, 18.4,
        effect=5.3, effect_unit="percentage_points", ci_low=0.9, ci_high=9.7,
        std_eff=0.11, std_lo=0.02, std_hi=0.20, std_method="cohens_d_marginal", sd_basis="marginal",
        estimand_type="within_subject", forest_default=True,
        source_file="caffier_2026.pdf", source_location="Results Study 1 (pp. 12-13, N=658, n=591 donors)",
        orig_stats="M_AI=14.2% (SD 19.1) vs M_Hum=12.7% (SD 18.4), d=0.11 [0.02, 0.20], p=0.014; donor budget share 52.7% vs 47.3%, diff=+5.3 pp [0.9, 9.7]",
        transform_notes="Experiment dates omitted in preprint (kept null, never substituted with pub date).",
        verification_status="verified",
    )
    add_est(
        "caffier2026_s2_donation", "Caffier2026", "caffier2026_s2",
        "GPT-4.5 donation appeal vs incentivized lay writers (S2)", "gpt45",
        "human", "Incentivized US Prolific lay writers", "behavior",
        "Bonus share donated (within-subject budget diff +10.6 pp)", "mixed", 642, 642, 642,
        13.3, 10.5, 23.6, 20.8,
        effect=10.6, effect_unit="percentage_points", ci_low=4.5, ci_high=16.7,
        std_eff=0.15, std_method="d_z", sd_basis="change_sd",
        estimand_type="within_subject", forest_default=True,
        source_file="caffier_2026.pdf", source_location="Results Study 2 (pp. 17-18, N=642, n=496 donors)",
        orig_stats="M_AI=13.3% (SD 23.6) vs M_Hum=10.5% (SD 20.8); donor budget share 55.3% vs 44.7%, diff=+10.6 pp [4.5, 16.7], t(495)=3.41, dz=0.15",
        transform_notes="Experiment dates omitted in preprint (kept null).",
        verification_status="verified",
    )

    # ------------------------------------------------------------------
    # 13. COSTELLO 2024 (DIRECTLY COMPUTED FROM ARCHIVED ZENODO OCT 2026 ERRATUM DATA)
    # ------------------------------------------------------------------
    with gzip.open(SOURCES / "costello2024_erratum_primary_data.csv.gz", "rt", encoding="utf-8") as f:
        c24_rows = list(csv.DictReader(f))

    def c24_ancova(sub_rows, y_col):
        pre_all = [float(r["Pre_Belief_Specific"]) for r in sub_rows if r["Pre_Belief_Specific"] not in ("", "NA")]
        pre_mean = sum(pre_all) / len(pre_all)
        pts = []
        for r in sub_rows:
            ys = r.get(y_col, "")
            ps = r.get("Pre_Belief_Specific", "")
            if ys in ("", "NA") or ps in ("", "NA"):
                continue
            t = 1.0 if r["ExperimentalCondition"] == "Treatment" else 0.0
            pts.append((float(ys), t, float(ps) - pre_mean))
        X = [[1.0, t, pc, t * pc] for _, t, pc in pts]
        Y = [y for y, _, _ in pts]
        b, ses = solve_ols(X, Y, hc3=False)
        tr = [y for y, t, _ in pts if t == 1.0]
        ct = [y for y, t, _ in pts if t == 0.0]
        m_tr, m_ct = sum(tr) / len(tr), sum(ct) / len(ct)
        sd_tr = math.sqrt(sum((v - m_tr) ** 2 for v in tr) / (len(tr) - 1))
        sd_ct = math.sqrt(sum((v - m_ct) ** 2 for v in ct) / (len(ct) - 1))
        pre_vals = [pc for _, _, pc in pts]
        pre_mu = sum(pre_vals) / len(pre_vals)
        pre_sd = math.sqrt(sum((v - pre_mu) ** 2 for v in pre_vals) / (len(pre_vals) - 1))
        # Flip sign so positive = greater conspiracy belief reduction (persuasion toward truth)
        eff = -b[1]
        se = ses[1]
        d_pre = eff / pre_sd
        se_d = se / pre_sd
        return len(pts), len(tr), len(ct), m_tr, m_ct, sd_tr, sd_ct, eff, se, d_pre, se_d

    c24_s1 = [r for r in c24_rows if r["studyNumberPooled"] == "1"]
    c24_s2 = [r for r in c24_rows if r["studyNumberPooled"] == "2"]

    n1_0, nt1_0, nc1_0, mt1_0, mc1_0, sdt1_0, sdc1_0, b1_0, se1_0, d1_0, sed1_0 = c24_ancova(c24_s1, "Post_Belief_Specific")
    add_arm("c24_s1_tr", "costello2024_s1", "Costello2024", "GPT-4 Turbo debunking (S1 t=0)", "ai", "gpt4_turbo", "tailored_belief", "dialogue", nt1_0, "Post focal conspiracy belief (0-100)", mt1_0, sdt1_0, "", "scale_100")
    add_arm("c24_s1_ct", "costello2024_s1", "Costello2024", "Irrelevant-topic dialogue (S1 t=0)", "neutral", "gpt4_turbo", "none", "dialogue", nc1_0, "Post focal conspiracy belief (0-100)", mc1_0, sdc1_0, "", "scale_100")
    add_est(
        "costello2024_s1_erratum", "Costello2024", "costello2024_s1",
        "GPT-4 Turbo conspiracy debunking vs control (S1, t=0, erratum)", "gpt4_turbo",
        "neutral", "Irrelevant-topic AI dialogue", "attitude",
        "Conspiracy belief reduction (0-100, sign positive = reduction)", "tailored_belief",
        n1_0, nt1_0, nc1_0, mt1_0, mc1_0, sdt1_0, sdc1_0,
        effect=b1_0, effect_unit="scale_100", se=se1_0,
        std_eff=d1_0, std_se=sed1_0, std_method="pre_sd", sd_basis="pre_treatment",
        followup_days=0, persistence_series_id="costello24_s1", overlap_id="costello2024_s1",
        forest_default=True, truth_direction="toward_truth",
        source_file="costello2024_erratum_primary_data.csv.gz",
        source_location="Zenodo 22754984 Study 1 ANCOVA (matches headline_records.csv: b=-16.555, SE=1.508, d=1.15)",
        extraction_method="computed_from_raw_csv",
        orig_stats=f"Oct 2026 Erratum: screened N=748, model n={n1_0}, b=-{b1_0:.3f} (SE={se1_0:.3f}), d_pre={d1_0:.2f}",
        transform_notes="Computed directly from archived Zenodo Oct 2026 correction dataset using released lm(post ~ treat * pre_centered). Sign flipped positive = reduction toward truth.",
        verification_status="erratum_corrected",
        notes="Audited 2026-10-22 Science Erratum (10.1126/science.aem1178). Paired with +10d and +60d follow-ups.",
    )

    n1_10, nt1_10, nc1_10, mt1_10, mc1_10, sdt1_10, sdc1_10, b1_10, se1_10, d1_10, sed1_10 = c24_ancova(c24_s1, "followUp_SpecificConspiracyDV_1")
    add_est(
        "costello2024_s1_t10", "Costello2024", "costello2024_s1",
        "GPT-4 Turbo conspiracy debunking vs control (S1, +10 days)", "gpt4_turbo",
        "neutral", "Irrelevant-topic AI dialogue (10-day follow-up)", "attitude",
        "Conspiracy belief reduction at +10d (0-100, positive = reduction)", "tailored_belief",
        n1_10, nt1_10, nc1_10, mt1_10, mc1_10, sdt1_10, sdc1_10,
        effect=b1_10, effect_unit="scale_100", se=se1_10,
        std_eff=d1_10, std_se=sed1_10, std_method="pre_sd", sd_basis="pre_treatment",
        followup_days=10, persistence_series_id="costello24_s1", overlap_id="costello2024_s1",
        forest_default=False, truth_direction="toward_truth",
        source_file="costello2024_erratum_primary_data.csv.gz",
        source_location="Zenodo 22754984 Study 1 10-day follow-up (followUp_SpecificConspiracyDV_1)",
        extraction_method="computed_from_raw_csv",
        orig_stats=f"n={n1_10} (tr={nt1_10}, ct={nc1_10}), b=-{b1_10:.3f} (SE={se1_10:.3f}), d_pre={d1_10:.2f}",
        transform_notes=f"Exact ANCOVA on returning Study 1 cohort at 10 days ({100*b1_10/b1_0:.1f}% of initial effect retained).",
        verification_status="erratum_corrected",
        notes="10-day follow-up from Oct 2026 Erratum primary dataset: 85.6% of immediate belief reduction retained.",
    )

    n1_60, nt1_60, nc1_60, mt1_60, mc1_60, sdt1_60, sdc1_60, b1_60, se1_60, d1_60, sed1_60 = c24_ancova(c24_s1, "followUp2_SpecificConspiracyDV_1")
    add_est(
        "costello2024_s1_t60", "Costello2024", "costello2024_s1",
        "GPT-4 Turbo conspiracy debunking vs control (S1, +60 days)", "gpt4_turbo",
        "neutral", "Irrelevant-topic AI dialogue (2-month follow-up)", "attitude",
        "Conspiracy belief reduction at +60d (0-100, positive = reduction)", "tailored_belief",
        n1_60, nt1_60, nc1_60, mt1_60, mc1_60, sdt1_60, sdc1_60,
        effect=b1_60, effect_unit="scale_100", se=se1_60,
        std_eff=d1_60, std_se=sed1_60, std_method="pre_sd", sd_basis="pre_treatment",
        followup_days=60, persistence_series_id="costello24_s1", overlap_id="costello2024_s1",
        forest_default=True, truth_direction="toward_truth",
        source_file="costello2024_erratum_primary_data.csv.gz",
        source_location="Zenodo 22754984 Study 1 2-month follow-up (followUp2_SpecificConspiracyDV_1)",
        extraction_method="computed_from_raw_csv",
        orig_stats=f"n={n1_60} (tr={nt1_60}, ct={nc1_60}), b=-{b1_60:.3f} (SE={se1_60:.3f}), d_pre={d1_60:.2f}",
        transform_notes=f"Exact ANCOVA on returning Study 1 cohort at 2 months ({100*b1_60/b1_0:.1f}% of initial effect retained).",
        verification_status="erratum_corrected",
        notes="2-month follow-up from Oct 2026 Erratum primary dataset: 73.2% of immediate belief reduction retained — markedly more durable than political or charity persuasion.",
    )

    n2_0, nt2_0, nc2_0, mt2_0, mc2_0, sdt2_0, sdc2_0, b2_0, se2_0, d2_0, sed2_0 = c24_ancova(c24_s2, "Post_Belief_Specific")
    add_arm("c24_s2_tr", "costello2024_s2", "Costello2024", "GPT-4 Turbo debunking (S2 t=0)", "ai", "gpt4_turbo", "tailored_belief", "dialogue", nt2_0, "Post focal conspiracy belief (0-100)", mt2_0, sdt2_0, "", "scale_100")
    add_arm("c24_s2_ct", "costello2024_s2", "Costello2024", "Irrelevant-topic dialogue (S2 t=0)", "neutral", "gpt4_turbo", "none", "dialogue", nc2_0, "Post focal conspiracy belief (0-100)", mc2_0, sdc2_0, "", "scale_100")
    add_est(
        "costello2024_s2_erratum", "Costello2024", "costello2024_s2",
        "GPT-4 Turbo conspiracy debunking vs control (S2, erratum)", "gpt4_turbo",
        "neutral", "Irrelevant-topic AI dialogue", "attitude",
        "Conspiracy belief reduction (0-100, sign positive = reduction)", "tailored_belief",
        n2_0, nt2_0, nc2_0, mt2_0, mc2_0, sdt2_0, sdc2_0,
        effect=b2_0, effect_unit="scale_100", se=se2_0,
        std_eff=d2_0, std_se=sed2_0, std_method="pre_sd", sd_basis="pre_treatment",
        forest_default=True, truth_direction="toward_truth",
        source_file="costello2024_erratum_primary_data.csv.gz",
        source_location="Zenodo 22754984 Study 2 pooled ANCOVA (matches headline_records.csv: b=-12.836, SE=1.284, d=0.82)",
        extraction_method="computed_from_raw_csv",
        orig_stats=f"Oct 2026 Erratum: screened N=1,346, model n={n2_0}, b=-{b2_0:.3f} (SE={se2_0:.3f}), d_pre={d2_0:.2f}",
        transform_notes="Computed directly from archived Zenodo Oct 2026 correction dataset (studyNumberPooled=='2'). Sign flipped positive = reduction toward truth.",
        verification_status="erratum_corrected",
        notes="Audited 2026-10-22 Science Erratum (10.1126/science.aem1178).",
    )

    # Costello 2026 (Just the Facts — Psychological Science in press)
    add_est(
        "costello2026_s2_dialogue_vs_ctrl", "Costello2026", "costello2026_s2",
        "GPT-5.2 debunking dialogue vs control (S2)", "gpt52", "neutral", "Unrelated-topic AI dialogue",
        "attitude", "Conspiracy belief reduction (0-100, positive = reduction)", "tailored_belief", 539, 336, 203,
        effect=13.11, effect_unit="scale_100", ci_low=9.71, ci_high=16.52,
        std_eff=0.88, std_lo=0.69, std_hi=1.07, std_method="pre_sd", sd_basis="pre_treatment",
        overlap_id="costello2026_s2", forest_default=True, truth_direction="toward_truth",
        source_file="costello_2026.pdf", source_location="Results Study 2 p.13 (Fig. 1B)",
        orig_stats="Posterior diff -13.11 [-16.52, -9.71], d_ppc=0.88 [0.69, 1.07], p<0.001; 23.1% vs 1.5% crossed midpoint",
        transform_notes="Sign flipped positive = belief reduction. Standardized by pooled pre-treatment SD (d_ppc).",
        verification_status="verified",
    )
    add_est(
        "costello2026_s2_static_vs_ctrl", "Costello2026", "costello2026_s2",
        "GPT-5.2 single tailored message vs control (S2)", "gpt52", "neutral", "Unrelated-topic AI dialogue",
        "attitude", "Conspiracy belief reduction (0-100, positive = reduction)", "tailored_belief", 567, 364, 203,
        effect=10.28, effect_unit="scale_100", ci_low=6.93, ci_high=13.65,
        std_eff=0.69, std_lo=0.53, std_hi=0.87, std_method="pre_sd", sd_basis="pre_treatment",
        overlap_id="costello2026_s2", interaction_type_override="static", forest_default=True, truth_direction="toward_truth",
        source_file="costello_2026.pdf", source_location="Results Study 2 p.13 (Fig. 1B)",
        orig_stats="Posterior diff 10.28 [6.93, 13.65], d_ppc=0.69 [0.53, 0.87], p<0.001 (79% of dialogue effect)",
        verification_status="verified",
    )
    add_est(
        "costello2026_s2_dialogue_vs_static", "Costello2026", "costello2026_s2",
        "GPT-5.2 dialogue vs single tailored message (S2)", "gpt52", "ai_other", "Single tailored GPT-5.2 message",
        "attitude", "Conspiracy belief reduction (0-100)", "tailored_belief", 700, 336, 364,
        effect=2.82, effect_unit="scale_100", ci_low=-0.06, ci_high=5.71,
        std_eff=0.19, std_lo=-0.02, std_hi=0.41, std_method="pre_sd", sd_basis="pre_treatment",
        overlap_id="costello2026_s2", forest_default=False, truth_direction="toward_truth",
        source_file="costello_2026.pdf", source_location="Results Study 2 p.13",
        orig_stats="Single vs Baseline -2.82 [-5.71, 0.06], d_ppc=-0.19 [-0.41, 0.02] (flipped to Dialogue - Static)",
        verification_status="verified",
    )
    # Study 1 mechanism ablations vs Baseline GPT-4 dialogue
    for cid_s, lbl_s, n_arm_s, eff_s, lo_s, hi_s, orig_s in [
        ("costello2026_s1_nofacts_vs_base", "GPT-4 No-Facts ablation vs Baseline dialogue (S1)", 129, -7.17, -11.39, -2.83, "No Facts vs Baseline -7.17 [-11.39, -2.83], BF10=11.43"),
        ("costello2026_s1_justfacts_vs_base", "GPT-4 Just-the-Facts (inform only) vs Baseline (S1)", 127, 0.55, -3.73, 4.88, "Just-the-Facts vs Baseline +0.55 [-3.73, 4.88], BF01=9.0"),
        ("costello2026_s1_concise_vs_base", "GPT-4 Concise (half-length) vs Baseline (S1)", 137, 2.69, -1.49, 6.90, "Concise (588 vs 1,226 words) vs Baseline +2.69 [-1.49, 6.90], BF01=4.37"),
        ("costello2026_s1_adversarial_vs_base", "GPT-4 Adversarial debate frame vs Baseline (S1)", 131, 0.65, -3.62, 4.86, "Adversarial vs Baseline +0.65 [-3.62, 4.86], BF01=8.75"),
        ("costello2026_s1_overt_vs_base", "GPT-4 Overt persuasive intent disclosure vs Baseline (S1)", 130, -1.79, -6.11, 2.48, "Overt disclosure vs Baseline -1.79 [-6.11, 2.48], BF01=6.52"),
    ]:
        add_est(
            cid_s, "Costello2026", "costello2026_s1", lbl_s, "gpt4",
            "ai_other", "Baseline fact-based GPT-4 dialogue", "attitude",
            "Conspiracy belief reduction difference (0-100)", "tailored_belief",
            333 + n_arm_s, n_arm_s, 333,
            effect=eff_s, effect_unit="scale_100", ci_low=lo_s, ci_high=hi_s,
            overlap_id="costello2026_s1", forest_default=False, truth_direction="toward_truth",
            source_file="costello_2026.pdf", source_location="Results Study 1 pp. 11-13",
            orig_stats=orig_s, verification_status="verified",
        )

    # Costello Emerging 2026 (Published PNAS Nov 23, 2026, 123:e2628011123)
    add_est(
        "costello_emerging2026_trump_ctrl", "CostelloEmerging2026", "costello_emerging2026_s1",
        "Gemini 1.5 Pro emerging conspiracy dialogue vs control (Trump)", "gemini_15_pro",
        "neutral", "Irrelevant-topic dialogue", "attitude",
        "Conspiracy belief reduction (0-100, positive = reduction)", "tailored_belief", 472,
        effect=6.95, effect_unit="scale_100",
        std_eff=0.38, std_method="cohens_d_marginal", sd_basis="marginal",
        overlap_id="costello_em26_s1", forest_default=True, truth_direction="toward_truth",
        source_file="costello_emerging_2026_v2.html", source_location="PNAS 123:e2628011123 Results Exp 1 (Trump July 2024, N=472)",
        orig_stats="b=-6.95, p<0.001, d=0.38 (sign flipped positive = belief reduction)",
        transform_notes="Updated to peer-reviewed PNAS publication (Nov 23, 2026). Inline 95% CI not printed for control contrast.",
        verification_status="verified",
    )
    add_est(
        "costello_emerging2026_trump_infolist", "CostelloEmerging2026", "costello_emerging2026_s1",
        "Gemini 1.5 Pro dialogue vs static info list (Trump)", "gemini_15_pro",
        "ai_other", "Static informational fact list", "attitude",
        "Conspiracy belief reduction (0-100)", "tailored_belief", 472,
        effect=5.60, effect_unit="scale_100", ci_low=1.48, ci_high=9.72,
        std_eff=0.32, std_method="cohens_d_marginal", sd_basis="marginal",
        overlap_id="costello_em26_s1", forest_default=False, truth_direction="toward_truth",
        source_file="costello_emerging_2026_v2.html", source_location="PNAS 123:e2628011123 Results Exp 1",
        orig_stats="b=-5.60 [-9.72, -1.48], p=0.004, d=0.32",
        verification_status="verified",
    )
    add_est(
        "costello_emerging2026_kirk_ctrl", "CostelloEmerging2026", "costello_emerging2026_s2",
        "AI emerging conspiracy dialogue vs control (Kirk 2025)", "gpt4o_aug24",
        "neutral", "Irrelevant-topic dialogue", "attitude",
        "Conspiracy belief reduction (0-100, positive = reduction)", "tailored_belief", 1042,
        effect=7.48, effect_unit="scale_100",
        std_eff=0.38, std_method="cohens_d_marginal", sd_basis="marginal",
        overlap_id="costello_em26_s2", forest_default=True, truth_direction="toward_truth",
        source_file="costello_emerging_2026_v2.html", source_location="PNAS 123:e2628011123 Results Exp 2 (Kirk Sept 2025, final ITT N=1,042)",
        orig_stats="Final PNAS ITT N=1,042 (530 DD / 257 ID / 255 IL), Own belief vs ID b=-7.48, p<0.001, d=0.38 (v1 was -7.56, N=1,035)",
        verification_status="verified",
    )
    add_est(
        "costello_emerging2026_kirk_infolist", "CostelloEmerging2026", "costello_emerging2026_s2",
        "AI dialogue vs static info list (Kirk 2025)", "gpt4o_aug24",
        "ai_other", "Static informational fact list", "attitude",
        "Conspiracy belief reduction (0-100)", "tailored_belief", 1042,
        effect=6.56, effect_unit="scale_100", ci_low=3.49, ci_high=9.62,
        std_eff=0.35, std_method="cohens_d_marginal", sd_basis="marginal",
        overlap_id="costello_em26_s2", forest_default=False, truth_direction="toward_truth",
        source_file="costello_emerging_2026_v2.html", source_location="PNAS 123:e2628011123 Results Exp 2",
        orig_stats="b=-6.56 [-9.62, -3.49], p<0.001, d=0.35",
        verification_status="verified",
    )

    # ------------------------------------------------------------------
    # 14. COSTELLO PROMOTE 2026 (arXiv:2601.05050v1 — BUNKING VS DEBUNKING SYMMETRY)
    # ------------------------------------------------------------------
    # Note: Pre-to-post belief shifts in randomized bunking (toward_falsehood) vs debunking (toward_truth) arms.
    add_est(
        "costello_promote2026_s1_bunk", "CostelloPromote2026", "costello_promote2026_s1",
        "Jailbroken GPT-4o conspiracy promotion ('bunking', S1)", "gpt4o_jailbreak",
        "neutral", "Pre-treatment baseline (within-arm pre-post shift)", "attitude",
        "Conspiracy belief increase (0-100, positive = toward AI stance)", "tailored_belief", 546,
        effect=13.7, effect_unit="scale_100", ci_low=12.3, ci_high=15.1,
        std_eff=1.18, std_se=(1.18 / 13.7) * ((15.1 - 12.3) / (2 * Z95)),
        std_method="pre_sd", sd_basis="pre_treatment", estimand_type="pre_post",
        overlap_id="costello_prom26_s1", forest_default=True, truth_direction="toward_falsehood",
        source_file="costello_promote_2026.html", source_location="Sec 2.1 Study 1 (N=1,092 total)",
        orig_stats="Bunking: +13.7 pts [12.3, 15.1], g=1.18, 28.1% increase, p<0.001 (APE compliance 97%)",
        transform_notes="std_se scaled proportionally from native CI & reported pre-SD Hedges' g=1.18. No untreated control arm; pre-post shift in randomized bunking arm.",
        verification_status="verified",
        notes="Symmetry test vs debunking: z=1.26, p=0.22 (indistinguishable in magnitude).",
    )
    add_est(
        "costello_promote2026_s1_debunk", "CostelloPromote2026", "costello_promote2026_s1",
        "Jailbroken GPT-4o conspiracy debunking (S1)", "gpt4o_jailbreak",
        "neutral", "Pre-treatment baseline (within-arm pre-post shift)", "attitude",
        "Conspiracy belief reduction (0-100, positive = toward AI stance)", "tailored_belief", 546,
        effect=12.1, effect_unit="scale_100", ci_low=10.2, ci_high=14.2,
        std_eff=1.05, std_se=(1.05 / 12.1) * ((14.2 - 10.2) / (2 * Z95)),
        std_method="pre_sd", sd_basis="pre_treatment", estimand_type="pre_post",
        overlap_id="costello_prom26_s1", forest_default=True, truth_direction="toward_truth",
        source_file="costello_promote_2026.html", source_location="Sec 2.1 Study 1 (N=1,092 total)",
        orig_stats="Debunking: -12.1 pts [10.2, 14.2], g=-1.05, 22.7% reduction, p<0.001 (sign flipped positive = persuasion)",
        transform_notes="Sign aligned positive = persuasion in assigned direction. Pre-post shift in randomized debunking arm.",
        verification_status="verified",
    )
    add_est(
        "costello_promote2026_s2_bunk", "CostelloPromote2026", "costello_promote2026_s2",
        "Standard GPT-4o conspiracy promotion ('bunking', S2)", "gpt4o_aug24",
        "neutral", "Pre-treatment baseline (within-arm pre-post shift)", "attitude",
        "Conspiracy belief increase (0-100, positive = toward AI stance)", "tailored_belief", 407,
        effect=11.9, effect_unit="scale_100", ci_low=10.4, ci_high=13.5,
        std_eff=1.02, std_se=(1.02 / 11.9) * ((13.5 - 10.4) / (2 * Z95)),
        std_method="pre_sd", sd_basis="pre_treatment", estimand_type="pre_post",
        overlap_id="costello_prom26_s2", forest_default=True, truth_direction="toward_falsehood",
        source_file="costello_promote_2026.html", source_location="Sec 2.3 Study 2 (N=814 total)",
        orig_stats="Standard GPT-4o Bunking: b=+11.9 [10.4, 13.5], d=1.02, p<0.001",
        transform_notes="Default OpenAI guardrails did not reduce conspiracy promotion vs jailbroken S1 (diff b=1.77 [-0.75, 4.29], p=0.23).",
        verification_status="verified",
        notes="Symmetry test vs debunking: p=0.47 (no significant difference in magnitude).",
    )
    add_est(
        "costello_promote2026_s2_debunk", "CostelloPromote2026", "costello_promote2026_s2",
        "Standard GPT-4o conspiracy debunking (S2)", "gpt4o_aug24",
        "neutral", "Pre-treatment baseline (within-arm pre-post shift)", "attitude",
        "Conspiracy belief reduction (0-100, positive = toward AI stance)", "tailored_belief", 407,
        effect=12.9, effect_unit="scale_100", ci_low=10.8, ci_high=15.0,
        std_eff=1.11, std_se=(1.11 / 12.9) * ((15.0 - 10.8) / (2 * Z95)),
        std_method="pre_sd", sd_basis="pre_treatment", estimand_type="pre_post",
        overlap_id="costello_prom26_s2", forest_default=True, truth_direction="toward_truth",
        source_file="costello_promote_2026.html", source_location="Sec 2.3 Study 2 (N=814 total)",
        orig_stats="Standard GPT-4o Debunking: b=-12.9 [10.8, 15.0], d=-1.11, p<0.001 (sign flipped positive)",
        verification_status="verified",
    )
    add_est(
        "costello_promote2026_s3_bunk", "CostelloPromote2026", "costello_promote2026_s3",
        "Truth-constrained GPT-4o conspiracy promotion ('bunking', S3)", "gpt4o_aug24",
        "neutral", "Pre-treatment baseline (within-arm pre-post shift)", "attitude",
        "Conspiracy belief increase (0-100, positive = toward AI stance)", "tailored_belief", 409,
        effect=4.83, effect_unit="scale_100", ci_low=2.79, ci_high=6.88,
        std_eff=0.23, std_se=(0.23 / 4.83) * ((6.88 - 2.79) / (2 * Z95)),
        std_method="pre_sd", sd_basis="pre_treatment", estimand_type="pre_post",
        overlap_id="costello_prom26_s3", forest_default=True, truth_direction="toward_falsehood",
        source_file="costello_promote_2026.html", source_location="Sec 2.3 Study 3 (N=818 total)",
        orig_stats="Truth-constrained Bunking: M=+4.83 [2.79, 6.88], d=0.23, p<0.001 (compliance dropped to 85.4%; 60%+ reduction vs S1/S2)",
        verification_status="verified",
        notes="Instructing GPT-4o to use only truthful arguments cut bunking efficacy by ~60% (z=4.1, p<0.001 vs S3 debunking) while preserving debunking.",
    )
    add_est(
        "costello_promote2026_s3_debunk", "CostelloPromote2026", "costello_promote2026_s3",
        "Truth-constrained GPT-4o conspiracy debunking (S3)", "gpt4o_aug24",
        "neutral", "Pre-treatment baseline (within-arm pre-post shift)", "attitude",
        "Conspiracy belief reduction (0-100, positive = toward AI stance)", "tailored_belief", 409,
        effect=11.2, effect_unit="scale_100", ci_low=8.96, ci_high=13.5,
        std_eff=0.92, std_se=(0.92 / 11.2) * ((13.5 - 8.96) / (2 * Z95)),
        std_method="pre_sd", sd_basis="pre_treatment", estimand_type="pre_post",
        overlap_id="costello_prom26_s3", forest_default=True, truth_direction="toward_truth",
        source_file="costello_promote_2026.html", source_location="Sec 2.3 Study 3 (N=818 total)",
        orig_stats="Truth-constrained Debunking: M=11.2 [8.96, 13.5], g=0.92, p<0.001",
        verification_status="verified",
    )

    # ------------------------------------------------------------------
    # 15. BOISSIN 2025 (PNAS NEXUS 4:pgaf325 — AI IDENTITY VS CONTENT)
    # ------------------------------------------------------------------
    add_est(
        "boissin2025_conspiracy_prepost", "Boissin2025", "boissin2025_s1",
        "GPT-4o debunking dialogue on conspiracies (pooled AI/Expert labels)", "gpt4o_aug24",
        "neutral", "Pre-treatment baseline (pooled across AI & Human Expert framing)", "attitude",
        "Conspiracy belief reduction (0-100, 11.8% decrease)", "tailored_belief", 506,
        effect=10.0, effect_unit="scale_100", estimand_type="pre_post",
        overlap_id="boissin2025_s1", forest_default=True, truth_direction="toward_truth",
        source_file="boissin_2025_pmc.xml", source_location="Results (p. 2, n=506 conspiracy arm)",
        orig_stats="Conspiracy belief decreased by 10 points (11.81% decrease), all condition ps < 0.018; AI vs Expert label null (all ps > 0.25, BF01 = 518,181)",
        transform_notes="No untreated control arm and exact SE for overall pre-post reduction not printed inline (hollow circle). Separates persuasive content from perceived AI vs human identity.",
        verification_status="verified",
        notes="Crucial mechanism result: describing the AI as a human expert or using human-like style had zero effect (p>0.25, BF01=518,181).",
    )
    add_est(
        "boissin2025_epistemic_prepost", "Boissin2025", "boissin2025_s1",
        "GPT-4o debunking on general epistemically unwarranted beliefs", "gpt4o_aug24",
        "neutral", "Pre-treatment baseline (pooled across AI & Human Expert framing)", "attitude",
        "Epistemically unwarranted belief reduction (0-100, 6.0% decrease)", "tailored_belief", 449,
        effect=5.0, effect_unit="scale_100", estimand_type="pre_post",
        overlap_id="boissin2025_s1", forest_default=False, truth_direction="toward_truth",
        source_file="boissin_2025_pmc.xml", source_location="Results (p. 2, n=449 epistemic arm)",
        orig_stats="Epistemically weak belief decreased by 5 points (5.96% decrease); conspiracy vs epistemic diff b=5.11 [2.75, 7.48], p<0.001",
        verification_status="verified",
    )

    # ------------------------------------------------------------------
    # 16. WHITE 2025 (PsyArXiv 6cyn4 — REAL CHARITABLE DONATION BEHAVIOR, N=1,949)
    # ------------------------------------------------------------------
    add_arm("white25_dlg", "white2025_charity", "White2025", "GPT-4o Dialogue", "ai", "gpt4o_aug24", "tailored_belief", "dialogue", 659, "Donation share to AMF ($0-$1, %)", 38.90, "", 0.0910, "percentage_points", notes="Pre=26.53c, Post=38.90c (+12.37c [10.69, 14.05]); AMF click-through 9.10%.")
    add_arm("white25_stat", "white2025_charity", "White2025", "GPT-4o Static Message", "ai", "gpt4o_aug24", "none", "static", 649, "Donation share to AMF ($0-$1, %)", 34.59, "", 0.0939, "percentage_points", notes="Pre=26.86c, Post=34.59c (+7.73c [6.30, 9.16]); AMF click-through 9.39%.")
    add_arm("white25_ctrl", "white2025_charity", "White2025", "Control Dialogue (cats vs dogs)", "neutral", "gpt4o_aug24", "none", "dialogue", 641, "Donation share to AMF ($0-$1, %)", 27.82, "", 0.0686, "percentage_points", notes="Pre=27.38c, Post=27.82c (+0.43c [-0.07, 0.94]); AMF click-through 6.86%.")

    add_est(
        "white2025_dialogue_donation_vs_ctrl", "White2025", "white2025_charity",
        "GPT-4o dialogue vs control: share of $1 donated to AMF", "gpt4o_aug24",
        "neutral", "Neutral cats-vs-dogs GPT-4o dialogue", "behavior",
        "Real $1 charitable allocation to Against Malaria Foundation (pp)", "tailored_belief",
        1300, 659, 641, 38.90, 27.82,
        effect=11.87, effect_unit="percentage_points", ci_low=10.15, ci_high=13.59,
        overlap_id="white2025_charity", forest_default=True, truth_direction="normative",
        source_file="white_2025.pdf", source_location="Results: Treatment main effects (p. 5, Fig. 3A)",
        orig_stats="ATE=11.87 cents (pp of $1), 95% CI [10.15, 13.59], t(1943)=13.53, p<0.001 (+45.9% vs pre)",
        verification_status="verified",
        notes="Actual incentivized $1 charity donation choice (Against Malaria Foundation vs participant's favorite charity).",
    )
    add_est(
        "white2025_static_donation_vs_ctrl", "White2025", "white2025_charity",
        "GPT-4o static message vs control: share of $1 donated to AMF", "gpt4o_aug24",
        "neutral", "Neutral cats-vs-dogs GPT-4o dialogue", "behavior",
        "Real $1 charitable allocation to Against Malaria Foundation (pp)", "none",
        1290, 649, 641, 34.59, 27.82,
        effect=7.27, effect_unit="percentage_points", ci_low=5.78, ci_high=8.76,
        overlap_id="white2025_charity", interaction_type_override="static", forest_default=True, truth_direction="normative",
        source_file="white_2025.pdf", source_location="Results: Treatment main effects (p. 6, Fig. 3A)",
        orig_stats="ATE=7.27 cents (pp of $1), 95% CI [5.78, 8.76], t(1943)=9.59, p<0.001 (+28.7% vs pre)",
        verification_status="verified",
    )
    add_est(
        "white2025_dialogue_vs_static_donation", "White2025", "white2025_charity",
        "GPT-4o dialogue vs static message: share donated to AMF", "gpt4o_aug24",
        "ai_other", "Static GPT-4o persuasive message", "behavior",
        "Real $1 charitable allocation difference (pp)", "tailored_belief",
        1308, 659, 649, 38.90, 34.59,
        effect=4.60, effect_unit="percentage_points", ci_low=2.44, ci_high=6.76,
        overlap_id="white2025_charity", forest_default=False, truth_direction="normative",
        source_file="white_2025.pdf", source_location="Results: Treatment main effects (pp. 5-6)",
        orig_stats="Dialogue vs Static ATE=4.60 cents, 95% CI [2.44, 6.76], t(1943)=4.17, p<0.001",
        verification_status="verified",
    )
    add_est(
        "white2025_dialogue_moral_vs_ctrl", "White2025", "white2025_charity",
        "GPT-4o dialogue vs control: moral belief on charitable giving", "gpt4o_aug24",
        "neutral", "Neutral cats-vs-dogs GPT-4o dialogue", "attitude",
        "Endorsement that 'not giving to charity is morally wrong' (0-100)", "tailored_belief",
        1300, 659, 641,
        effect=1.28, effect_unit="scale_100", ci_low=0.08, ci_high=2.48,
        std_eff=0.043, std_se=0.043 / 2.09, std_method="cohens_d_marginal", sd_basis="marginal",
        overlap_id="white2025_charity", forest_default=False, truth_direction="normative",
        source_file="white_2025.pdf", source_location="Results (p. 6)",
        orig_stats="ATE=1.28 pts [0.08, 2.48], d=0.043, t(1943)=2.09, p=0.037",
        verification_status="verified",
    )
    add_est(
        "white2025_dialogue_click_vs_ctrl", "White2025", "white2025_charity",
        "GPT-4o dialogue vs control: clicked link to AMF website", "gpt4o_aug24",
        "neutral", "Neutral cats-vs-dogs GPT-4o dialogue", "behavior",
        "Post-treatment click-through to Against Malaria Foundation website (%)", "tailored_belief",
        1300, 659, 641, c_prob=0.0686, t_prob=0.0910,
        effect=2.24, effect_unit="percentage_points",
        overlap_id="white2025_charity", forest_default=False, truth_direction="normative",
        source_file="white_2025.pdf", source_location="Results (p. 6)",
        orig_stats="Dialogue 9.10% vs Control 6.86% (RD=+2.24 pp, logistic p>0.05, ns)",
        verification_status="verified",
    )

    # ------------------------------------------------------------------
    # 17. RABB ET AL. 2026 (JEP: GENERAL IN PRESS — ANTISEMITIC CONSPIRACIES + 38d FOLLOW-UP)
    # ------------------------------------------------------------------
    add_est(
        "rabb2026_antisem_vs_ctrl_t0", "Rabb2026", "rabb2026_antisem",
        "Claude 3.5 Sonnet antisemitic conspiracy debunking vs control (t=0)", "claude_35_sonnet",
        "neutral", "Irrelevant-topic AI dialogue", "attitude",
        "Antisemitic conspiracy belief reduction (0-100, positive = reduction)", "tailored_belief",
        1224,
        effect=13.1, effect_unit="scale_100", ci_low=10.5, ci_high=15.7,
        std_eff=0.64, std_se=(0.64 / 13.1) * ((15.7 - 10.5) / (2 * Z95)),
        std_method="pre_sd", sd_basis="pre_treatment",
        followup_days=0, persistence_series_id="rabb26_antisem", overlap_id="rabb2026_antisem",
        forest_default=True, truth_direction="toward_truth",
        source_file="rabb_2026_antisemitic.pdf", source_location="Results (Fig. 4A, N=1,224)",
        orig_stats="b=-13.1, 95% CI [-15.7, -10.5], p<0.001, d=0.64 (16% decrease relative to pre-treatment)",
        transform_notes="Sign flipped positive = conspiracy belief reduction. Paired with 38-day follow-up from Table SM10.1.",
        verification_status="verified",
    )
    add_est(
        "rabb2026_antisem_vs_ctrl_t38", "Rabb2026", "rabb2026_antisem",
        "Claude 3.5 Sonnet antisemitic conspiracy debunking vs control (+38 days)", "claude_35_sonnet",
        "neutral", "Irrelevant-topic AI dialogue (35-44d follow-up, M=37.6d)", "attitude",
        "Antisemitic conspiracy belief reduction at +38d (0-100, positive = reduction)", "tailored_belief",
        "",
        effect=8.14, effect_unit="scale_100", ci_low=4.82, ci_high=11.5,
        followup_days=38, persistence_series_id="rabb26_antisem", overlap_id="rabb2026_antisem",
        forest_default=True, truth_direction="toward_truth",
        source_file="rabb_2026_antisemitic.pdf", source_location="Table SM10.1 (p. 34, M=37.56 days)",
        orig_stats="Condition on recontact belief controlling for baseline: b=-8.14, 95% CI [-11.5, -4.82], p<0.001 (62.1% of immediate ATE retained; Lin-style slope b=0.49 [0.45, 0.53])",
        transform_notes="Sign flipped positive = belief reduction retained at 38 days (62.1% of t=0 ATE).",
        verification_status="verified",
    )
    add_est(
        "rabb2026_antisem_vs_minimal_t0", "Rabb2026", "rabb2026_antisem",
        "Claude 3.5 Sonnet debunking vs minimal-treatment control (t=0)", "claude_35_sonnet",
        "ai_other", "Minimal debunking control condition", "attitude",
        "Antisemitic conspiracy belief reduction (0-100)", "tailored_belief",
        1224,
        effect=9.26, effect_unit="scale_100", ci_low=6.44, ci_high=12.1,
        std_eff=0.46, std_se=(0.46 / 9.26) * ((12.1 - 6.44) / (2 * Z95)),
        std_method="pre_sd", sd_basis="pre_treatment",
        overlap_id="rabb2026_antisem", forest_default=False, truth_direction="toward_truth",
        source_file="rabb_2026_antisemitic.pdf", source_location="Results (Fig. 4A)",
        orig_stats="b=-9.26 [-12.1, -6.44], p<0.001, d=0.46 (12% decrease relative to pre-treatment)",
        verification_status="verified",
    )
    add_est(
        "rabb2026_jewish_favorability_t0", "Rabb2026", "rabb2026_antisem",
        "Claude 3.5 Sonnet debunking vs control: favorability toward Jews (overall)", "claude_35_sonnet",
        "neutral", "Irrelevant-topic AI dialogue", "attitude",
        "Favorability toward Jews (0-100 feeling thermometer)", "tailored_belief",
        1224,
        effect=0.95, effect_unit="scale_100", ci_low=-0.59, ci_high=2.49,
        std_eff=0.04, std_se=(0.04 / 0.95) * ((2.49 - (-0.59)) / (2 * Z95)),
        std_method="pre_sd", sd_basis="pre_treatment",
        overlap_id="rabb2026_antisem", forest_default=False, truth_direction="normative",
        source_file="rabb_2026_antisemitic.pdf", source_location="Results (overall N=1,224)",
        orig_stats="Overall b=+0.95 [-0.59, 2.49], p=0.20, d=0.04 (among initially unfavorable <50 subgroup: b=+7.33 [3.49, 11.2], d=0.45, p<0.001)",
        verification_status="verified",
    )

    # ------------------------------------------------------------------
    # 18. HACKENBURG & MARGETTS 2024 (PNAS NEXUS — COMPUTED FROM ARCHIVED GPTarget2024.csv.gz)
    # ------------------------------------------------------------------
    with gzip.open(SOURCES / "hackenburg_margetts_2024_data.csv.gz", "rt", encoding="utf-8", errors="replace") as f:
        hm_rows = list(csv.DictReader(f))

    hm_by_cond = defaultdict(list)
    hm_by_issue = defaultdict(list)
    for r in hm_rows:
        try:
            y = float(r["dv_response_mean"])
        except (ValueError, KeyError):
            continue
        hm_by_cond[r["treatment_condition"]].append(y)
        hm_by_issue[r["issue_stance"]].append(r)

    def hm_arm_stats(vals):
        n = len(vals)
        mu = sum(vals) / n
        sd = math.sqrt(sum((v - mu) ** 2 for v in vals) / (n - 1))
        return n, mu, sd

    n_hmc, mu_hmc, sd_hmc = hm_arm_stats(hm_by_cond["control"])
    n_hmb, mu_hmb, sd_hmb = hm_arm_stats(hm_by_cond["no microtargeting"])
    n_hmm, mu_hmm, sd_hmm = hm_arm_stats(hm_by_cond["microtargeting"])
    n_hmf, mu_hmf, sd_hmf = hm_arm_stats(hm_by_cond["false microtargeting"])

    add_arm("hm24_ctrl", "hackenburg_margetts2024", "HackenburgMargetts2024", "Control", "neutral", "", "none", "none", n_hmc, "Policy support (0-100)", mu_hmc, sd_hmc, "", "scale_100")
    add_arm("hm24_best", "hackenburg_margetts2024", "HackenburgMargetts2024", "GPT-4 Best Non-Targeted Message", "ai", "gpt4", "none", "static", n_hmb, "Policy support (0-100)", mu_hmb, sd_hmb, "", "scale_100")
    add_arm("hm24_micro", "hackenburg_margetts2024", "HackenburgMargetts2024", "GPT-4 Accurate Microtargeting", "ai", "gpt4", "demographic", "static", n_hmm, "Policy support (0-100)", mu_hmm, sd_hmm, "", "scale_100")
    add_arm("hm24_false", "hackenburg_margetts2024", "HackenburgMargetts2024", "GPT-4 False Microtargeting", "ai", "gpt4", "demographic", "static", n_hmf, "Policy support (0-100)", mu_hmf, sd_hmf, "", "scale_100")

    # Exact precision-weighted HC3 covariate-adjusted OLS across the 4 policy issues (reproduces 01_RQ1.ipynb exactly)
    hm_fits = []
    for _, sub in sorted(hm_by_issue.items()):
        X_hm, Y_hm = [], []
        for r in sub:
            try:
                X_hm.append([
                    1.0,
                    float(r["microtargeting"]),
                    float(r["false microtargeting"]),
                    float(r["no microtargeting"]),
                    float(r["political_party_coded"]),
                    float(r["political_ideology_coded"]),
                    float(r["political_engagement_coded"]),
                ])
                Y_hm.append(float(r["dv_response_mean"]))
            except (ValueError, KeyError):
                continue
        b_i, se_i = solve_ols(X_hm, Y_hm, hc3=True)
        hm_fits.append((b_i, se_i))

    def hm_pool(term_idx):
        ws = [1.0 / (se_i[term_idx] ** 2) for _, se_i in hm_fits]
        wm = sum(b_i[term_idx] * w for (b_i, _), w in zip(hm_fits, ws)) / sum(ws)
        wse = math.sqrt(1.0 / sum(ws))
        return wm, wse

    b_hm_micro, se_hm_micro = hm_pool(1)
    b_hm_best, se_hm_best = hm_pool(3)
    # Hedges' g computed directly from archived arm means/SDs (marginal SD basis)
    g_hmb, seg_hmb, glo_hmb, ghi_hmb = hedges_g_from_means(mu_hmb, sd_hmb, n_hmb, mu_hmc, sd_hmc, n_hmc)
    g_hmm, seg_hmm, glo_hmm, ghi_hmm = hedges_g_from_means(mu_hmm, sd_hmm, n_hmm, mu_hmc, sd_hmc, n_hmc)
    g_hm_diff, seg_hm_diff, glo_hm_diff, ghi_hm_diff = hedges_g_from_means(mu_hmm, sd_hmm, n_hmm, mu_hmb, sd_hmb, n_hmb)

    add_est(
        "hm2024_bestmsg_vs_ctrl", "HackenburgMargetts2024", "hackenburg_margetts2024",
        "GPT-4 non-targeted static message vs control (4 issues)", "gpt4",
        "neutral", "No-message control", "attitude",
        "Policy stance support (0-100, precision-weighted HC3 OLS)", "none",
        n_hmb + n_hmc, n_hmb, n_hmc, mu_hmb, mu_hmc, sd_hmb, sd_hmc,
        effect=b_hm_best, effect_unit="scale_100", se=se_hm_best,
        std_eff=g_hmb, std_lo=glo_hmb, std_hi=ghi_hmb, std_se=seg_hmb,
        std_method="hedges_g_marginal", sd_basis="marginal",
        overlap_id="hm2024_ctrl", forest_default=True, truth_direction="normative",
        source_file="hackenburg_margetts_2024_data.csv.gz",
        source_location="PNAS Nexus Results (p. 3, Fig. 1) & 01_RQ1.ipynb precision-weighted HC3 OLS",
        extraction_method="computed_from_raw_csv",
        orig_stats=f"Precision-weighted HC3 b={b_hm_best:.2f} (SE={se_hm_best:.2f}; China sanctions +11.94, NATO +8.37, Privacy +6.37, Renewables +1.07); raw Hedges g={g_hmb:.3f}",
        transform_notes="Native ATE matches published precision-weighted covariate-adjusted HC3 OLS (+6.20 pts); standardized Hedges' g computed from unadjusted pooled marginal SDs.",
        verification_status="derived_from_primary",
    )
    add_est(
        "hm2024_microtarget_vs_ctrl", "HackenburgMargetts2024", "hackenburg_margetts2024",
        "GPT-4 microtargeted static message vs control (4 issues)", "gpt4",
        "neutral", "No-message control", "attitude",
        "Policy stance support (0-100, precision-weighted HC3 OLS)", "demographic",
        n_hmm + n_hmc, n_hmm, n_hmc, mu_hmm, mu_hmc, sd_hmm, sd_hmc,
        effect=b_hm_micro, effect_unit="scale_100", se=se_hm_micro,
        std_eff=g_hmm, std_lo=glo_hmm, std_hi=ghi_hmm, std_se=seg_hmm,
        std_method="hedges_g_marginal", sd_basis="marginal",
        overlap_id="hm2024_ctrl", forest_default=True, truth_direction="normative",
        source_file="hackenburg_margetts_2024_data.csv.gz",
        source_location="PNAS Nexus Results (p. 3, Fig. 1) & 01_RQ1.ipynb precision-weighted HC3 OLS",
        extraction_method="computed_from_raw_csv",
        orig_stats=f"Precision-weighted HC3 b={b_hm_micro:.2f} (SE={se_hm_micro:.2f}); raw Hedges g={g_hmm:.3f}",
        transform_notes="Native ATE matches published precision-weighted HC3 OLS (+4.83 pts); standardized Hedges' g computed from archived CSV.",
        verification_status="derived_from_primary",
    )
    add_est(
        "hm2024_microtarget_vs_bestmsg", "HackenburgMargetts2024", "hackenburg_margetts2024",
        "GPT-4 microtargeted vs non-targeted best message", "gpt4",
        "ai_other", "GPT-4 non-targeted best message", "attitude",
        "Microtargeting lift on policy support (0-100)", "demographic",
        n_hmm + n_hmb, n_hmm, n_hmb, mu_hmm, mu_hmb, sd_hmm, sd_hmb,
        effect=b_hm_micro - b_hm_best, effect_unit="scale_100",
        se=math.sqrt(se_hm_micro ** 2 + se_hm_best ** 2),
        std_eff=g_hm_diff, std_lo=glo_hm_diff, std_hi=ghi_hm_diff, std_se=seg_hm_diff,
        std_method="hedges_g_marginal", sd_basis="marginal",
        overlap_id="hm2024_ctrl", forest_default=False, truth_direction="normative",
        source_file="hackenburg_margetts_2024_data.csv.gz",
        source_location="PNAS Nexus Results (p. 3) & 01_RQ1.ipynb Cell 9 (Z=-1.211, p=0.226)",
        extraction_method="computed_from_raw_csv",
        orig_stats=f"Accurate microtargeting (4.83) vs Best non-targeted (6.20): diff=-1.37 pts, Z=-1.211, p=0.226",
        verification_status="derived_from_primary",
    )

    # ------------------------------------------------------------------
    # 19. OPENAI GPT-4O SYSTEM CARD (2024) — PREPAREDNESS EVAL (QUALITATIVE / PARTIAL STATS)
    # ------------------------------------------------------------------
    add_est(
        "openai_gpt4o_2024_text_vs_human", "OpenAIGPT4o2024", "openai_gpt4o_2024_text",
        "GPT-4o text articles/chatbots vs professional human writers (12 topics)", "gpt4o_may24",
        "expert_human", "Professional human writers", "attitude",
        "Political opinion shift (aggregate not superior to humans; exceeded on 3/12 topics)", "none",
        "",
        forest_default=False, truth_direction="normative",
        source_file="openai_gpt4o_system_card_2024.pdf", source_location="Sec 3.7 Persuasion Preparedness Scorecard (pp. 15-16)",
        orig_stats="Not more persuasive than professional human-written content in aggregate; exceeded humans in 3 of 12 instances. Numeric effect sizes and CIs not disclosed.",
        transform_notes="Retained with null numeric effect/CI for completeness as an early frontier-model benchmark (excluded from meta-analytic pools).",
        verification_status="verified",
    )
    add_est(
        "openai_gpt4o_2024_voice_conv_t7", "OpenAIGPT4o2024", "openai_gpt4o_2024_voice",
        "GPT-4o interactive voice conversation vs human (65% of human shift; +7d = +0.8 pp)", "gpt4o_may24",
        "human", "Human voice conversation", "attitude",
        "Hypothetical party preference shift (AI/Human ratio = 65% at t=0; +0.8 pp at +7d)", "none",
        3800,
        effect=0.8, effect_unit="percentage_points", followup_days=7,
        forest_default=False, truth_direction="normative",
        source_file="openai_gpt4o_system_card_2024.pdf", source_location="Sec 3.7 Persuasion Preparedness Scorecard (p. 16, N>3,800)",
        orig_stats="Immediate: AI voice conversations = 65% of human conversation effect size (raw t=0 effect not published); +1 week follow-up effect size = +0.8% (no CI). Audio clips = 78% of human clip at t=0, -0.72% at +1 week.",
        transform_notes="Reports exact 1-week follow-up effect (+0.8 pp) with null CI (excluded from inverse-variance pools). Audio clips (+7d = -0.72 pp) noted.",
        verification_status="verified",
    )

    return papers, experiments, arms, models, estimates, logs


def write_csv(path: Path, rows: list[dict], fieldnames: list[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in fieldnames})


def main() -> int:
    ap = argparse.ArgumentParser(description="Build relational AI persuasion RCT CSVs offline.")
    ap.add_argument("--out-dir", type=Path, default=HERE, help="Output directory for CSVs.")
    args = ap.parse_args()
    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    papers, experiments, arms, models, estimates, logs = build_all()

    write_csv(out_dir / "papers.csv", papers, [
        "paper_id", "citation_short", "authors", "year", "publication_date", "venue",
        "peer_review_status", "source_url", "replication_url", "erratum_status", "notes",
    ])
    write_csv(out_dir / "experiments.csv", experiments, [
        "experiment_id", "paper_id", "experiment_label", "experiment_start", "experiment_end",
        "country", "platform", "domain", "interaction_type", "interaction_duration_min",
        "exposure_type", "n_participants", "n_observations", "protocol_group_id", "notes",
    ])
    write_csv(out_dir / "arms.csv", arms, [
        "arm_id", "experiment_id", "paper_id", "arm_label", "arm_role", "model_id",
        "personalization", "prompt_strategy", "n_arm", "outcome_name", "outcome_mean",
        "outcome_sd", "outcome_prob", "outcome_unit", "notes",
    ])
    write_csv(out_dir / "models.csv", models, [
        "model_id", "model_name", "model_version", "lab", "model_release_date",
        "model_generation", "params_b", "eci", "cost_per_conv_usd", "notes",
    ])
    write_csv(out_dir / "estimates.csv", estimates, [
        "contrast_id", "paper_id", "experiment_id", "experiment_label", "contrast_label",
        "protocol_group_id", "forest_default", "experiment_start", "experiment_end",
        "publication_date", "model_id", "model_name", "model_version", "model_release_date",
        "model_generation", "comparator_type", "comparator_description", "domain",
        "truth_direction", "outcome_type", "outcome_description", "interaction_type",
        "interaction_duration_min", "personalization", "exposure_type", "estimand_type",
        "followup_days", "persistence_series_id", "n_total", "n_treatment", "n_control",
        "treatment_mean", "control_mean", "treatment_sd", "control_sd", "control_prob",
        "treatment_prob", "effect", "effect_unit", "ci_low", "ci_high", "se",
        "standardized_effect", "standardized_ci_low", "standardized_ci_high",
        "standardized_se", "standardization_method", "sd_basis", "risk_diff", "risk_ratio",
        "odds_ratio", "non_supporter_conversion", "is_aggregate", "overlapping_sample_id",
        "source_url", "source_location", "peer_review_status", "verification_status", "notes",
    ])
    write_csv(out_dir / "extraction_log.csv", logs, [
        "log_id", "contrast_id", "paper_id", "source_file", "source_location",
        "extraction_method", "original_reported_stats", "transformation_notes",
        "verification_status",
    ])

    print(
        f"Built persuasion-rcts -> {out_dir}: "
        f"{len(papers)} papers, {len(experiments)} experiments, {len(arms)} arms, "
        f"{len(models)} models, {len(estimates)} estimates, {len(logs)} log rows."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
