#!/usr/bin/env bash
# Open Power System Data 'Time series' package, version 2020-10-06 (final release; ENTSO-E Transparency load forecast + actual).
set -euo pipefail
DEST=${1:?dest}; mkdir -p "$DEST"
curl -sS -m 900 -o "$DEST/time_series_60min_singleindex.csv" https://data.open-power-system-data.org/time_series/2020-10-06/time_series_60min_singleindex.csv
