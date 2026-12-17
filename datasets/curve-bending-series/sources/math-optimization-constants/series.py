"""Counting step for math-optimization-constants: turns this folder's ledger into one cumulative series.

Called by ../../build.py. The shape function it calls records the series in lib.cumulative.RESULTS.
"""

from __future__ import annotations

from pathlib import Path

from lib.cumulative import events_chart
from lib.table import read_csv

HERE = Path(__file__).resolve().parent


STEP = ("yes", "assumed")


SOURCE_URL = "https://github.com/teorth/optimizationproblems"


def steps() -> list[dict[str, str]]:
    rows = [row for row in read_csv(HERE / "optimization-constants-bounds.csv")
            if row["is_record"] in STEP and row["year"]]
    return sorted(rows, key=lambda row: (int(row["year"]), row["constant"],
                                         row["side"], int(row["row"])))


def cumulative() -> None:
    rows = steps()
    events_chart(
        HERE / "cumulative-math-optimization-constants.png",
        title="Optimization constants: cumulative record steps",
        ylabel="Record steps to date",
        dates=[row["year"] for row in rows],
        source_label="optimization-constants-bounds.csv",
        source_url=SOURCE_URL,
        built_by=__file__,
    )
