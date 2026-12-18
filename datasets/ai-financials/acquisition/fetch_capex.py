#!/usr/bin/env python3
"""Network step for capex.csv and topline.csv of datasets/ai-financials.

Downloads, byte-for-byte, from the original publishers into sources/upstream/<group>/:

  sec/     SEC EDGAR XBRL companyconcept API (data.sec.gov) responses: cash purchases of
           property and equipment for Amazon (PaymentsToAcquireProductiveAssets), Alphabet,
           Microsoft, Meta and Oracle (PaymentsToAcquirePropertyPlantAndEquipment).  Each
           response holds every reported duration (3-month, year-to-date, annual) from every
           10-Q/10-K, with filing dates.
  nvidia/  NVIDIA newsroom quarterly results press releases (nvidianews.nvidia.com), one HTML
           page per fiscal quarter from Q1 FY2023 to the latest published one.  The release
           text states that quarter's Data Center revenue.  Data Center is a market platform,
           not a reportable segment, so it is absent from the XBRL company facts on data.sec.gov
           (checked: only dimensionless facts there); the CFO commentaries on www.sec.gov/Archives
           return 403 to automated clients without a contact address, and investor.nvidia.com
           returns 403 as well.
  census/  US Census Bureau C30 construction spending, private, seasonally adjusted annual
           rate, time series workbook (privsatime.xlsx; 'Data center' column).

Each group gets a sources.json (list of {filename, url, retrieved_at, sha256, bytes,
content_type, license, notes}).  Usage:  python3 fetch_capex.py
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import pathlib
import re
import time
import urllib.error
import urllib.request

HERE = pathlib.Path(__file__).resolve().parent
UP = HERE.parent / "sources" / "upstream"
UA = "panelbeater-research/1.0"

SEC_CONCEPTS = [
    # (company, CIK, us-gaap concept)
    ("Amazon", "0001018724", "PaymentsToAcquireProductiveAssets"),
    ("Alphabet", "0001652044", "PaymentsToAcquirePropertyPlantAndEquipment"),
    ("Microsoft", "0000789019", "PaymentsToAcquirePropertyPlantAndEquipment"),
    ("Meta", "0001326801", "PaymentsToAcquirePropertyPlantAndEquipment"),
    ("Oracle", "0001341439", "PaymentsToAcquirePropertyPlantAndEquipment"),
]
SEC_LICENSE = ("US SEC EDGAR data (company filings); public domain US government "
               "distribution of public filings, no usage restrictions (sec.gov privacy & "
               "fair-access policy applies to access).")
NV_LICENSE = ("NVIDIA Corporation press release (nvidianews.nvidia.com); (c) NVIDIA, "
              "public company disclosure, factual figures quoted for research.")
CENSUS_LICENSE = "US Census Bureau, public domain (US government work)."

NV_BASE = "https://nvidianews.nvidia.com/news/"
NV_ORD = {1: "first", 2: "second", 3: "third", 4: "fourth"}
NV_FIRST_FY = 2023

CENSUS_URL = "https://www.census.gov/construction/c30/xlsx/privsatime.xlsx"


def get(url: str) -> tuple[bytes, str]:
    last = None
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=120) as r:
                return r.read(), r.headers.get("Content-Type", "")
        except urllib.error.HTTPError as e:
            if e.code in (403, 404):
                raise
            last = e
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


def save(group: str, fn: str, data: bytes) -> None:
    p = UP / group / fn
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)
    print("ok", group, fn, len(data))


def write_manifest(group: str, entries: list[dict]) -> None:
    (UP / group / "sources.json").write_text(json.dumps(entries, indent=1) + "\n")


def fetch_sec() -> None:
    entries = []
    for name, cik, concept in SEC_CONCEPTS:
        url = f"https://data.sec.gov/api/xbrl/companyconcept/CIK{cik}/us-gaap/{concept}.json"
        data, ctype = get(url)
        fn = f"CIK{cik}_{concept}.json"
        save("sec", fn, data)
        entries.append(entry(fn, url, data, ctype, SEC_LICENSE,
                             f"{name}: us-gaap:{concept} (cash flow statement, investing "
                             "activities), all reported durations from all 10-Q/10-K filings, raw "
                             "XBRL companyconcept API response."))
        time.sleep(0.5)  # SEC fair access: well under 10 requests/second
    write_manifest("sec", entries)


def nv_slug(fy: int, q: int) -> str:
    if q == 4:
        return f"nvidia-announces-financial-results-for-fourth-quarter-and-fiscal-{fy}"
    return f"nvidia-announces-financial-results-for-{NV_ORD[q]}-quarter-fiscal-{fy}"


def fetch_nvidia() -> None:
    entries = []
    fy, q = NV_FIRST_FY, 1
    while True:
        slug = nv_slug(fy, q)
        url = NV_BASE + slug
        try:
            data, ctype = get(url)
        except urllib.error.HTTPError as e:
            print("stop", slug, e.code)
            break
        # Unpublished releases are served (HTTP 200) as the generic newsroom page.
        canon = re.search(rb'<link rel="canonical" href="([^"]+)"', data)
        if not canon or canon.group(1).decode().split("://", 1)[-1] != url.split("://", 1)[-1]:
            print("stop", slug, "(not published)")
            break
        fn = slug + ".html"
        save("nvidia", fn, data)
        entries.append(entry(fn, url, data, ctype, NV_LICENSE,
                             f"NVIDIA quarterly results press release, Q{q} fiscal {fy}; the "
                             "'Data Center' highlights paragraph states that quarter's Data "
                             "Center revenue."))
        q += 1
        if q == 5:
            fy, q = fy + 1, 1
        time.sleep(0.5)
    write_manifest("nvidia", entries)


def fetch_census() -> None:
    data, ctype = get(CENSUS_URL)
    fn = "privsatime.xlsx"
    save("census", fn, data)
    write_manifest("census", [entry(
        fn, CENSUS_URL, data, ctype, CENSUS_LICENSE,
        "C30 Value of Private Construction Put in Place, seasonally adjusted annual rate, "
        "millions of dollars, monthly time series (sheet 'Private SA'); 'Data center' column. "
        "Latest months preliminary (p) or revised (r). Linked from "
        "https://www.census.gov/construction/c30/data/index.html")])


def main() -> None:
    fetch_sec()
    fetch_nvidia()
    fetch_census()


if __name__ == "__main__":
    main()
