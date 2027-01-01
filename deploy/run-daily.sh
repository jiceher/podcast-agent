#!/bin/bash
# Daily job: pull mail (read-only), then run the whole pipeline. Used by launchd (macOS) or cron (Linux).
set -eo pipefail
# Hold the Mac awake for the whole job: with a short idle-sleep timer it otherwise sleeps mid-run and the job stalls for hours
if [ -z "$PODCAST_AWAKE" ] && command -v caffeinate >/dev/null; then
  PODCAST_AWAKE=1 exec caffeinate -i -s /bin/bash "$0" "$@"
fi
cd "$(dirname "$0")/.."
export PATH="$HOME/.local/bin:$PATH"
export PYTHONPATH="$(pwd)/src:${PYTHONPATH:-}"
mkdir -p logs
# RunAtLoad also fires at every login/boot: skip if before the scheduled hour or if today's episode already exists
[ "$((10#$(date +%H%M)))" -lt "$((10#${PODCAST_EARLIEST:-0500}))" ] && exit 0
uv run podcast-agent published && exit 0
{
  echo "=== $(date) ==="
  command -v mbsync >/dev/null && mbsync -a || echo "mbsync not installed or failed, using the last local copy"
  uv run podcast-agent run
} >> logs/daily.log 2>&1
