"""Install the daily macOS launch agent from the schedule chosen on the settings page."""
import plistlib
import subprocess
import sys
from pathlib import Path

LABEL = "com.podcast-agent.daily"
RETRY_MINUTES = (0, 19, 49, 94)  # later attempts only run if today's episode is still missing


def launch_agent(root: Path, hour: int, minute: int) -> dict:
    start = hour * 60 + minute
    times = [divmod(min(start + d, 1439), 60) for d in RETRY_MINUTES]
    earliest = max(start - 60, 0)
    return {
        "Label": LABEL,
        "ProgramArguments": ["/bin/bash", str(root / "deploy" / "run-daily.sh")],
        "EnvironmentVariables": {
            "PATH": "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin",
            "PODCAST_EARLIEST": "%02d%02d" % divmod(earliest, 60),
        },
        "StartCalendarInterval": [{"Hour": h, "Minute": m} for h, m in dict.fromkeys(times)],
        "RunAtLoad": True,
    }


def install(root: Path, hour: int, minute: int, agents_dir: Path | None = None) -> str:
    if sys.platform != "darwin":
        raise RuntimeError("Automatic scheduling is only available on macOS; use cron with deploy/run-daily.sh")
    target = (agents_dir or Path.home() / "Library" / "LaunchAgents") / f"{LABEL}.plist"
    target.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["launchctl", "unload", str(target)], capture_output=True)
    target.write_bytes(plistlib.dumps(launch_agent(root, hour, minute)))
    r = subprocess.run(["launchctl", "load", str(target)], capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f"launchctl failed: {r.stderr.strip()}")
    wake = (hour * 60 + minute - 1) % 1440
    return "Daily generation is on. To let the Mac wake by itself, run once in Terminal: sudo pmset repeat wake MTWRFSU %02d:%02d:00" % divmod(wake, 60)
