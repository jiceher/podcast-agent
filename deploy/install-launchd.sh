#!/bin/bash
# Install the daily job in macOS launchd, at the time set in config.yaml (schedule.hour / schedule.minute)
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="$HOME/.local/bin:$PATH"
uv run python -c '
from pathlib import Path
from podcast_agent.setup_ui import schedule, store
s = store.load_raw(Path.cwd()).get("schedule") or {}
print(schedule.install(Path.cwd(), int(s.get("hour", 6)), int(s.get("minute", 0))))
'
