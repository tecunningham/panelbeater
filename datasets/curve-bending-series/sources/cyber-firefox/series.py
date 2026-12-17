"""Counting step for cyber-firefox: turns this folder's ledger into one cumulative series.

Called by ../../build.py. The shape function it calls records the series in lib.cumulative.RESULTS.
"""

from __future__ import annotations

from pathlib import Path

from lib.cumulative import counts_chart
from lib.table import read_csv

HERE = Path(__file__).resolve().parent


SOURCE_URL = "https://github.com/mozilla/foundation-security-advisories"


def undated_cves() -> int:
    """Ledger rows with no parseable announcement date.

    They carry a year but no quarter, so they are present in the annual counts
    and absent from every quarterly total; the charts that mix the two grains
    state the gap rather than letting it read as a miscount.
    """
    return sum(not row["date"] for row in read_csv(HERE / "firefox-cves.csv"))


def cumulative() -> None:
    rows = read_csv(HERE / "firefox-by-quarter.csv")
    undated = undated_cves()
    counts_chart(
        HERE / "cumulative-cyber-firefox.png",
        title="Firefox vulnerabilities: cumulative distinct CVEs",
        ylabel="Distinct CVEs to date",
        period_labels=[row["quarter"] for row in rows],
        counts=[int(row["unique_cves"]) for row in rows],
        source_label="Mozilla foundation-security-advisories, "
                     "counted in the vendored CSV",
        source_url=SOURCE_URL,
        built_by=__file__,
        note=(f"{undated} undated CVEs are in the annual counts "
              "but not this line" if undated else ""),
    )
