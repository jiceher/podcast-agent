import json

import pytest
from fastapi.testclient import TestClient

from podcast_agent.collectors.location import collect_location
from podcast_agent.config import Config
from podcast_agent.receiver import create_app, parse_reminder_lines

TOKEN = "t" * 24
H = {"Authorization": f"Bearer {TOKEN}"}


@pytest.fixture
def setup(tmp_path):
    cfg = Config(location={"file": tmp_path / "loc.json"}, icloud={"reminders_file": tmp_path / "rem.json"})
    return cfg, TestClient(create_app(cfg, TOKEN))


def test_requires_valid_token(setup):
    _, c = setup
    body = {"latitude": 45.7, "longitude": 4.8}
    assert c.post("/location", json=body).status_code == 401
    assert c.post("/location", json=body, headers={"Authorization": "Bearer nope"}).status_code == 401
    assert c.get("/health").status_code == 200


def test_location_is_stored_and_used(setup):
    cfg, c = setup
    assert c.post("/location", json={"latitude": 45.76, "longitude": 4.84, "city": "Lyon"}, headers=H).status_code == 200
    loc = collect_location(cfg)
    assert (loc.city, loc.source) == ("Lyon", "phone")


def test_location_validation(setup):
    _, c = setup
    assert c.post("/location", json={"latitude": 200, "longitude": 4}, headers=H).status_code == 422


def test_reminders_json_and_text(setup):
    cfg, c = setup
    r = c.post("/reminders", json={"reminders": [{"title": "Payer", "due": "2026-12-17T09:00:00+01:00", "list": "Perso"}]}, headers=H)
    assert r.json()["count"] == 1
    r = c.post("/reminders", content="Appeler maman|2026-12-16T18:00:00+01:00|Perso\nSans date||\n", headers=H)
    assert r.json()["count"] == 2
    saved = json.loads(cfg.icloud.reminders_file.read_text(encoding="utf-8"))
    assert saved[1] == {"title": "Sans date", "due": None, "list": None}


def test_parse_lines_skips_blank():
    assert [r.title for r in parse_reminder_lines("a|b|c\n\n d \n")] == ["a", "d"]


def test_short_token_refused(tmp_path):
    with pytest.raises(RuntimeError):
        create_app(Config(), "short")
