"""Counting step for cyber-openssl: turns this folder's ledger into one cumulative series.

Called by ../../build.py. The shape function it calls records the series in lib.cumulative.RESULTS.
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path

from lib.cumulative import counts_chart
from lib.table import read_csv

HERE = Path(__file__).resolve().parent


SOURCE_URL = "https://github.com/openssl/release-metadata/tree/main/secjson"


def quarter_of(published: str) -> str:
    return f"{published[:4]}-Q{(int(published[5:7]) + 2) // 3}"


def cumulative() -> None:
    rows = read_csv(HERE / "openssl-cves.csv")
    per_quarter = Counter(quarter_of(row["published"]) for row in rows)
    quarters = sorted(per_quarter)
    counts_chart(
        HERE / "cumulative-cyber-openssl.png",
        title="OpenSSL vulnerabilities: cumulative disclosures",
        ylabel="Disclosures to date",
        period_labels=quarters,
        counts=[per_quarter[quarter] for quarter in quarters],
        source_label="OpenSSL release-metadata",
        source_url=SOURCE_URL,
        built_by=__file__,
    )
