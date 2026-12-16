"""Kyutai Pocket TTS: small multilingual model that runs on CPU (pip install 'podcast-agent[pocket]')."""

import logging

from ..config import Config
from ..voices import POCKET_LANGUAGES, POCKET_VOICES
from .audio import pcm_to_mp3

log = logging.getLogger("podcast_agent")


def pocket_settings(cfg: Config) -> tuple[str, str]:
    key = (cfg.user.language, cfg.user.voice_gender)
    return cfg.tts.pocket_language or POCKET_LANGUAGES[cfg.user.language], cfg.tts.pocket_voice or POCKET_VOICES[key]


def synthesize_pocket(text: str, cfg: Config) -> bytes:
    try:
        import torch
        from pocket_tts import TTSModel
    except ImportError as e:
        raise RuntimeError("Pocket TTS is not installed: run `uv sync --extra pocket`") from e

    language, voice = pocket_settings(cfg)
    model = TTSModel.load_model(language=language)
    state = model.get_state_for_audio_prompt(voice)
    rate = model.sample_rate
    gap = torch.zeros(int(rate * 0.6))
    parts = []
    for i, para in enumerate(p.strip() for p in text.split("\n\n") if p.strip()):
        log.info("pocket-tts paragraph %d", i + 1)
        parts += [model.generate_audio(state, para).reshape(-1).float().cpu(), gap]
    audio = torch.cat(parts).clamp(-1, 1)
    return pcm_to_mp3((audio * 32767).to(torch.int16).numpy().tobytes(), rate)
