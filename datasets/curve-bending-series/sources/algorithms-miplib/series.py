"""Counting step for algorithms-miplib: turns this folder's ledger into one cumulative series.

Called by ../../build.py. The shape function it calls records the series in lib.cumulative.RESULTS.
"""

from __future__ import annotations

from pathlib import Path

from lib.cumulative import events_chart
from lib.table import read_csv

HERE = Path(__file__).resolve().parent


def cumulative() -> None:
    # Headline: problems whose status moved forward in each release (solved,
    # proven infeasible, or moved from hard to easy), hand-tallied from the
    # News Log into the status_advances column. Releases with none add no step.
    rows = sorted((row for row in read_csv(HERE / "miplib-solution-releases.csv")
                   if int(row["status_advances"])),
                  key=lambda row: row["release_date"])
    events_chart(
        HERE / "cumulative-algorithms-miplib.png",
        title="MIPLIB 2017: problems with a status advance",
        ylabel="Count to date",
        dates=[row["release_date"] for row in rows],
        weights=[int(row["status_advances"]) for row in rows],
        source_label="MIPLIB 2017 News Log",
        source_url="https://miplib.zib.de/news.html",
        built_by=__file__,
    )
