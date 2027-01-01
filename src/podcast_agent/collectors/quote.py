import json
import random

import httpx
from bs4 import BeautifulSoup

from ..config import Config
from ..models import Quote


def parse_quote(html: bytes) -> Quote:
    art = BeautifulSoup(html, "html.parser").select_one("article")
    title = art.select_one(".entry-title a")
    author = art.select_one(".lauteur")
    return Quote(
        text=title.get_text(strip=True).rstrip(","),
        author=author.get_text(strip=True),
        url=title.get("href"),
    )


def _fallback(cfg: Config) -> Quote:
    return Quote(**random.choice(json.loads(cfg.quote.fallback_file.read_text(encoding="utf-8"))))


async def collect_quote(cfg: Config, client: httpx.AsyncClient) -> Quote:
    try:
        r = await client.get(cfg.quote.url)
        r.raise_for_status()
        return parse_quote(r.content)
    except Exception:
        return _fallback(cfg)
