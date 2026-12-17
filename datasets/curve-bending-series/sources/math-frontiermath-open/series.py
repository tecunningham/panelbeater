"""Counting step for math-frontiermath-open: turns this folder's ledger into one cumulative series.

Called by ../../build.py. The shape function it calls records the series in lib.cumulative.RESULTS.
"""

from __future__ import annotations

from pathlib import Path

from lib.cumulative import events_chart
from lib.table import read_csv

HERE = Path(__file__).resolve().parent


def cumulative() -> None:
    events = read_csv(HERE / "frontiermath-open-solutions.csv")
    dated = [row for row in events if row["date"]]
    events_chart(
        HERE / "cumulative-math-frontiermath-open.png",
        title="FrontierMath Open Problems",
        ylabel="Problems marked solved",
        dates=sorted(row["date"] for row in dated),
        source_label="epoch.ai problem pages",
        source_url="https://epoch.ai/frontiermath/open-problems",
        built_by=__file__,
        subtitle="Cumulative dated solution events; undated solves omitted",
    )
