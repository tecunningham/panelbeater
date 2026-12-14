#!/usr/bin/env bash
# Fetch WASDE releases from USDA ESMIS (the Cornell Mann Library archive usda.library.cornell.edu now redirects here).
# Usage: download.sh DEST_DIR   -> DEST_DIR/txt (all .txt releases), DEST_DIR/xls (2010-2016 .xls + 'latest.xls')
set -euo pipefail
DEST=${1:?dest}; mkdir -p "$DEST/pages" "$DEST/txt" "$DEST/xls"; cd "$DEST"
BASE=https://esmis.nal.usda.gov/publication/world-agricultural-supply-and-demand-estimates
for p in $(seq 0 70); do curl -sS -m 60 "$BASE?page=$p" -o pages/p$p.html; sleep 0.3; done
cat pages/*.html | grep -oE '/sites/default/release-files/[^"]*' | sort -u > files.txt
fetch() { while read p; do o=$(echo ${p#/sites/default/release-files/} | tr '/' '_'); [ -s "$1/$o" ] || curl -sS -m 120 --retry 2 -o "$1/$o" "https://esmis.nal.usda.gov$p"; sleep 0.2; done; }
grep -E '\.txt$' files.txt | fetch txt
grep -E '\.xls$' files.txt | grep -E '(2010|2011|2012|2013|2014|2015|2016)\.xls$|latest\.xls' | fetch xls
