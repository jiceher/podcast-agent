import re
from xml.sax.saxutils import escape

import httpx

from ..config import TTSConfig
from ..secrets import get_secret


def split_chunks(text: str, max_chars: int) -> list[str]:
    chunks: list[str] = []
    cur = ""
    for para in (p.strip() for p in text.split("\n\n") if p.strip()):
        sentences = re.split(r"(?<=[.!?…])\s+", para) if len(para) > max_chars else [para]
        for s in sentences:
            if cur and len(cur) + len(s) + 2 > max_chars:
                chunks.append(cur)
                cur = ""
            cur = f"{cur}\n\n{s}" if cur else s
    if cur:
        chunks.append(cur)
    return chunks


def build_ssml(text: str, cfg: TTSConfig) -> str:
    paras = "".join(f"<p>{escape(p.strip())}</p>" for p in text.split("\n\n") if p.strip())
    lang = "-".join(cfg.voice.split("-")[:2])
    return (
        f'<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" xml:lang="{lang}">'
        f'<voice name="{cfg.voice}"><prosody rate="{cfg.rate}">{paras}</prosody></voice></speak>'
    )


def synthesize(text: str, cfg: TTSConfig, client: httpx.Client | None = None) -> bytes:
    key, region = get_secret(cfg.key_env), get_secret(cfg.region_env)
    if not key or not region:
        raise RuntimeError(f"Set {cfg.key_env} and {cfg.region_env} (Azure Speech resource key and region)")
    url = f"https://{region}.tts.speech.microsoft.com/cognitiveservices/v1"
    headers = {
        "Ocp-Apim-Subscription-Key": key,
        "Content-Type": "application/ssml+xml",
        "X-Microsoft-OutputFormat": cfg.output_format,
        "User-Agent": "podcast-agent",
    }
    c = client or httpx.Client(timeout=120)
    audio = b""
    for chunk in split_chunks(text, cfg.chunk_chars):
        r = c.post(url, headers=headers, content=build_ssml(chunk, cfg).encode("utf-8"))
        r.raise_for_status()
        audio += r.content
    return audio
