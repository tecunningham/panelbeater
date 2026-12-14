#!/usr/bin/env bash
# AirNow daily 'reportingarea.dat' snapshots from the public AirNowTech file archive (no key needed).
# Keeps only daily forecast (F) and yesterday's observed daily AQI (Y) records; gzip per day.
# Usage: download.sh DEST_DIR [START] [END]
set -uo pipefail
DEST=${1:?dest}; START=${2:-2012-01-01}; END=${3:-2026-12-13}; mkdir -p "$DEST"; cd "$DEST"
d=$START
while [[ "$d" < "$END" || "$d" == "$END" ]]; do echo "$d"; d=$(date -u -d "$d + 1 day" +%F); done |
  xargs -P 3 -I{} sh -c 'y=$(echo {} | cut -c1-4); k=$(echo {} | tr -d -); [ -s $k.FY.gz ] || { curl -sS -m 90 -f https://files.airnowtech.org/airnow/$y/$k/reportingarea.dat | awk -F"|" "\$6==\"F\"||\$6==\"Y\"" | gzip > $k.FY.gz || echo "missing {}"; }'
