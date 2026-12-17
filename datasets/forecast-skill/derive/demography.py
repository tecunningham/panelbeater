#!/usr/bin/env python3
"""Offline derivation for the forecast-skill `demography` group.

derive(src) -> {slug: series-object} in the same per-series structure as the DATA object
embedded in sources/forecast_skill.html (metadata keys + points[{t, y, label, url, credit,
fitted}]).  Every point value y is computed here from the archived upstream files in
src = sources/upstream/demography.  Series metadata text (title, subtitle, caveats, ...) is
read from acquisition/demography/series_text.json (copied text, no point values).

Dependencies: stdlib + xlrd (legacy .xls: WPP 1992-1996 archives, ONS 2008-2018 qx
workbooks) + openpyxl (.xlsx: ONS comparison datasets and 2024-based qx workbook).

Families
  act-wpp-e0-*, act-wpp-imr-*      UN WPP archive revisions vs WPP 2024 estimates
  act-onsuk-qx-*                   ONS NPP qx workbooks (2008-2018 based) vs 2024-based workbook
  act-europop-qx-*                 EUROPOP 2015/2018 (DBnomics mirror), 2019 (Eurostat) vs demo_mlifetable
  act-population-onsuk-*, act-le-onsuk-*   ONS projection-vs-estimate comparison workbooks
Not produced (upstream refused): act-ssa-cost-4y, act-ssa-benefits-4y (www.ssa.gov HTTP 403).
"""
from __future__ import annotations

import csv
import gzip
import io
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATASET = HERE.parent
TEXT = DATASET / "acquisition" / "demography" / "series_text.json"

WPP_BASE = "https://population.un.org/wpp/assets/Excel%20Files/5_Archive/"
WPP_FILES = {1992: "WPP1992-Excel-files.zip", 1994: "WPP1994-Excel-files.zip",
             1996: "WPP1996-Excel-files.zip", 1998: "WPP1998-CSV-data.zip",
             2000: "WPP2000-CSV-data.zip", 2002: "WPP2002-CSV-data.zip",
             2004: "WPP2004-CSV-data.zip", 2006: "WPP2006-CSV-data.zip",
             2008: "WPP2008-CSV-data.zip", 2010: "WPP2010-CSV-data.zip",
             2012: "WPP2012-CSV-data.zip", 2015: "WPP2015-CSV-data.zip",
             2017: "WPP2017-CSV-data.zip"}
WPP_LAST_ESTIMATE = 2023
WPP2024_FILE = "WPP2024_Demographic_Indicators_Medium_countries_LEx_IMR_to2023.csv.gz"  # WPP 2024: estimates to 2023, projections from 2024

ONS_FILE = "https://www.ons.gov.uk/file?uri="
ONS_QX = {
    2008: ("ukcalyr08.xls", "/peoplepopulationandcommunity/birthsdeathsandmarriages/lifeexpectancies/adhocs/0063602008basedmortalityratesukcalendaryear/ukcalyr08.xls"),
    2010: ("ukcalyr10.xls", "/peoplepopulationandcommunity/birthsdeathsandmarriages/lifeexpectancies/adhocs/0063612010basedmortalityratesukcalendaryear/ukcalyr10.xls"),
    2012: ("wukprincipal12qxr.xls", "/peoplepopulationandcommunity/birthsdeathsandmarriages/lifeexpectancies/datasets/mortalityratesqxprincipalprojectionunitedkingdom/2012based/wukprincipal12qxr.xls"),
    2014: ("wukprincipal14qx.xls", "/peoplepopulationandcommunity/birthsdeathsandmarriages/lifeexpectancies/datasets/mortalityratesqxprincipalprojectionunitedkingdom/2014based/wukprincipal14qx.xls"),
    2016: ("wukprincipal16qx.xls", "/peoplepopulationandcommunity/birthsdeathsandmarriages/lifeexpectancies/datasets/mortalityratesqxprincipalprojectionunitedkingdom/2016based/wukprincipal16qx.xls"),
    2018: ("ukppp18qx.xls", "/peoplepopulationandcommunity/birthsdeathsandmarriages/lifeexpectancies/datasets/mortalityratesqxprincipalprojectionunitedkingdom/2018based/ukppp18qx.xls"),
}
ONS_QX_OUTTURN = "ukppp24qx.xlsx"
ONS_POP_PAGE = ("https://www.ons.gov.uk/peoplepopulationandcommunity/populationandmigration/populationprojections/"
                "datasets/comparisonofmidyearpopulationestimateswithprojectionsukandconstituentcountries")
ONS_LE_PAGE = ("https://www.ons.gov.uk/peoplepopulationandcommunity/populationandmigration/populationprojections/"
               "datasets/comparisonoflifeexpectancyestimateswithprojectionsukandconstituentcountries")

EURO_ROUNDS = {2015: ("dbnomics", "proj_15naasmr", "https://db.nomics.world/Eurostat/proj_15naasmr"),
               2018: ("dbnomics", "proj_18naasmr", "https://db.nomics.world/Eurostat/proj_18naasmr"),
               2019: ("eurostat", "proj_19naasmr_BSL.csv.gz",
                      "https://ec.europa.eu/eurostat/databrowser/view/proj_19naasmr/default/table")}
EURO_LIFETABLE = "demo_mlifetable_probdeath_F_M_2000on.csv.gz"


def _read_maybe_gz(path):
    path = Path(path)
    return gzip.decompress(path.read_bytes()) if path.suffix == ".gz" else path.read_bytes()


def _ons_path(src, fname):
    """ONS files over 2 MB are archived gzipped (fetch.py); accept either form."""
    p = src / "ons" / fname
    return p if p.exists() else src / "ons" / (fname + ".gz")


# ----------------------------------------------------------------------------- statistics
def median(xs):
    s = sorted(xs)
    n = len(s)
    m = n // 2
    return s[m] if n % 2 else 0.5 * (s[m - 1] + s[m])


def _ranks(xs):
    idx = sorted(range(len(xs)), key=lambda i: xs[i])
    r = [0.0] * len(xs)
    i = 0
    while i < len(idx):
        j = i
        while j + 1 < len(idx) and xs[idx[j + 1]] == xs[idx[i]]:
            j += 1
        for k in range(i, j + 1):
            r[idx[k]] = (i + j) / 2 + 1
        i = j + 1
    return r


def spearman(a, b):
    ra, rb = _ranks(a), _ranks(b)
    n = len(a)
    ma, mb = sum(ra) / n, sum(rb) / n
    num = sum((x - ma) * (y - mb) for x, y in zip(ra, rb))
    return num / math.sqrt(sum((x - ma) ** 2 for x in ra) * sum((y - mb) ** 2 for y in rb))


def ols_extrap(xs, ys, t):
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    b = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sum((x - mx) ** 2 for x in xs)
    return my + b * (t - mx)


def stats(rows, log):
    """rows: (proj, naive, outturn, proj_base, outturn_base), all on the error scale
    (log for rates).  Returns the family statistics."""
    eo = [p - o for p, nv, o, pb, ob in rows]
    en = [nv - o for p, nv, o, pb, ob in rows]
    mo, mn = median([abs(e) for e in eo]), median([abs(e) for e in en])
    me = sum(eo) / len(eo)
    pc = [p - pb for p, nv, o, pb, ob in rows]
    nc = [nv - pb for p, nv, o, pb, ob in rows]
    rc = [o - ob for p, nv, o, pb, ob in rows]
    f = (lambda x: 100.0 * (math.exp(x) - 1.0)) if log else (lambda x: x)
    return {
        "n": len(rows),
        "level": f(mo),
        "naive": f(mn),
        "skill": mo / mn,
        "rel": f(median([abs(e - me) for e in eo])),
        "rank": 1.0 - spearman(pc, rc),
        "chgskill": median([abs(a - b) for a, b in zip(pc, rc)]) / median([abs(a - b) for a, b in zip(nc, rc)]),
        "mse": me,
    }


# ----------------------------------------------------------------------------- WPP
def _wpp2024(src):
    out = {}
    with gzip.open(src / "wpp" / WPP2024_FILE, "rt", encoding="utf-8") as f:
        for r in csv.DictReader(f):  # already restricted to Country/Area rows by fetch.py
            t = int(r["Time"])
            if t > WPP_LAST_ESTIMATE:
                continue
            out[(int(r["LocID"]), t)] = (float(r["LEx"]) if r["LEx"] else None,
                                          float(r["IMR"]) if r["IMR"] else None)
    return out


def _wpp_vintage(src, v):
    """{locid: {period_start: (e0, imr)}} from the revision's five-year-period file."""
    d = {}
    if v <= 1996:
        import xlrd
        raw = gzip.open(src / "wpp" / f"WPP{v}_LIFE_EXPECTANCY_0.xls.gz").read()
        sh = xlrd.open_workbook(file_contents=raw).sheet_by_index(0)
        hdr = None
        for i in range(sh.nrows):
            row = sh.row_values(i)
            if hdr is None:
                if "1950-1955" in row:
                    hdr = {j: int(c[:4]) for j, c in enumerate(row)
                           if isinstance(c, str) and len(c) == 9 and c[4] == "-"}
                continue
            if isinstance(row[3], float):
                d[int(row[3])] = {s: (float(row[j]), None) for j, s in hdr.items() if isinstance(row[j], float)}
        return d
    member = f"WPP{v}_Period_Indicators_Medium.csv"
    raw = gzip.open(src / "wpp" / (member + ".gz")).read()
    for r in csv.DictReader(io.StringIO(raw.decode("latin-1"))):
        d.setdefault(int(r["LocID"]), {})[int(r["Time"][:4])] = (
            float(r["LEx"]) if r["LEx"] else None, float(r["IMR"]) if r["IMR"] else None)
    return d


def _interp(per, t, k, log):
    xs = sorted(s for s in per if per[s][k] is not None)
    for a, b in zip(xs, xs[1:]):
        ma, mb = a + 2.5, b + 2.5
        if ma <= t <= mb:
            va, vb = per[a][k], per[b][k]
            if log:
                va, vb = math.log(va), math.log(vb)
            w = (t - ma) / (mb - ma)
            return va * (1 - w) + vb * w
    return None


def wpp_rows(v, h, ind, out24, per_all):
    """One row per country.  Projection: period values at midpoints (start+2.5) linearly
    interpolated to calendar year T (log rate for IMR).  Naive: jump-off J = last period ending
    <= revision year, slope = (v_J - v_{J-10})/10, extrapolated from J+2.5.  Base for change
    measures: vintage's own value for period J vs the WPP 2024 mean over the same mid-year to
    mid-year period (trapezoid weights 0.5,1,1,1,1,0.5 on calendar years J..J+5)."""
    k = 0 if ind == "e0" else 1
    log = ind == "imr"
    L = math.log if log else (lambda x: x)
    T = v + h
    J = max(s for s in range(1950, v + 1, 5) if s + 5 <= v)
    w = [0.5, 1, 1, 1, 1, 0.5]
    rows = []
    for loc, per in per_all.items():
        o = out24.get((loc, T), (None, None))[k]
        if o is None:
            continue
        p = _interp(per, T, k, log)
        if p is None or J not in per or (J - 10) not in per or per[J][k] is None or per[J - 10][k] is None:
            continue
        vj, vj2 = L(per[J][k]), L(per[J - 10][k])
        nv = vj + (vj - vj2) / 10 * (T - (J + 2.5))
        bv = [out24.get((loc, y), (None, None))[k] for y in range(J, J + 6)]
        if any(b is None for b in bv):
            continue
        ob = sum(wi * L(b) for wi, b in zip(w, bv)) / 5
        rows.append((p, nv, L(o), vj, ob))
    return rows, J


def derive_wpp(src):
    out24 = _wpp2024(src)
    res = {}
    for v in sorted(WPP_FILES):
        per = _wpp_vintage(src, v)
        for ind in ("e0", "imr"):
            if ind == "imr" and v < 1998:
                continue
            for h in (5, 10, 20):
                if v + h > WPP_LAST_ESTIMATE or (ind == "imr" and h == 20):
                    continue
                rows, _ = wpp_rows(v, h, ind, out24, per)
                st = stats(rows, ind == "imr")
                pt = {"label": f"{v} Revision, target {v + h}", "url": WPP_BASE + WPP_FILES[v]}
                for key in ("level", "naive", "skill", "rel", "rank", "chgskill"):
                    if key == "chgskill" and ind == "imr":
                        continue
                    slug = f"act-wpp-{ind}-{h}y" if key == "level" else f"act-wpp-{ind}-{key}-{h}y"
                    res.setdefault(slug, []).append(dict(pt, t=v, y=round(st[key], 4)))
    return res


# ----------------------------------------------------------------------------- ONS qx
def _yr(c):
    if isinstance(c, (int, float)) and not isinstance(c, bool):
        return int(c)
    if isinstance(c, str):
        s = c.replace("Year", "").strip()
        if s.isdigit():
            return int(s)
    return None


def _qx_sheet(rows):
    years, out = None, {}
    for r in rows:
        if years is None:
            ys = [_yr(c) for c in r[1:]]
            if sum(1 for y in ys if y and 1900 < y < 2200) >= 10:
                years = {j + 1: y for j, y in enumerate(ys) if y and 1900 < y < 2200}
            continue
        a = r[0] if r else None
        if isinstance(a, str) and a.strip().isdigit():
            a = int(a.strip())
        if isinstance(a, float) and a == int(a):
            a = int(a)
        if isinstance(a, int) and 0 <= a <= 100 and a not in out:
            out[a] = {y: float(r[j]) for j, y in years.items()
                      if j < len(r) and isinstance(r[j], (int, float)) and not isinstance(r[j], bool)}
    return out


def load_qx(path):
    """{'M'|'F': {age: {year: qx per 100,000}}} from the principal period-qx sheets."""
    raw = _read_maybe_gz(path)
    if path.name.endswith((".xls", ".xls.gz")):
        import xlrd
        b = xlrd.open_workbook(file_contents=raw)
        sheets = [(s.name, [s.row_values(i) for i in range(s.nrows)]) for s in b.sheets()]
    else:
        import openpyxl
        wb = openpyxl.load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
        sheets = [(ws.title, [list(r) for r in ws.iter_rows(values_only=True)]) for ws in wb.worksheets]
    res = {}
    for name, rows in sheets:
        n = name.lower()
        if "period" not in n or "hle" in n or "lle" in n:
            continue
        sex = "F" if "female" in n else "M" if "male" in n else None
        if sex:
            res[sex] = _qx_sheet(rows)
    return res


def derive_ons_qx(src):
    out = load_qx(_ons_path(src, ONS_QX_OUTTURN))
    last = max(out["M"][0])
    last_actual = max(y for y in out["M"][0] if y <= 2024)  # 2024-based workbook: actual rates to 2024
    res = {}
    for B, (fname, path) in ONS_QX.items():
        v = load_qx(_ons_path(src, fname))
        for h in (5, 10):
            T = B + h
            if T > last_actual or T > last:
                continue
            rows = []
            hy = list(range(B - 10, B + 1))
            for s in ("M", "F"):
                for a in range(101):
                    p = math.log(v[s][a][T])
                    nv = ols_extrap(hy, [math.log(v[s][a][y]) for y in hy], T)
                    rows.append((p, nv, math.log(out[s][a][T]), math.log(v[s][a][B]), math.log(out[s][a][B])))
            st = stats(rows, True)
            pt = {"label": f"{B}-based NPP, target {T}", "url": ONS_FILE + path}
            for key in ("level", "naive", "skill", "rel", "rank"):
                slug = f"act-onsuk-qx-{h}y" if key == "level" else f"act-onsuk-qx-{key}-{h}y"
                res.setdefault(slug, []).append(dict(pt, t=B, y=round(st[key], 4)))
    return res


# ----------------------------------------------------------------------------- EUROPOP
def _age(a):
    if a == "Y_LT1":
        return 0
    if a.startswith("Y") and a[1:].isdigit():
        return int(a[1:])
    return None


def _sdmx(path, keep):
    out = {}
    with gzip.open(path, "rt", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if not keep(r) or r["OBS_VALUE"] == "":
                continue
            a = _age(r["age"])
            if a is not None:
                out[(r["geo"], r["sex"], a, int(r["TIME_PERIOD"]))] = float(r["OBS_VALUE"])
    return out


def _dbnomics(src, ds):
    out = {}
    with gzip.open(src / "dbnomics" / f"{ds}_BSL.csv.gz", "rt", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            a = _age(r["age"])
            if r["projection"] == "BSL" and a is not None:
                out[(r["geo"], r["sex"], a, int(r["period"]))] = float(r["value"])
    return out


def derive_europop(src):
    lt = _sdmx(src / "eurostat" / EURO_LIFETABLE, lambda r: True)
    last = max(k[3] for k in lt)

    def adj(g, s, x, y):  # life table onto the projection's period-cohort age basis
        a, b = lt.get((g, s, x - 1, y)), lt.get((g, s, x, y))
        if not a or not b or a <= 0 or b <= 0:
            return None
        return math.log(math.sqrt(a * b))

    res = {}
    for B, (kind, name, url) in EURO_ROUNDS.items():
        T = B + 5
        if T > last:
            continue
        proj = _dbnomics(src, name) if kind == "dbnomics" else \
            _sdmx(src / "eurostat" / name, lambda r: r["projection"] == "BSL")
        hy = list(range(B - 11, B))  # eleven years ending the year before the base year
        rows = []
        for g in sorted({k[0] for k in proj}):
            for s in ("F", "M"):
                for x in range(1, 85):
                    pT, pB = proj.get((g, s, x, T)), proj.get((g, s, x, B))
                    if not pT or not pB:
                        continue
                    oT, oB = adj(g, s, x, T), adj(g, s, x, B)
                    hv = [adj(g, s, x, y) for y in hy]
                    if oT is None or oB is None or any(h is None for h in hv):
                        continue
                    rows.append((math.log(pT), ols_extrap(hy, hv, T), oT, math.log(pB), oB))
        st = stats(rows, True)
        pt = {"label": f"EUROPOP{B}, target {T}", "url": url}
        for key in ("level", "naive", "skill", "rel", "rank"):
            slug = "act-europop-qx-5y" if key == "level" else f"act-europop-qx-{key}-5y"
            res.setdefault(slug, []).append(dict(pt, t=B, y=round(st[key], 4)))
    return res


# ----------------------------------------------------------------------------- ONS comparisons
def _cmp_sheet(path, name):
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(_read_maybe_gz(path)), read_only=True, data_only=True)
    rows = [list(r) for r in wb[name].iter_rows(values_only=True)]
    hi = next(i for i, r in enumerate(rows) if r and r[0] == "Year")
    hdr = rows[hi]
    data = {}
    for r in rows[hi + 1:]:
        if r and isinstance(r[0], (int, float)):
            data[int(r[0])] = {hdr[j]: r[j] for j in range(1, len(hdr)) if isinstance(r[j], (int, float))}
    return hdr, data


def derive_ons_compare(src):
    res = {}
    specs = [("populationprojectionsandestimatesuk.xlsx", "UK Total", "act-population-onsuk", True, ONS_POP_PAGE),
             ("lifeexpectancyprojectionsandestimatesuk.xlsx", "UK Males", "act-le-onsuk-male", False, ONS_LE_PAGE),
             ("lifeexpectancyprojectionsandestimatesuk.xlsx", "UK Females", "act-le-onsuk-female", False, ONS_LE_PAGE)]
    for fname, sheet, stem, pct, page in specs:
        hdr, data = _cmp_sheet(_ons_path(src, fname), sheet)
        est = hdr[1]
        for h in (10, 20):
            for col in hdr[2:]:
                if not (isinstance(col, str) and col.endswith("-based") and col[:4].isdigit()):
                    continue  # principal projections only (drops e.g. '2020-based migration variant')
                B = int(col[:4])
                T = B + h
                row = data.get(T, {})
                if col in row and est in row:
                    p, e = row[col], row[est]
                    y = abs(100.0 * (p - e) / e) if pct else abs(p - e)
                    res.setdefault(f"{stem}-{h}y", []).append(
                        {"t": B, "y": round(y, 2), "label": f"{B}-based NPP, target {T}", "url": page})
    return res


# ----------------------------------------------------------------------------- entry point
def derive(src: Path) -> dict[str, object]:
    src = Path(src)
    text = json.loads(TEXT.read_text(encoding="utf-8"))["series"]
    pts = {}
    for fn in (derive_wpp, derive_ons_qx, derive_europop, derive_ons_compare):
        pts.update(fn(src))
    out = {}
    for slug in sorted(pts):
        meta = dict(text[slug])
        meta["points"] = [{"credit": "unknown" if "-naive-" in slug else "human", "fitted": True, "label": p["label"], "t": p["t"],
                           "url": p["url"], "y": p["y"]} for p in sorted(pts[slug], key=lambda p: p["t"])]
        out[slug] = meta
    return out


def _vendored():
    html = (DATASET / "sources" / "forecast_skill.html").read_text(encoding="utf-8")
    i = html.index("const DATA = ") + len("const DATA = ")
    data, _ = json.JSONDecoder().raw_decode(html, i)
    return {s["slug"]: s for s in data["series"]}


def main() -> int:
    src = DATASET / "sources" / "upstream" / "demography"
    got = derive(src)
    ven = _vendored()
    mine = sorted(s for s in ven if ven[s]["domain"] == "actuarial")
    print(f"{'slug':34s} {'n_new':>5s} {'n_old':>5s} {'max_abs':>9s} {'max_rel':>9s}  added/removed/meta")
    for slug in mine:
        if slug not in got:
            print(f"{slug:34s}  NOT DERIVED (upstream failed; see REPORT.md)")
            continue
        old = {p["t"]: p for p in ven[slug]["points"]}
        new = {p["t"]: p for p in got[slug]["points"]}
        common = sorted(set(old) & set(new))
        da = max((abs(new[t]["y"] - old[t]["y"]) for t in common), default=0.0)
        dr = max((abs(new[t]["y"] - old[t]["y"]) / abs(old[t]["y"]) for t in common if old[t]["y"]), default=0.0)
        lab = sum(1 for t in common if (new[t]["label"], new[t]["url"]) != (old[t]["label"], old[t]["url"]))
        meta_diff = [k for k in ven[slug] if k != "points" and ven[slug][k] != got[slug].get(k)]
        print(f"{slug:34s} {len(new):5d} {len(old):5d} {da:9.4g} {dr:9.4g}  "
              f"+{sorted(set(new) - set(old))} -{sorted(set(old) - set(new))}"
              f"{' label/url diffs=' + str(lab) if lab else ''}{' meta=' + str(meta_diff) if meta_diff else ''}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
