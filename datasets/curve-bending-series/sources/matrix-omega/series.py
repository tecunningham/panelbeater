"""Counting step for matrix-omega: turns this folder's ledger into one cumulative series.

Called by ../../build.py. The shape function it calls records the series in lib.cumulative.RESULTS.
"""

from __future__ import annotations

from pathlib import Path

from lib.cumulative import staircase_chart
from lib.table import read_csv

HERE = Path(__file__).resolve().parent


def cumulative() -> None:
    rows = read_csv(HERE / "matrix-multiplication-omega.csv")
    staircase_chart(
        HERE / "cumulative-matrix-omega.png",
        title="Matrix-multiplication exponent ω: standing record",
        subtitle="Best proved asymptotic upper bound; lower is better",
        ylabel="Best proved upper bound on ω",
        series=[("", [float(row["year"]) for row in rows],
                 [float(row["omega"]) for row in rows])],
        source_label="matrix-multiplication-omega.csv, a secondary chronology",
        source_url="https://en.wikipedia.org/wiki/Matrix_multiplication_algorithm#Sub-cubic_algorithms",
        built_by=__file__,
        note="Conjectured limit is 2; the 2026 step is AI-credited.",
    )
