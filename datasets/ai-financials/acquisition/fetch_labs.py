#!/usr/bin/env python3
"""Network step for the lab revenue, valuation and inference-cost series.

Downloads the original files into sources/upstream/<group>/ and records each
in that group's sources.json (URL, retrieval time, SHA-256, size):
  epoch/ai_companies.zip    Epoch AI, Data on AI companies (CC BY 4.0)
  epoch/benchmark_data.zip  Epoch AI, Benchmarking hub download (CC BY 4.0)
  menlo/<report>.pdf        Menlo Ventures, 2026: The State of Enterprise AI

build.py then works offline from these files.
"""
from __future__ import annotations

import hashlib
import json
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
UP = HERE / "sources" / "upstream"
UA = {"User-Agent": "panelbeater-research/1.0"}

FILES = {
    "epoch": [
        ("ai_companies.zip", "https://epoch.ai/data/ai_companies.zip", "application/zip",
         "CC BY 4.0 (Epoch AI)",
         "Epoch AI, Data on AI companies: revenue reports and funding rounds for each lab, each row with its own sources and a confidence rating."),
        ("benchmark_data.zip", "https://epoch.ai/data/benchmark_data.zip", "application/zip",
         "CC BY 4.0 (Epoch AI)",
         "Epoch AI Benchmarking hub download; 16 of its external benchmark files report the dollar cost of each run, used for the inference cost index."),
    ],
    "menlo": [
        ("menlo_ventures_enterprise_ai_report-2026-110326.pdf",
         "https://menlovc.com/wp-content/uploads/2026/11/menlo_ventures_enterprise_ai_report-2026-110326.pdf",
         "application/pdf", "All rights reserved (Menlo Ventures); archived for citation of four published figures",
         "Menlo Ventures, 2026: The State of Enterprise AI (3 November 2026)."),
    ],
}


def main() -> None:
    for group, files in FILES.items():
        d = UP / group
        d.mkdir(parents=True, exist_ok=True)
        entries = []
        for name, url, ctype, lic, notes in files:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r:
                data = r.read()
            (d / name).write_bytes(data)
            entries.append(dict(filename=name, url=url,
                                retrieved_at=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                                sha256=hashlib.sha256(data).hexdigest(), bytes=len(data),
                                content_type=ctype, license=lic, notes=notes))
            print(group, name, len(data))
        (d / "sources.json").write_text(json.dumps({"group": group, "sources": entries}, indent=2) + "\n")


if __name__ == "__main__":
    main()
