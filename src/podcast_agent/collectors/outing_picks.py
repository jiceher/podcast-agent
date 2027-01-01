"""For each outing headline, open the source article and ask the LLM for its single most popular / anticipated / acclaimed pick."""
import asyncio
import json
import logging
import re
from urllib.parse import quote

import httpx
from bs4 import BeautifulSoup

from ..models import Outing
from ..writer.llm import LLM

log = logging.getLogger("podcast_agent")

GN_COOKIES = {"SOCS": "CAI", "CONSENT": "YES+"}  # skips the Google consent wall (EU); must live in the jar to survive redirects
MAX_CHARS = 6000
SYSTEM = (
    "Tu lis un article de sortie culturelle (films, expositions, spectacles). Choisis-y UNE SEULE recommandation : "
    "l'élément le plus attendu, le plus fréquenté ou le mieux noté d'après l'article lui-même (note, succès, coup de cœur, mise en avant). "
    "Si l'article ne classe pas ses éléments, retiens celui qui semble le plus populaire (grand musée ou institution, artiste ou film très connu, "
    "exposition événement), en le justifiant par ce que dit le texte. N'invente aucun fait : base-toi uniquement sur le texte. "
    'Réponds par un JSON strict {"titre": "...", "raison": "une phrase courte"} ; {"titre": null} seulement si l\'article ne contient aucune sortie précise.'
)


async def resolve_google_news_url(client: httpx.AsyncClient, link: str) -> str | None:
    """Decode a news.google.com/rss/articles/... link to the publisher URL."""
    m = re.search(r"/articles/([^?/]+)", link)
    if not m:
        return link
    for k, v in GN_COOKIES.items():
        client.cookies.set(k, v, domain=".google.com")
    page = await client.get(link)
    attrs = {k: re.search(rf'data-n-a-{k}="([^"]*)"', page.text) for k in ("sg", "ts")}
    if not all(attrs.values()):
        return None
    payload = (
        '["garturlreq",[["X","X",["X","X"],null,null,1,1,"US:en",null,1,null,null,null,null,null,0,1],"X","X",1,[1,1,1],1,1,null,0,0,null,0],'
        f'"{m.group(1)}",{attrs["ts"].group(1)},"{attrs["sg"].group(1)}"]'
    )
    freq = json.dumps([[["Fbv4je", payload, None, "generic"]]])
    r = await client.post(
        "https://news.google.com/_/DotsSplashUi/data/batchexecute",
        content="f.req=" + quote(freq),
        headers={"Content-Type": "application/x-www-form-urlencoded;charset=UTF-8"},
    )
    return json.loads(json.loads(r.text.split("\n\n", 1)[1])[0][2])[1]


def _article_text(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    for t in soup(["script", "style", "nav", "header", "footer", "aside", "form"]):
        t.decompose()
    return re.sub(r"\s+", " ", soup.get_text(" ")).strip()[:MAX_CHARS]


async def _pick(client: httpx.AsyncClient, llm: LLM, o: Outing, seen: list[str]) -> None:
    try:
        url = await resolve_google_news_url(client, o.link or "")
        if not url:
            return
        r = await client.get(url)
        r.raise_for_status()
        text = _article_text(r.text)
        if len(text) < 200:
            return
        avoid = "Déjà recommandés ces derniers jours (n'en choisis aucun ; si tout a déjà été recommandé, réponds {\"titre\": null}) :\n- " + "\n- ".join(seen) + "\n\n" if seen else ""
        out = await asyncio.to_thread(llm.chat, SYSTEM, f"{avoid}Titre : {o.title}\nSource : {o.location}\n\n{text}")
        j = json.loads(re.search(r"\{.*\}", out, re.S).group(0))
        if j.get("titre"):
            o.pick = f"{j['titre']} : {j.get('raison', '')}".strip(" :")
    except Exception as e:
        log.warning("outing pick failed for %r: %r", o.title, e)


async def add_picks(client: httpx.AsyncClient, llm: LLM, outings: list[Outing], seen: list[str] | None = None, limit: int = 4) -> None:
    await asyncio.gather(*(_pick(client, llm, o, seen or []) for o in outings[:limit] if o.link))
