"""Counting step for integer-factorization: turns this folder's ledger into one cumulative series.

Called by ../../build.py. The shape function it calls records the series in lib.cumulative.RESULTS.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

from lib.chart import year_fraction
from lib.cumulative import staircase_chart
from lib.table import read_csv

HERE = Path(__file__).resolve().parent


def cumulative() -> None:
    rows = sorted(
        (row for row in read_csv(HERE / "factoring-records.csv")
         if row["domain"] == "integer_factorization"),
        key=lambda row: row["date"],
    )
    xs: list[float] = []
    ys: list[float] = []
    best = 0
    last_record = rows[0]["date"]
    for row in rows:
        digits = int(row["digits"])
        if digits > best:
            best = digits
            xs.append(year_fraction(row["date"]))
            ys.append(float(digits))
            last_record = row["date"]
    stalled_since = date.fromisoformat(last_record).strftime("%B %Y")
    staircase_chart(
        HERE / "cumulative-integer-factorization.png",
        title="Integer factorization: standing record",
        subtitle="Largest hard semiprime factored, in decimal digits; "
                 "higher is better",
        ylabel="Decimal digits of largest factored semiprime",
        series=[("", xs, ys)],
        source_label="the RSA Factoring Challenge record list and the "
                     "record-setters' own announcements",
        source_url="https://en.wikipedia.org/wiki/RSA_numbers",
        built_by=__file__,
        note=f"Higher is better; no record since {stalled_since}.",
    )
