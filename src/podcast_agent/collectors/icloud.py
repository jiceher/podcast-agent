import asyncio
import json
import logging
import sys
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from ..config import Config
from ..models import CalendarEvent, Reminder
from ..secrets import get_secret
from .macos_reminders import collect_macos_reminders

log = logging.getLogger("podcast_agent")


def window_end(today: date) -> date:
    """Last day (inclusive) of the window: the coming Sunday (the following one if today is Sunday)."""
    return today + timedelta(days=(6 - today.weekday()) or 7)


def _local(v, tz: ZoneInfo) -> tuple[datetime, bool]:
    if isinstance(v, datetime):
        return (v.astimezone(tz) if v.tzinfo else v.replace(tzinfo=tz)), False
    return datetime.combine(v, time.min, tzinfo=tz), True


def parse_events(components, tz: ZoneInfo, calendar: str | None = None) -> list[CalendarEvent]:
    events = []
    for c in components:
        if c.get("DTSTART") is None or str(c.get("STATUS", "")).upper() == "CANCELLED":
            continue
        start, all_day = _local(c.decoded("DTSTART"), tz)
        end = None
        if c.get("DTEND") is not None:
            end, _ = _local(c.decoded("DTEND"), tz)
        events.append(CalendarEvent(
            title=str(c.get("SUMMARY", "(sans titre)")), start=start, end=end, all_day=all_day,
            location=str(c["LOCATION"]) if c.get("LOCATION") else None, calendar=calendar,
        ))
    return sorted(events, key=lambda e: e.start)


def parse_todos(components, tz: ZoneInfo, now: datetime, list_name: str | None = None) -> list[Reminder]:
    out = []
    for c in components:
        if str(c.get("STATUS", "")).upper() in ("COMPLETED", "CANCELLED") or c.get("COMPLETED") is not None:
            continue
        due = _local(c.decoded("DUE"), tz)[0] if c.get("DUE") is not None else None
        out.append(Reminder(
            title=str(c.get("SUMMARY", "")), due=due, list=list_name,
            overdue=bool(due and due < now),
            priority=int(c["PRIORITY"]) if c.get("PRIORITY") else None,
        ))
    return out


def _credentials(cfg: Config) -> tuple[str, str] | None:
    u, p = get_secret(cfg.icloud.username_env), get_secret(cfg.icloud.password_env)
    return (u, p) if u and p else None


def _keep(name: str, include: list[str], exclude: list[str]) -> bool:
    return (not include or name in include) and name not in exclude


def _fetch(cfg: Config, today: date, creds: tuple[str, str], want_todos: bool = False) -> tuple[list[CalendarEvent], list[Reminder]]:
    import caldav

    tz = ZoneInfo(cfg.timezone)
    start = datetime.combine(today, time.min, tzinfo=tz)
    end = datetime.combine(window_end(today) + timedelta(days=1), time.min, tzinfo=tz)
    now = datetime.now(tz)
    events: list[CalendarEvent] = []
    todos: list[Reminder] = []
    with caldav.DAVClient(url=cfg.icloud.url, username=creds[0], password=creds[1]) as client:
        for cal in client.principal().calendars():
            name = cal.name or ""
            try:
                comps = cal.get_supported_components()
            except Exception:
                comps = ["VEVENT"]
            if "VEVENT" in comps and _keep(name, cfg.icloud.calendars, cfg.icloud.exclude_calendars):
                found = cal.search(start=start, end=end, event=True, expand=True)
                events += parse_events((o.icalendar_component for o in found), tz, name)
            if want_todos and "VTODO" in comps and _keep(name, cfg.icloud.reminder_lists, []):
                try:
                    found = cal.search(todo=True, include_completed=False)
                    todos += parse_todos((o.icalendar_component for o in found), tz, now, name)
                except Exception as e:  # iCloud hides upgraded reminder lists from CalDAV
                    log.info("reminders via CalDAV unavailable for %s: %r", name, e)
    return sorted(events, key=lambda e: e.start), todos


def load_reminders_file(cfg: Config, tz: ZoneInfo, now: datetime) -> list[Reminder]:
    """JSON list pushed by the iPhone Shortcut: [{"title": "...", "due": "2026-12-17T09:00:00+01:00" | null, "list": "..."}]"""
    f = cfg.icloud.reminders_file
    if not f.exists():
        return []
    out = []
    for r in json.loads(f.read_text(encoding="utf-8")):
        if not _keep(r.get("list") or "", cfg.icloud.reminder_lists, []):
            continue
        due = None
        if r.get("due"):
            due, _ = _local(datetime.fromisoformat(r["due"]), tz)
        out.append(Reminder(title=r["title"], due=due, list=r.get("list"), overdue=bool(due and due < now)))
    return out


def _dedupe(reminders: list[Reminder]) -> list[Reminder]:
    seen, out = set(), []
    for r in sorted(reminders, key=lambda r: (r.due is None, r.due)):
        k = (r.title.strip().lower(), r.due)
        if k not in seen:
            seen.add(k)
            out.append(r)
    return out


def _reminders_source(cfg: Config) -> str:
    src = cfg.icloud.reminders_source
    return ("macos" if sys.platform == "darwin" else "file") if src == "auto" else src


async def collect_icloud(cfg: Config, today: date) -> tuple[list[CalendarEvent] | None, list[Reminder]]:
    """Returns (events or None if not configured, reminders). Raises if CalDAV is configured but fails."""
    tz = ZoneInfo(cfg.timezone)
    now = datetime.now(tz)
    source = _reminders_source(cfg)
    events, todos = None, []
    creds = _credentials(cfg)
    if creds:
        events, todos = await asyncio.to_thread(_fetch, cfg, today, creds, source == "caldav")
    else:
        log.warning("iCloud credentials not set (%s, %s): calendar skipped", cfg.icloud.username_env, cfg.icloud.password_env)
    reminders = list(todos)
    if source == "macos":
        try:
            reminders = await asyncio.to_thread(collect_macos_reminders, tz, now, cfg.icloud.reminder_lists)
        except Exception as e:
            log.warning("macOS Reminders unavailable (%r): falling back to %s", e, cfg.icloud.reminders_file)
            reminders = load_reminders_file(cfg, tz, now)
    else:
        reminders += load_reminders_file(cfg, tz, now)
    return events, _dedupe(reminders)
