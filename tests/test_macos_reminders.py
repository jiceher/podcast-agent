import asyncio
import json
import subprocess
import sys
from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest

from podcast_agent.collectors import icloud, macos_reminders
from podcast_agent.config import Config

PARIS = ZoneInfo("Europe/Paris")
NOW = datetime(2026, 12, 16, 8, tzinfo=PARIS)
RAW = json.dumps([
    {"title": "Payer facture", "due": "2026-12-15T08:00:00.000Z", "list": "Maison", "priority": 1},
    {"title": "Appeler maman", "due": "2026-12-16T17:00:00.000Z", "list": "Perso", "priority": 0},
    {"title": "Idée cadeau", "due": None, "list": "Perso", "priority": 0},
])


def test_parse_macos_json_timezones_overdue_filter():
    r = macos_reminders.parse_macos_json(RAW, PARIS, NOW, [])
    assert [x.title for x in r] == ["Payer facture", "Appeler maman", "Idée cadeau"]
    assert r[0].overdue and not r[1].overdue and r[1].due.hour == 18 and r[2].due is None
    assert r[0].priority == 1 and r[1].priority is None
    only = macos_reminders.parse_macos_json(RAW, PARIS, NOW, ["Maison"])
    assert [x.title for x in only] == ["Payer facture"]


def test_runs_osascript_jxa(monkeypatch):
    calls = []

    def fake_run(cmd, **kw):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, stdout=RAW + "\n", stderr="")

    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(subprocess, "run", fake_run)
    r = macos_reminders.collect_macos_reminders(PARIS, NOW, [])
    assert len(r) == 3 and calls[0][:3] == ["osascript", "-l", "JavaScript"]


def test_osascript_error_and_non_mac(monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(subprocess, "run", lambda cmd, **kw: subprocess.CompletedProcess(cmd, 1, stdout="", stderr="not allowed"))
    with pytest.raises(RuntimeError, match="not allowed"):
        macos_reminders.collect_macos_reminders(PARIS, NOW, [])
    monkeypatch.setattr(sys, "platform", "win32")
    with pytest.raises(RuntimeError):
        macos_reminders.collect_macos_reminders(PARIS, NOW, [])


def test_source_selection_and_fallback_to_file(monkeypatch, tmp_path):
    f = tmp_path / "r.json"
    f.write_text(json.dumps([{"title": "Depuis le fichier", "due": None, "list": "Perso"}]))
    cfg = Config(icloud={"reminders_source": "macos", "reminders_file": f})
    monkeypatch.delenv("ICLOUD_USERNAME", raising=False)

    def boom(*a, **k):
        raise RuntimeError("permission denied")

    monkeypatch.setattr(icloud, "collect_macos_reminders", boom)
    events, reminders = asyncio.run(icloud.collect_icloud(cfg, date(2026, 12, 16)))
    assert events is None and [r.title for r in reminders] == ["Depuis le fichier"]

    monkeypatch.setattr(icloud, "collect_macos_reminders", lambda *a, **k: macos_reminders.parse_macos_json(RAW, PARIS, NOW, []))
    _, reminders = asyncio.run(icloud.collect_icloud(cfg, date(2026, 12, 16)))
    assert len(reminders) == 3

    monkeypatch.setattr(sys, "platform", "linux")
    assert icloud._reminders_source(Config()) == "file"
    monkeypatch.setattr(sys, "platform", "darwin")
    assert icloud._reminders_source(Config()) == "macos"
