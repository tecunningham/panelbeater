#!/usr/bin/env bash
# Reproducible downloader for CDC FluSight forecast + target data (raw ~300MB, not committed).
# Usage: download.sh DEST_DIR
set -euo pipefail
DEST=${1:?dest dir}; mkdir -p "$DEST"; cd "$DEST"
HUB_COMMIT=6b60e9795e8a1a2d923ddfd05deb3b6c8c1fdb66   # cdcepi/FluSight-forecast-hub, 2026-12-14
OLD_COMMIT=c42804d2507ac590b4d900c28143db289f7d5645   # cdcepi/Flusight-forecast-data, 2023-11-30 (archived)
git clone -q --filter=blob:none --sparse https://github.com/cdcepi/FluSight-forecast-hub.git hub
git -C hub sparse-checkout set model-output/FluSight-ensemble model-output/FluSight-baseline target-data
git -C hub checkout -q "$HUB_COMMIT"
git clone -q --filter=blob:none --sparse https://github.com/cdcepi/Flusight-forecast-data.git old
git -C old sparse-checkout set data-truth data-forecasts/Flusight-ensemble data-forecasts/Flusight-baseline
git -C old checkout -q "$OLD_COMMIT"
