"""Counting step for cyber-oss-fuzz: turns this folder's ledger into one cumulative series.

Called by ../../build.py. The shape function it calls records the series in lib.cumulative.RESULTS.
"""

from __future__ import annotations

from pathlib import Path

from lib.cumulative import counts_chart
from lib.table import read_csv

HERE = Path(__file__).resolve().parent


SOURCE_URL = "https://osv.dev/list?q=ecosystem%3AOSS-Fuzz"


def cumulative() -> None:
    rows = read_csv(HERE / "ossfuzz-by-quarter.csv")
    counts_chart(
        HERE / "cumulative-cyber-oss-fuzz.png",
        title="OSS-Fuzz vulnerability records: cumulative",
        ylabel="Records published to date",
        period_labels=[row["quarter"] for row in rows],
        counts=[int(row["discoveries"]) for row in rows],
        source_label="OSV OSS-Fuzz archive, bucketed by publication quarter",
        source_url=SOURCE_URL,
        built_by=__file__,
    )
