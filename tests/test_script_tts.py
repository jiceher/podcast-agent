from datetime import date

import httpx
import pytest
import respx

from podcast_agent.config import Config, TTSConfig
from podcast_agent.insights import french_date, weather_insights
from podcast_agent.models import DayForecast, Weather
from podcast_agent.tts.azure import build_ssml, split_chunks, synthesize
from podcast_agent.writer.script import build_user_prompt, clean, system_prompt, word_count, write_script


def day(d, prob=0, mm=0.0, tmin=8, tmax=14, wind=10):
    return DayForecast(date=d, weather_code=0, description="x", temp_min=tmin, temp_max=tmax,
                       precipitation_mm=mm, precipitation_probability=prob, wind_max_kmh=wind)


def test_umbrella_and_weekend_insights():
    today = date(2026, 12, 16)  # Wednesday
    w = Weather(city="Paris", days=[day(today, prob=80, mm=3), day(date(2026, 12, 19), prob=90), day(date(2026, 12, 20), prob=70)])
    ins = weather_insights(w, today)
    assert any("parapluie" in i for i in ins) and any("pluvieux" in i for i in ins)


def test_french_date():
    assert french_date(date(2026, 12, 16)) == "mercredi 16 décembre"


def test_clean_removes_markdown_and_think():
    assert clean("<think>x</think>**Bonjour** #toi") == "Bonjour toi"


class FakeLLM:
    def __init__(self, replies):
        self.replies, self.calls = list(replies), []

    def chat(self, system, user):
        self.calls.append(user)
        return self.replies.pop(0)


def test_script_shortening_loop():
    cfg = Config(script={"max_words": 10, "target_words": 5, "max_retries": 1})
    data = {"date": "2026-12-16", "weather": Weather(city="Paris", days=[day(date(2026, 12, 16), prob=80)]).model_dump(mode="json")}
    llm = FakeLLM(["mot " * 50, "court texte"])
    assert write_script(cfg, data, llm) == "court texte"
    assert "parapluie" in llm.calls[0] and "trop long" in llm.calls[1]


def test_split_chunks_and_ssml():
    text = "\n\n".join(["Une phrase. " * 30] * 4)
    chunks = split_chunks(text, 500)
    assert all(len(c) <= 500 for c in chunks) and len(chunks) > 1
    assert "&amp;" in build_ssml("a & b", TTSConfig(voice="fr-FR-DeniseNeural")) and "fr-FR-DeniseNeural" in build_ssml("a", TTSConfig(voice="fr-FR-DeniseNeural"))


def test_tts_requires_key(monkeypatch):
    monkeypatch.delenv("AZURE_SPEECH_KEY", raising=False)
    with pytest.raises(RuntimeError):
        synthesize("bonjour", TTSConfig(voice="fr-FR-DeniseNeural"))


def test_tts_concatenates_chunks(monkeypatch):
    monkeypatch.setenv("AZURE_SPEECH_KEY", "k")
    monkeypatch.setenv("AZURE_SPEECH_REGION", "francecentral")
    cfg = TTSConfig(chunk_chars=20, voice="fr-FR-DeniseNeural")
    with respx.mock:
        route = respx.post("https://francecentral.tts.speech.microsoft.com/cognitiveservices/v1").mock(
            return_value=httpx.Response(200, content=b"AB"))
        audio = synthesize("Première partie.\n\nDeuxième partie.", cfg)
    assert route.call_count == 2 and audio == b"ABAB"
    assert word_count("l'été d'aujourd'hui") == 2


def test_voice_derived_from_language_and_gender():
    assert Config().tts.voice == "fr-FR-DeniseNeural"
    assert Config().tts.piper_model.endswith("fr_FR-siwis-medium.onnx")
    c = Config(user={"language": "en", "voice_gender": "male"})
    assert c.tts.voice == "en-US-GuyNeural" and c.tts.piper_model.endswith("en_US-ryan-medium.onnx")
    assert Config(tts={"voice": "fr-FR-RemyMultilingualNeural"}).tts.voice == "fr-FR-RemyMultilingualNeural"
    assert 'xml:lang="en-US"' in build_ssml("hi", c.tts)


def test_prompts_use_name_language_interests():
    c = Config(user={"name": "Jean", "address_form": "vous", "interests": ["football"]})
    assert "Jean" in system_prompt(c) and "Vouvoiement" in system_prompt(c)
    assert "football" in build_user_prompt({"date": "2026-12-16"}, [], 500, c)
    e = Config(user={"language": "en", "name": "John"})
    assert "ENGLISH" in system_prompt(e) and "John" in system_prompt(e)
    assert "Today is" in build_user_prompt({"date": "2026-12-16"}, [], 500, e)


def test_quote_inserted_deterministically():
    from podcast_agent.writer.script import insert_quote, quote_paragraph

    q = quote_paragraph({"text": "Oser.", "author": "Sören Kierkegaard (philosophe danois)"})
    assert q == "La citation du jour : « Oser. » Sören Kierkegaard, philosophe danois."
    assert insert_quote("a\n\n[[CITATION]]\n\nfin", q) == f"a\n\n{q}\n\nfin"
    assert insert_quote("a\n\nfin", q) == f"a\n\n{q}\n\nfin"


def test_normalize_and_separators():
    from podcast_agent.tts.normalize import normalize_for_speech

    assert normalize_for_speech("13,3 km/h, 10 %, 7°C") == "treize virgule trois kilomètres par heure, dix pour cent, sept degrés"
    assert clean("a\n\n---\n\nb") == "a\n\nb"


def test_spoken_time():
    from podcast_agent.insights import spoken_time

    assert spoken_time(14, 30) == "quatorze heures trente"
    assert spoken_time(12, 30) == "midi trente" and spoken_time(12, 0) == "midi" and spoken_time(0, 0) == "minuit"
    assert spoken_time(1, 5) == "une heure cinq" and spoken_time(21, 0) == "vingt et une heures" and spoken_time(18, 21) == "dix-huit heures vingt et un"
