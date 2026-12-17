"""Counting step for algorithms-cifar10: turns this folder's ledger into one cumulative series.

Called by ../../build.py. The shape function it calls records the series in lib.cumulative.RESULTS.
"""

from __future__ import annotations

from pathlib import Path

from lib.chart import year_fraction
from lib.cumulative import staircase_chart
from lib.table import read_csv

HERE = Path(__file__).resolve().parent


def cumulative() -> None:
    rows = [row for row in read_csv(HERE / "cifar-speedrun-records.csv") if row["date"] >= "2022"]
    staircase_chart(
        HERE / "cumulative-algorithms-cifar10.png",
        title="CIFAR-10 speedrun: standing record",
        subtitle="Seconds to 94% accuracy on one A100; lower is better",
        ylabel="Seconds to 94% accuracy",
        series=[("", [year_fraction(row["date"]) for row in rows],
                 [float(row["seconds"]) for row in rows])],
        ylog=True,
        source_label="dates assembled from releases and announcements in "
                     "cifar-speedrun-records.csv; no official ledger exists",
        source_url="https://github.com/KellerJordan/cifar10-airbench",
        built_by=__file__,
        note="Lower is better.",
    )
