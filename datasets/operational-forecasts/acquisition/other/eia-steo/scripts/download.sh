#!/usr/bin/env bash
# Download every archived EIA Short-Term Energy Outlook base-case workbook listed on the STEO page.
# Usage: download.sh DEST_DIR      (~270 files, ~250 MB; not committed)
set -euo pipefail
DEST=${1:?dest}; mkdir -p "$DEST"; cd "$DEST"
curl -sS -m 60 https://www.eia.gov/outlooks/steo/outlook.php -o outlook.php.html
grep -oE 'href="archives/[a-z]{3}[0-9]{2}_base\.xlsx?"' outlook.php.html | sed 's/href="//;s/"//' | sort -u | while read p; do
  f=${p#archives/}; [ -s "$f" ] || curl -sS -m 180 --retry 2 -o "$f" "https://www.eia.gov/outlooks/steo/$p"; sleep 0.3
done
