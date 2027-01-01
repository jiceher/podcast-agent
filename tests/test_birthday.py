from datetime import date

import pytest

from podcast_agent.writer.script import build_user_prompt, is_birthday


@pytest.mark.parametrize("born, today, expected", [
    ("1980-03-15", date(2027, 3, 15), True),
    ("1980-03-15", date(2027, 3, 16), False),
    ("1980-02-29", date(2027, 2, 28), True),
    ("1980-02-29", date(2028, 2, 28), False),
    ("1980-02-29", date(2028, 2, 29), True),
    ("", date(2027, 3, 15), False),
    ("not a date", date(2027, 3, 15), False),
])
def test_is_birthday(born, today, expected):
    assert is_birthday(born, today) is expected


def test_prompt_mentions_birthday_without_the_date(monkeypatch):
    monkeypatch.setenv("USER_BIRTHDAY", "1980-03-15")
    prompt = build_user_prompt({"date": "2027-03-15"}, [], 700)
    assert "anniversaire" in prompt and "1980" not in prompt
    assert "anniversaire" not in build_user_prompt({"date": "2027-03-16"}, [], 700)
