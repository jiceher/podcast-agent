import asyncio
import logging
from urllib.parse import quote

import feedparser
import httpx

from ..config import Config
from ..models import NewsItem, NewsSection


CATEGORY_LABELS = {
    "fr": {"local": "Local", "national": "France", "world": "Monde", "business": "Économie",
           "science": "Science", "technology": "Technologie", "sports": "Sport",
           "entertainment": "Culture et loisirs", "health": "Santé"},
    "en": {"local": "Local", "national": "National", "world": "World", "business": "Business",
           "science": "Science", "technology": "Technology", "sports": "Sports",
           "entertainment": "Entertainment", "health": "Health"},
}
TOPIC_IDS = {"world": "WORLD", "business": "BUSINESS", "science": "SCIENCE", "technology": "TECHNOLOGY",
             "sports": "SPORTS", "entertainment": "ENTERTAINMENT", "health": "HEALTH"}


def build_feeds(cfg: Config, city: str | None = None) -> dict[str, str]:
    """Ordered {label: rss_url} for the user's preferred categories."""
    if cfg.news.topics:
        return dict(cfg.news.topics)
    lang, country = cfg.user.language, cfg.news.country
    ed = f"hl={lang}&gl={country}&ceid={country}:{lang}"
    labels = CATEGORY_LABELS[lang]
    feeds: dict[str, str] = {}
    for c in cfg.news.categories:
        if c == "national":
            feeds[labels[c]] = f"https://news.google.com/rss?{ed}"
        elif c == "local":
            place = quote(city or cfg.home.city)
            feeds[f"{labels[c]} ({city or cfg.home.city})"] = f"https://news.google.com/rss/headlines/section/geo/{place}?{ed}"
        elif c in TOPIC_IDS:
            feeds[labels[c]] = f"https://news.google.com/rss/headlines/section/topic/{TOPIC_IDS[c]}?{ed}"
        else:
            raise ValueError(f"Unknown news category {c!r}; available: local, national, {', '.join(TOPIC_IDS)}")
    return feeds


log = logging.getLogger("podcast_agent")


def _split_source(title: str, entry) -> tuple[str, str | None]:
    src = (entry.get("source") or {}).get("title")
    if src and title.endswith(f" - {src}"):
        title = title[: -len(f" - {src}")]
    return title, src


async def _fetch_topic(topic: str, url: str, limit: int, client: httpx.AsyncClient, attempts: int = 3) -> NewsSection:
    for attempt in range(attempts):
        try:
            r = await client.get(url)
            r.raise_for_status()
            if feedparser.parse(r.content).entries:
                break
            raise ValueError("empty feed")
        except Exception:
            if attempt == attempts - 1:
                raise
            await asyncio.sleep(1 + attempt)
    seen: set[str] = set()
    items: list[NewsItem] = []
    for e in feedparser.parse(r.content).entries:
        title, src = _split_source(e.title, e)
        key = title.lower()
        if key in seen:
            continue
        seen.add(key)
        items.append(NewsItem(title=title, source=src, link=e.link, published=e.get("published")))
        if len(items) >= limit:
            break
    return NewsSection(topic=topic, items=items)


async def collect_news(cfg: Config, client: httpx.AsyncClient, city: str | None = None) -> list[NewsSection]:
    res = await asyncio.gather(
        *(_fetch_topic(t, u, cfg.news.items_per_category, client) for t, u in build_feeds(cfg, city).items()),
        return_exceptions=True,
    )
    for (topic, _), r in zip(build_feeds(cfg, city).items(), res):
        if isinstance(r, Exception):
            log.warning("news feed %s failed: %r", topic, r)
    return [s for s in res if isinstance(s, NewsSection)]
