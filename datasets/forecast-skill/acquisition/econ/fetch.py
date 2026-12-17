#!/usr/bin/env python3
"""Network step for the `econ` group of datasets/forecast-skill.

Downloads, byte-for-byte, into sources/upstream/econ/:

1. Philadelphia Fed SPF Error Statistics data files (median SPF forecasts at
   horizons 1-5 and five real-time realisation measures, by target quarter),
   plus the accompanying documentation text files:
     RGDP (transformation 3: annualised q/q growth), UNEMP (1: level),
     CPI (1: level, which for CPI is already annualised q/q inflation).
2. IMF World Economic Outlook vintages of real GDP growth (NGDP_RPCH), every
   April/October vintage April 2008 .. latest, country table (WEO) and
   aggregates table (WEOAGG).  imf.org refuses automated access (Akamai
   "Access Denied", HTTP 403, checked 2026-12-14 for the WEO database pages
   and the WEO<Mon><YYYY>all download files), so these are taken from the
   DBnomics mirror of the official IMF files (api.db.nomics.world, v22).
   One JSON file per (table, vintage) holding the raw API response(s); when
   the API paginates, the pages are stored as a JSON list of responses.

Writes sources.json (filename, url, retrieved_at, sha256, bytes, content_type,
license, notes).  Usage:  python3 fetch.py
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import pathlib
import time
import urllib.request

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE.parent.parent / "sources" / "upstream" / "econ"
UA = "panelbeater-dataset-fetch/1.0"

SPF_BASE = ("https://www.philadelphiafed.org/-/media/FRBP/Assets/Surveys-And-Data/"
            "survey-of-professional-forecasters/data-files/")
SPF_FILES = [
    "RGDP/Data_SPF_Error_Statistics_RGDP_3_AIC.xls",
    "UNEMP/Data_SPF_Error_Statistics_UNEMP_1_AIC.xls",
    "CPI/Data_SPF_Error_Statistics_CPI_1_AIC.xls",
    "RGDP/SPF_Error_Statistics_RGDP_3_AICt.txt",
    "UNEMP/SPF_Error_Statistics_UNEMP_1_AICt.txt",
    "CPI/SPF_Error_Statistics_CPI_1_AICt.txt",
]
SPF_LICENSE = ("Federal Reserve Bank of Philadelphia, Real-Time Data Research Center; "
               "public data, free to use with attribution (philadelphiafed.org terms of use).")
IMF_LICENSE = ("IMF World Economic Outlook database, (c) IMF; free reuse with attribution under "
               "IMF Copyright and Usage terms. Retrieved via DBnomics (a redistribution/mirror, "
               "data licence follows the original provider).")

DBN = "https://api.db.nomics.world/v22"


def get(url: str) -> tuple[bytes, str]:
    last = None
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=120) as r:
                return r.read(), r.headers.get("Content-Type", "")
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(2 + 3 * attempt)
    raise RuntimeError(f"{url}: {last}")


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def entry(fn: str, url: str, data: bytes, ctype: str, lic: str, notes: str) -> dict:
    return {"filename": fn, "url": url, "retrieved_at": now(),
            "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data),
            "content_type": ctype, "license": lic, "notes": notes}


def weo_vintages() -> list[str]:
    raw, _ = get(f"{DBN}/datasets/IMF?limit=500")
    codes = [d["code"] for d in json.loads(raw)["datasets"]["docs"]]
    return sorted(c.split(":", 1)[1] for c in codes if c.startswith("WEO:"))


def fetch_dbn_series(table: str, vintage: str) -> tuple[bytes, str]:
    """All NGDP_RPCH series of IMF/<table>:<vintage>, with observations."""
    base = f"{DBN}/series/IMF/{table}:{vintage}/.NGDP_RPCH.?observations=1&limit=1000"
    pages, offset = [], 0
    while True:
        raw, _ = get(base + f"&offset={offset}")
        doc = json.loads(raw)
        pages.append(raw)
        s = doc["series"]
        offset += len(s["docs"])
        if offset >= s["num_found"] or not s["docs"]:
            break
    data = pages[0] if len(pages) == 1 else b"[" + b",".join(pages) + b"]"
    return data, base


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    entries = []
    for f in SPF_FILES:
        url = SPF_BASE + f
        data, ctype = get(url)
        fn = "spf/" + f.split("/")[-1]
        (OUT / fn).parent.mkdir(parents=True, exist_ok=True)
        (OUT / fn).write_bytes(data)
        kind = "data file (BIFF Excel worksheet)" if f.endswith(".xls") else "documentation text"
        entries.append(entry(fn, url, data, ctype, SPF_LICENSE,
                             f"SPF Error Statistics {kind}; linked from "
                             "https://www.philadelphiafed.org/surveys-and-data/real-time-data-research/error-statistics"))
        print("ok", fn, len(data))
    for v in weo_vintages():
        for table in ("WEO", "WEOAGG"):
            data, url = fetch_dbn_series(table, v)
            fn = f"weo/{table}_{v}_NGDP_RPCH.json"
            (OUT / fn).parent.mkdir(parents=True, exist_ok=True)
            (OUT / fn).write_bytes(data)
            entries.append(entry(fn, url, data, "application/json", IMF_LICENSE,
                                 f"IMF WEO {v} vintage, table {table}, indicator NGDP_RPCH "
                                 "(real GDP, annual % change), all series, raw DBnomics API v22 response. "
                                 "Original publisher: IMF (imf.org blocked automated access, HTTP 403)."))
            print("ok", fn, len(data))
            time.sleep(0.5)
    (OUT / "sources.json").write_text(json.dumps(entries, indent=1) + "\n")


if __name__ == "__main__":
    main()
