"""Offline derivation of capex.csv and topline.csv (all series but OpenAI + Anthropic).

Inputs (archived by acquisition/fetch_capex.py), under src = sources/upstream/:
  sec/CIK<cik>_<concept>.json   SEC XBRL companyconcept API responses
  nvidia/<slug>.html            NVIDIA quarterly results press releases
  census/privsatime.xlsx        Census C30 private construction, SAAR

capex (one series per company, $B per quarter, cash purchases of property and equipment):
  Amazon us-gaap:PaymentsToAcquireProductiveAssets; Alphabet, Microsoft, Meta, Oracle
  us-gaap:PaymentsToAcquirePropertyPlantAndEquipment.  For each (start, end) duration the
  value of the most recently filed fact is used (later filings restate comparatives).  A
  quarter is the 3-month fact when one was reported, otherwise the difference of two
  year-to-date facts with the same fiscal-year start (n months less n-3 months; every
  fourth quarter is the 10-K annual figure less the 9-month YTD).  Dated at the fiscal
  quarter's end date as reported (calendar quarter ends, except Oracle: Feb/May/Aug/Nov).
  Quarters ending 2022-01-01 or later.  period = fiscal quarter (FY named by its end year).

topline (annualized $B):
  Big-4 capex: 4 x (Amazon + Alphabet + Microsoft + Meta) for calendar quarters in which
    all four are available.
  Nvidia data-center revenue: 4 x the quarter's Data Center revenue as stated in the
    press release's 'Data Center' highlights paragraph ("<Nth>-quarter revenue was ...
    $X billion").  Dated at the last day of the nominal fiscal-quarter month (Apr, Jul,
    Oct, Jan; Nvidia's quarters end on the last Sunday of that month or the first days of
    the next).
  US data-center construction: Census 'Data center' column of sheet 'Private SA'
    (millions -> $B), months from 2022-01, dated the 15th.  Preliminary (p) and revised
    (r) months are flagged in the note.
"""
from __future__ import annotations

import calendar
import html
import json
import re
from datetime import date, timedelta
from pathlib import Path

import openpyxl

CAPEX = [
    # series, CIK, concept, fiscal-year-end month
    ("Amazon", "0001018724", "PaymentsToAcquireProductiveAssets", 12),
    ("Alphabet", "0001652044", "PaymentsToAcquirePropertyPlantAndEquipment", 12),
    ("Microsoft", "0000789019", "PaymentsToAcquirePropertyPlantAndEquipment", 6),
    ("Meta", "0001326801", "PaymentsToAcquirePropertyPlantAndEquipment", 12),
    ("Oracle", "0001341439", "PaymentsToAcquirePropertyPlantAndEquipment", 5),
]
BIG4 = ("Amazon", "Alphabet", "Microsoft", "Meta")
START = "2022-01-01"
ORD = {"first": 1, "second": 2, "third": 3, "fourth": 4}
MON = {m: i for i, m in enumerate(calendar.month_abbr) if m}


def _fmt(v: float) -> str:
    return f"{v:.4f}".rstrip("0").rstrip(".")


def _row(d: str, series: str, v: float, period: str = "", note: str = "") -> dict:
    return {"date": d, "series": series, "value_usd_b": _fmt(v), "period": period,
            "is_estimate": "false", "note": note}


def _months(start: str, end: str) -> int:
    s, e = date.fromisoformat(start), date.fromisoformat(end) + timedelta(days=1)
    return round((e - s).days / 30.44)


def _fiscal(end: str, fy_end_month: int) -> str:
    e = date.fromisoformat(end)
    k = (e.month - fy_end_month) % 12  # months after fiscal year end
    q = 4 if k == 0 else k // 3
    fy = e.year if e.month <= fy_end_month else e.year + 1
    return f"FY{fy} Q{q}"


def _sec_quarters(path: Path) -> dict[str, tuple[int, str]]:
    """{end date: (quarterly value in USD, how derived)}."""
    facts = json.loads(path.read_text(encoding="utf-8"))["units"]["USD"]
    latest: dict[tuple[str, str], tuple[tuple[str, str], int]] = {}
    for f in facts:
        if "start" not in f:
            continue
        k, key = (f["start"], f["end"]), (f["filed"], f["accn"])
        if k not in latest or key > latest[k][0]:
            latest[k] = (key, f["val"])
    vals = {k: v for k, (_, v) in latest.items()}
    out = {}
    for end in sorted({e for _, e in vals}):
        spans = sorted((_months(s, e), s, v) for (s, e), v in vals.items() if e == end)
        direct = [v for m, _, v in spans if m == 3]
        if direct:
            out[end] = (direct[0], "")
            continue
        for m, s, v in spans:
            prev = [v2 for (s2, e2), v2 in vals.items() if s2 == s and _months(s2, e2) == m - 3]
            if m in (6, 9, 12) and prev:
                out[end] = (v - prev[0], f"{m}-month year-to-date less {m - 3}-month year-to-date")
                break
    return out


def capex(src: Path) -> list[dict]:
    rows = []
    for name, cik, concept, fye in CAPEX:
        q = _sec_quarters(src / "sec" / f"CIK{cik}_{concept}.json")
        for end, (v, how) in q.items():
            if end >= START:
                rows.append(_row(end, name, v / 1e9, _fiscal(end, fye), how))
    rows.sort(key=lambda r: (r["series"], r["date"]))
    return rows


def _big4(capex_rows: list[dict]) -> list[dict]:
    by: dict[str, dict[str, float]] = {}
    for r in capex_rows:
        if r["series"] in BIG4:
            by.setdefault(r["date"], {})[r["series"]] = float(r["value_usd_b"])
    return [_row(d, "Big-4 capex", 4 * sum(v.values()), "", "4 x quarterly sum")
            for d, v in sorted(by.items()) if len(v) == len(BIG4)]


def _text(raw: str) -> str:
    raw = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", raw, flags=re.S)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", raw)))


def _nvidia(src: Path) -> list[dict]:
    rows = []
    for p in sorted((src / "nvidia").glob("*.html")):
        m = re.fullmatch(r"nvidia-announces-financial-results-for-(first|second|third|fourth)"
                         r"-quarter(?:-and)?-fiscal-(\d{4})\.html", p.name)
        q, fy = ORD[m.group(1)], int(m.group(2))
        t = _text(p.read_text(encoding="utf-8"))
        hit = re.search(r"Data Center (First|Second|Third|Fourth)-quarter revenue was "
                        r"(?:a record )?\$([\d.]+) billion", t)
        if not hit or ORD[hit.group(1).lower()] != q:
            raise ValueError(f"{p.name}: Data Center revenue sentence not found")
        month = {1: 4, 2: 7, 3: 10, 4: 1}[q]
        year = fy if q == 4 else fy - 1
        d = date(year, month, calendar.monthrange(year, month)[1]).isoformat()
        rows.append(_row(d, "Nvidia data-center revenue", 4 * float(hit.group(2)),
                         f"FY{fy} Q{q}", f"4 x quarterly ${hit.group(2)}B (press release)"))
    return rows


def _census(src: Path) -> list[dict]:
    wb = openpyxl.load_workbook(src / "census" / "privsatime.xlsx", read_only=True, data_only=True)
    ws = wb["Private SA"]
    rows, col = [], None
    for r in ws.iter_rows(values_only=True):
        if col is None:
            if r and r[0] == "Date":
                col = list(r).index("Data center")
            continue
        m = re.fullmatch(r"([A-Z][a-z]{2})-(\d{2})([pr]?)", str(r[0] or ""))
        if not m or r[col] is None:
            continue
        yy = int(m.group(2))
        year = 2000 + yy if yy < 90 else 1900 + yy
        d = f"{year:04d}-{MON[m.group(1)]:02d}-15"
        if d < START:
            continue
        note = {"p": "preliminary", "r": "revised", "": ""}[m.group(3)]
        rows.append(_row(d, "US data-center construction", r[col] / 1000, "", note))
    wb.close()
    return sorted(rows, key=lambda r: r["date"])


def derive(src: Path) -> dict[str, list[dict]]:
    src = Path(src)
    if (src / "upstream").is_dir():
        src = src / "upstream"
    cap = capex(src)
    top = _big4(cap) + _nvidia(src) + _census(src)
    top.sort(key=lambda r: (r["series"], r["date"]))
    return {"capex": cap, "topline": top}


if __name__ == "__main__":
    import csv
    import sys

    out = derive(Path(__file__).resolve().parent.parent / "sources" / "upstream")
    for k, rows in out.items():
        w = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]), lineterminator="\n")
        print(f"# {k}")
        w.writeheader()
        w.writerows(rows)
