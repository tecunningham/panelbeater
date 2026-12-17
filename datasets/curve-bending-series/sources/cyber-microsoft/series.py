"""Counting step for cyber-microsoft: turns this folder's ledger into one cumulative series.

Called by ../../build.py. The shape function it calls records the series in lib.cumulative.RESULTS.
"""

from __future__ import annotations

from pathlib import Path

from lib.cumulative import counts_chart
from lib.table import read_csv

HERE = Path(__file__).resolve().parent


SOURCE_URL = "https://api.msrc.microsoft.com/cvrf/v3.0/updates"


def cumulative() -> None:
    rows = read_csv(HERE / "msrc-by-month.csv")
    counts_chart(
        HERE / "cumulative-cyber-microsoft.png",
        title="Microsoft security-update CVEs: cumulative",
        ylabel="CVEs to date",
        period_labels=[row["month"] for row in rows],
        counts=[int(row["cves"]) for row in rows],
        source_label="MSRC Security Update Guide, counted in the vendored CSV",
        source_url=SOURCE_URL,
        built_by=__file__,
    )
