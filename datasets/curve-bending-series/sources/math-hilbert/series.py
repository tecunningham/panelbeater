"""Counting step for math-hilbert: turns this folder's ledger into one cumulative series.

Called by ../../build.py. The shape function it calls records the series in lib.cumulative.RESULTS.
"""

from __future__ import annotations

from pathlib import Path

from lib.cumulative import ledger_remaining_chart

HERE = Path(__file__).resolve().parent


def cumulative() -> None:
    ledger_remaining_chart(
        HERE / "hilbert-problems.csv",
        HERE / "cumulative-math-hilbert.png",
        __file__,
    )
