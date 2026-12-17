"""Counting step for algorithms-miplib: turns this folder's ledger into one cumulative series.

Called by ../../build.py. The shape function it calls records the series in lib.cumulative.RESULTS.
"""

from __future__ import annotations

from pathlib import Path

from lib.cumulative import events_chart
from lib.table import read_csv

HERE = Path(__file__).resolve().parent


def cumulative() -> None:
    # The same columns the annual bars stack — better incumbents, first feasible
    # solutions, and both kinds of optimality update — summed per release date.
    rows = sorted(read_csv(HERE / "miplib-solution-releases.csv"),
                  key=lambda row: row["release_date"])
    events_chart(
        HERE / "cumulative-algorithms-miplib.png",
        title="MIPLIB 2017 solution updates: cumulative",
        ylabel="Solution updates to date",
        dates=[row["release_date"] for row in rows],
        weights=[int(row["better_incumbents"]) + int(row["first_known_feasible"])
                 + int(row["new_optimal_solutions"]) + int(row["optimal_status_only"])
                 for row in rows],
        source_label="MIPLIB 2017 News Log",
        source_url="https://miplib.zib.de/news.html",
        built_by=__file__,
    )
