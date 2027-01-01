import json
from datetime import datetime, timedelta, timezone

import httpx
import pytest
import respx

from podcast_agent.collectors.location import collect_location, save_location
from podcast_agent.collectors.news import collect_news
from podcast_agent.collectors.quote import collect_quote, parse_quote
from podcast_agent.collectors.weather import URL, collect_weather
from podcast_agent.config import Config

QUOTE_HTML = """<article><h2 class="entry-title"><a href="https://x/y">Oser c'est perdre pied,</a></h2>
<div class="entry-content"><a class="lauteur">Kierkegaard</a></div></article>""".encode()


def test_location_fallback_chain(tmp_path):
    cfg = Config(location={"file": tmp_path / "loc.json", "icloud_file": tmp_path / "phone.json"})
    assert collect_location(cfg).source == "default"
    save_location(cfg, 45.76, 4.84, "Lyon")
    loc = collect_location(cfg)
    assert (loc.source, loc.city) == ("phone", "Lyon")
    later = datetime.now(timezone.utc) + timedelta(hours=13)
    assert collect_location(cfg, now=later).source == "last_known"


def test_parse_quote():
    q = parse_quote(QUOTE_HTML)
    assert q.text == "Oser c'est perdre pied" and q.author == "Kierkegaard"


@pytest.mark.asyncio
async def test_quote_fallback_on_failure(tmp_path):
    f = tmp_path / "q.json"
    f.write_text(json.dumps([{"text": "t", "author": "a"}]))
    cfg = Config(quote={"fallback_file": f})
    with respx.mock:
        respx.get(cfg.quote.url).mock(return_value=httpx.Response(500))
        async with httpx.AsyncClient() as c:
            assert (await collect_quote(cfg, c)).text == "t"


@pytest.mark.asyncio
async def test_weather_parsing():
    cfg = Config()
    from podcast_agent.models import Location

    daily = {
        "time": ["2026-12-16"], "weather_code": [61], "temperature_2m_max": [9.0],
        "temperature_2m_min": [4.0], "precipitation_sum": [3.2],
        "precipitation_probability_max": [80], "wind_speed_10m_max": [25.0],
    }
    with respx.mock:
        respx.get(URL).mock(return_value=httpx.Response(200, json={"daily": daily}))
        async with httpx.AsyncClient() as c:
            w = await collect_weather(cfg, Location(latitude=1, longitude=2, city="Paris", source="default"), c)
    assert w.days[0].description == "pluie légère" and w.days[0].precipitation_probability == 80


@pytest.mark.asyncio
async def test_news_dedup_and_failure_isolated(monkeypatch):
    async def no_sleep(*a, **k):
        return None

    monkeypatch.setattr("podcast_agent.collectors.news.asyncio.sleep", no_sleep)
    rss = """<rss version="2.0"><channel>
    <item><title>Titre A - Le Monde</title><link>http://a</link><source url="http://m">Le Monde</source></item>
    <item><title>Titre A - Le Monde</title><link>http://a2</link><source url="http://m">Le Monde</source></item>
    <item><title>Titre B - AFP</title><link>http://b</link><source url="http://m">AFP</source></item>
    </channel></rss>"""
    cfg = Config(news={"topics": {"France": "http://ok/rss", "Monde": "http://ko/rss"}})
    with respx.mock:
        respx.get("http://ok/rss").mock(return_value=httpx.Response(200, text=rss))
        respx.get("http://ko/rss").mock(return_value=httpx.Response(500))
        async with httpx.AsyncClient() as c:
            sections = await collect_news(cfg, c)
    assert [s.topic for s in sections] == ["France"]
    assert [i.title for i in sections[0].items] == ["Titre A", "Titre B"]


def test_news_categories_order_and_edition():
    from podcast_agent.collectors.news import build_feeds

    cfg = Config(news={"categories": ["sports", "local", "science"], "country": "FR"}, user={"language": "en"})
    feeds = build_feeds(cfg, "Lyon")
    assert list(feeds) == ["Sports", "Local (Lyon)", "Science"]
    assert "geo/Lyon" in feeds["Local (Lyon)"] and "hl=en&gl=FR&ceid=FR:en" in feeds["Sports"]
    with pytest.raises(ValueError):
        build_feeds(Config(news={"categories": ["nope"]}))


@pytest.mark.asyncio
async def test_news_feed_is_retried(monkeypatch):
    async def no_sleep(*a, **k):
        return None

    monkeypatch.setattr("podcast_agent.collectors.news.asyncio.sleep", no_sleep)
    rss = '<rss version="2.0"><channel><item><title>Titre - AFP</title><link>http://a</link></item></channel></rss>'
    cfg = Config(news={"topics": {"Sport": "http://flaky/rss"}})
    with respx.mock:
        route = respx.get("http://flaky/rss").mock(side_effect=[httpx.Response(503), httpx.Response(200, text="<rss/>"), httpx.Response(200, text=rss)])
        async with httpx.AsyncClient() as c:
            sections = await collect_news(cfg, c)
    assert route.call_count == 3 and [i.title for i in sections[0].items] == ["Titre - AFP"]
