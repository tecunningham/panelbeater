"""Counting step for output-github-pushes: turns this folder's ledger into one cumulative series.

Called by ../../build.py. The shape function it calls records the series in lib.cumulative.RESULTS.
"""

from __future__ import annotations

from pathlib import Path

from lib.cumulative import counts_chart
from lib.table import read_csv

HERE = Path(__file__).resolve().parent


def cumulative() -> None:
    rows = read_csv(HERE / "github-innovationgraph-global.csv")
    counts_chart(
        HERE / "cumulative-output-github-pushes.png",
        title="Git pushes to GitHub: cumulative",
        ylabel="Git pushes to date, billions",
        period_labels=[row["quarter"] for row in rows],
        counts=[int(row["git_pushes"]) / 1e9 for row in rows],
        source_label="github/innovationgraph, summed over economies here",
        source_url="https://github.com/github/innovationgraph",
        built_by=__file__,
    )
