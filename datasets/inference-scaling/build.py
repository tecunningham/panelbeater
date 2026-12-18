#!/usr/bin/env python3
"""Offline deterministic build for /datasets/inference-scaling/.

Published results on how outcomes scale with inference spent on one task through
many agents ("swarms"), compared where the source allows with the same spend as
independent attempts or one long run. Each *result* is one chart-sized comparison;
each *point* belongs to a series within a result.

Inputs under sources/:
  epoch_inference_scaling_research_math.html  Epoch AI article (quotes, checks)
  epoch_frontiermath_erdos_runs.csv           one row per run, compiled by
                                              compile_epoch_runs.py from Epoch's
                                              LeanOpenProblems-results repository
  anthropic_scaling_agents.html               Anthropic Institute report page; the
                                              labelled chart values are read from
                                              the SVG aria-labels
  metr_swarm_team_size.json                   METR chart data (Data Figure 61)
  openai_gpt-5-6.html                         OpenAI page; chart data read from the
                                              embedded Vega-Lite specs
  paradigm3_runs.csv                          Paradigm 3 per-run data
  transcribed_points.csv                      hand transcription (arXiv 2609.21032)
  artificial_analysis_leaderboard_models.csv  Artificial Analysis LLM leaderboard: one row
                                              per model setting with an Intelligence Index
                                              (read from the page's embedded model list)

Writes results.csv (one row per result) and points.csv (one row per point).
`basis` on each point is "published" (a number the source prints or embeds as
chart data) or "derived" (computed here from the publisher's per-run file).
Stdlib only.
"""

from __future__ import annotations

import argparse
import csv
import html
import json
import re
from collections import defaultdict
from math import comb
from pathlib import Path
from statistics import mean

HERE = Path(__file__).resolve().parent
SRC = HERE / "sources"

RESULT_COLS = ["result_id", "group", "publisher", "title", "benchmark", "source_title", "source_url", "pub_date",
               "x_label", "x_scale", "x_kind", "y_label", "y_format", "caption", "caveat"]
POINT_COLS = ["result_id", "series", "kind", "mark", "lab", "model", "x", "y", "runs", "basis", "note"]

results: list[dict] = []
points: list[dict] = []


def result(**kw) -> str:
    # what the x-axis measures; the dashboard puts "agents" and "time" charts on Swarm Scaling,
    # "spend" and "tokens" charts on Inference Scaling
    xl = kw["x_label"].lower()
    kw["x_kind"] = ("agents" if xl.startswith("agents") else "time" if "hours" in xl
                    else "tokens" if "tokens" in xl else "spend" if "usd" in xl else None)
    assert kw["x_kind"], kw["x_label"]
    results.append(kw)
    return kw["result_id"]


def point(rid, series, kind, mark, lab, model, x, y, runs="", basis="published", note=""):
    points.append(dict(result_id=rid, series=series, kind=kind, mark=mark, lab=lab, model=model,
                       x=repr(round(float(x), 4)), y=repr(round(float(y), 4)), runs=runs, basis=basis, note=note))


def read_csv(name: str) -> list[dict]:
    with open(SRC / name, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def page_text(name: str) -> str:
    raw = (SRC / name).read_text(encoding="utf-8")
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", raw)))


def require(text: str, *quotes: str) -> None:
    for q in quotes:
        assert q in text, f"quote not found in archived source: {q!r}"


# --------------------------------------------------------------------------------------
# Epoch AI: FrontierMath Erdős, 32x the default budget spent three ways
# --------------------------------------------------------------------------------------
def build_epoch() -> None:
    src = dict(group="Epoch AI", publisher="Epoch AI",
               source_title="Testing the limits of inference scaling for research mathematics",
               source_url="https://epoch.ai/publications/inference-scaling-research-mathematics", pub_date="2026-12-16",
               benchmark="FrontierMath Erdős (68 open Erdős problems, proofs checked in Lean)")
    text = page_text("epoch_inference_scaling_research_math.html")
    require(text,
            "With GPT-6.2 Astra, the swarm solved 25% of problems, and the long trajectory 21%",
            "With GPT-6 Astra, the swarm solved 7% and the long trajectory 9%",
            "When x is a whole number of attempt limits, it equals the expected share of problems solved by that many attempts.",
            "This is not the same as what runs given a cost limit of x would have done.")
    runs = defaultdict(list)
    for r in read_csv("epoch_frontiermath_erdos_runs.csv"):
        runs[r["experiment"]].append(r)
    problem = lambda r: re.sub(r"_epoch\d+$", "", r["conjecture"])
    # GPT-6.2 Astra was metered at GPT-6 Astra prices before release; Epoch plots it at release prices.
    cost_col = {"GPT-6 Astra": "total_cost_logged", "GPT-6.2 Astra": "cost_recomputed_gpt62_release_prices"}
    exp = {"GPT-6 Astra": "bloom68-gpt6astra-", "GPT-6.2 Astra": "bloom68-gpt62astra-"}

    def solved_curve(rid, model, name, series, kind):
        rs = runs[exp[model] + name]
        assert len({problem(r) for r in rs}) == 68 and len(rs) == 68
        solved = sorted(float(r[cost_col[model]]) for r in rs if r["accepted"] == "1")
        for i, c in enumerate(solved, 1):
            point(rid, series, kind, "step", "OpenAI", model, c, 100 * i / 68, runs=68, basis="derived",
                  note="spend at which the run solved its problem; cumulative share of 68 problems")
        last = max(float(r[cost_col[model]]) for r in rs)
        point(rid, series, kind, "step", "OpenAI", model, last, 100 * len(solved) / 68, runs=68, basis="derived",
              note="largest spend of any run; final share solved")
        return solved

    def best_of_k(rid, model, name, series, kind, per_problem, kmax):
        rs = runs[exp[model] + name]
        per = defaultdict(list)
        for r in rs:
            per[problem(r)].append(int(r["accepted"]))
        assert len(per) == 68 and all(len(v) == per_problem for v in per.values())
        unit = mean(float(r[cost_col[model]]) for r in rs)  # mean spend of one run
        for k in range(1, kmax + 1):
            y = 100 * mean(1 - comb(per_problem - sum(v), k) / comb(per_problem, k) for v in per.values())
            point(rid, series, kind, "line", "OpenAI", model, k * unit, y, runs=len(rs), basis="derived",
                  note=f"expected share solved by at least one of k={k} runs; x = k x mean spend of one run (${unit:.0f})")

    checks = {"GPT-6.2 Astra": (14, 17), "GPT-6 Astra": (6, 5)}  # long trajectory, 32-swarm: 21% / 25%, 9% / 7%
    for model, slug in (("GPT-6.2 Astra", "gpt62"), ("GPT-6 Astra", "gpt6")):
        rid = result(result_id=f"epoch-erdos-{slug}", title=f"FrontierMath Erdős — {model}, three ways to spend 32× the budget",
                     x_label="Spend per problem (USD" + (", release prices" if slug == "gpt62" else "") + ", log scale)", x_scale="log",
                     y_label="Share of 68 problems solved", y_format="pct",
                     caption="Epoch gave each problem 32 times the default $300 budget, spent as 32 independent attempts, one long trajectory, or one 32-member leaderless swarm"
                             + (" (plus repeated 4- and 16-member swarms)." if slug == "gpt62" else ".")
                             + " Step lines show what a run given the full limit had solved by the time it had spent x; smooth lines are the expected share solved by the best of k runs.",
                     caveat="Curves are rebuilt here from Epoch’s per-run files, since the article’s figures have no data download; they match the article’s headline shares. Each long trajectory and 32-swarm ran once per problem. "
                            + ("GPT-6.2 Astra was metered at GPT-6 Astra prices before release and is shown at release prices, as in the article." if slug == "gpt62" else "With so few problems solved, differences between methods are within noise."),
                     **src)
        best_of_k(rid, model, "attempts", "Independent attempts (best of k)", "independent", 32, 32)
        if slug == "gpt62":
            best_of_k(rid, model, "swarm4", "4-member swarms (best of k)", "swarm", 14, 8)
            best_of_k(rid, model, "swarm16", "16-member swarms (best of k)", "swarm", 2, 2)
        lt = solved_curve(rid, model, "long-trajectory", "One long trajectory", "single")
        sw = solved_curve(rid, model, "swarm32", "32-member swarm", "swarm")
        assert (len(lt), len(sw)) == checks[model], (model, len(lt), len(sw))
        if slug == "gpt62":
            require(text, "$1,076 for GPT-6.2 Astra", "long trajectory had solved 12% of problems")
            assert sum(c <= 1076 for c in lt) == 8  # 12% of 68

    rid = result(result_id="epoch-erdos-swarm-size", title="FrontierMath Erdős — GPT-6.2 Astra, by swarm size",
                 x_label="Agents in the swarm (log scale; same budget per member)", x_scale="log",
                 y_label="Share of runs that solved their problem", y_format="pct",
                 caption="One run of an N-member leaderless swarm, with the same metered budget per member ($300), so total spend grows with N. N = 1 is a single independent attempt.",
                 caveat="Computed here from Epoch’s per-run files: accepted runs ÷ runs at each size (2,176, 952, 136 and 68 runs). Budget per member was not varied.", **src)
    for name, n in (("attempts", 1), ("swarm4", 4), ("swarm16", 16), ("swarm32", 32)):
        rs = runs[exp["GPT-6.2 Astra"] + name]
        point(rid, "Leaderless swarm", "swarm", "line", "OpenAI", "GPT-6.2 Astra", n,
              100 * sum(int(r["accepted"]) for r in rs) / len(rs), runs=len(rs), basis="derived")


# --------------------------------------------------------------------------------------
# Anthropic Institute: labelled values on the report's charts
# --------------------------------------------------------------------------------------
def build_anthropic() -> None:
    src = dict(group="Anthropic", publisher="Anthropic (The Anthropic Institute)",
               source_title="Evidence from scaling agents at Anthropic",
               source_url="https://www.anthropic.com/institute/scaling-agents", pub_date="2026-12-15")
    raw = (SRC / "anthropic_scaling_agents.html").read_text(encoding="utf-8")
    charts = defaultdict(list)  # chart aria-label -> list (one per chart) of point labels
    for m in re.finditer(r'<svg class="_3ia3wq_svg"[^>]*aria-label="([^"]*)"', raw):
        body = raw[m.end():raw.find("</svg>", m.end())]
        charts[html.unescape(m.group(1))].append([html.unescape(x) for x in re.findall(r'aria-label="([^"]*)"', body)])
    text = page_text("anthropic_scaling_agents.html")
    internal = "Internal tests, self-reported. Only the values labelled on the report’s chart are available, not the full lines."

    require(text, "Each team ran for three hours.")
    rid = result(result_id="anthropic-training-step", title="Speeding up a model training step, by team size",
                 benchmark="Speed up one model training step (controlled test modelled on AI R&D)",
                 x_label="Agents in the team (log scale)", x_scale="log", y_label="Speedup of the training step after 3 hours (×)", y_format="times",
                 caption="Teams of 1 to 30 Claude Mythos 5 agents each ran for three hours; separate markers show four-agent teams on three Opus generations.",
                 caveat=internal + " Wall-clock time is fixed, so agent-hours grow with team size.", **src)
    for lab in charts["Speedup of the training step"][0]:
        m = re.fullmatch(r"(\d+) agents?: ([\d.]+) 3", lab)
        point(rid, "Claude Mythos 5 teams", "swarm", "line", "Anthropic", "Claude Mythos 5", m.group(1), m.group(2), note=f'chart label "{lab}"')
    for lab in charts["Speedup of the training step, team of four agents"][0]:
        m = re.fullmatch(r"(Claude .+): ([\d.]+) 3", lab)
        point(rid, f"{m.group(1)}, team of four", "swarm", "dots", "Anthropic", m.group(1), 4, m.group(2), note=f'chart label "{lab}"')

    require(text, "Each team ran for 18 hours.")
    rid = result(result_id="anthropic-antibody", title="Antibody design score, by team size",
                 benchmark="Antibody design test (predicted binding, averaged over targets)",
                 x_label="Agents in the team (log scale)", x_scale="log", y_label="Antibody design score", y_format="num",
                 caption="Teams of 10, 30 and 100 agents on an internal research model, read at 6, 12 and 18 hours.",
                 caveat=internal + " The model is unnamed.", **src)
    for lab in charts["Antibody design score"][0]:
        m = re.fullmatch(r"(\d+) agents: ([\d.]+) (\d+)", lab)
        point(rid, f"After {m.group(3)} hours", "swarm", "line", "Anthropic", "Internal research model", m.group(1), m.group(2), note=f'chart label "{lab}"')

    require(text, "Each team ran for 30 minutes.")
    rid = result(result_id="anthropic-microscope", title="Microscope observations in 30 minutes, by team size",
                 benchmark="Microscope observation test (physical device control)",
                 x_label="Agents in the team (log scale)", x_scale="log", y_label="Observations made in 30 minutes (mean)", y_format="num",
                 caption="Teams of 1 to 32 Claude Opus 5.5 agents sharing one or two physical microscopes.",
                 caveat=internal + " With one microscope the device, not the agents, becomes the bottleneck.", **src)
    for title, series in (("Observations, 1 microscope", "1 microscope"), ("Observations, 2 microscopes", "2 microscopes")):
        for lab in charts[title][0]:
            m = re.fullmatch(r"(\d+): ([\d.]+) (\d+)", lab)
            if m.group(3) == "30":
                point(rid, series, "swarm", "line", "Anthropic", "Claude Opus 5.5", m.group(1), m.group(2), note=f'chart label "{lab}" in "{title}"')

    require(text, "averaged over 14 internal tests on Claude Fable 5.2")
    a, b = charts["Share of a 100-agent team’s final score"]
    for rid, labs, xl, pat, cap in (
        ("anthropic-14-tests-tokens", b, "Output tokens used (% of the 100-agent team’s total)", r"(\d+) agents: (\d+)% ([\d.]+)%",
         "Output tokens each team had used when it reached 50%, 95% and its final share of the 100-agent team’s final score."),
        ("anthropic-14-tests-hours", a, "Elapsed hours (log scale)", r"(\d+) agents: (\d+)% ([\d.]+)",
         "Hours each team took to reach 50%, 95% and its final share of the 100-agent team’s final score."),
    ):
        result(result_id=rid, title="14 internal tests — score reached against " + ("elapsed hours" if "hours" in rid else "output tokens") + ", teams of 10, 30 and 100",
               benchmark="14 internal tests (AI R&D, engineering, mathematics, science), average",
               x_label=xl, x_scale="log" if "hours" in rid else "linear", y_label="Share of the 100-agent team’s final score", y_format="pct",
               caption=cap + " Claude Fable 5.2; the teams ran for 180, 60 and 18 hours, the same total agent-hours.",
               caveat=internal + " The y-axis is relative to the 100-agent team, not an absolute score.", **src)
        for lab in labs:
            m = re.fullmatch(pat, lab)
            point(rid, f"{m.group(1)} agents", "swarm", "line", "Anthropic", "Claude Fable 5.2", m.group(3), m.group(2), note=f'chart label "{lab}"')


# --------------------------------------------------------------------------------------
# METR: swarms against the best of n independent agents
# --------------------------------------------------------------------------------------
def build_metr() -> None:
    j = json.loads((SRC / "metr_swarm_team_size.json").read_text(encoding="utf-8"))
    assert j["title"] == "Swarms against the best of k independents, by swarm size"
    lab = lambda m: "OpenAI" if m.startswith("GPT") else "Anthropic"
    seen = {}
    for p in j["panels"]:
        for t in p["tables"]:
            for r in t["rows"]:
                rid = "metr-" + re.sub(r"[^a-z0-9]+", "-", r["task"].lower()).strip("-")
                if rid not in seen:
                    seen[rid] = result(
                        result_id=rid, group="METR", publisher="METR", title=f"{r['task']} — swarm against best of n independents",
                        benchmark=r["task"], source_title="Q4 2026 capability update, Appendix J: Swarm experiments",
                        source_url="https://metr.org/blog/2026-11-20-q4-2026-capability-update/#swarm-experiments", pub_date="2026-11-20",
                        x_label="Agents (log scale)", x_scale="log", y_label=p["y"]["label"], y_format="num",
                        caption="Dots are single runs of a leaderless swarm on a shared message board; lines are the same model’s best-of-n score over n independent agents.",
                        caveat="METR calls these data noisy: most swarm sizes are a single run, and team size and sample count were not varied systematically.")
                if t["name"] == "best of n independents":
                    point(rid, f"{r['model']}, best of n independent", "independent", "line", lab(r["model"]), r["model"], r["n"], r["best_of_n_score"])
                else:
                    assert t["name"] == "swarm runs"
                    point(rid, f"{r['model']}, swarm", "swarm", "dots", lab(r["model"]), r["model"], r["team_size"], r["score"], runs=1, note=f"run {r['run']}")


# --------------------------------------------------------------------------------------
# OpenAI: GPT-5.6 Sol with 1, 4 and 16 agents across reasoning efforts
# --------------------------------------------------------------------------------------
def build_openai() -> None:
    raw = (SRC / "openai_gpt-5-6.html").read_text(encoding="utf-8")
    seen = set()
    for m in re.finditer(r'\\"vegaLiteSpec\\":\{', raw):
        seg = raw[m.end():m.end() + 400000]
        t = re.search(r'\\"title\\":\{\\"text\\":\\"(.*?)\\"', seg)
        d = re.search(r'\\"data\\":\{\\"values\\":\[', seg)
        if not t or not d or "(Multi-Agent)" not in t.group(1):
            continue
        i = d.end() - 1
        depth = 0
        for k in range(i, len(seg)):
            depth += {"[": 1, "]": -1}.get(seg[k], 0)
            if depth == 0:
                break
        vals = json.loads(seg[i:k + 1].replace('\\"', '"').replace("\\\\", "\\"))
        bench = t.group(1).replace(" (Multi-Agent)", "")
        key = (bench, json.dumps(vals, sort_keys=True))
        if key in seen:
            continue
        seen.add(key)
        rid = "openai-gpt56-" + re.sub(r"[^a-z0-9]+", "-", bench.lower()).strip("-")
        if not any(r["result_id"] == rid for r in results):
            result(result_id=rid, group="OpenAI", publisher="OpenAI", title=f"{bench} — GPT-5.6 Sol with 1, 4 and 16 agents",
                   benchmark=bench, source_title="GPT-5.6: Frontier intelligence that scales with your ambition",
                   source_url="https://openai.com/index/gpt-5-6/", pub_date="2026-07-09",
                   x_label="Estimated API cost per task (USD, log scale)", x_scale="log", y_label="Benchmark score", y_format="share",
                   caption="Each line is one agent count in Codex’s multi-agent mode; points along a line are reasoning efforts from low to max.",
                   caveat="Cost is OpenAI’s simulated estimate and includes all agents’ tokens. Agent counts are not compute-matched: at the same effort, more agents spend more.")
        for v in vals:
            if v.get("x_metric") != "api_cost_usd" or not v["model"].startswith("GPT-5.6 Sol · "):
                continue
            n = v["model"].split(" · ")[1]
            point(rid, n, "single" if n == "1 agent" else "swarm", "line", "OpenAI", "GPT-5.6 Sol", v["x_value"], v["score"],
                  note=f"reasoning effort {v['juice_level']}")
    assert len(seen) == 3, len(seen)  # BrowseComp, SEC-Bench Pro, Terminal-Bench 2.1


# --------------------------------------------------------------------------------------
# Paradigm 3: git-to-zig, teams against a single agent at matched token budgets
# --------------------------------------------------------------------------------------
def build_paradigm3() -> None:
    src = dict(group="Independent replications", publisher="Paradigm 3", benchmark="git-to-zig (FrontierSWE v2): reimplement git in Zig",
               source_title="Swarms do not yet raise the roof", source_url="https://www.paradigm3.org/research/swarms", pub_date="2026-11-24")
    text = page_text("paradigm3_swarms.html")
    require(text, "Percentage of git’s tests passed")
    names = {"opus": ("Claude Opus 5.5", "Anthropic"), "sonnet": ("Claude Sonnet 5.5", "Anthropic"),
             "sol": ("GPT-6.1 Sol", "OpenAI"), "terra": ("GPT-6.1 Terra", "OpenAI")}
    cell = defaultdict(list)
    for r in read_csv("paradigm3_runs.csv"):
        if r["counted"] == "1" and r["final"] and r["task"] == "gitzig" and r["part"] in ("main", "teams-16-32") and r["model"] in names:
            cell[(r["model"], r["setup_name"], float(r["budget_M"]), int(r["team_size"]))].append(float(r["final"]))
    caveat = "Means of the per-run final scores in Paradigm 3’s data file, mostly 3 runs per configuration (10 for some GPT-6.1 cells). One task; budgets are in weighted tokens."

    rid = result(result_id="paradigm3-gitzig-team-size", title="git-to-zig — team size at a fixed 8M-token budget",
                 x_label="Agents sharing the budget (log scale)", x_scale="log", y_label="Share of git’s tests passed", y_format="pct",
                 caption="A single agent and self-organized teams of 2, 4 and 8, all given the same total budget of 8M weighted tokens.", caveat=caveat, **src)
    for m, (name, lab) in names.items():
        for size in (1, 2, 4, 8):
            v = cell[(m, "Single agent" if size == 1 else "Self-organized teams", 8.0, size)]
            point(rid, name, "single" if size == 1 else "swarm", "line", lab, name, size, mean(v), runs=len(v), basis="derived")

    rid = result(result_id="paradigm3-gitzig-terra-32m", title="git-to-zig — GPT-6.1 Terra teams up to 32 at a fixed 32M-token budget",
                 x_label="Agents sharing the budget (log scale)", x_scale="log", y_label="Share of git’s tests passed", y_format="pct",
                 caption="A single agent and self-organized teams of 2 to 32, all given the same total budget of 32M weighted tokens.", caveat=caveat, **src)
    for size in (1, 2, 4, 8, 16, 32):
        v = cell[("terra", "Single agent" if size == 1 else "Self-organized teams", 32.0, size)]
        point(rid, "GPT-6.1 Terra", "single" if size == 1 else "swarm", "line", "OpenAI", "GPT-6.1 Terra", size, mean(v), runs=len(v), basis="derived")

    rid = result(result_id="paradigm3-gitzig-budget", title="git-to-zig — score against token budget, single agent and teams of 8",
                 x_label="Total budget (million weighted tokens, log scale)", x_scale="log", y_label="Share of git’s tests passed", y_format="pct",
                 caption="The same task at 2M, 8M and 32M weighted tokens: one agent (dotted) and a self-organized team of 8 (solid) where it was run.", caveat=caveat, **src)
    for m, (name, lab) in names.items():
        for setup, size, series, kind in (("Single agent", 1, f"{name}, single agent", "single"), ("Self-organized teams", 8, f"{name}, team of 8", "swarm")):
            for budget in (2.0, 8.0, 32.0):
                v = cell.get((m, setup, budget, size))
                if v:
                    point(rid, series, kind, "line", lab, name, budget, mean(v), runs=len(v), basis="derived")


# --------------------------------------------------------------------------------------
# Artificial Analysis: Intelligence Index against cost per task, one model at several settings
# --------------------------------------------------------------------------------------
AA_EFFORT = ["Minimal", "Low", "Medium", "High", "Xhigh", "Max"]
AA_CARDS = [("anthropic", "Anthropic", "Claude models"), ("openai", "OpenAI", "GPT models"),
            ("google", "Google", "Gemini models"), ("other", None, "other labs’ models")]


def build_artificial_analysis() -> None:
    by_release: dict[str, list[dict]] = defaultdict(list)
    for r in read_csv("artificial_analysis_leaderboard_models.csv"):
        # non-reasoning is a different mode, not a point on the effort ladder, so it stays off the lines
        if r["cost_per_task_usd"] and float(r["cost_per_task_usd"]) > 0 and r["setting"] != "Non-reasoning":
            by_release[r["release"]].append(r)
    sweeps = {k: v for k, v in by_release.items() if len(v) > 1}
    assert len(sweeps) == 15 and sum(map(len, sweeps.values())) == 60, (len(sweeps), sum(map(len, sweeps.values())))
    named = {c[1] for c in AA_CARDS}
    for key, creator, what in AA_CARDS:
        rid = f"aa-intelligence-index-{key}"
        result(result_id=rid, group="Artificial Analysis", publisher="Artificial Analysis",
               title=f"Intelligence Index — {what} at each reasoning setting",
               benchmark="Artificial Analysis Intelligence Index (composite of Artificial Analysis’s evaluations, 0–100)",
               source_title="LLM Leaderboard", source_url="https://artificialanalysis.ai/leaderboards/models", pub_date="2026-12-18",
               x_label="Cost per Intelligence Index task (USD, log scale)", x_scale="log",
               y_label="Artificial Analysis Intelligence Index", y_format="index",
               caption="Each line is one model; points along it are the reasoning settings Artificial Analysis ran, from low to max.",
               caveat="Data: Artificial Analysis (artificialanalysis.ai), read from its leaderboard on 2026-12-18; a snapshot that the publisher revises. Cost per task is its weighted average cost of one index task at list prices. Only models with two or more costed reasoning settings are shown; non-reasoning modes are left out.")
        for release, rows in sweeps.items():
            if (rows[0]["creator"] != creator) if creator else (rows[0]["creator"] in named):
                continue
            for r in sorted(rows, key=lambda r: AA_EFFORT.index(r["setting"].split(",")[0])):
                point(rid, release, "single", "line", r["creator"], release, r["cost_per_task_usd"], r["intelligence_index"],
                      note=f'setting: {r["setting"].split(",")[0].lower()}; time per task {float(r["time_per_task_s"]) / 60:.1f} min')


# --------------------------------------------------------------------------------------
# Hand-transcribed table values
# --------------------------------------------------------------------------------------
def build_transcribed() -> None:
    result(result_id="park-arc-agi-3", group="Independent replications", publisher="Park et al. (arXiv 2609.21032)",
           title="ARC-AGI-3 — communicating team against best of k independent agents", benchmark="ARC-AGI-3 (public set, 25 games)",
           source_title="Scaling Discovery through Test-Time Communication", source_url="https://arxiv.org/abs/2609.21032", pub_date="2026-09-17",
           x_label="Agents (log scale; same resources per agent)", x_scale="log", y_label="Full-game success rate", y_format="pct",
           caption="Claude Sonnet 4.6: a team of 3 or 5 agents that share findings, against the best of 3 to 33 agents working alone.",
           caveat="Transcribed from the paper’s Tables 1 and 2. The authors note independent agents may do better when compute is limited or progress is hard to measure.")
    for r in read_csv("transcribed_points.csv"):
        point(r["result_id"], r["series"], r["kind"], "line", "Anthropic", "Claude Sonnet 4.6", r["x"], r["y"], note=f'{r["location"]}: "{r["quote"]}"')


def build(out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    build_epoch()
    build_anthropic()
    build_metr()
    build_openai()
    build_paradigm3()
    build_transcribed()
    build_artificial_analysis()
    ids = [r["result_id"] for r in results]
    assert len(ids) == len(set(ids)) and {p["result_id"] for p in points} == set(ids)
    for name, cols, rows in (("results.csv", RESULT_COLS, results), ("points.csv", POINT_COLS, points)):
        with (out_dir / name).open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=cols, lineterminator="\n")
            w.writeheader()
            w.writerows(rows)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", type=Path, default=HERE)
    build(ap.parse_args().out_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
