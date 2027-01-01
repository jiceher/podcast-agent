"""Collect weekend outing ideas matching the user's interests (Google News RSS search, no API key needed)."""
import asyncio
import logging
from urllib.parse import quote

import feedparser
import httpx

from ..config import Config
from ..models import Outing
from .news import _split_source

log = logging.getLogger("podcast_agent")

# interest keyword -> (category, search query template). Matched as substring, case/accent-insensitive.
INTEREST_QUERIES: dict[str, tuple[str, str]] = {
    "movie": ("movie", "film à l'affiche sortie cinéma week-end {city}"),
    "cin": ("movie", "film à l'affiche sortie cinéma week-end {city}"),
    "photo": ("exhibition", "exposition photographie {city}"),
    "histor": ("exhibition", "exposition histoire musée conférence {city}"),
    "litt": ("literature", "salon du livre rencontre auteur librairie {city}"),
    "lit": ("literature", "salon du livre rencontre auteur librairie {city}"),
    "music": ("concert", "concert week-end {city}"),
    "theat": ("theater", "théâtre spectacle {city}"),
    "art": ("exhibition", "exposition art musée {city}"),
}
DEFAULT_QUERY = ("outing", "sortie week-end {city}")


def build_queries(cfg: Config, city: str) -> list[tuple[str, str]]:
    seen: set[str] = set()
    out: list[tuple[str, str]] = []
    for interest in cfg.user.interests:
        key = interest.lower().replace("é", "e").replace("è", "e")
        match = next((v for k, v in INTEREST_QUERIES.items() if k in key), None)
        cat, tpl = match or ("outing", f"{interest} {{city}} week-end")
        q = tpl.format(city=city)
        if q not in seen:
            seen.add(q)
            out.append((cat, q))
    return out or [(DEFAULT_QUERY[0], DEFAULT_QUERY[1].format(city=city))]


async def _search(client: httpx.AsyncClient, cfg: Config, category: str, query: str, limit: int, exclude: set[str] = frozenset()) -> list[Outing]:
    lang, country = cfg.user.language, cfg.news.country
    url = f"https://news.google.com/rss/search?q={quote(query + ' when:7d')}&hl={lang}&gl={country}&ceid={country}:{lang}"
    r = await client.get(url)
    r.raise_for_status()
    items = []
    for e in feedparser.parse(r.content).entries:
        title, src = _split_source(e.title, e)
        if title.lower() in exclude:
            continue
        if len(items) >= limit:
            break
        items.append(Outing(title=title, category=category, date=e.get("published"), location=src, link=e.link))
    return items


async def collect_outings(cfg: Config, client: httpx.AsyncClient, city: str, llm=None, history: list[dict] | None = None) -> list[Outing]:
    from ..writer.history import seen_picks, seen_titles

    queries = build_queries(cfg, city)
    exclude = seen_titles(history or [])
    per_query = max(1, -(-cfg.outings.max_items // len(queries)))
    res = await asyncio.gather(*(_search(client, cfg, c, q, per_query, exclude) for c, q in queries), return_exceptions=True)
    seen: set[str] = set()
    outings: list[Outing] = []
    # round-robin so every interest is represented
    lists = []
    for (c, q), r in zip(queries, res):
        if isinstance(r, Exception):
            log.warning("outings search %r failed: %r", q, r)
        else:
            lists.append(r)
    for group in zip(*[l + [None] * (per_query - len(l)) for l in lists]) if lists else []:
        for o in group:
            if o and o.title.lower() not in seen and len(outings) < cfg.outings.max_items:
                seen.add(o.title.lower())
                outings.append(o)
    if llm is not None:
        from .outing_picks import add_picks

        await add_picks(client, llm, outings, seen_picks(history or []))
    return outings
