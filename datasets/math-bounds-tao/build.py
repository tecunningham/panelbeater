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
from datetime import datetime, timezone
import json
import math
import re
from decimal import Decimal, localcontext
from pathlib import Path

HERE = Path(__file__).resolve().parent

MONTH_MAP = {
    "jan": 1, "january": 1,
    "feb": 2, "february": 2,
    "mar": 3, "march": 3,
    "apr": 4, "april": 4,
    "may": 5,
    "jun": 6, "june": 6,
    "jul": 7, "july": 7,
    "aug": 8, "august": 8,
    "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10,
    "nov": 11, "november": 11,
    "dec": 12, "december": 12,
}
_MONTH_PAT = r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"
_RE_ISO_YMD = re.compile(r"(?<!\d)(1[789]\d{2}|20[0-2]\d)-(\d{2})-(\d{2})(?!\d)")
_RE_SLASH_YMD = re.compile(r"(?<!\d)(1[789]\d{2}|20[0-2]\d)/(\d{2})/(\d{2})(?!\d)")
_RE_DMY = re.compile(rf"(?<!\d)(\d{{1,2}})\s+({_MONTH_PAT})\.?,?\s+(1[789]\d{{2}}|20[0-2]\d)(?!\d)", re.I)
_RE_MDY = re.compile(rf"\b({_MONTH_PAT})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?,?\s+(1[789]\d{{2}}|20[0-2]\d)(?!\d)", re.I)
_RE_MDY_DASH = re.compile(rf"\b({_MONTH_PAT})-(\d{{1,2}})-(1[789]\d{{2}}|20[0-2]\d)(?!\d)", re.I)
_RE_ARXIV_NEW = re.compile(r"(?:arXiv[:\s]+|arxiv\.org/(?:abs|pdf|html)/)(\d{2})(\d{2})\.\d{4,5}", re.I)
_RE_ARXIV_OLD = re.compile(r"(?:arXiv[:\s]+|arxiv\.org/(?:abs|pdf|html)/)[a-z\-]+/(\d{2})(\d{2})\d{3}", re.I)
_RE_MY = re.compile(rf"\b({_MONTH_PAT})\.?,?\s+(1[789]\d{{2}}|20[0-2]\d)(?!\d)", re.I)
_RE_ISO_YM = re.compile(r"(?<!\d)(1[789]\d{2}|20[0-2]\d)-(\d{2})(?![-\d])")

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


def parse_ref_section(md_text: str) -> dict[str, str]:
    """Map bibliography citation keys to their reference bullet text.

    Restricts scanning to the `## References` / `## Bibliography` section (stopping
    at any subsequent `## ` heading such as AI-disclosure notes) and anchors keys to
    the start of list items so downstream footnotes never overwrite citation entries.
    """
    m = re.search(r"^##\s+(?:References|Bibliography)\b.*$", md_text, flags=re.M | re.I)
    if not m:
        return {}
    tail = md_text[m.end():]
    next_h = re.search(r"^##\s+", tail, flags=re.M)
    sec = tail[: next_h.start()] if next_h else tail

    refs: dict[str, str] = {}
    cur_key: str | None = None
    bullet_re = re.compile(r"^\s*[-*]\s*(?:<a[^>]*></a>\s*)?(?:\*\*)?\[([A-Za-z0-9_\-]+)\](?:\*\*)?")
    linkdef_re = re.compile(r"^\s*\[([A-Za-z0-9_\-]+)\]:\s*")
    for line in sec.splitlines():
        bm = bullet_re.match(line) or linkdef_re.match(line)
        if bm:
            cur_key = bm.group(1)
            if cur_key not in refs:
                refs[cur_key] = line.strip()
        elif cur_key and line.strip() and not line.lstrip().startswith("#"):
            refs[cur_key] = refs[cur_key] + " " + line.strip()
    return refs


def _valid_ymd(y: int, m: int, d: int) -> bool:
    if not (1 <= m <= 12 and 1 <= d <= 31):
        return False
    try:
        datetime(y, m, d, tzinfo=timezone.utc)
        return True
    except ValueError:
        return False


def extract_date_from_text(text: str, expected_year: int) -> tuple[str, int] | None:
    """Extract the most precise date matching `expected_year` from `text`.

    Returns `(date_str, precision)` where precision is 3 for YYYY-MM-DD and 2 for YYYY-MM,
    or None if no month/day-level date matching `expected_year` is present.
    """
    if not text:
        return None

    # Precision 3: exact YYYY-MM-DD
    for pat in (_RE_ISO_YMD, _RE_SLASH_YMD):
        for m in pat.finditer(text):
            y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
            if y == expected_year and _valid_ymd(y, mo, d):
                return f"{y:04d}-{mo:02d}-{d:02d}", 3

    for m in _RE_DMY.finditer(text):
        d, mo_s, y = int(m.group(1)), m.group(2).lower(), int(m.group(3))
        mo = MONTH_MAP.get(mo_s)
        if mo and y == expected_year and _valid_ymd(y, mo, d):
            return f"{y:04d}-{mo:02d}-{d:02d}", 3

    for pat in (_RE_MDY, _RE_MDY_DASH):
        for m in pat.finditer(text):
            mo_s, d, y = m.group(1).lower(), int(m.group(2)), int(m.group(3))
            mo = MONTH_MAP.get(mo_s)
            if mo and y == expected_year and _valid_ymd(y, mo, d):
                return f"{y:04d}-{mo:02d}-{d:02d}", 3

    # Precision 2: YYYY-MM (arXiv IDs or Month YYYY)
    for m in _RE_ARXIV_NEW.finditer(text):
        yy, mo = int(m.group(1)), int(m.group(2))
        y = 2000 + yy
        if y == expected_year and 1 <= mo <= 12:
            return f"{y:04d}-{mo:02d}", 2

    for m in _RE_ARXIV_OLD.finditer(text):
        yy, mo = int(m.group(1)), int(m.group(2))
        y = 1900 + yy if yy >= 90 else 2000 + yy
        if y == expected_year and 1 <= mo <= 12:
            return f"{y:04d}-{mo:02d}", 2

    for m in _RE_MY.finditer(text):
        mo_s, y = m.group(1).lower(), int(m.group(2))
        mo = MONTH_MAP.get(mo_s)
        if mo and y == expected_year:
            return f"{y:04d}-{mo:02d}", 2

    for m in _RE_ISO_YM.finditer(text):
        y, mo = int(m.group(1)), int(m.group(2))
        if y == expected_year and 1 <= mo <= 12:
            return f"{y:04d}-{mo:02d}", 2

    return None


def date_str_to_year_dec(date_str: str) -> float:
    parts = date_str.split("-")
    y = int(parts[0])
    if len(parts) == 3:
        m, d = int(parts[1]), int(parts[2])
        start = datetime(y, 1, 1, tzinfo=timezone.utc)
        end = datetime(y + 1, 1, 1, tzinfo=timezone.utc)
        dt = datetime(y, m, d, tzinfo=timezone.utc)
        return y + (dt - start).total_seconds() / (end - start).total_seconds()
    if len(parts) == 2:
        m = int(parts[1])
        return y + (m - 0.5) / 12.0
    return float(y)


def fmt_year_dec(v: float) -> str:
    s = f"{float(v):.6f}".rstrip("0").rstrip(".")
    return s or "0"


def load_exact_date_overrides() -> list[dict]:
    p = HERE / "sources/exact_dates.json"
    if not p.is_file():
        return []
    return json.loads(p.read_text(encoding="utf-8")).get("overrides", [])


def resolve_row_date(
    cid: str,
    side: str,
    yr: int,
    rcell: str,
    ccell: str,
    ref_clean: str,
    ref_map: dict[str, str],
    overrides: list[dict],
) -> str:
    for ov in overrides:
        if ov.get("constant_id") == cid and ov.get("side") == side:
            sub = ov.get("ref_substring", "")
            if sub and (sub in ref_clean or sub in rcell):
                return str(ov["date"])

    candidates: list[str] = [rcell, ccell]
    for k in re.findall(r"\[([A-Za-z0-9_\-]+)\]", rcell):
        if k in ref_map:
            candidates.append(ref_map[k])

    best: tuple[str, int] | None = None
    for cand in candidates:
        found = extract_date_from_text(cand, yr)
        if found is not None and (best is None or found[1] > best[1]):
            best = found
            if best[1] == 3:
                break
    return best[0] if best is not None else f"{yr:04d}"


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


LadderRow = tuple[int, float, str, float, bool, str]


def extract_ladder(
    md_text: str, side: str, cid: str, overrides: list[dict]
) -> tuple[list[LadderRow], list[LadderRow], tuple[float, str] | None]:
    ref_map = parse_ref_section(md_text)
    sections = re.split(r"^##\s+", md_text, flags=re.M)
    raw_rows: list[LadderRow] = []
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
                date_str = resolve_row_date(cid, side, yr, rcell, ccell, ref_clean, ref_map, overrides)
                ydec = date_str_to_year_dec(date_str)
                raw_rows.append((yr, ydec, date_str, float(v), star, ref_clean))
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

    # When a year contains both month/day-dated bounds and year-only ("YYYY") bounds,
    # avoid placing a tighter year-only bound on Jan 1 ahead of an earlier looser dated
    # bound from the same year. Interpolate only the plotting coordinate `ydec` between
    # dated neighbors in tightening order while keeping `date_str` strictly "YYYY".
    by_year_idx: dict[int, list[int]] = {}
    for idx, row in enumerate(raw_rows):
        by_year_idx.setdefault(row[0], []).append(idx)
    for yr, idxs in by_year_idx.items():
        has_fine = any(len(raw_rows[i][2]) > 4 for i in idxs)
        has_coarse = any(len(raw_rows[i][2]) == 4 for i in idxs)
        if not (has_fine and has_coarse):
            continue
        ordered = sorted(
            idxs,
            key=lambda i: (-raw_rows[i][3] if direction == "down" else raw_rows[i][3], raw_rows[i][1]),
        )
        for pos, i in enumerate(ordered):
            r = raw_rows[i]
            if len(r[2]) != 4:
                continue
            prev_dates = [raw_rows[j][1] for j in ordered[:pos] if len(raw_rows[j][2]) > 4]
            next_dates = [raw_rows[j][1] for j in ordered[pos + 1 :] if len(raw_rows[j][2]) > 4]
            prev_t = max(prev_dates) if prev_dates else None
            next_t = min(next_dates) if next_dates else None
            if prev_t is not None and next_t is not None and prev_t < next_t:
                new_ydec = (prev_t + next_t) / 2.0
            elif prev_t is not None:
                new_ydec = min(yr + 0.95, prev_t + 0.015)
            else:
                new_ydec = r[1]
            raw_rows[i] = (r[0], new_ydec, r[2], r[3], r[4], r[5])

    def build_ladder(include_star: bool) -> list[LadderRow]:
        by_t: dict[float, LadderRow] = {}
        for row in raw_rows:
            yr, ydec, date_str, val, st, ref = row
            if not include_star and st:
                continue
            tkey = round(ydec, 6)
            if tkey not in by_t:
                by_t[tkey] = row
            else:
                prev = by_t[tkey][3]
                if (direction == "down" and val < prev) or (direction == "up" and val > prev):
                    by_t[tkey] = row
        ladder: list[LadderRow] = []
        best = float("inf") if direction == "down" else float("-inf")
        for tkey in sorted(by_t):
            row = by_t[tkey]
            val = row[3]
            if (direction == "down" and val < best) or (direction == "up" and val > best):
                best = val
                ladder.append(row)
        return ladder

    return build_ladder(False), build_ladder(True), trivial_best


def fmt_val(v: float) -> str:
    return f"{v:.10g}"


DUAL_SUBTITLES = {
    "15a": "Smallest exponent ω for O(n^ω+o(1)) matrix multiplication",
    "8a": "Classical zero-free region constant R for ζ(s)",
    "4a": "Asymptotic cap set capacity constant Λ in F₃ⁿ",
    "1b": "Minimum overlap constant C_1b",
    "7a": "Irrationality exponent μ(π)",
    "94a": "Asymptotic competitive ratio for online bin packing",
    "43a": "Euclidean Steiner ratio constant",
    "86a": "Algebraic integer trace constant",
    "55a": "Leading coefficient on max degree Δ",
    "9a": "Shannon capacity Θ(C₇)",
    "5a": "Asymptotic Sidon set size coefficient",
    "50a": "Provable approximation ratio for Quantum Max Cut",
    "78a": "Maximum edges / vertices ratio for thrackles",
    "89a": "Asymptotic Ramsey multiplicity constant for K₄",
    "11b": "Critical isoperimetric exponent on the Hamming cube",
    "10c": "Six-standard-deviations discrepancy constant",
    "1a": "First autocorrelation inequality constant C_1a",
    "84b": "Real sum-product exponent",
    "14a": "Smallest state count n with ZFC-independent BB(n)",
    "19a": "Absolute constant in the Berry–Esseen CLT inequality",
    "13a": "Infimal convex area covering every unit-length arc",
}


def clean_dual_subtitle(cid: str, raw_subtitle: str) -> str:
    if cid in DUAL_SUBTITLES:
        return DUAL_SUBTITLES[cid]
    return re.sub(r"\s*\((?:lower|higher)\s*=\s*[^)]+\)\s*", " ", raw_subtitle, flags=re.I).strip()


def build(out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    src = json.loads((HERE / "sources/teorth_optimizationproblems_selected.json").read_text(encoding="utf-8"))
    overrides = load_exact_date_overrides()

    meta_rows = []
    bound_rows = []

    for item in src["constants"]:
        cid = item["constant_id"]
        pri_side = item["side"]
        better = "down" if pri_side == "upper" else "up"

        side_data = {}
        for s in ("lower", "upper"):
            lv, la, triv = extract_ladder(item["markdown"], s, cid, overrides)
            star_extras = [r for r in la if r[4]]
            side_data[s] = (lv, la, star_extras, triv)

            # Emit trivial/classical baseline if it adds a real floor/ceiling
            # (either when there are no dated bounds on this side, or when the
            # first dated bound is tighter than the trivial bound)
            if triv is not None:
                t_val, t_ref = triv
                keep_triv = (
                    not lv
                    or (s == "upper" and t_val > lv[0][3])
                    or (s == "lower" and t_val < lv[0][3])
                )
                if keep_triv:
                    bound_rows.append(
                        {
                            "constant_id": cid,
                            "side": s,
                            "year": "",
                            "date": "",
                            "year_dec": "",
                            "value": fmt_val(t_val),
                            "is_starred": "false",
                            "is_trivial": "true",
                            "reference": t_ref,
                        }
                    )

            for yr, ydec, date_str, val, st, ref in lv:
                bound_rows.append(
                    {
                        "constant_id": cid,
                        "side": s,
                        "year": yr,
                        "date": date_str,
                        "year_dec": fmt_year_dec(ydec),
                        "value": fmt_val(val),
                        "is_starred": "false",
                        "is_trivial": "false",
                        "reference": ref,
                    }
                )
            for yr, ydec, date_str, val, st, ref in star_extras:
                bound_rows.append(
                    {
                        "constant_id": cid,
                        "side": s,
                        "year": yr,
                        "date": date_str,
                        "year_dec": fmt_year_dec(ydec),
                        "value": fmt_val(val),
                        "is_starred": "true",
                        "is_trivial": "false",
                        "reference": ref,
                    }
                )

        pri_lv, pri_la, pri_stars, _ = side_data[pri_side]
        lo_lv, lo_la, lo_stars, lo_triv = side_data["lower"]
        hi_lv, hi_la, hi_stars, hi_triv = side_data["upper"]

        lo_ver = lo_lv[-1][3] if lo_lv else (lo_triv[0] if lo_triv else None)
        hi_ver = hi_lv[-1][3] if hi_lv else (hi_triv[0] if hi_triv else None)
        lo_all = lo_la[-1][3] if lo_la else (lo_triv[0] if lo_triv else None)
        hi_all = hi_la[-1][3] if hi_la else (hi_triv[0] if hi_triv else None)

        all_ver_years = [r[0] for r in lo_lv + hi_lv]
        all_any_years = [r[0] for r in lo_la + hi_la]
        total_stars = len(lo_stars) + len(hi_stars)

        # Recommend log y-axis when both bounds are strictly positive and dynamic range > 15x
        pos_vals = [
            v
            for v in ([r[3] for r in lo_lv + hi_lv] + ([lo_ver] if lo_ver is not None else []) + ([hi_ver] if hi_ver is not None else []))
            if v is not None
        ]
        use_log_y = bool(pos_vals) and min(pos_vals) > 0 and (max(pos_vals) / min(pos_vals) > 15)

        meta_rows.append(
            {
                "constant_id": cid,
                "title": item["title"],
                "subtitle": clean_dual_subtitle(cid, item["subtitle"]),
                "side": pri_side,
                "better": better,
                "n_verified": len(pri_lv),
                "n_lower_verified": len(lo_lv),
                "n_upper_verified": len(hi_lv),
                "n_starred": total_stars,
                "first_year": pri_lv[0][0] if pri_lv else "",
                "latest_verified_year": max(all_ver_years) if all_ver_years else "",
                "latest_verified_value": fmt_val(pri_lv[-1][3]) if pri_lv else "",
                "latest_all_year": max(all_any_years) if all_any_years else "",
                "latest_all_value": fmt_val(pri_la[-1][3]) if pri_la else "",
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
            lineterminator="\n",
        )
        w.writeheader()
        w.writerows(meta_rows)

    with (out_dir / "bounds.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(
            f,
            fieldnames=["constant_id", "side", "year", "date", "year_dec", "value", "is_starred", "is_trivial", "reference"],
            lineterminator="\n",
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
