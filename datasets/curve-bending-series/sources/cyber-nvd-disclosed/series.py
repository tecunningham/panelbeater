"""Counting step for cyber-nvd-disclosed: turns this folder's ledger into one cumulative series.

Called by ../../build.py. The shape function it calls records the series in lib.cumulative.RESULTS.
"""

from __future__ import annotations

from pathlib import Path

from lib.cumulative import counts_chart
from lib.table import read_csv

HERE = Path(__file__).resolve().parent


SOURCE_URL = "https://nvd.nist.gov/developers/vulnerabilities"


def cumulative() -> None:
    rows = read_csv(HERE / "nvd-by-quarter.csv")
    counts_chart(
        HERE / "cumulative-cyber-nvd-disclosed.png",
        title="NVD-published CVEs: cumulative",
        ylabel="CVEs published to date",
        period_labels=[row["quarter"] for row in rows],
        counts=[int(row["nvd_published"]) for row in rows],
        source_label="NVD API, counted by publication quarter",
        source_url=SOURCE_URL,
        built_by=__file__,
    )
