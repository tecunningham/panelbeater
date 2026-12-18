"""Counting step for algorithms-stockfish: turns this folder's ledger into one cumulative series.

Called by ../../build.py. The shape function it calls records the series in lib.cumulative.RESULTS.
"""

from __future__ import annotations

from pathlib import Path

from lib.chart import year_fraction
from lib.cumulative import staircase_chart
from lib.table import read_csv

HERE = Path(__file__).resolve().parent


def cumulative() -> None:
    rows = read_csv(HERE / "stockfish-ncm-elo.csv")
    staircase_chart(
        HERE / "cumulative-algorithms-stockfish.png",
        title="Stockfish dev builds: measured strength",
        subtitle="Every tested build's Elo vs Stockfish 15 on fixed hardware; "
                 "higher is better",
        ylabel="Elo vs Stockfish 15",
        series=[("", [year_fraction(row["date"]) for row in rows],
                 [float(row["elo_vs_sf15"]) for row in rows])],
        source_label="nextchessmove.com fixed-machine development-build "
                     "tests, vendored as stockfish-ncm-elo.csv",
        source_url="https://nextchessmove.com/dev-builds",
        built_by=__file__,
        note=f"{len(rows):,} tested development builds",
    )
