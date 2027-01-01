import logging
import time
from typing import Protocol

import httpx

from ..config import LLMConfig
from ..secrets import get_secret

log = logging.getLogger("podcast_agent")


class LLM(Protocol):
    def chat(self, system: str, user: str) -> str: ...


def _post(cfg: LLMConfig, url: str, retries: int = 2, **kw) -> httpx.Response:
    """POST with a connect timeout and retries on stalled/failed connections (a hung socket must not block the daily run)."""
    for attempt in range(retries + 1):
        try:
            return httpx.post(url, timeout=httpx.Timeout(cfg.timeout_s, connect=20), **kw)
        except (httpx.TimeoutException, httpx.TransportError) as e:
            if attempt == retries:
                raise
            log.warning("LLM request failed (%r), retry %d/%d", e, attempt + 1, retries)
            time.sleep(5 * (attempt + 1))


class OllamaLLM:
    def __init__(self, cfg: LLMConfig):
        self.cfg = cfg

    def chat(self, system: str, user: str) -> str:
        r = _post(
            self.cfg,
            f"{self.cfg.base_url}/api/chat",
            json={
                "model": self.cfg.model,
                "stream": False,
                "think": False,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                "options": {"temperature": self.cfg.temperature, "num_ctx": self.cfg.num_ctx},
            },
        )
        r.raise_for_status()
        return r.json()["message"]["content"].strip()


class AnthropicLLM:
    def __init__(self, cfg: LLMConfig):
        self.cfg = cfg

    def chat(self, system: str, user: str) -> str:
        max_tokens = self.cfg.max_tokens
        for _ in range(3):  # thinking tokens count against max_tokens: a truncated answer is retried with a bigger budget
            r = _post(
                self.cfg,
                f"{self.cfg.base_url or 'https://api.anthropic.com'}/v1/messages",
                headers={
                    "x-api-key": get_secret(self.cfg.api_key_env or "ANTHROPIC_API_KEY"),
                    "anthropic-version": "2023-06-01",
                },
                json={
                    "model": self.cfg.model,
                    "max_tokens": max_tokens,
                    **({"temperature": self.cfg.temperature} if self.cfg.temperature is not None else {}),
                    "system": system,
                    "messages": [{"role": "user", "content": user}],
                },
                )
            r.raise_for_status()
            j = r.json()
            if j.get("stop_reason") != "max_tokens":
                return "".join(b["text"] for b in j["content"] if b["type"] == "text").strip()
            max_tokens *= 2
        raise RuntimeError("LLM answer truncated (max_tokens reached); raise llm.max_tokens")


class OpenAILLM:
    """Any OpenAI-compatible chat completions endpoint."""

    def __init__(self, cfg: LLMConfig):
        self.cfg = cfg

    def chat(self, system: str, user: str) -> str:
        r = _post(
            self.cfg,
            f"{self.cfg.base_url or 'https://api.openai.com'}/v1/chat/completions",
            headers={"Authorization": f"Bearer {get_secret(self.cfg.api_key_env or 'OPENAI_API_KEY')}"},
            json={
                "model": self.cfg.model,
                "temperature": self.cfg.temperature,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            },
        )
        r.raise_for_status()
        choice = r.json()["choices"][0]
        if choice.get("finish_reason") == "length":
            raise RuntimeError("LLM answer truncated (finish_reason=length)")
        return choice["message"]["content"].strip()


def make_llm(cfg: LLMConfig) -> LLM:
    return {"ollama": OllamaLLM, "anthropic": AnthropicLLM, "openai": OpenAILLM}[cfg.provider](cfg)
