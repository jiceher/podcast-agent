import io
import wave
from pathlib import Path

import httpx

from ..config import Config
from ..voices import PIPER_BASE_URL, PIPER_VOICES


def _to_mp3(wav_bytes: bytes, bitrate: int = 64) -> bytes:
    import lameenc

    with wave.open(io.BytesIO(wav_bytes)) as w:
        enc = lameenc.Encoder()
        enc.set_bit_rate(bitrate)
        enc.set_in_sample_rate(w.getframerate())
        enc.set_channels(w.getnchannels())
        enc.set_quality(2)
        pcm = w.readframes(w.getnframes())
    return enc.encode(pcm) + enc.flush()


def ensure_model(cfg: Config) -> Path:
    """Download the configured Piper voice on first use."""
    model = Path(cfg.tts.piper_model)
    if not model.exists():
        remote = PIPER_VOICES.get((cfg.user.language, cfg.user.voice_gender))
        if not remote or remote.rsplit("/", 1)[1] != model.stem:
            raise RuntimeError(f"Piper model not found: {model}")
        model.parent.mkdir(parents=True, exist_ok=True)
        for suffix in (".onnx", ".onnx.json"):
            r = httpx.get(PIPER_BASE_URL + remote + suffix, follow_redirects=True, timeout=300)
            r.raise_for_status()
            model.with_name(model.stem + suffix).write_bytes(r.content)
    return model


def synthesize_local(text: str, cfg: Config) -> bytes:
    """Offline TTS with Piper; returns mp3 bytes."""
    from piper import PiperVoice

    model = ensure_model(cfg)
    voice = PiperVoice.load(model)
    pcm = b""
    rate = None
    for para in (p.strip() for p in text.split("\n\n") if p.strip()):
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            voice.synthesize_wav(para, w)
        with wave.open(io.BytesIO(buf.getvalue())) as r:
            rate = r.getframerate()
            pcm += r.readframes(r.getnframes()) + b"\x00\x00" * int(rate * 0.6)
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)
    return _to_mp3(out.getvalue())
