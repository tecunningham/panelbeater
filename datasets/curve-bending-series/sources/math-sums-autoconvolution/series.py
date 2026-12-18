"""Counting step for math-sums-autoconvolution: turns this folder's ledger into one cumulative series.

Called by ../../build.py. The shape function it calls records the series in lib.cumulative.RESULTS.
"""

from __future__ import annotations

from pathlib import Path

from lib.cumulative import staircase_chart
from lib.table import read_csv

HERE = Path(__file__).resolve().parent


def cumulative() -> None:
    rows = [
        row for row in read_csv(HERE / "sums-autoconvolution-records.csv")
        if row["problem"] in ("6.44", "6.3") and row["value"]
        and row["is_record"] == "yes"
    ]
    series = []
    for problem in ("6.44", "6.3"):
        local = sorted((row for row in rows if row["problem"] == problem),
                       key=lambda row: (int(row["year"]), int(row["step"])))
        series.append((local[0]["quantity"],
                       [float(row["year"]) for row in local],
                       [float(row["value"]) for row in local]))
    staircase_chart(
        HERE / "cumulative-math-sums-autoconvolution.png",
        title="Sums-and-differences and autoconvolution constants: "
              "standing records",
        subtitle="Two related standing lower-bound ladders; higher is better",
        ylabel="Best known lower bound",
        series=series,
        source_label="sums-autoconvolution-records.csv, transcribed from the "
                     "paper and cited follow-ons",
        source_url=sorted({row["ref"] for row in rows if row["ref"]})[0],
        built_by=__file__,
        note="Higher is better for both ladders.",
    )
