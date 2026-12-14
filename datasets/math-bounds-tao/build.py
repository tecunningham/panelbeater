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


def parse_year_from_ref(ref_cell: str, full_text: str) -> int | None:
    yrs = [int(y) for y in re.findall(r"(?<!\d)(1[789]\d{2}|20[0-2]\d)(?!\d)", ref_cell)]
    if yrs:
        return max(yrs)
    for k in re.findall(r"\[([^\]]+)\]", ref_cell):
        m = re.search(r"\[" + re.escape(k) + r"\][^\n]*?(1[789]\d{2}|20[0-2]\d)", full_text)
        if m:
            return int(m.group(1))
    return None


def clean_ref(ref_cell: str) -> str:
    s = re.sub(r"<[^>]+>", "", ref_cell)
    s = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def extract_ladder(md_text: str, side: str) -> tuple[list[tuple[int, float, bool, str]], list[tuple[int, float, bool, str]]]:
    sections = re.split(r"^##\s+", md_text, flags=re.M)
    raw_rows = []
    for sec in sections[1:]:
        hdr = sec.splitlines()[0].strip().lower()
        s = "upper" if "upper bound" in hdr else "lower" if "lower bound" in hdr else None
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
            yr = parse_year_from_ref(rcell + " " + ccell, md_text)
            star = is_row_starred(bcell)
            if v is not None and yr is not None and math.isfinite(float(v)):
                raw_rows.append((yr, float(v), star, clean_ref(rcell)))

    direction = "down" if side == "upper" else "up"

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

    return build_ladder(False), build_ladder(True)


def fmt_val(v: float) -> str:
    return f"{v:.10g}"


def build(out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    src = json.loads((HERE / "sources/teorth_optimizationproblems_selected.json").read_text(encoding="utf-8"))

    meta_rows = []
    bound_rows = []

    for item in src["constants"]:
        cid = item["constant_id"]
        side = item["side"]
        better = "down" if side == "upper" else "up"
        lv, la = extract_ladder(item["markdown"], side)

        # Emit all verified standing-record steps + any strictly tighter starred (*) steps
        for yr, val, st, ref in lv:
            bound_rows.append(
                {
                    "constant_id": cid,
                    "year": yr,
                    "value": fmt_val(val),
                    "is_starred": "false",
                    "reference": ref,
                }
            )
        star_extras = [r for r in la if r[2]]
        for yr, val, st, ref in star_extras:
            bound_rows.append(
                {
                    "constant_id": cid,
                    "year": yr,
                    "value": fmt_val(val),
                    "is_starred": "true",
                    "reference": ref,
                }
            )

        meta_rows.append(
            {
                "constant_id": cid,
                "title": item["title"],
                "subtitle": item["subtitle"],
                "side": side,
                "better": better,
                "n_verified": len(lv),
                "n_starred": len(star_extras),
                "first_year": lv[0][0] if lv else "",
                "latest_verified_year": lv[-1][0] if lv else "",
                "latest_verified_value": fmt_val(lv[-1][1]) if lv else "",
                "latest_all_year": la[-1][0] if la else "",
                "latest_all_value": fmt_val(la[-1][1]) if la else "",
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
                "n_starred",
                "first_year",
                "latest_verified_year",
                "latest_verified_value",
                "latest_all_year",
                "latest_all_value",
                "tao_url",
            ],
        )
        w.writeheader()
        w.writerows(meta_rows)

    with (out_dir / "bounds.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["constant_id", "year", "value", "is_starred", "reference"])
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
