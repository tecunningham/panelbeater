#!/usr/bin/env bash
# Reproduce the solar-flare acquisition. Downloads go to $RAW (outside scripts/).
# Usage: scripts/run_all.sh RAW_DIR [END_DATE]
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"; ROOT="$(cd "$HERE/.." && pwd)"
REPO="$(cd "$ROOT/../../../.." && pwd)"   # panelbeater repo root
OPS="$REPO/datasets/operational-forecasts"
RAW="$1"; END="${2:-$(date -u -d yesterday +%F)}"
mkdir -p "$RAW"
python3 -I "$HERE/download.py" "$RAW" 2023-01-01 "$END"
python3 -I "$HERE/parse.py" "$RAW/rsga" "$RAW/events" "$ROOT/data/parsed_ncei_2023-2026.csv"
python3 -I "$HERE/validate.py" "$ROOT/data/parsed_ncei_2023-2026.csv" "$OPS/sources/event_probabilities_with_classes_final.csv" ${ASR_CSV:-} > "$ROOT/data/validation_ncei_rerun.txt"
python3 -I "$HERE/build_outputs.py" "$OPS/sources/event_probabilities_with_classes_final.csv" "$ROOT/data/parsed_ncei_2023-2026.csv" "$ROOT/data" "$OPS/data.csv"
