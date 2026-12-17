"""Counting step for algorithms-cvrplib: turns this folder's ledger into one cumulative series.

Called by ../../build.py. The shape function it calls records the series in lib.cumulative.RESULTS.
"""

from __future__ import annotations

from pathlib import Path

from lib import chart
from lib.cumulative import remaining_chart
from lib.table import read_csv

HERE = Path(__file__).resolve().parent


COHORT = 100


def cumulative() -> None:
    rows = read_csv(HERE / "cvrplib-x-frontier.csv")
    xs = [min(chart.year_fraction(row["recorded_date"]) for row in rows)]
    ys = [float(COHORT)]
    proved: set[str] = set()
    for row in sorted(rows, key=lambda row: row["recorded_date"]):
        if row["event_type"] != "optimality_proof" or row["instance"] in proved:
            continue
        proved.add(row["instance"])
        xs.append(chart.year_fraction(row["recorded_date"]))
        ys.append(float(COHORT - len(proved)))
    remaining_chart(
        HERE / "cumulative-algorithms-cvrplib.png",
        title="CVRPLIB X instances: unproven remaining",
        subtitle="The fixed 100-instance cohort minus instances with a posted "
                 "optimality proof",
        ylabel="Instances without optimality proof",
        xs=xs,
        ys=ys,
        source_label="CVRPLIB Updates",
        source_url="https://galgos.inf.puc-rio.br/cvrplib/index.php/en/updates/",
        built_by=__file__,
        note=f"{len(proved)} of {COHORT} instances proven optimal; "
             "objective improvements do not move this line",
    )
