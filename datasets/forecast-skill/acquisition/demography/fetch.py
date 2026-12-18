#!/usr/bin/env python3
"""Network step for the forecast-skill `demography` group.

Downloads the original publishers' files behind the actuarial/demography series and
writes them (as served when <= 2 MB, otherwise as a documented byte-exact gzip or row/column reduction) into
    datasets/forecast-skill/sources/upstream/demography/
together with sources.json (one entry per archived file).

Publishers:
  * UN Population Division, World Population Prospects archive (population.un.org)
  * Office for National Statistics (www.ons.gov.uk)
  * Eurostat (ec.europa.eu) and the DBnomics mirror of two retired Eurostat tables
  * US Social Security Administration (www.ssa.gov) -- currently refused (HTTP 403 from
    the site's CDN for every path, including robots.txt); attempted and logged only.

Usage:  python3 fetch.py [--only wpp,ons,eurostat,dbnomics,ssa]
Stdlib only.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import gzip
import hashlib
import io
import json
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATASET = HERE.parents[1]
OUT = DATASET / "sources" / "upstream" / "demography"  # overridable with --out
UA = "panelbeater-dataset-fetch/1.0"
SIZE_LIMIT = 20 * 1024 * 1024
GZIP_OVER = 2 * 1024 * 1024  # repo-size policy: files above this are gzipped or reduced

LIC_UN = "CC BY 3.0 IGO (United Nations, DESA, Population Division, World Population Prospects)"
LIC_ONS = "Open Government Licence v3.0 (Office for National Statistics)"
LIC_ESTAT = "Eurostat reuse policy: free reuse with attribution (Commission Decision 2011/833/EU; CC BY 4.0)"
LIC_DBN = ("Eurostat data (Eurostat reuse policy, CC BY 4.0) redistributed by DBnomics "
           "(CEPREMAP); DBnomics passes through the provider's licence")

WPP_BASE = "https://population.un.org/wpp/assets/Excel%20Files/5_Archive/"
WPP_VINTAGES = {  # revision year -> archive file actually used (1998 has no Excel archive)
    1992: "WPP1992-Excel-files.zip",
    1994: "WPP1994-Excel-files.zip",
    1996: "WPP1996-Excel-files.zip",
    1998: "WPP1998-CSV-data.zip",
    2000: "WPP2000-CSV-data.zip",
    2002: "WPP2002-CSV-data.zip",
    2004: "WPP2004-CSV-data.zip",
    2006: "WPP2006-CSV-data.zip",
    2008: "WPP2008-CSV-data.zip",
    2010: "WPP2010-CSV-data.zip",
    2012: "WPP2012-CSV-data.zip",
    2015: "WPP2015-CSV-data.zip",
    2017: "WPP2017-CSV-data.zip",
}
WPP2024_URL = ("https://population.un.org/wpp/assets/Excel%20Files/1_Indicator%20(Standard)/"
               "CSV_FILES/WPP2024_Demographic_Indicators_Medium.csv.gz")

ONS_FILE = "https://www.ons.gov.uk/file?uri="
ONS_FILES = {
    "populationprojectionsandestimatesuk.xlsx":
        "/peoplepopulationandcommunity/populationandmigration/populationprojections/datasets/"
        "comparisonofmidyearpopulationestimateswithprojectionsukandconstituentcountries/current/"
        "populationprojectionsandestimatesuk.xlsx",
    "lifeexpectancyprojectionsandestimatesuk.xlsx":
        "/peoplepopulationandcommunity/populationandmigration/populationprojections/datasets/"
        "comparisonoflifeexpectancyestimateswithprojectionsukandconstituentcountries/current/"
        "lifeexpectancyprojectionsandestimatesuk.xlsx",
    "ukcalyr08.xls":
        "/peoplepopulationandcommunity/birthsdeathsandmarriages/lifeexpectancies/adhocs/"
        "0063602008basedmortalityratesukcalendaryear/ukcalyr08.xls",
    "ukcalyr10.xls":
        "/peoplepopulationandcommunity/birthsdeathsandmarriages/lifeexpectancies/adhocs/"
        "0063612010basedmortalityratesukcalendaryear/ukcalyr10.xls",
    "wukprincipal12qxr.xls":
        "/peoplepopulationandcommunity/birthsdeathsandmarriages/lifeexpectancies/datasets/"
        "mortalityratesqxprincipalprojectionunitedkingdom/2012based/wukprincipal12qxr.xls",
    "wukprincipal14qx.xls":
        "/peoplepopulationandcommunity/birthsdeathsandmarriages/lifeexpectancies/datasets/"
        "mortalityratesqxprincipalprojectionunitedkingdom/2014based/wukprincipal14qx.xls",
    "wukprincipal16qx.xls":
        "/peoplepopulationandcommunity/birthsdeathsandmarriages/lifeexpectancies/datasets/"
        "mortalityratesqxprincipalprojectionunitedkingdom/2016based/wukprincipal16qx.xls",
    "ukppp18qx.xls":
        "/peoplepopulationandcommunity/birthsdeathsandmarriages/lifeexpectancies/datasets/"
        "mortalityratesqxprincipalprojectionunitedkingdom/2018based/ukppp18qx.xls",
    "ukppp24qx.xlsx":
        "/peoplepopulationandcommunity/birthsdeathsandmarriages/lifeexpectancies/datasets/"
        "mortalityratesqxprincipalprojectionunitedkingdom/2024based/ukppp24qx.xlsx",
}

ESTAT_SDMX = "https://ec.europa.eu/eurostat/api/dissemination/sdmx/2.1/data/"
ESTAT_FILES = {
    # filename -> (url, notes)
    "proj_19naasmr.csv.gz": (
        ESTAT_SDMX + "proj_19naasmr/?format=SDMX-CSV&compressed=true",
        "EUROPOP2019 assumptions for probability of dying by age, sex and type of projection "
        "(whole table, SDMX-CSV, gzip as served)."),
    "demo_mlifetable_probdeath_F_M_2000on.csv.gz": (
        ESTAT_SDMX + "demo_mlifetable/A.PROBDEATH.F+M../?format=SDMX-CSV&compressed=true&startPeriod=2000",
        "Eurostat life table demo_mlifetable, server-side filtered query: indic_de=PROBDEATH "
        "(probability of dying), sex F and M, all ages and geos, years 2000 onward "
        "(SDMX-CSV, gzip as served). The unfiltered table is ~22.8 MB gzip; this query is the "
        "reduction."),
}

DBN_API = "https://api.db.nomics.world/v22/series/Eurostat/"
DBN_DATASETS = ["proj_15naasmr", "proj_18naasmr"]

SSA_PAGES = (
    [f"https://www.ssa.gov/OACT/TR/TR{y:02d}/III_cyoper.html" for y in range(3, 9)]
    + [f"https://www.ssa.gov/OACT/TR/{y}/III_cyoper.html" for y in (2009, 2010)]
    + [f"https://www.ssa.gov/OACT/TR/{y}/III_A_cyoper.html" for y in range(2011, 2027)]
)


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def get(url: str, retries: int = 3) -> tuple[bytes, str]:
    last = None
    for i in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=600) as r:
                return r.read(), r.headers.get("Content-Type", "")
        except urllib.error.HTTPError as e:
            if e.code in (403, 404):
                raise
            last = e
        except Exception as e:  # noqa: BLE001
            last = e
        time.sleep(5 * (i + 1))
    raise RuntimeError(f"failed {url}: {last}")


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


class Registry:
    def __init__(self) -> None:
        p = OUT / "sources.json"
        self.entries = {e["filename"]: e for e in json.loads(p.read_text())["files"]} if p.exists() else {}

    def add(self, rel: str, data: bytes, **kw) -> None:
        path = OUT / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        e = {"filename": rel, "url": kw.pop("url"), "retrieved_at": now(), "sha256": sha(data),
             "bytes": len(data), "content_type": kw.pop("content_type", ""),
             "license": kw.pop("license"), "notes": kw.pop("notes", "")}
        e.update(kw)
        self.entries[rel] = e
        print(f"  wrote {rel} ({len(data):,} bytes)")

    def save(self) -> None:
        doc = {"group": "demography", "dataset": "forecast-skill",
               "files": [self.entries[k] for k in sorted(self.entries)]}
        (OUT / "sources.json").write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n")


def gz_det(b: bytes) -> bytes:
    """Deterministic gzip (mtime 0, no filename)."""
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", mtime=0, filename="") as g:
        g.write(b)
    return buf.getvalue()


def wpp_member(year: int) -> str:
    """The single archive member derive uses for a revision."""
    if year <= 1996:
        return f"WPP{year}_LIFE_EXPECTANCY_0.xls"
    return f"WPP{year}_Period_Indicators_Medium.csv"


def reduce_wpp2024(raw_gz: bytes) -> bytes:
    """Keep Country/Area rows with Time <= 2023 (estimates) and the columns LocID, Location,
    Time, LEx, IMR, with the original field text unchanged; deterministic gzip."""
    text = gzip.decompress(raw_gz).decode("utf-8-sig")
    rdr = csv.DictReader(io.StringIO(text))
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    cols = ["LocID", "Location", "Time", "LEx", "IMR"]
    w.writerow(cols)
    for r in rdr:
        if r["LocTypeName"] == "Country/Area" and int(r["Time"]) <= 2023:
            w.writerow([r[c] for c in cols])
    return gz_det(buf.getvalue().encode("utf-8"))


def fetch_wpp(reg: Registry) -> None:
    for year, fname in WPP_VINTAGES.items():
        url = WPP_BASE + fname
        data, _ = get(url)
        member = wpp_member(year)
        inner = zipfile.ZipFile(io.BytesIO(data)).read(member)
        reg.add(f"wpp/{member}.gz", gz_det(inner), url=url, content_type="application/gzip",
                license=LIC_UN, original_url=url, original_sha256=sha(data), original_bytes=len(data),
                reduction=(f"Zip member '{member}' extracted byte-for-byte (sha256 {sha(inner)}, "
                           f"{len(inner)} bytes) and gzipped with mtime=0. All other members are not used."),
                notes=(f"WPP {year} Revision, " + ("life expectancy at birth by five-year period (Excel)."
                       if year <= 1996 else "five-year-period indicators (LEx, IMR, ...), medium variant.")))
    data, _ = get(WPP2024_URL)
    red = reduce_wpp2024(data)
    reg.add("wpp/WPP2024_Demographic_Indicators_Medium_countries_LEx_IMR_to2023.csv.gz", red,
            url=WPP2024_URL, content_type="application/gzip", license=LIC_UN,
            original_url=WPP2024_URL, original_sha256=sha(data), original_bytes=len(data),
            reduction=("Rows with LocTypeName == 'Country/Area' and Time <= 2023 only; columns LocID, "
                       "Location, Time, LEx, IMR with field text unchanged; CSV re-written (LF) and "
                       "gzipped with mtime=0."),
            notes="WPP 2024 annual estimates of life expectancy at birth and infant mortality; used as outturn.")


def fetch_ons(reg: Registry) -> None:
    for fname, path in ONS_FILES.items():
        url = ONS_FILE + path
        data, ctype = get(url)
        if len(data) <= GZIP_OVER:
            reg.add(f"ons/{fname}", data, url=url, content_type=ctype, license=LIC_ONS, notes="Archived as served.")
        else:
            reg.add(f"ons/{fname}.gz", gz_det(data), url=url, content_type="application/gzip", license=LIC_ONS,
                    original_url=url, original_sha256=sha(data), original_bytes=len(data),
                    reduction="Whole file, byte-exact, gzipped with mtime=0 (repo size).",
                    notes=f"Served as {ctype}.")


def fetch_eurostat(reg: Registry) -> None:
    for fname, (url, notes) in ESTAT_FILES.items():
        for attempt in range(20):
            data, ctype = get(url)
            if data[:2] == b"\x1f\x8b":
                break
            # Large extractions are queued asynchronously; the API answers with an XML ticket.
            print("  Eurostat queued the extraction; waiting ...")
            time.sleep(30)
        else:
            raise RuntimeError(f"Eurostat never served {url}")
        if fname == "proj_19naasmr.csv.gz":
            red = reduce_sdmx_bsl(data)
            reg.add("eurostat/proj_19naasmr_BSL.csv.gz", red, url=url, content_type="application/gzip",
                    license=LIC_ESTAT, original_url=url, original_sha256=sha(data), original_bytes=len(data),
                    reduction=("Header plus the data lines whose 'projection' field is BSL (baseline), kept "
                               "byte-for-byte in original order; gzipped with mtime=0."),
                    notes=notes)
        else:
            reg.add(f"eurostat/{fname}", data, url=url, content_type=ctype, license=LIC_ESTAT, notes=notes)


def reduce_sdmx_bsl(raw_gz: bytes) -> bytes:
    lines = gzip.decompress(raw_gz).decode("utf-8").splitlines(keepends=True)
    col = lines[0].rstrip("\r\n").split(",").index("projection")
    keep = [lines[0]] + [ln for ln in lines[1:] if ln.split(",")[col] == "BSL"]
    return gz_det("".join(keep).encode("utf-8"))


def dbnomics_rows(page: bytes) -> list[tuple]:
    rows = []
    for s in json.loads(page)["series"]["docs"]:
        dm = s["dimensions"]
        for p, v in zip(s["period"], s["value"]):
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                rows.append((dm["geo"], dm["sex"], dm["age"], dm["projection"], p, repr(float(v))))
    return rows


def fetch_dbnomics(reg: Registry) -> None:
    for ds in DBN_DATASETS:
        off, rows, pages = 0, [], []
        while True:
            q = urllib.parse.urlencode({"dimensions": json.dumps({"projection": ["BSL"]}, separators=(",", ":")),
                                        "limit": 1000, "offset": off, "observations": 1})
            url = f"{DBN_API}{ds}?{q}"
            data, _ = get(url)
            found = json.loads(data)["series"]["num_found"]
            pages.append({"url": url, "sha256": sha(data), "bytes": len(data)})
            rows += dbnomics_rows(data)
            off += 1000
            if off >= found:
                break
        rows.sort()
        buf = io.StringIO()
        w = csv.writer(buf, lineterminator="\n")
        w.writerow(["geo", "sex", "age", "projection", "period", "value"])
        w.writerows(rows)
        red = gz_det(buf.getvalue().encode("utf-8"))
        reg.add(f"dbnomics/{ds}_BSL.csv.gz", red, url=f"{DBN_API}{ds}", content_type="application/gzip",
                license=LIC_DBN, original_url=[p["url"] for p in pages],
                original_sha256=[p["sha256"] for p in pages], original_bytes=[p["bytes"] for p in pages],
                reduction=(f"{len(pages)} JSON pages (limit 1000, BSL filter, observations=1) flattened to one "
                           "row per non-null observation: geo, sex, age, projection, period, value (repr of "
                           "the JSON number); rows sorted; gzipped with mtime=0."),
                notes=(f"DBnomics mirror of retired Eurostat table {ds} (indexed 2022-04-14), baseline "
                       f"projection only ({found} series)."))


def fetch_ssa(reg: Registry) -> None:  # noqa: ARG001 - nothing is archived while refused
    for url in SSA_PAGES:
        try:
            data, _ = get(url, retries=1)
            print(f"  SSA {url}: got {len(data)} bytes (not archived automatically: check REPORT.md)")
        except Exception as e:  # noqa: BLE001
            print(f"  SSA {url}: FAILED {e}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="wpp,ons,eurostat,dbnomics,ssa")
    ap.add_argument("--out", type=Path, default=None, help="write somewhere else (e.g. to verify reproducibility)")
    a = ap.parse_args()
    global OUT
    if a.out:
        OUT = a.out
    OUT.mkdir(parents=True, exist_ok=True)
    reg = Registry()
    steps = {"wpp": fetch_wpp, "ons": fetch_ons, "eurostat": fetch_eurostat,
             "dbnomics": fetch_dbnomics, "ssa": fetch_ssa}
    for name in a.only.split(","):
        print(f"[{name}]")
        steps[name](reg)
        reg.save()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
