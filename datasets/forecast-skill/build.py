#!/usr/bin/env python3
"""
Deterministic offline builder for datasets/forecast-skill/.

Hybrid source: each series is re-derived offline from the original publishers'
files archived under sources/upstream/<group>/ (derive/<group>.py; groups
weather, econ, demography, other). The per-series files under sources/skill/
(one CSV of dated values and one JSON of metadata per series, loaded by
skill_series.py) are the readable record and the fallback: a series or point
that could not be re-derived (its original is unreachable from the build
environment) is taken from sources/skill/ and marked provenance=copied.
reconciliation.csv compares the two for every series. Then computes exact OLS annual error
change rates (%/yr ± 1 SE, R², and first-half vs. second-half split rates)
using a log10 / linear-mean-normalized specification, and writes:
  - series_meta.csv (110 rows, 1 per series)
  - points.csv      (1,722 rows, 1 per dated verification observation)
"""

from __future__ import annotations

import argparse
import csv
import importlib.util
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from skill_series import load_skill_series  # noqa: E402

GROUPS = ("weather", "econ", "demography", "other")


def derive_all() -> dict[str, dict]:
    out: dict[str, dict] = {}
    for g in GROUPS:
        spec = importlib.util.spec_from_file_location(f"pb_fs_derive_{g}", ROOT / "derive" / f"{g}.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = mod
        spec.loader.exec_module(mod)
        out.update(mod.derive(ROOT / "sources" / "upstream" / g))
    return out


def _key(p: dict, dup_t: bool) -> tuple:
    return (float(p["t"]), p.get("label") or "") if dup_t else (float(p["t"]),)


FILL = json.loads((ROOT / "sources" / "fill_from_ledger.json").read_text(encoding="utf-8"))["series"]


def hybrid_series() -> tuple[list[dict], list[dict]]:
    """Derived series first; per-series files fill what could not be derived."""
    derived = derive_all()
    ledger = {s["slug"]: s for s in load_skill_series()}
    series, recon = [], []
    for slug in sorted(set(derived) | set(ledger)):
        d, l = derived.get(slug), ledger.get(slug)
        if d is None:
            s = dict(l)
            s["points"] = [{**p, "provenance": "copied"} for p in l.get("points") or []]
            s["provenance"] = "copied"
            series.append(s)
            recon.append({"slug": slug, "status": "copied (not re-derived)", "n_derived": 0,
                          "n_ledger": len(l.get("points") or []), "n_common": 0, "max_abs_diff": "",
                          "max_rel_diff": "", "only_derived": 0, "only_ledger": 0, "filled_from_ledger": 0})
            continue
        s = dict(d)
        dpts = [{**p, "provenance": "derived"} for p in d.get("points") or []]
        lpts = (l or {}).get("points") or []
        ts = [float(p["t"]) for p in dpts + lpts]
        dup_t = len(ts) != len(set(ts)) and any(
            [float(q["t"]) for q in pts].count(float(p["t"])) > 1 for pts in (dpts, lpts) for p in pts)
        dk = {_key(p, dup_t): p for p in dpts}
        lk = {_key(p, dup_t): p for p in lpts}
        common = [k for k in dk if k in lk]
        diffs = [abs(float(dk[k]["y"]) - float(lk[k]["y"])) for k in common]
        rels = [abs(float(dk[k]["y"]) - float(lk[k]["y"])) / abs(float(lk[k]["y"]))
                for k in common if float(lk[k]["y"]) != 0]
        # Points are filled from the per-series file only for series listed in
        # sources/fill_from_ledger.json (an original that could not be fetched),
        # never where the derivation relabelled or corrected a point.
        fill = [lk[k] for k in lk if k not in dk] if slug in FILL else []
        s["points"] = dpts + [{**p, "provenance": "copied"} for p in fill]
        s["provenance"] = "partly_copied" if fill else "derived"
        series.append(s)
        recon.append({"slug": slug, "status": ("derived + copied points" if fill else "derived") if l else "derived (no ledger file)",
                      "n_derived": len(dpts), "n_ledger": len(lpts), "n_common": len(common),
                      "max_abs_diff": f"{max(diffs):.6g}" if diffs else "",
                      "max_rel_diff": f"{max(rels):.6g}" if rels else "",
                      "only_derived": sum(1 for k in dk if k not in lk),
                      "only_ledger": sum(1 for k in lk if k not in dk), "filled_from_ledger": len(fill)})
    return series, recon

# Curated non-redundant flagship series: 1-2 canonical series per forecasting
# enterprise/group across all 6 long-run domains (22 series total) so summary
# panels avoid triple-counting the same agency across autumn/spring or 4 leads.
HEADLINE_SLUGS = {
    # Weather (4)
    "wx-nhc-track-48h",
    "wx-nhc-intensity-48h",
    "wx-ecmwf-acc-d3",
    "wx-ecmwf-acc-d7",
    # Macroeconomics (5)
    "macro-spf-rgdp-1y",
    "macro-spf-unemployment-1y",
    "macro-spf-cpi-1y",
    "macro-imf-country-1y",
    "macro-imf-country-skill-1y",
    # Elections (3)
    "elec-polling-error-world",
    "elec-polling-error-us",
    "elec-generic-ballot",
    # Actuarial / Demography (4)
    "act-wpp-e0-10y",
    "act-wpp-e0-skill-10y",
    "act-population-onsuk-10y",
    "act-ssa-cost-4y",
    # Medicine / Clinical Risk (4)
    "med-mimic3-ihm-all",
    "med-physionet2012-rerun-2026",
    "med-ehrshot-operational-all",
    "med-cvd-kpsc-pce-prevent",
    # Sport (2)
    "sport-football-odds-brier",
    "sport-football-closing-brier",
}

DOMAIN_ORDER = [
    "weather",
    "macroeconomics",
    "elections",
    "actuarial",
    "medicine",
    "sport",
    "epidemiology",
]


def median(vals: list[float]) -> float | None:
    if not vals:
        return None
    s = sorted(vals)
    m = len(s) // 2
    return s[m] if len(s) % 2 else 0.5 * (s[m - 1] + s[m])


def ols(pts: list[tuple[float, float]]) -> dict | None:
    n = len(pts)
    if n < 3:
        return None
    tm = sum(t for t, _ in pts) / n
    zm = sum(z for _, z in pts) / n
    sxx = sum((t - tm) ** 2 for t, _ in pts)
    if sxx <= 0:
        return None
    sxy = sum((t - tm) * (z - zm) for t, z in pts)
    slope = sxy / sxx
    intercept = zm - slope * tm
    ssr = sum((z - intercept - slope * t) ** 2 for t, z in pts)
    szz = sum((z - zm) ** 2 for _, z in pts)
    sigma = math.sqrt(ssr / (n - 2))
    se = sigma / math.sqrt(sxx)
    r2 = 1.0 - ssr / szz if szz > 0 else 1.0
    return {
        "slope": slope,
        "intercept": intercept,
        "se": se,
        "r2": r2,
        "n": n,
    }


def rate_and_se(scale: str, fit: dict | None, mean_y: float | None) -> tuple[float | None, float | None]:
    if fit is None:
        return None, None
    if scale == "log":
        rate = (10.0 ** fit["slope"] - 1.0) * 100.0
        se_rate = (10.0 ** (fit["slope"] + fit["se"]) - 10.0 ** (fit["slope"] - fit["se"])) * 50.0
        return rate, se_rate
    if not mean_y:
        return None, None
    rate = 100.0 * fit["slope"] / mean_y
    se_rate = 100.0 * fit["se"] / abs(mean_y)
    return rate, se_rate


def fmt(v: float | None, dec: int = 4) -> str:
    if v is None or not math.isfinite(v):
        return ""
    return f"{v:.{dec}f}"


def build(out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    series_list, recon_rows = hybrid_series()

    # Verify every curated headline slug exists
    all_slugs = {s["slug"] for s in series_list}
    missing = HEADLINE_SLUGS - all_slugs
    if missing:
        raise RuntimeError(f"Missing headline slugs in archived source: {sorted(missing)}")

    # Deterministic ordering: domain order, headline first, then group & slug
    dom_rank = {d: i for i, d in enumerate(DOMAIN_ORDER)}
    series_list = sorted(
        series_list,
        key=lambda s: (
            dom_rank.get(s["domain"], 99),
            0 if s["slug"] in HEADLINE_SLUGS else 1,
            s.get("group") or "",
            s["slug"],
        ),
    )

    meta_rows = []
    point_rows = []

    for s in series_list:
        slug = s["slug"]
        scale = s.get("scale", "linear")
        raw_pts = sorted(s.get("points") or [], key=lambda p: (p["t"], p.get("label") or ""))

        fitted_pts = [
            p for p in raw_pts
            if p.get("fitted") and p.get("y") is not None and (scale != "log" or p["y"] > 0)
        ]
        tz = [(float(p["t"]), math.log10(float(p["y"])) if scale == "log" else float(p["y"])) for p in fitted_pts]
        fit = ols(tz)
        pos_ys = [float(p["y"]) for p in fitted_pts if float(p["y"]) > 0]
        med_y = median(pos_ys)
        mean_y = sum(float(p["y"]) for p in fitted_pts) / len(fitted_pts) if fitted_pts else None
        rate, rse = rate_and_se(scale, fit, mean_y)
        sig = (
            "true"
            if (rate is not None and rse is not None and abs(rate) > 2.0 * rse)
            else "false"
        )

        # Midpoint acceleration check (exact upstream rule: >=12 obs, >=5 on each side)
        rate_early = None
        rate_late = None
        split_year = None
        if len(fitted_pts) >= 12:
            mid = 0.5 * (float(fitted_pts[0]["t"]) + float(fitted_pts[-1]["t"]))
            early_pts = [p for p in fitted_pts if float(p["t"]) <= mid]
            late_pts = [p for p in fitted_pts if float(p["t"]) > mid]
            if len(early_pts) >= 5 and len(late_pts) >= 5:
                ea = ols([(float(p["t"]), math.log10(float(p["y"])) if scale == "log" else float(p["y"])) for p in early_pts])
                la = ols([(float(p["t"]), math.log10(float(p["y"])) if scale == "log" else float(p["y"])) for p in late_pts])
                r_e, _ = rate_and_se(scale, ea, mean_y)
                r_l, _ = rate_and_se(scale, la, mean_y)
                if r_e is not None and r_l is not None:
                    rate_early, rate_late, split_year = r_e, r_l, round(mid)

        first_pt = fitted_pts[0] if fitted_pts else (raw_pts[0] if raw_pts else None)
        last_pt = fitted_pts[-1] if fitted_pts else (raw_pts[-1] if raw_pts else None)
        upstream = s.get("upstream") or []
        caveats = s.get("caveats") or []

        meta_rows.append({
            "slug": slug,
            "provenance": s.get("provenance") or "derived",
            "domain": s["domain"],
            "group": s.get("group") or "",
            "short": s.get("short") or s["title"],
            "title": s["title"],
            "subtitle": s.get("subtitle") or "",
            "unit": s.get("unit") or "",
            "lead": s.get("lead") or "",
            "frequency": s.get("frequency") or "",
            "scale": scale,
            "forecaster": s.get("forecaster") or "evolving",
            "trend_quality": s.get("trendQuality") or "regular",
            "is_headline": "true" if slug in HEADLINE_SLUGS else "false",
            "n_points": len(raw_pts),
            "n_fitted": len(fitted_pts),
            "t_first": f"{first_pt['t']}" if first_pt else "",
            "t_last": f"{last_pt['t']}" if last_pt else "",
            "y_first": fmt(float(first_pt["y"]), 5) if first_pt else "",
            "y_last": fmt(float(last_pt["y"]), 5) if last_pt else "",
            "median_y": fmt(med_y, 5),
            "mean_y": fmt(mean_y, 5),
            "rate_pct_yr": fmt(rate, 3),
            "rate_se": fmt(rse, 3),
            "significant": sig,
            "r2": fmt(fit["r2"], 4) if fit else "",
            "ols_slope": fmt(fit["slope"], 6) if fit else "",
            "ols_intercept": fmt(fit["intercept"], 6) if fit else "",
            "rate_early": fmt(rate_early, 3),
            "rate_late": fmt(rate_late, 3),
            "split_year": str(split_year) if split_year is not None else "",
            "pre_trend": s.get("preTrend") or "",
            "bend": s.get("bend") or "",
            "ai_exposure": s.get("aiExposure") or "",
            "forecaster_note": s.get("forecasterNote") or "",
            "caveats_json": json.dumps(caveats, ensure_ascii=False),
            "upstream_url": upstream[0] if upstream else "",
            "upstream_json": json.dumps(upstream, ensure_ascii=False),
        })

        for p in raw_pts:
            point_rows.append({
                "slug": slug,
                "t": p["t"],
                "y": p["y"],
                "fitted": "true" if p.get("fitted") else "false",
                "credit": p.get("credit") or "human",
                "label": p.get("label") or "",
                "url": p.get("url") or "",
                "provenance": p.get("provenance") or "derived",
            })

    with (out_dir / "series_meta.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(meta_rows[0].keys()))
        writer.writeheader()
        writer.writerows(meta_rows)

    with (out_dir / "points.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(point_rows[0].keys()))
        writer.writeheader()
        writer.writerows(point_rows)

    with (out_dir / "reconciliation.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(recon_rows[0].keys()), lineterminator="\n")
        writer.writeheader()
        writer.writerows(recon_rows)

    n_head = sum(1 for r in meta_rows if r["is_headline"] == "true")
    n_evol = sum(1 for r in meta_rows if r["forecaster"] != "fixed" and r["trend_quality"] != "short")
    print(f"Wrote {len(meta_rows)} series ({n_head} headline, {n_evol} evolving regular) and {len(point_rows)} points.")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", type=Path, default=ROOT)
    args = ap.parse_args()
    build(args.out_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
