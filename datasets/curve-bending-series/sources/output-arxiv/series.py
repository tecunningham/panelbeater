"""Counting step for output-arxiv: turns this folder's ledger into one cumulative series.

Called by ../../build.py. The shape function it calls records the series in lib.cumulative.RESULTS.
"""

from __future__ import annotations

from pathlib import Path

from lib.cumulative import counts_chart
from lib.table import read_csv

HERE = Path(__file__).resolve().parent


def cumulative() -> None:
    rows = read_csv(HERE / "arxiv-by-month.csv")
    counts_chart(
        HERE / "cumulative-output-arxiv.png",
        title="arXiv submissions: cumulative",
        ylabel="Submissions to date, millions",
        period_labels=[row["month"] for row in rows],
        counts=[int(row["submissions"]) / 1e6 for row in rows],
        source_label="arxiv.org/stats download, vendored as arxiv-by-month.csv",
        source_url="https://arxiv.org/stats/monthly_submissions",
        built_by=__file__,
    )
