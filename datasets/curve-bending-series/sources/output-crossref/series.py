"""Counting step for output-crossref: turns this folder's ledger into one cumulative series.

Called by ../../build.py. The shape function it calls records the series in lib.cumulative.RESULTS.
"""

from __future__ import annotations

from pathlib import Path

from lib.cumulative import counts_chart
from lib.table import read_csv

HERE = Path(__file__).resolve().parent


def cumulative() -> None:
    rows = read_csv(HERE / "crossref-dois-by-year.csv")
    counts_chart(
        HERE / "cumulative-output-crossref.png",
        title="Crossref DOI records: cumulative",
        ylabel="DOI records to date, millions",
        period_labels=[row["year"] for row in rows],
        counts=[int(row["dois_created"]) / 1e6 for row in rows],
        source_label="Crossref REST API by created date, vendored as "
                     "crossref-dois-by-year.csv",
        source_url="https://api.crossref.org/works",
        built_by=__file__,
    )
