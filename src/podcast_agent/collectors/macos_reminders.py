"""Read the Apple Reminders app directly on a Mac (works with upgraded iCloud lists, no network, no phone).

First run: macOS asks to allow the terminal / Python to control Reminders (System Settings > Privacy & Security >
Automation, and Reminders). For a launchd/cron job, grant the access to the program that runs the agent.
"""

import json
import subprocess
import sys
from datetime import datetime
from zoneinfo import ZoneInfo

from ..models import Reminder

JXA_SCRIPT = """
const app = Application('Reminders');
const out = [];
for (const l of app.lists()) {
  const q = l.reminders.whose({completed: false});
  const names = q.name(), dues = q.dueDate(), prios = q.priority();
  for (let i = 0; i < names.length; i++) {
    out.push({title: names[i], due: dues[i] ? dues[i].toISOString() : null, list: l.name(), priority: prios[i]});
  }
}
JSON.stringify(out);
"""


def parse_macos_json(raw: str, tz: ZoneInfo, now: datetime, include_lists: list[str]) -> list[Reminder]:
    out = []
    for r in json.loads(raw):
        if include_lists and r["list"] not in include_lists:
            continue
        due = datetime.fromisoformat(r["due"]).astimezone(tz) if r.get("due") else None
        prio = r.get("priority") or None
        out.append(Reminder(title=r["title"], due=due, list=r["list"], overdue=bool(due and due < now), priority=prio))
    return out


def collect_macos_reminders(tz: ZoneInfo, now: datetime, include_lists: list[str], timeout: int = 120) -> list[Reminder]:
    if sys.platform != "darwin":
        raise RuntimeError("macOS Reminders is only available on a Mac")
    res = subprocess.run(
        ["osascript", "-l", "JavaScript", "-e", JXA_SCRIPT], capture_output=True, text=True, timeout=timeout
    )
    if res.returncode != 0:
        raise RuntimeError(f"osascript failed: {res.stderr.strip()[:300]}")
    return parse_macos_json(res.stdout.strip(), tz, now, include_lists)
