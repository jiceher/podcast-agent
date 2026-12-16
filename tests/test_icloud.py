import json
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

import icalendar

from podcast_agent.collectors.icloud import load_reminders_file, parse_events, parse_todos, window_end
from podcast_agent.config import Config
from podcast_agent.writer.script import _agenda, _reminders

PARIS = ZoneInfo("Europe/Paris")


def comp(kind, **props):
    c = icalendar.Event() if kind == "event" else icalendar.Todo()
    for k, v in props.items():
        c.add(k, v)
    return c


def test_window_end():
    assert window_end(date(2026, 12, 16)) == date(2026, 12, 20)  # Wed -> Sunday
    assert window_end(date(2026, 12, 20)) == date(2026, 12, 27)  # Sunday -> next Sunday
    assert window_end(date(2026, 12, 19)) == date(2026, 12, 20)  # Saturday -> Sunday


def test_parse_events_utc_allday_cancelled():
    comps = [
        comp("event", summary="Dentiste", dtstart=datetime(2026, 12, 17, 13, 30, tzinfo=timezone.utc), location="Rue X"),
        comp("event", summary="Férié", dtstart=date(2026, 12, 18)),
        comp("event", summary="Annulé", dtstart=datetime(2026, 12, 17, 8, 0, tzinfo=timezone.utc), status="CANCELLED"),
    ]
    ev = parse_events(comps, PARIS, "Perso")
    assert [e.title for e in ev] == ["Dentiste", "Férié"]
    assert ev[0].start.hour == 14 and ev[0].location == "Rue X" and not ev[0].all_day
    assert ev[1].all_day


def test_parse_todos_overdue_and_completed():
    now = datetime(2026, 12, 16, 8, tzinfo=PARIS)
    comps = [
        comp("todo", summary="Payer facture", due=datetime(2026, 12, 15, 9, tzinfo=PARIS)),
        comp("todo", summary="Fait", status="COMPLETED"),
        comp("todo", summary="Sans date"),
    ]
    r = parse_todos(comps, PARIS, now, "Maison")
    assert [(x.title, x.overdue) for x in r] == [("Payer facture", True), ("Sans date", False)]


def test_reminders_file(tmp_path):
    f = tmp_path / "r.json"
    f.write_text(json.dumps([{"title": "Appeler maman", "due": "2026-12-16T18:00:00+01:00", "list": "Perso"}, {"title": "Autre", "due": None, "list": "Pro"}]))
    cfg = Config(icloud={"reminders_file": f, "reminder_lists": ["Perso"]})
    r = load_reminders_file(cfg, PARIS, datetime(2026, 12, 16, 8, tzinfo=PARIS))
    assert [x.title for x in r] == ["Appeler maman"] and not r[0].overdue


def test_prompt_agenda_and_reminders_format():
    ev = [
        {"title": "Dentiste", "start": "2026-12-17T14:30:00+01:00", "all_day": False, "location": "Rue X"},
        {"title": "Férié", "start": "2026-12-18T00:00:00+01:00", "all_day": True},
    ]
    a = _agenda(ev)
    assert a[0] == {"jour": "jeudi 17 décembre", "événements": [{"titre": "Dentiste", "horaire": "quatorze heures trente", "lieu": "Rue X"}]}
    assert a[1]["événements"][0]["horaire"] == "toute la journée"
    assert _agenda(None) is None and "aucun" in _agenda([])[0]["jour"]
    r = _reminders([{"title": "Payer", "due": "2026-12-15T00:00:00+01:00", "overdue": True}])
    assert r == [{"titre": "Payer", "échéance": "mardi 15 décembre", "en_retard": True}]
