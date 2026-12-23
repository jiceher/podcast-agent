#!/bin/bash
# Daily job: pull mail (read-only), then run the whole pipeline. Used by launchd (macOS) or cron (Linux).
set -eo pipefail
cd "$(dirname "$0")/.."
export PYTHONPATH="$(pwd)/src:${PYTHONPATH:-}"
mkdir -p logs
{
  echo "=== $(date) ==="
  command -v mbsync >/dev/null && mbsync -a || echo "mbsync not installed or failed, using the last local copy"
  uv run podcast-agent run
} >> logs/daily.log 2>&1
