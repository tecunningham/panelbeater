#!/usr/bin/env python3
"""Network step for the `weather` group of datasets/forecast-skill.

Downloads (exact bytes) into sources/upstream/weather/:
  - NHC official-forecast (OFCL) verification tables, Atlantic basin (PDF):
      1970-present track errors (tropical storms + hurricanes, no TDs)
      1990-present intensity errors (all tropical cyclones)
  - WMO Lead Centre for Deterministic NWP Verification (hosted by ECMWF)
    plot-data JSON for 500 hPa height anomaly correlation, N. Hem. extratropics,
    vs analysis, monthly time series, at T+72/120/168/240 h.

Then transcribes the NHC PDF tables into small CSVs (year, lead, error, N, page)
by text extraction with pdfplumber, and writes sources.json.

Usage: python3 fetch.py            (needs network + pdfplumber)
"""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import json
import re
import sys
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE.parents[1] / "sources" / "upstream" / "weather"

NHC_LICENSE = "US Government work (NOAA/NWS National Hurricane Center), public domain in the US"
ECMWF_LICENSE = ("ECMWF / WMO Lead Centre for Deterministic NWP Verification; ECMWF terms of use "
                 "https://www.ecmwf.int/en/terms-use (ECMWF web content is published under CC BY 4.0; attribute ECMWF/WMO LC-DNV)")

NHC_FILES = {
    "nhc_1970-present_OFCL_ATL_annual_trk_errors_noTDs.pdf":
        "https://www.nhc.noaa.gov/verification/pdfs/1970-present_OFCL_ATL_annual_trk_errors_noTDs.pdf",
    "nhc_1990-present_OFCL_ATL_annual_int_errors.pdf":
        "https://www.nhc.noaa.gov/verification/pdfs/1990-present_OFCL_ATL_annual_int_errors.pdf",
}
ECMWF_STEPS = [72, 120, 168, 240]
ECMWF_URL = ("https://wmolcdnv.ecmwf.int/api/plot-data/?field=z500&score=ccaf&domain=n.hem"
             "&reference=an&plotType=timeseries&steps={steps}&runningMean=1")

LEADS = ["0", "12", "24", "36", "48", "72", "96", "120"]


def get(url: str) -> tuple[bytes, str]:
    req = urllib.request.Request(url, headers={"User-Agent": "panelbeater-dataset-fetch/1.0"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read(), r.headers.get("Content-Type", "")


def parse_nhc_pdf(path: Path) -> list[dict]:
    """Parse the per-year rows of an NHC annual-errors table (text layer, no OCR).

    Each table row is: Year, then (Error, N) pairs for leads 0,12,24,36,48,72,96,120 h,
    with cells blank for leads not yet verified (e.g. 36 h before 1988, 96/120 h before
    2001). Each pair is assigned to the lead whose "Error" column header is nearest in x.
    """
    import pdfplumber  # only needed at fetch time

    rows = []
    with pdfplumber.open(path) as pdf:
        for pno, page in enumerate(pdf.pages, start=1):
            words = page.extract_words()
            err_hdr = sorted((w for w in words if w["text"] == "Error"), key=lambda w: w["x0"])
            if len(err_hdr) != len(LEADS):
                raise RuntimeError(f"page {pno}: expected {len(LEADS)} Error headers, got {len(err_hdr)}")
            hdr_x = [(w["x0"] + w["x1"]) / 2 for w in err_hdr]
            lines: dict[int, list] = {}
            for w in words:
                lines.setdefault(round(w["top"]), []).append(w)
            for top in sorted(lines):
                ws = sorted(lines[top], key=lambda w: w["x0"])
                if not re.fullmatch(r"(19[6-9]\d|20[0-4]\d)", ws[0]["text"]):
                    continue
                year = int(ws[0]["text"])
                nums = ws[1:]
                if len(nums) % 2 or not all(re.fullmatch(r"\d+(\.\d)?", w["text"]) for w in nums):
                    raise RuntimeError(f"bad row for {year} on page {pno}: {[w['text'] for w in nums]}")
                used = set()
                for i in range(0, len(nums), 2):
                    e, n = nums[i], nums[i + 1]
                    xc = (e["x0"] + e["x1"]) / 2
                    k = min(range(len(LEADS)), key=lambda j: abs(hdr_x[j] - xc))
                    if k in used or abs(hdr_x[k] - xc) > 20:
                        raise RuntimeError(f"ambiguous column for {year} p{pno} value {e['text']}")
                    used.add(k)
                    rows.append({"year": year, "lead_h": int(LEADS[k]), "error": e["text"],
                                 "n": n["text"], "page": pno})
    return rows


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    entries = []

    for fn, url in NHC_FILES.items():
        data, ctype = get(url)
        (OUT / fn).write_bytes(data)
        entries.append({"filename": fn, "url": url, "retrieved_at": now,
                        "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data),
                        "content_type": ctype, "license": NHC_LICENSE,
                        "notes": "Raw PDF table; NHC publishes no machine-readable version of these annual tables "
                                 "(verification page https://www.nhc.noaa.gov/verification/verify5.shtml links PDFs only)."})

    for steps in ECMWF_STEPS:
        url = ECMWF_URL.format(steps=steps)
        data, ctype = get(url)
        fn = f"ecmwf_wmolcdnv_z500_ccaf_nhem_an_T{steps}.json"
        (OUT / fn).write_bytes(data)
        entries.append({"filename": fn, "url": url, "retrieved_at": now,
                        "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data),
                        "content_type": ctype, "license": ECMWF_LICENSE,
                        "notes": f"Plotly JSON behind https://wmolcdnv.ecmwf.int/plot?field=z500&score=ccaf&domain=n.hem"
                                 f"&reference=an&plotType=timeseries&steps={steps}&runningMean=1 ; monthly ACC (%) per "
                                 f"centre and run (00/12 UTC); the 'ECMWF 00' trace is used."})

    # Transcriptions of the PDF tables (text extraction, not OCR).
    for fn, out_csv in [("nhc_1970-present_OFCL_ATL_annual_trk_errors_noTDs.pdf", "nhc_atl_track_transcription.csv"),
                        ("nhc_1990-present_OFCL_ATL_annual_int_errors.pdf", "nhc_atl_intensity_transcription.csv")]:
        rows = parse_nhc_pdf(OUT / fn)
        with (OUT / out_csv).open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=["year", "lead_h", "error", "n", "page"])
            w.writeheader()
            w.writerows(rows)
        b = (OUT / out_csv).read_bytes()
        entries.append({"filename": out_csv, "url": NHC_FILES[fn], "retrieved_at": now,
                        "sha256": hashlib.sha256(b).hexdigest(), "bytes": len(b), "content_type": "text/csv",
                        "license": NHC_LICENSE,
                        "notes": f"Transcription of {fn}: every per-year (Error, N) cell, extracted from the PDF text "
                                 f"layer with pdfplumber (no OCR); 'page' is the 1-based PDF page. Multi-year summary "
                                 f"rows (e.g. 1970-79) are excluded. derive/weather.py re-checks this CSV against the "
                                 f"PDF when pdfplumber is installed."})

    (OUT / "sources.json").write_text(json.dumps(entries, indent=2) + "\n")
    print(f"wrote {len(entries)} files to {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
