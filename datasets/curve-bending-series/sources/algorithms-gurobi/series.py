"""Counting step for algorithms-gurobi: turns this folder's ledger into one cumulative series.

Called by ../../build.py. The shape function it calls records the series in lib.cumulative.RESULTS.
"""

from __future__ import annotations

from pathlib import Path

from lib.chart import year_fraction
from lib.cumulative import staircase_chart
from lib.table import read_csv

HERE = Path(__file__).resolve().parent


def cumulative() -> None:
    rows = sorted(read_csv(HERE / "gurobi-milp-speedups.csv"),
                  key=lambda row: row["date"])
    xs = [2022.0] + [year_fraction(row["date"]) for row in rows]
    ys = [1.0]
    for row in rows:
        ys.append(ys[-1] * float(row["release_speedup"]))
    staircase_chart(
        HERE / "cumulative-algorithms-gurobi.png",
        title="Gurobi MILP speed: cumulative speedup",
        subtitle="Cumulative vendor-reported speedup over v9.5 on fixed "
                 "machines; higher is better",
        ylabel="Speedup factor vs v9.5",
        series=[("", xs, ys)],
        source_label="Gurobi release announcements; vendor-run figures, "
                     "transcribed with URLs in gurobi-milp-speedups.csv",
        source_url=rows[0]["source_url"],
        built_by=__file__,
        note="Higher is better; vendor-reported benchmark.",
    )
