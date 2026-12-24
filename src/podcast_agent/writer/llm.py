from typing import Protocol

import httpx

from ..config import LLMConfig
from ..secrets import get_secret


class LLM(Protocol):
    def chat(self, system: str, user: str) -> str: ...


class OllamaLLM:
    def __init__(self, cfg: LLMConfig):
        self.cfg = cfg

    def chat(self, system: str, user: str) -> str:
        r = httpx.post(
            f"{self.cfg.base_url}/api/chat",
            json={
                "model": self.cfg.model,
                "stream": False,
                "think": False,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                "options": {"temperature": self.cfg.temperature, "num_ctx": self.cfg.num_ctx},
            },
            timeout=self.cfg.timeout_s,
        )
        r.raise_for_status()
        return r.json()["message"]["content"].strip()


class AnthropicLLM:
    def __init__(self, cfg: LLMConfig):
        self.cfg = cfg

    def chat(self, system: str, user: str) -> str:
        r = httpx.post(
            f"{self.cfg.base_url or 'https://api.anthropic.com'}/v1/messages",
            headers={
                "x-api-key": get_secret(self.cfg.api_key_env or "ANTHROPIC_API_KEY"),
                "anthropic-version": "2023-06-01",
            },
            json={
                "model": self.cfg.model,
                "max_tokens": self.cfg.max_tokens,
                **({"temperature": self.cfg.temperature} if self.cfg.temperature is not None else {}),
                "system": system,
                "messages": [{"role": "user", "content": user}],
            },
            timeout=self.cfg.timeout_s,
        )
        r.raise_for_status()
        return "".join(b["text"] for b in r.json()["content"] if b["type"] == "text").strip()


class OpenAILLM:
    """Any OpenAI-compatible chat completions endpoint."""

    def __init__(self, cfg: LLMConfig):
        self.cfg = cfg

    def chat(self, system: str, user: str) -> str:
        r = httpx.post(
            f"{self.cfg.base_url or 'https://api.openai.com'}/v1/chat/completions",
            headers={"Authorization": f"Bearer {get_secret(self.cfg.api_key_env or 'OPENAI_API_KEY')}"},
            json={
                "model": self.cfg.model,
                "temperature": self.cfg.temperature,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            },
            timeout=self.cfg.timeout_s,
        )
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"].strip()


def make_llm(cfg: LLMConfig) -> LLM:
    return {"ollama": OllamaLLM, "anthropic": AnthropicLLM, "openai": OpenAILLM}[cfg.provider](cfg)
