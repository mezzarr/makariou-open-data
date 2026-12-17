#!/usr/bin/env bash
# Nightly on the poller machine: derive bus traversals for yesterday, commit the live-polled data, push.
set -euo pipefail
cd "$(dirname "$0")/.."
git pull --rebase --autostash -q
python3 collect/bus_traversals.py                       # yesterday by default
git add data/bus data/bluetooth data/waze data/nextbike data/poller 2>/dev/null || true
git diff --cached --quiet || git commit -q -m "data: live poller $(date +%F)"
git push -q
# keep raw bus positions locally, compressed after 3 days (they are not committed: ~3-4 MB/day)
find raw/bus -name '*.csv' -mtime +3 -exec gzip -q {} \; 2>/dev/null || true
