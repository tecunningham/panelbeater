#!/usr/bin/env python3
"""Recompute the main estimates in Garicano & Imas (2026) from archived sources. Offline.

  capability_points.csv  21 AECI scores digitized from METR's chart, with cumulative R&D at each date
  rd_periods.csv         Anthropic R&D by filing period (appendix A table)
  accounting.csv         before/after October 2025 growth accounting
  starting_stock.csv     slopes, returns (phi), spending share and jump, by assumed pre-2024 R&D stock
  stock_fit_band.csv     unbroken fit with the starting stock estimated, and its 95% bootstrap band
  gain_per_dollar.csv    AECI gained per $1B between successive frontier models, and averages over three gaps
  gain_fit_band.csv      the same unbroken fit written as gain per $1B against the AECI level
  break_tests.csv        starting stock estimated under each specification, with tests for a break
  phi_lambda.csv         implied phi for each assumed congestion elasticity lambda

Model (appendix E-F): dA/dt = delta X^lambda A^phi, A = 2^(AECI / 5), so with lambda = 1 the score is
linear in log2(starting stock + cumulative R&D) and phi = 1 - 5 / (points per doubling).

Usage: python3 build.py [--out-dir DIR] [--audit-png]
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import math
import random
import re
from pathlib import Path

import pymupdf

HERE = Path(__file__).resolve().parent
SRC = HERE / "sources"
POINTS_PER_DOUBLING = 5.0  # AECI points per doubling of A (appendix F1)


def day(s: str) -> int:
    return dt.date.fromisoformat(s).toordinal()


HINGE = day("2025-10-07")  # METR's fitted breakpoint
START = day("2024-02-29")
END = day("2026-09-25")

# ---------------------------------------------------------------- digitizing

# Left to right on METR's chart; filled markers are frontier, open markers are not.
FRONTIER = [
    "Claude 3 Opus", "Claude 3.5 Sonnet", "Claude 3.5 Sonnet New", "Claude 3.7 Sonnet", "Opus 4", "Sonnet 4.5",
    "Opus 4.5", "Opus 4.6", "Mythos Preview Early", "Mythos Preview", "Mythos 5", "Model 2 Early", "Model 2",
    "Model 3 Early", "Model 3", "Model 4",
]
NOT_FRONTIER = ["Opus 4.7", "Opus 4.8", "Opus 5", "Mythos 5.1", "Opus 5.5"]
COLORS = {"public": (26, 112, 72), "internal": (217, 119, 76)}


def linfit(xs: list[float], ys: list[float]) -> tuple[float, float]:
    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
    b = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sum((x - mx) ** 2 for x in xs)
    return my - b * mx, b


def digitize() -> list[dict]:
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.Pixmap(str(SRC / "metr_aeci_main.png")))
    if pix.alpha:
        pix = pymupdf.Pixmap(pix, 0)
    w, buf = pix.width, pix.samples

    def rgb(x: int, y: int) -> tuple[int, int, int]:
        i = 3 * (y * w + x)
        return buf[i], buf[i + 1], buf[i + 2]

    def centers(candidates: list[int], ink) -> list[float]:
        groups: list[list[int]] = []
        for c in candidates:
            if groups and c - groups[-1][-1] <= 1:
                groups[-1].append(c)
            else:
                groups.append([c])
        out = []
        for g in groups:
            span = range(g[0] - 2, g[-1] + 3)
            weights = [255 - ink(c) for c in span]
            out.append(sum(c * k for c, k in zip(span, weights)) / sum(weights))
        return out

    # Axis ticks: 190..120 on the left spine, quarter starts Apr 2024..Oct 2026 on the bottom spine
    yt = centers([y for y in range(370, 1300) if all(rgb(x, y)[0] < 235 for x in range(111, 114))], lambda y: rgb(111, y)[0])
    xt = centers([x for x in range(120, 1700) if all(rgb(x, y)[0] < 190 for y in range(1322, 1325))], lambda x: rgb(x, 1323)[0])
    quarters = [dt.date(y, m, 1).toordinal() for y in (2024, 2025, 2026) for m in (1, 4, 7, 10)][1:]
    assert len(yt) == 8 and len(xt) == len(quarters), (yt, xt)
    y0, y1 = linfit(yt, [float(v) for v in range(190, 119, -10)])
    x0, x1 = linfit(xt, [float(q) for q in quarters])

    found = []
    for kind, (r, g, b) in COLORS.items():
        todo = {
            (x, y) for y in range(370, 1315) for x in range(120, 1700)
            if abs(rgb(x, y)[0] - r) + abs(rgb(x, y)[1] - g) + abs(rgb(x, y)[2] - b) < 60
        }
        while todo:
            stack = [todo.pop()]
            blob = []
            while stack:
                x, y = stack.pop()
                blob.append((x, y))
                for q in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                    if q in todo:
                        todo.remove(q)
                        stack.append(q)
            if len(blob) < 60:
                continue
            bx, by = [p[0] for p in blob], [p[1] for p in blob]
            cx, cy = (min(bx) + max(bx)) / 2, (min(by) + max(by)) / 2
            found.append(
                {"kind": kind, "frontier": len(blob) > 200, "px": cx, "py": cy, "day": round(x0 + x1 * cx), "score": round(y0 + y1 * cy, 2)}
            )
    out = []
    for flag, names in ((True, FRONTIER), (False, NOT_FRONTIER)):
        group = sorted((p for p in found if p["frontier"] == flag), key=lambda p: (p["px"], -p["py"]))
        assert len(group) == len(names), (flag, len(group))
        out += [{**p, "model": n} for p, n in zip(group, names)]
    # Values stated in text: Claude 3 Opus 124.7 and Mythos Preview Early 162.3 (appendix F6), Model 4 178.6 (METR)
    by_name = {p["model"]: p["score"] for p in out}
    for name, stated in (("Claude 3 Opus", 124.7), ("Mythos Preview Early", 162.3), ("Model 4", 178.6)):
        assert abs(by_name[name] - stated) < 0.15, (name, by_name[name], stated)
    return sorted(out, key=lambda p: (p["day"], p["score"]))


# ---------------------------------------------------------------- R&D spending

PERIODS = [
    ("2024", "2024-01-01", "2025-01-01"),
    ("January–June 2025", "2025-01-01", "2025-07-01"),
    ("July–September 2025", "2025-07-01", "2025-10-01"),
    ("October–December 2025", "2025-10-01", "2026-01-01"),
    ("January–June 2026", "2026-01-01", "2026-07-01"),
    ("July–September 2026", "2026-07-01", "2026-10-01"),
]


def rd_periods() -> list[dict]:
    text = pymupdf.open(SRC / "garicano_imas_appendix.pdf")[1].get_text().replace("\u200b", "")
    text = re.sub(r"\s+", " ", text)
    out = []
    for label, start, end in PERIODS:
        m = re.search(rf"{label} (\d{{1,2}},\d{{3}})\b", text)
        assert m, label
        out.append({"label": label, "start": day(start), "end": day(end), "usd_b": int(m.group(1).replace(",", "")) / 1000})
    return out


def cumulative(periods: list[dict], t: float, lam: float = 1.0) -> float:
    """Integral of spending^lambda since January 2024, spending spread evenly within each period."""
    base = periods[0]["usd_b"] * 365.25 / (periods[0]["end"] - periods[0]["start"])
    total = 0.0
    for p in periods:
        rate = p["usd_b"] * 365.25 / (p["end"] - p["start"])
        flow = rate if lam == 1.0 else (rate / base) ** lam
        total += flow * min(max(t - p["start"], 0), p["end"] - p["start"]) / 365.25
    return total


# ---------------------------------------------------------------- fits


def sse_line(xs: list[float], ys: list[float]) -> tuple[float, float, float]:
    a, b = linfit(xs, ys)
    return sum((y - a - b * x) ** 2 for x, y in zip(xs, ys)), a, b


def kinked(xs: list[float], ys: list[float], knot: float) -> tuple[float, float, float]:
    """Least squares line with one change of slope at knot: (value at knot, slope before, slope after)."""
    cols = [[1.0] * len(xs), [min(x - knot, 0.0) for x in xs], [max(x - knot, 0.0) for x in xs]]
    m = [[sum(a * b for a, b in zip(ci, cj)) for cj in cols] + [sum(a * y for a, y in zip(ci, ys))] for ci in cols]
    for i in range(3):
        p = m[i][i]
        m[i] = [v / p for v in m[i]]
        for j in range(3):
            if j != i:
                m[j] = [v - m[j][i] * u for v, u in zip(m[j], m[i])]
    return m[0][3], m[1][3], m[2][3]


def minimize(f, lo: float, hi: float) -> float:
    """Grid search, then golden section."""
    grid = [lo + (hi - lo) * i / 60 for i in range(61)]
    k = min(range(61), key=lambda i: f(grid[i]))
    a, b = grid[max(k - 1, 0)], grid[min(k + 1, 60)]
    g = (math.sqrt(5) - 1) / 2
    for _ in range(60):
        c, d = b - g * (b - a), a + g * (b - a)
        if f(c) < f(d):
            b = d
        else:
            a = c
    return (a + b) / 2


def t_two_sided(t: float, df: int) -> float:
    """Two-sided p-value of Student's t (Simpson's rule)."""
    k = math.exp(math.lgamma((df + 1) / 2) - math.lgamma(df / 2)) / math.sqrt(df * math.pi)
    f = lambda x: k * (1 + x * x / df) ** (-(df + 1) / 2)  # noqa: E731
    n, h = 2000, abs(t) / 2000
    area = h / 3 * sum((1 if i in (0, n) else 4 if i % 2 else 2) * f(i * h) for i in range(n + 1))
    return max(0.0, 1 - 2 * area)


def t_crit(df: int) -> float:
    lo, hi = 1.0, 20.0
    for _ in range(50):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if t_two_sided(mid, df) > 0.05 else (lo, mid)
    return (lo + hi) / 2


def profile_interval(sse, df: int, lo: float, hi: float) -> tuple[float, float, float, float]:
    """Best value of a log-scale parameter, its 95% profile interval and the minimum SSE.

    An interval end that reaches lo or hi is unbounded in the range searched."""
    best = minimize(sse, lo, hi)
    floor = sse(best)
    cut = floor * (1 + t_crit(df) ** 2 / df)
    inside = [v for v in (lo + (hi - lo) * i / 2000 for i in range(2001)) if sse(v) <= cut]
    return best, min(inside), max(inside), floor


def phi(points_per_doubling: float) -> float:
    return 1 - POINTS_PER_DOUBLING / points_per_doubling


# Published values. Starting stock: table image. Accounting: table image. Lambda-phi: appendix table F1.
STOCKS = [
    (0.6, "Own spending", 0.46, 0.64, 30, 2.2),
    (1.0, "Fitted on data before Oct 2025", 0.54, 0.65, 51, 1.7),
    (1.4, "Fitted with a break", 0.59, 0.66, 69, 1.4),
    (2.1, "Fitted with no break", 0.66, 0.67, 93, 1.1),
]
TABLE_F1 = [
    ("R&D", 1.0, 0.66, 0.63, 0.70),
    ("R&D", 0.75, 0.78, 0.74, 0.82),
    ("R&D, 6-month lag", 0.75, 0.82, 0.77, 0.87),
    ("Compute and labor", 1.0, 0.75, 0.70, 0.79),
    ("Compute and labor", 0.75, 0.84, 0.81, 0.88),
    ("Compute and labor", 0.5, 0.94, 0.90, 0.99),
    ("Technical staff", 0.75, 0.91, 0.86, 0.96),
]


PUBLISHED_RATIO = {
    "AECI points per year": "1.91", "R&D spending ($B per year)": "6.19", "Average technical workforce": "3.10",
    "AECI points per $1B of R&D": "0.31", "AECI points per 1,000 technical employee-years": "0.62",
}


def write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def write_estimated_stock(out: Path, front: list[dict], ys: list[float], cum: list[float], cum_h: float, early: list[int]) -> None:
    """Treat the starting stock as a parameter, and restate the fit as gain per dollar against the AECI level."""
    lo, hi = math.log(0.02), math.log(200)
    line = lambda z, c, y: sse_line([math.log2(math.exp(z) + v) for v in c], y)  # noqa: E731

    def kink_sse(z: float) -> float:
        xs, knot = [math.log2(math.exp(z) + v) for v in cum], math.log2(math.exp(z) + cum_h)
        v, b0, b1 = kinked(xs, ys, knot)
        return sum((y - v - b0 * min(x - knot, 0) - b1 * max(x - knot, 0)) ** 2 for x, y in zip(xs, ys))

    def jump_sse(d: float) -> float:
        c = [min(v, cum_h) + math.exp(d) * max(v - cum_h, 0.0) for v in cum]
        return line(minimize(lambda z: line(z, c, ys)[0], lo, hi), c, ys)[0]

    n = len(ys)
    s0, s0_lo, s0_hi, sse0 = profile_interval(lambda z: line(z, cum, ys)[0], n - 3, lo, hi)
    e, e_lo, e_hi, _ = profile_interval(lambda z: line(z, [cum[i] for i in early], [ys[i] for i in early])[0], len(early) - 3, lo, hi)
    k, k_lo, k_hi, sse_k = profile_interval(kink_sse, n - 4, lo, hi)
    d = minimize(jump_sse, -1.0, 2.0)
    sse_j = jump_sse(d)
    cut = sse_j * (1 + t_crit(n - 4) ** 2 / (n - 4))
    inside = [v for v in (-1 + 3 * i / 300 for i in range(301)) if jump_sse(v) <= cut]
    p = lambda full: t_two_sided(math.sqrt((sse0 - full) / (full / (n - 4))), n - 4)  # noqa: E731

    def bound(z: float) -> str:
        return "" if z in (lo, hi) or abs(z - hi) < 1e-9 else f"{math.exp(z):.2f}"

    write_csv(out / "break_tests.csv", [
        {"fit": "No break, all models", "n": n, "starting_stock_usd_b": f"{math.exp(s0):.2f}", "stock_lo": bound(s0_lo), "stock_hi": bound(s0_hi), "jump": "", "jump_lo": "", "jump_hi": "", "p_break": ""},
        {"fit": "No break, models before October 2025", "n": len(early), "starting_stock_usd_b": f"{math.exp(e):.2f}", "stock_lo": bound(e_lo), "stock_hi": bound(e_hi), "jump": "", "jump_lo": "", "jump_hi": "", "p_break": ""},
        {"fit": "Change in slope", "n": n, "starting_stock_usd_b": f"{math.exp(k):.2f}", "stock_lo": bound(k_lo), "stock_hi": bound(k_hi), "jump": "", "jump_lo": "", "jump_hi": "", "p_break": f"{p(sse_k):.3f}"},
        {"fit": "One-time jump", "n": n, "starting_stock_usd_b": "", "stock_lo": "", "stock_hi": "", "jump": f"{math.exp(d):.2f}", "jump_lo": f"{math.exp(min(inside)):.2f}", "jump_hi": f"{math.exp(max(inside)):.2f}", "p_break": f"{p(sse_j):.3f}"},
    ])

    # Residual bootstrap of the unbroken fit, refitting the starting stock each time
    _, a, b = line(s0, cum, ys)
    fitted = [a + b * math.log2(math.exp(s0) + c) for c in cum]
    resid = [(y - f) * math.sqrt(n / (n - 3)) for y, f in zip(ys, fitted)]
    rng, draws = random.Random(2026), []
    for _ in range(1000):
        y = [f + resid[int(rng.random() * n)] for f in fitted]
        z = minimize(lambda v: line(v, cum, y)[0], lo, hi)
        draws.append((math.exp(z), *line(z, cum, y)[1:]))

    def band(f) -> tuple[float, float, float]:
        v = sorted(f(*q) for q in draws)
        return f(math.exp(s0), a, b), v[24], v[974]

    # With score = a + b log2(S + C), the gain per $1B is b / (ln2 (S + C)) = b / ln2 * 2^((a - score) / b)
    level = lambda c: lambda s, a_, b_: a_ + b_ * math.log2(s + c)  # noqa: E731
    gain = lambda y: lambda s, a_, b_: b_ / math.log(2) * 2 ** ((a_ - y) / b_)  # noqa: E731
    grid = [cum[0] * (cum[-1] / cum[0]) ** (i / 60) for i in range(61)]
    write_csv(out / "stock_fit_band.csv", [
        dict(zip(("cum_rd_usd_b", "aeci", "aeci_lo", "aeci_hi"), (f"{c:.4f}", *(f"{v:.3f}" for v in band(level(c)))))) for c in grid
    ])
    write_csv(out / "gain_fit_band.csv", [
        dict(zip(("aeci", "gain_per_usd_b", "gain_lo", "gain_hi"), (f"{y:.1f}", *(f"{v:.4f}" for v in band(gain(y)))))) for y in range(125, 180, 2)
    ])
    rows = []
    for kind, step in (("single gap", 1), ("three-gap average", 3)):
        for i in range(0, n - 1, step):
            j = i + step
            rows.append({
                "kind": kind, "from_model": front[i]["model"], "to_model": front[j]["model"], "aeci_mid": f"{(ys[i] + ys[j]) / 2:.2f}",
                "aeci_gain": f"{ys[j] - ys[i]:.2f}", "rd_usd_b": f"{cum[j] - cum[i]:.4f}", "gain_per_usd_b": f"{(ys[j] - ys[i]) / (cum[j] - cum[i]):.3f}",
                "period": "before" if j in early else "after" if i not in early else "spans break",
            })
    write_csv(out / "gain_per_dollar.csv", rows)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", type=Path, default=HERE)
    ap.add_argument("--audit-png", action="store_true", help="Redraw sources/audit_aeci.png")
    args = ap.parse_args()

    points, periods = digitize(), rd_periods()
    iso = lambda d: dt.date.fromordinal(d).isoformat()  # noqa: E731
    front = [p for p in points if p["frontier"]]
    ts, ys = [p["day"] for p in front], [p["score"] for p in front]
    early = [i for i, t in enumerate(ts) if t < HINGE]
    years = [(t - HINGE) / 365.25 for t in ts]
    cum = [cumulative(periods, t) for t in ts]
    cum_h = cumulative(periods, HINGE)
    at_hinge, rate0, rate1 = kinked(years, ys, 0.0)
    speedup = rate1 / rate0

    write_csv(args.out_dir / "capability_points.csv", [
        {
            "model": p["model"], "date": iso(p["day"]), "aeci": f"{p['score']:.2f}", "is_internal": str(p["kind"] == "internal").lower(),
            "is_frontier": str(p["frontier"]).lower(), "period": "before" if p["day"] < HINGE else "after",
            "cum_rd_usd_b": f"{cumulative(periods, p['day']):.4f}",
        }
        for p in points
    ])
    write_csv(args.out_dir / "rd_periods.csv", [
        {
            "period": p["label"], "start": iso(p["start"]), "end": iso(p["end"]), "rd_usd_b": f"{p['usd_b']:.3f}",
            "cum_rd_usd_b_end": f"{cumulative(periods, p['end']):.3f}",
        }
        for p in periods
    ])

    spend0 = cum_h - cumulative(periods, START)
    spend1 = cumulative(periods, END + 1) - cum_h
    r0, r1 = spend0 / ((HINGE - START) / 365.25), spend1 / ((END + 1 - HINGE) / 365.25)
    acc = [
        ("AECI points per year", rate0, rate1, 15.37, 29.30, "recomputed"),
        ("R&D spending ($B per year)", r0, r1, 3.55, 22.00, "recomputed"),
        ("Average technical workforce", 630, 1960, 630, 1960, "published"),
        ("AECI points per $1B of R&D", rate0 / r0, rate1 / r1, 4.32, 1.33, "recomputed"),
        ("AECI points per 1,000 technical employee-years", rate0 / 0.630, rate1 / 1.960, 24.4, 15.0, "recomputed"),
        ("AECI at October 2025 break", at_hinge, at_hinge, 149.7, 149.7, "recomputed"),
    ]
    write_csv(args.out_dir / "accounting.csv", [
        {
            "measure": n, "before": f"{a:.3f}", "after": f"{b:.3f}", "ratio": f"{b / a:.3f}",
            "published_before": f"{pa:g}", "published_after": f"{pb:g}",
            "published_ratio": PUBLISHED_RATIO.get(n, ""), "status": s,
        }
        for n, a, b, pa, pb, s in acc
    ])

    stock_rows = []
    for stock, basis, p0, p1, share, jump in STOCKS:
        xs = [math.log2(stock + c) for c in cum]
        knot = math.log2(stock + cum_h)
        v, s0, s1 = kinked(xs, ys, knot)
        # Share of METR's speedup reproduced by one unbroken line in log2(cumulative R&D)
        _, a, b = sse_line(xs, ys)
        _, q0, q1 = kinked(years, [a + b * x for x in xs], 0.0)
        # One-time productivity multiplier after the break, with returns held constant
        jumped = lambda d: [math.log2(stock + min(c, cum_h) + math.exp(d) * max(c - cum_h, 0.0)) for c in cum]  # noqa: E731
        d = minimize(lambda z: sse_line(jumped(z), ys)[0], -1.0, 2.5)
        stock_rows.append({
            "starting_stock_usd_b": f"{stock:.1f}", "basis": basis, "cum_rd_at_break_usd_b": f"{cum_h:.4f}", "aeci_at_break": f"{v:.3f}",
            "points_per_doubling_before": f"{s0:.3f}", "points_per_doubling_after": f"{s1:.3f}",
            "phi_before": f"{phi(s0):.3f}", "phi_after": f"{phi(s1):.3f}",
            "spending_share_pct": f"{100 * (q1 / q0 - 1) / (speedup - 1):.1f}", "jump": f"{math.exp(d):.3f}",
            "published_phi_before": f"{p0:.2f}", "published_phi_after": f"{p1:.2f}",
            "published_spending_share_pct": str(share), "published_jump": f"{jump:.1f}",
        })
    write_csv(args.out_dir / "starting_stock.csv", stock_rows)

    def fit_stock(c: list[float], y: list[float]) -> tuple[float, float, float]:
        s = math.exp(minimize(lambda z: sse_line([math.log2(math.exp(z) + v) for v in c], y)[0], -5.0, 5.0))
        _, a, b = sse_line([math.log2(s + v) for v in c], y)
        return s, a, b

    rows = []
    for k in range(7, 21):  # below 0.35 the fitted starting stock runs off to infinity
        lam = k / 20
        s, _, b = fit_stock([cumulative(periods, t, lam) for t in ts], ys)
        rows.append({"input": "R&D", "lambda": f"{lam:.2f}", "phi": f"{phi(b):.3f}", "phi_lo": "", "phi_hi": "", "status": "recomputed"})
        if lam == 1.0:
            print(f"no break: starting stock ${s:.2f}B, beta {math.log(2) / b:.4f} (published 2.1, 0.0467)")
    rows += [
        {"input": n, "lambda": f"{lam:.2f}", "phi": f"{p:.2f}", "phi_lo": f"{lo:.2f}", "phi_hi": f"{hi:.2f}", "status": "published"}
        for n, lam, p, lo, hi in TABLE_F1
    ]
    write_csv(args.out_dir / "phi_lambda.csv", rows)

    s, a, b = fit_stock([cum[i] for i in early], [ys[i] for i in early])
    write_estimated_stock(args.out_dir, front, ys, cum, cum_h, early)

    print(f"six early points only: predict {a + b * math.log2(s + cum[-1]):.1f} for Model 4 (published 171.6; observed {ys[-1]})")
    print(f"METR trend: {rate0:.2f} then {rate1:.2f} points/yr (published 15.37, 29.30)")

    if args.audit_png:
        from PIL import Image, ImageDraw

        im = Image.open(SRC / "metr_aeci_main.png").convert("RGB")
        dr = ImageDraw.Draw(im)
        for p in points:
            x, y = p["px"], p["py"]
            dr.line([(x - 14, y), (x + 14, y)], fill=(200, 0, 200))
            dr.line([(x, y - 14), (x, y + 14)], fill=(200, 0, 200))
            dr.text((x - 44, y + 14), f"{p['score']:.1f}", fill=(200, 0, 200))
        im.save(SRC / "audit_aeci.png", optimize=True)


if __name__ == "__main__":
    main()
