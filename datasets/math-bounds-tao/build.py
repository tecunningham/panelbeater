#!/usr/bin/env python3
"""Offline deterministic build for /datasets/math-bounds-tao/.

Parses the 21 archived mathematical constant pages from
teorth/optimizationproblems (sources/teorth_optimizationproblems_selected.json)
using the decimal bound-parsing and exclusion rules of Tao's scripts/bounds.py,
and emits:
  - series_meta.csv : metadata & summary stats for each cardinal bound series
  - bounds.csv      : chronological standing-record ladders (verified unstarred
                      steps plus optional minimal-verification * steps)
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
from decimal import Decimal, localcontext
from pathlib import Path

HERE = Path(__file__).resolve().parent

EXCLUDED_ROW = re.compile(
    r"(?<!un)\bconditional\s+(?:on|upon)\b"
    r"|\b(?:G?RH|ERH)-conditional\b"
    r"|(?<!optimal )(?<!not )(?<!never )\bassum(?:e[sd]?|ing)\s+(?:the\s+)?(?:G?RH|ERH|generali[sz]ed\s+Riemann|Riemann|Schanuel|ABC|conjectur|hypothes|unproven)",
    re.I,
)
_WITHDRAWN_ROW = re.compile(r"\bwithdrawn\b", re.I)
_NEG_WITHDRAWN = re.compile(r"\b(?:not|never)\s+(?:been\s+)?withdrawn\b", re.I)
UNCONDITIONAL_PREFIX = re.compile(r"^\s*\*{0,2}unconditional\b", re.I)
_FRAC_EXPR = re.compile(r"\\[dt]?frac\s*\{\s*(-?\d+(?:\.\d+)?)\s*\}\s*\{\s*(\d+(?:\.\d+)?)\s*\}")
_COMPACT_FRAC = re.compile(r"\\([dt]?frac)\s*(\d)\s*(\d)")
_RATIO_EXPR = re.compile(r"(?<![\w.])(-?\d+)\s*/\s*(\d+)(?![\w.])")
_RATIO_POW = re.compile(r"^(-?\d+)\s*/\s*(2|10)\s*\^\s*(?:\{\s*(\d+)\s*\}|(\d+))$")
_SCALED_POW2 = re.compile(r"(-?\d+(?:\.\d+)?)\s*(?:\\cdot|\\times|\*|×)\s*2\s*\^\s*\{\s*(-?\d+)\s*\}")
_SCI_EXPR = re.compile(r"(-?\d+(?:\.\d+)?)\s*(?:\\times|\\cdot|\*|×)\s*10\s*\^\s*\{\s*(-?\d+)\s*\}")
_POW2_EXPR = re.compile(r"^2\s*\^\s*\{\s*(-?\d+)\s*\}$")
_POW10_EXPR = re.compile(r"^10\s*\^\s*\{\s*(-?\d+)\s*\}$")
_EXISTENTIAL_CLAUSE = re.compile(
    r"\b(?:for\s+some|for\s+an?\s+absolute|with\s+\\?delta|with\s+[a-z]\s*\\?approx)\b",
    re.I,
)
_END_STAR = re.compile(r"(?:\^\{\\?\*\}|\^\\?\*|\\?\*)\s*\$?\s*$")
CALC_PREC = 80


def is_excluded_row(comments_text: str) -> bool:
    cleaned = _NEG_WITHDRAWN.sub("", comments_text)
    if _WITHDRAWN_ROW.search(cleaned):
        return True
    if UNCONDITIONAL_PREFIX.match(comments_text):
        return False
    return bool(EXCLUDED_ROW.search(cleaned))


def is_row_starred(cell: str) -> bool:
    s = cell.strip()
    s_no_paren = re.sub(r"\s*\([^()]*\)\s*$", "", s).strip()
    return any(_END_STAR.search(cand) for cand in (s_no_paren, s))


def _strip_trailing_star(expr: str) -> str:
    t = expr.strip()
    t = _END_STAR.sub("", t).strip()
    t = t.replace("$", "").strip()
    t = _END_STAR.sub("", t).strip()
    return re.sub(r"\^\s*$", "", t).strip()


def _parse_atomic_bound(expr: str) -> Decimal | None:
    t = _COMPACT_FRAC.sub(r"\\\1{\2}{\3}", _strip_trailing_star(expr))
    t = re.sub(r"\\l?dots|\u2026|\\cdots|\.{3}", "", t).strip()
    t = re.sub(r"^(?:\\ge(?:q)?|\\le(?:q)?|\\approx|>=|<=|>|<|=|\\!|\\,|\\;|\s)+", "", t).strip()
    t = t.replace("{,}", "").replace("\\,", "")
    t = re.sub(r"(?<=\d),(?=\d{3}\b)", "", t)
    if not t or "\\infty" in t or "\u221e" in t:
        return None
    with localcontext() as ctx:
        ctx.prec = CALC_PREC
        m = _SCALED_POW2.fullmatch(t)
        if m:
            return Decimal(m.group(1)) * (Decimal(2) ** int(m.group(2)))
        m = _SCI_EXPR.fullmatch(t)
        if m:
            return Decimal(m.group(1)) * (Decimal(10) ** int(m.group(2)))
        m = _POW2_EXPR.fullmatch(t)
        if m:
            return Decimal(2) ** int(m.group(1))
        m = _POW10_EXPR.fullmatch(t)
        if m:
            return Decimal(10) ** int(m.group(1))
        m = _FRAC_EXPR.fullmatch(t)
        if m and Decimal(m.group(2)) != 0:
            return Decimal(m.group(1)) / Decimal(m.group(2))
        m = _RATIO_POW.fullmatch(t)
        if m:
            exp = int(m.group(3) if m.group(3) is not None else m.group(4))
            return Decimal(m.group(1)) / (Decimal(m.group(2)) ** exp)
        m = _RATIO_EXPR.fullmatch(t)
        if m and int(m.group(2)) != 0:
            return Decimal(m.group(1)) / Decimal(m.group(2))
        if re.fullmatch(r"-?\d+(?:\.\d+)?", t):
            return Decimal(t)
    return None


def _parse_core_bound(expr: str) -> Decimal | None:
    t = expr.strip()
    if _EXISTENTIAL_CLAUSE.search(t.replace("$", "")):
        return None
    v = _parse_atomic_bound(t)
    if v is not None:
        return v
    parts = re.split(r"\\approx|\\le(?:q)?|\\ge(?:q)?|<=|>=|[=<>]", t)
    if len(parts) > 1:
        for part in parts:
            vp = _parse_atomic_bound(part)
            if vp is not None:
                return vp
    return None


def parse_bound_value(expr: str) -> Decimal | None:
    t = expr.strip()
    paren_m = re.search(r"\(([^()]+)\)\s*$", t)
    paren_val = None
    if paren_m:
        inner = re.sub(r"^(?:hence|exact|or|i\.e\.,?)\s+", "", paren_m.group(1).strip(), flags=re.I)
        if re.search(r"\d", inner) and not re.search(r"\b(?:unpublished|conjectured|heuristic)\b", inner, re.I):
            paren_val = _parse_core_bound(inner)
        t_main = t[: paren_m.start()].strip()
    else:
        t_main = t
    v_main = _parse_core_bound(t_main)
    if v_main is not None:
        if paren_val is not None and re.search(r"\b(?:hence|exact)\b", paren_m.group(1), re.I):
            return paren_val
        return v_main
    return paren_val


def parse_year_from_ref(rcell: str, ccell: str, full_text: str) -> int | None:
    rc_low = clean_ref(rcell).lower()
    if rc_low in ("", "-", "trivial", "classical", "folklore", "elementary"):
        return None
    # Prefer year directly inside reference cell or its bibliography key
    yrs = [int(y) for y in re.findall(r"(?<!\d)(1[789]\d{2}|20[0-2]\d)(?!\d)", rcell)]
    if yrs:
        return max(yrs)
    for k in re.findall(r"\[([^\]]+)\]", rcell):
        # Match markdown reference definition or bibliography bullet at start of line for [key]
        m = re.search(r"(?m)^(?:\s*[-*]\s*)?\[" + re.escape(k) + r"\][^\n]*?(1[789]\d{2}|20[0-2]\d)", full_text)
        if m:
            return int(m.group(1))
        # Fallback: 2-digit year at end of citation key like [ErSz83] or [GP19] or [P25]
        m2 = re.search(r"(\d{2})$", k.strip())
        if m2:
            yy = int(m2.group(1))
            return 1900 + yy if yy >= 30 else 2000 + yy
    # Fallback to comments only if reference cell had a real citation/author name
    yrs_c = [int(y) for y in re.findall(r"(?<!\d)(1[789]\d{2}|20[0-2]\d)(?!\d)", ccell)]
    if yrs_c:
        return max(yrs_c)
    return None


def clean_ref(ref_cell: str) -> str:
    s = re.sub(r"<[^>]+>", "", ref_cell)
    s = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def extract_ladder(
    md_text: str, side: str
) -> tuple[list[tuple[int, float, bool, str]], list[tuple[int, float, bool, str]], tuple[float, str] | None]:
    sections = re.split(r"^##\s+", md_text, flags=re.M)
    raw_rows = []
    trivial_candidates: list[tuple[float, str]] = []
    for sec in sections[1:]:
        hdr = sec.splitlines()[0].strip().lower()
        s = (
            "upper"
            if hdr.startswith("known upper bound") or hdr.startswith("upper bound")
            else "lower"
            if hdr.startswith("known lower bound") or hdr.startswith("lower bound")
            else None
        )
        if s != side:
            continue
        for line in sec.splitlines()[1:]:
            if not line.startswith("|"):
                continue
            cells = [c.strip() for c in line.split("|")]
            if len(cells) < 4:
                continue
            bcell, rcell, ccell = cells[1], cells[2], cells[3]
            if bcell.lower() in ("bound", "") or set(bcell.replace("-", "").replace(":", "").strip()) == set():
                continue
            if is_excluded_row(line):
                continue
            v = parse_bound_value(bcell)
            if v is None or not math.isfinite(float(v)):
                continue
            star = is_row_starred(bcell)
            yr = parse_year_from_ref(rcell, ccell, md_text)
            ref_clean = clean_ref(rcell) or "Classical / trivial"
            if yr is not None:
                raw_rows.append((yr, float(v), star, ref_clean))
            elif not star:
                trivial_candidates.append((float(v), ref_clean))

    direction = "down" if side == "upper" else "up"
    trivial_best: tuple[float, str] | None = None
    if trivial_candidates:
        trivial_best = (
            min(trivial_candidates, key=lambda x: x[0])
            if direction == "down"
            else max(trivial_candidates, key=lambda x: x[0])
        )

    def build_ladder(include_star: bool) -> list[tuple[int, float, bool, str]]:
        by_yr: dict[int, tuple[float, bool, str]] = {}
        for yr, val, st, ref in raw_rows:
            if not include_star and st:
                continue
            if yr not in by_yr:
                by_yr[yr] = (val, st, ref)
            else:
                prev = by_yr[yr][0]
                if (direction == "down" and val < prev) or (direction == "up" and val > prev):
                    by_yr[yr] = (val, st, ref)
        ladder = []
        best = float("inf") if direction == "down" else float("-inf")
        for yr in sorted(by_yr):
            val, st, ref = by_yr[yr]
            if (direction == "down" and val < best) or (direction == "up" and val > best):
                best = val
                ladder.append((yr, val, st, ref))
        return ladder

    return build_ladder(False), build_ladder(True), trivial_best


def fmt_val(v: float) -> str:
    return f"{v:.10g}"


def build(out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    src = json.loads((HERE / "sources/teorth_optimizationproblems_selected.json").read_text(encoding="utf-8"))

    meta_rows = []
    bound_rows = []

    for item in src["constants"]:
        cid = item["constant_id"]
        pri_side = item["side"]
        better = "down" if pri_side == "upper" else "up"

        side_data = {}
        for s in ("lower", "upper"):
            lv, la, triv = extract_ladder(item["markdown"], s)
            star_extras = [r for r in la if r[2]]
            side_data[s] = (lv, la, star_extras, triv)

            # Emit trivial/classical baseline if it adds a real floor/ceiling
            # (either when there are no dated bounds on this side, or when the
            # first dated bound is tighter than the trivial bound)
            if triv is not None:
                t_val, t_ref = triv
                keep_triv = (
                    not lv
                    or (s == "upper" and t_val > lv[0][1])
                    or (s == "lower" and t_val < lv[0][1])
                )
                if keep_triv:
                    bound_rows.append(
                        {
                            "constant_id": cid,
                            "side": s,
                            "year": "",
                            "value": fmt_val(t_val),
                            "is_starred": "false",
                            "is_trivial": "true",
                            "reference": t_ref,
                        }
                    )

            for yr, val, st, ref in lv:
                bound_rows.append(
                    {
                        "constant_id": cid,
                        "side": s,
                        "year": yr,
                        "value": fmt_val(val),
                        "is_starred": "false",
                        "is_trivial": "false",
                        "reference": ref,
                    }
                )
            for yr, val, st, ref in star_extras:
                bound_rows.append(
                    {
                        "constant_id": cid,
                        "side": s,
                        "year": yr,
                        "value": fmt_val(val),
                        "is_starred": "true",
                        "is_trivial": "false",
                        "reference": ref,
                    }
                )

        pri_lv, pri_la, pri_stars, _ = side_data[pri_side]
        lo_lv, lo_la, lo_stars, lo_triv = side_data["lower"]
        hi_lv, hi_la, hi_stars, hi_triv = side_data["upper"]

        lo_ver = lo_lv[-1][1] if lo_lv else (lo_triv[0] if lo_triv else None)
        hi_ver = hi_lv[-1][1] if hi_lv else (hi_triv[0] if hi_triv else None)
        lo_all = lo_la[-1][1] if lo_la else (lo_triv[0] if lo_triv else None)
        hi_all = hi_la[-1][1] if hi_la else (hi_triv[0] if hi_triv else None)

        all_ver_years = [r[0] for r in lo_lv + hi_lv]
        all_any_years = [r[0] for r in lo_la + hi_la]
        total_stars = len(lo_stars) + len(hi_stars)

        # Recommend log y-axis when both bounds are strictly positive and dynamic range > 15x
        pos_vals = [
            v
            for v in ([r[1] for r in lo_lv + hi_lv] + ([lo_ver] if lo_ver is not None else []) + ([hi_ver] if hi_ver is not None else []))
            if v is not None
        ]
        use_log_y = bool(pos_vals) and min(pos_vals) > 0 and (max(pos_vals) / min(pos_vals) > 15)

        meta_rows.append(
            {
                "constant_id": cid,
                "title": item["title"],
                "subtitle": item["subtitle"],
                "side": pri_side,
                "better": better,
                "n_verified": len(pri_lv),
                "n_lower_verified": len(lo_lv),
                "n_upper_verified": len(hi_lv),
                "n_starred": total_stars,
                "first_year": pri_lv[0][0] if pri_lv else "",
                "latest_verified_year": max(all_ver_years) if all_ver_years else "",
                "latest_verified_value": fmt_val(pri_lv[-1][1]) if pri_lv else "",
                "latest_all_year": max(all_any_years) if all_any_years else "",
                "latest_all_value": fmt_val(pri_la[-1][1]) if pri_la else "",
                "lower_verified": fmt_val(lo_ver) if lo_ver is not None else "",
                "upper_verified": fmt_val(hi_ver) if hi_ver is not None else "",
                "lower_all": fmt_val(lo_all) if lo_all is not None else "",
                "upper_all": fmt_val(hi_all) if hi_all is not None else "",
                "has_both_sides": "true" if (lo_ver is not None and hi_ver is not None) else "false",
                "use_log_y": "true" if use_log_y else "false",
                "tao_url": item["tao_url"],
            }
        )

    with (out_dir / "series_meta.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(
            f,
            fieldnames=[
                "constant_id",
                "title",
                "subtitle",
                "side",
                "better",
                "n_verified",
                "n_lower_verified",
                "n_upper_verified",
                "n_starred",
                "first_year",
                "latest_verified_year",
                "latest_verified_value",
                "latest_all_year",
                "latest_all_value",
                "lower_verified",
                "upper_verified",
                "lower_all",
                "upper_all",
                "has_both_sides",
                "use_log_y",
                "tao_url",
            ],
        )
        w.writeheader()
        w.writerows(meta_rows)

    with (out_dir / "bounds.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(
            f,
            fieldnames=["constant_id", "side", "year", "value", "is_starred", "is_trivial", "reference"],
        )
        w.writeheader()
        w.writerows(bound_rows)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", type=Path, default=HERE)
    args = ap.parse_args()
    build(args.out_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
