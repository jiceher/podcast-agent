import json
from datetime import datetime, timezone

from podcast_agent.collectors.location import collect_location, save_location
from podcast_agent.config import Config

NOW = datetime(2027, 1, 2, 5, 0, tzinfo=timezone.utc)


def _cfg(tmp_path):
    return Config(location={"file": tmp_path / "location.json", "icloud_file": tmp_path / "phone.json"})


def test_icloud_file_with_french_decimals(tmp_path):
    cfg = _cfg(tmp_path)
    cfg.location.icloud_file.write_text(json.dumps(
        {"latitude": "45,764", "longitude": "4,8357", "city": "Lyon", "timestamp": "2027-01-02T05:30:00+01:00"}))
    loc = collect_location(cfg, NOW)
    assert (loc.latitude, loc.longitude, loc.city, loc.source) == (45.764, 4.8357, "Lyon", "phone")


def test_newest_position_wins_and_old_one_is_last_known(tmp_path):
    cfg = _cfg(tmp_path)
    save_location(cfg, 48.85, 2.35, "Paris")  # stamped with the real current time
    cfg.location.icloud_file.write_text(json.dumps(
        {"latitude": 45.7, "longitude": 4.8, "city": "Lyon", "timestamp": "2020-01-01T00:00:00+00:00"}))
    assert collect_location(cfg).city == "Paris"
    cfg.location.file.unlink()
    assert collect_location(cfg, NOW).source == "last_known"


def test_unreadable_file_falls_back_to_home(tmp_path):
    cfg = _cfg(tmp_path)
    cfg.location.icloud_file.write_text("not json")
    assert collect_location(cfg, NOW).source == "default"
