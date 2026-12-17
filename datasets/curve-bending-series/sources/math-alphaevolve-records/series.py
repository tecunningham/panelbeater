"""Counting step for math-alphaevolve-records: turns this folder's ledger into one cumulative series.

Called by ../../build.py. The shape function it calls records the series in lib.cumulative.RESULTS.
"""

from __future__ import annotations

from pathlib import Path

from lib.cumulative import events_chart
from lib.table import read_csv

HERE = Path(__file__).resolve().parent


RECORDS = HERE / "alphaevolve-records.csv"


def cumulative() -> None:
    # The same five groups and record filter as related_groups(), pooled into
    # one line for the collection-wide cumulative index.
    selected = {"6.5", "6.7", "6.48", "6.49", "6.50"}
    rows = [
        row
        for row in read_csv(RECORDS)
        if row["problem"] in selected and row["year"] and row.get("is_record", "yes") == "yes"
    ]
    rows.sort(key=lambda row: (int(row["year"]), row["quantity"], int(row["step"])))
    events_chart(
        HERE / "cumulative-math-alphaevolve-records.png",
        title="AlphaEvolve-adjacent construction records: cumulative steps",
        ylabel="Record steps to date",
        dates=[row["year"] for row in rows],
        source_label="alphaevolve-records.csv",
        source_url="https://github.com/google-deepmind/alphaevolve_repository_of_problems",
        built_by=__file__,
    )
