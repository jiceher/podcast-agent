import sys
import types

import pytest

torch = pytest.importorskip("torch", reason="Pocket TTS extra not installed (uv sync --extra pocket)")

from podcast_agent.config import Config
from podcast_agent.tts.pocket import pocket_settings, synthesize_pocket


class FakeModel:
    sample_rate = 24000
    calls: list = []
    loaded: list = []

    @classmethod
    def load_model(cls, language=None, **kw):
        cls.loaded.append(language)
        return cls()

    def get_state_for_audio_prompt(self, voice):
        FakeModel.calls.append(("voice", voice))
        return {"voice": voice}

    def generate_audio(self, state, text):
        FakeModel.calls.append(("text", text))
        t = torch.arange(24000) / 24000
        return torch.sin(2 * torch.pi * 220 * t).unsqueeze(0) * 0.3  # 1 s of tone, shape [1, samples]


@pytest.fixture
def fake_pocket(monkeypatch):
    FakeModel.calls, FakeModel.loaded = [], []
    monkeypatch.setitem(sys.modules, "pocket_tts", types.SimpleNamespace(TTSModel=FakeModel))


def test_language_and_voice_follow_user_preferences():
    assert pocket_settings(Config()) == ("french", "estelle")
    assert pocket_settings(Config(user={"language": "en", "voice_gender": "male"})) == ("english", "charles")
    assert pocket_settings(Config(tts={"pocket_language": "french_24l", "pocket_voice": "cosette"})) == ("french_24l", "cosette")


def test_synthesis_one_call_per_paragraph_returns_mp3(fake_pocket):
    mp3 = synthesize_pocket("Premier paragraphe.\n\nDeuxième paragraphe.", Config())
    assert FakeModel.loaded == ["french"] and ("voice", "estelle") in FakeModel.calls
    assert [c[1] for c in FakeModel.calls if c[0] == "text"] == ["Premier paragraphe.", "Deuxième paragraphe."]
    assert mp3[:3] == b"ID3" or mp3[0] == 0xFF
    assert 2.0 < len(mp3) * 8 / 64000 < 4.0  # about 2 s of speech + 1.2 s of pauses at 64 kbps


def test_missing_dependency_gives_actionable_error(monkeypatch):
    monkeypatch.setitem(sys.modules, "pocket_tts", None)
    with pytest.raises(RuntimeError, match="--extra pocket"):
        synthesize_pocket("x", Config())
