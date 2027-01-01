import json
from datetime import date

from podcast_agent.config import Config
from podcast_agent.writer.history import history_block, load_history, seen_picks, seen_titles


def _day(tmp_path, d, paras, outings):
    f = tmp_path / d
    f.mkdir()
    (f / "script.md").write_text("\n\n".join(paras), encoding="utf-8")
    (f / "data.json").write_text(json.dumps({"outings": outings}), encoding="utf-8")


def test_history_window_and_blocks(tmp_path):
    cfg = Config(output_dir=tmp_path)
    paras = ["Bonjour un", "meteo", "sorties : voir Film X au cinéma", "citation", "Bonne journée", "musique"]
    _day(tmp_path, "2026-12-25", paras, [{"title": "T1", "pick": "Film X : très aimé"}])
    _day(tmp_path, "2026-12-10", paras, [{"title": "Old"}])
    _day(tmp_path, "2026-12-26", paras, [{"title": "Today"}])
    h = load_history(cfg, date(2026, 12, 26))
    assert [x["date"] for x in h] == ["2026-12-25"]
    assert seen_titles(h) == {"t1"} and seen_picks(h) == ["Film X : très aimé"]
    block = history_block(h)
    assert "Bonjour un" in block and "Film X" in block and "Bonne journée" in block and "meteo" not in block
    assert history_block([]) == ""
