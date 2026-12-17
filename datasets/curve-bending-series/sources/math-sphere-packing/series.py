"""Counting step for math-sphere-packing: turns this folder's ledger into one cumulative series.

Called by ../../build.py. The shape function it calls records the series in lib.cumulative.RESULTS.
"""

from __future__ import annotations

from pathlib import Path

from lib.cumulative import events_chart
from lib.table import read_csv

HERE = Path(__file__).resolve().parent


def cumulative() -> None:
    # The bound changes functional form across the ladder and constant_c is
    # non-numeric in several rows, so the main chart counts steps rather than
    # plotting a value; the cumulative view mirrors that count.
    rows = read_csv(HERE / "sphere-packing-lower-bound-records.csv")
    events_chart(
        HERE / "cumulative-math-sphere-packing.png",
        title="Sphere-packing lower bound: cumulative record steps",
        subtitle="Cumulative count of published improvements; the bound's "
                 "changing functional form precludes one numeric axis",
        ylabel="Cumulative improvements to the bound",
        dates=[row["year"] for row in rows],
        source_label="sphere-packing-lower-bound-records.csv; source URLs "
                     "carried row-by-row",
        source_url=sorted({row["source_url"] for row in rows})[0],
        built_by=__file__,
    )
