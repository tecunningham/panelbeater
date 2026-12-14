#!/usr/bin/env bash
# CNRFC short-range hourly deterministic forecast CSV archive, American River forecast group, 12Z issuance, daily.
# Usage: download.sh DEST_DIR [START YYYY-MM-DD] [END YYYY-MM-DD]   (~30 KB/file, ~5000 files for 2013-2026)
set -uo pipefail
DEST=${1:?dest}; START=${2:-2013-01-01}; END=${3:-2026-12-13}; GROUP=${GROUP:-american}
mkdir -p "$DEST"; cd "$DEST"
d=$START
while [[ "$d" < "$END" || "$d" == "$END" ]]; do echo "${d//-/}12"; d=$(date -u -d "$d + 1 day" +%F); done |
  xargs -P 3 -I{} sh -c '[ -s {}_'$GROUP'.zip ] || curl -sS -m 60 -f -o {}_'$GROUP'.zip https://www.cnrfc.noaa.gov/csv/{}_'$GROUP'_csv_export.zip || echo "missing {}"'
