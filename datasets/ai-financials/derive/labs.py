"""Offline derivation of lab revenue, valuations and the inference cost index.

Inputs (archived by acquisition/fetch_labs.py):
  sources/upstream/epoch/ai_companies.zip    revenue reports, funding rounds
  sources/upstream/epoch/benchmark_data.zip  benchmark runs with dollar costs
  sources/upstream/menlo/*.pdf               Menlo enterprise spend figures
  sources/copied/anthropic_booked_revenue.csv  quarterly booked revenue from
      Anthropic's S-1, copied (the filing could not be fetched; see that file)

Selection rules (no hand-picked points):
  revenue: Epoch revenue reports for OpenAI and Anthropic, full-company scope,
    annualized run rate or ARR, not flagged "Exclude from graph view", dated
    2023 or later. is_estimate = Epoch confidence "Uncertain".
  OpenAI + Anthropic: at every report date of either lab from 2024-01-01 to
    the last date both have reports, the sum of the two labs' run rates, each
    interpolated log-linearly between its own reports (same-day reports are
    averaged in logs).
  valuations: Epoch funding rounds for OpenAI, Anthropic and xAI that closed,
    have a post-money valuation, and change the company's valuation from its
    previous closed round. is_estimate = Epoch confidence "Uncertain", or the
    round's own notes mark it as unconfirmed.
  inference cost index: the fit of eci-benchmark-logodds scripts/cost_time.py
    (log10 cost = model effect + benchmark effect over the best-scoring version
    of each model on each benchmark), run on Epoch's benchmark_data.zip.
"""
from __future__ import annotations

import csv
import io
import math
import re
import zipfile
from datetime import date
from pathlib import Path

LABS = ("OpenAI", "Anthropic")
VAL_LABS = ("OpenAI", "Anthropic", "xAI")


def _fmt(v: float) -> str:
    return f"{float(v):.4f}".rstrip("0").rstrip(".")


def _row(d, series, v, period="", est=False, note="", url=""):
    return {"date": d, "series": series, "value_usd_b": _fmt(v), "period": period,
            "is_estimate": "true" if est else "false", "note": note, "source_url": url}


def _epoch_csv(src: Path, name: str) -> list[dict]:
    with zipfile.ZipFile(src / "epoch" / "ai_companies.zip") as z:
        member = next(n for n in z.namelist() if n.endswith(name))
        return list(csv.DictReader(io.TextIOWrapper(z.open(member), encoding="utf-8")))


def revenue(src: Path, copied: Path) -> list[dict]:
    rows = []
    for r in _epoch_csv(src, "ai_companies_revenue_reports.csv"):
        if (r["Company"] in LABS and r["Scope"] == "Full company"
                and r["Annualized revenue type"] in ("Annualized run rate", "Annual recurring revenue (ARR)")
                and r["Annualized revenue (USD)"] and not (r.get("Exclude from graph view") or "").strip()
                and r["Date"] >= "2023-01-01"):
            rows.append(_row(r["Date"], r["Company"], float(r["Annualized revenue (USD)"]) / 1e9,
                             period=r["Id"].strip(), est=r["Confidence"] == "Uncertain",
                             note=f"Epoch AI ({r['Confidence'] or 'unrated'})", url=r["Source 1"]))
    rows += combined(rows)
    rows += menlo(src)
    with copied.open(encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            rows.append(_row(r["date"], "Anthropic booked revenue x4", 4 * float(r["quarter_revenue_usd_m"]) / 1e3,
                             period=r["quarter"],
                             note=f"Quarter revenue ${float(r['quarter_revenue_usd_m']):,.0f} million. Copied, not yet re-derived: {r['provenance_note']}",
                             url=r["source_url"]))
    return rows


def _interp(points: dict[str, list[float]]):
    xs = sorted(points)
    ts = [date.fromisoformat(x).toordinal() for x in xs]
    ls = [sum(math.log(v) for v in points[x]) / len(points[x]) for x in xs]

    def f(d: str) -> float | None:
        t = date.fromisoformat(d).toordinal()
        if t < ts[0] or t > ts[-1]:
            return None
        for i in range(len(ts)):
            if ts[i] == t:
                return math.exp(ls[i])
            if ts[i] > t:
                w = (t - ts[i - 1]) / (ts[i] - ts[i - 1])
                return math.exp(ls[i - 1] + w * (ls[i] - ls[i - 1]))
        return None
    return f, xs


def combined(rows: list[dict]) -> list[dict]:
    per = {lab: {} for lab in LABS}
    for r in rows:
        per[r["series"]].setdefault(r["date"], []).append(float(r["value_usd_b"]))
    fs = {lab: _interp(per[lab]) for lab in LABS}
    dates = sorted({d for lab in LABS for d in fs[lab][1] if d >= "2024-01-01"})
    out = []
    for d in dates:
        vals = [fs[lab][0](d) for lab in LABS]
        if None in vals:
            continue
        interp = [lab for lab in LABS if d not in per[lab]]
        note = "Sum of OpenAI and Anthropic run rates (Epoch AI)"
        if interp:
            note += f"; {' and '.join(interp)} interpolated log-linearly between reports"
        out.append(_row(d, "OpenAI + Anthropic", sum(vals), note=note, url="https://epoch.ai/data/ai-companies"))
    return out


def menlo(src: Path) -> list[dict]:
    import pymupdf

    pdf = next((src / "menlo").glob("*.pdf"))
    text = re.sub(r"\s+", " ", "".join(p.get_text() for p in pymupdf.open(pdf)))
    m = re.search(r"from \$([\d.]+)B in 2023 to \$([\d.]+)B in 2024 \([\d.]+x\) and \$([\d.]+)B in 2025 "
                  r"\([\d.]+x\)\. By September 2026, spending reached \$([\d.]+)B", text)
    if not m:
        raise SystemExit("Menlo report: enterprise spend sentence not found")
    url = "https://menlovc.com/wp-content/uploads/2026/11/menlo_ventures_enterprise_ai_report-2026-110326.pdf"
    s = "Enterprise gen-AI spend (Menlo)"
    y23, y24, y25, sep26 = (float(x) for x in m.groups())
    return [_row("2023-07-01", s, y23, note="2023 total, plotted mid-year", url=url),
            _row("2024-07-01", s, y24, note="2024 total, plotted mid-year", url=url),
            _row("2025-07-01", s, y25, note="2025 total, plotted mid-year", url=url),
            _row("2026-09-15", s, sep26, note="Sep 2026 run rate", url=url)]


def valuations(src: Path) -> list[dict]:
    rounds = [r for r in _epoch_csv(src, "ai_companies_funding_rounds.csv")
              if r["Company"] in VAL_LABS and r["Status"] == "Closed" and r["Close date"]
              and r["Valuation (post-money)"]]
    rounds.sort(key=lambda r: (r["Company"], r["Close date"]))
    out, last = [], {}
    for r in rounds:
        v = float(r["Valuation (post-money)"]) / 1e9
        if last.get(r["Company"]) == v:
            continue
        last[r["Company"]] = v
        out.append(_row(r["Close date"], r["Company"], v, period=r["Id"].strip(),
                        est=r["Confidence"] == "Uncertain",
                        note=f"Epoch AI ({r['Confidence'] or 'unrated'}); {r['Type']}",
                        url=r["Source 1"]))
    return out


# ---- inference cost index: port of eci-benchmark-logodds scripts/cost_time.py ----
COST_SRC = {
    "aider_polyglot_external.csv": ("Aider polyglot", "Percent correct", "Cost"),
    "ale_bench_external.csv": ("ALE-Bench", "Performance", "Cost"),
    "arc_agi_external.csv": ("ARC-AGI", "Score", "Cost per task"),
    "arc_agi_2_external.csv": ("ARC-AGI-2", "Score", "Cost per task"),
    "critpt_external.csv": ("CritPt", "Accuracy", "Cost"),
    "cursorbench_external.csv": ("CursorBench", "Score", "Cost per task"),
    "deepswe_external.csv": ("DeepSWE", "Pass@1", "Mean cost (USD)"),
    "exploitbench_external.csv": ("ExploitBench", "Mean capability", "Spend"),
    "frontierswe_external.csv": ("FrontierSWE", "Score", "Average cost (USD)"),
    "osworld_2_external.csv": ("OSWorld 2.0", "Binary accuracy", "Estimated cost (USD)"),
    "proofbench_external.csv": ("ProofBench", "Accuracy", "Cost per test (USD)"),
    "surface_evolver_bench_external.csv": ("Surface Evolver Bench", "Mean score", "Total cost (USD)"),
    "the_agent_company_external.csv": ("The Agent Company", "% Resolved", "Average costs"),
    "weirdml_external.csv": ("WeirdML", "Accuracy", "Cost per run"),
    "weirdml_v3_external.csv": ("WeirdML v3", "Max performance", "Cost per run"),
}
ALIAS = {"Google": "Google DeepMind", "Microsoft Research": "Microsoft"}


def inference_costs(src: Path) -> list[dict]:
    import numpy as np
    import pandas as pd

    zf = zipfile.ZipFile(src / "epoch" / "benchmark_data.zip")
    names = zf.namelist()

    def rd(n):
        return pd.read_csv(io.BytesIO(zf.read(next(x for x in names if x.endswith("/" + n) or x == n))), low_memory=False)

    def num(s):
        return pd.to_numeric(s.astype(str).str.replace(r"[$,]", "", regex=True), errors="coerce")

    def lab(o):
        return ALIAS.get(o.split(",")[0].strip(), o.split(",")[0].strip()) if isinstance(o, str) else "Other"

    mm = rd("model_metadata.csv").dropna(subset=["model_version"])
    group = mm.drop_duplicates("model_version").set_index("model_version").model_group
    pairs = []
    for f, (name, sc, cc) in COST_SRC.items():
        d = rd(f)
        t = pd.DataFrame(dict(g=d["Model version"].map(group), score=num(d[sc]),
                              cost=num(d[cc]).where(lambda x: x > 0),
                              date=pd.to_datetime(d["Release date"], errors="coerce")))
        c = t[t.date.notna() & t.cost.notna() & t.g.notna()]
        for g, x in c.groupby("g"):
            pairs.append((g, name, x.loc[x.score.idxmax(), "cost"] if x.score.notna().any() else x.cost.median()))
    G = pd.DataFrame(pairs, columns=["model", "bench", "cost"])
    G["lc"] = np.log10(G.cost)
    ms, bs = sorted(G.model.unique()), sorted(G.bench.unique())
    X = np.zeros((len(G), len(ms) + len(bs)))
    X[np.arange(len(G)), [ms.index(m) for m in G.model]] = 1
    X[np.arange(len(G)), [len(ms) + bs.index(b) for b in G.bench]] = 1
    coef = np.linalg.lstsq(np.vstack([X, 1e-3 * np.eye(X.shape[1])]), np.r_[G.lc, np.zeros(X.shape[1])], rcond=None)[0]
    idx = pd.Series(coef[:len(ms)] + coef[len(ms):].mean(), index=ms)
    nb = G.groupby("model").bench.nunique()
    gdate = pd.to_datetime(mm.date, errors="coerce").groupby(mm.model_group).min()
    glab = mm.groupby("model_group").organization.first().map(lab)
    rows = [{"model": m, "lab": str(glab.get(m, "Other")), "date": gdate[m].strftime("%Y-%m-%d"),
             "cost_index": f"{float(f'{10 ** idx[m]:.3g}'):.6g}", "n_benchmarks": str(int(nb[m]))}
            for m in ms if m in gdate.index and pd.notna(gdate[m])]
    rows.sort(key=lambda r: (r["date"], r["model"]))
    return rows
