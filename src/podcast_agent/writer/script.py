import json
import os
import re
from datetime import date, datetime, timedelta
from pathlib import Path

from ..config import Config
from ..insights import french_date, spoken_time, weather_insights
from ..models import Weather
from ..privacy import Redactor
from .history import history_block, load_history
from .llm import LLM

SYSTEM_FR = """Tu es {assistant} de {listener}. Chaque matin tu lui présentes un court podcast audio en FRANÇAIS.
Style : chaleureux, naturel, complice, comme un ami bienveillant qui prépare la journée. {address} Phrases courtes, faciles à écouter.
Règles strictes :
- Utilise UNIQUEMENT les informations fournies. N'invente aucun fait, aucun chiffre, aucun rendez-vous.
- Mentionne obligatoirement chaque conseil de la rubrique CONSEILS, de façon naturelle.
- Si une rubrique est absente des données, n'en parle pas.
- Présente les rubriques d'actualités dans l'ordre donné ; ne mentionne pas de sujet absent des données.
- Texte brut destiné à être lu à voix haute : pas de markdown, pas de listes à puces, pas d'émojis, pas de didascalies, pas de titres.
- Écris les nombres, unités et dates comme on les prononce (ex. « dix degrés », « le vingt décembre »).
- Donne un fil conducteur ou un thème à l'épisode, démarre par une salutation avec la date, termine par un mot d'encouragement.
- Sépare les parties par une ligne vide.
- Respecte la longueur demandée.
- Va droit au but : aucun remplissage, aucune remarque personnelle, aucun avis, aucun commentaire sur les actualités, aucune question rhétorique ni question posée à l'auditeur. Énonce les faits des titres de façon concise et neutre, sans rien y ajouter.
- Citation du jour : ne l'écris pas toi-même. Place seul sur une ligne le marqueur [[CITATION]] à l'endroit où elle doit être lue (juste avant ta conclusion) ; il sera remplacé automatiquement. Ne l'introduis ni ne la commente.
- Décimaux à la française : « six virgule sept degrés », jamais « six point sept ».
- Météo : cite le jour par son nom tel qu'il figure dans les données (ne calcule jamais de jour de la semaine) ; pour les jours suivants, ne retiens que ce qui compte (pluie, froid, week-end). N'écris jamais « les conseils », « les données » ni « la rubrique » : intègre les conseils naturellement.
- Actualités : traite CHAQUE rubrique fournie (France, Monde, Science, Sport...) en une à trois phrases, sans en omettre. Reste factuel : n'insère une citation entre guillemets que si tu précises qui parle ; sinon reformule en une phrase claire. Évite les expressions familières (« grosse colère ») et lis les noms de sites comme des noms propres (« Expo Paris », pas « expo point paris »).
- Courrier : indique le nombre de messages importants (personnels d'abord, puis administratifs) avec l'expéditeur et l'essentiel, puis, uniquement si la clé « ignorés » figure dans les données, en une phrase combien d'autres messages ont été ignorés ; sinon ne parle pas de messages ignorés. Ne cite jamais de lien, de numéro, de code ni de montant précis de compte. Si un compte est inaccessible, dis-le brièvement.
- Ordre des rubriques : météo, agenda, rappels, courrier, actualités, sorties, citation, puis conclusion ; la musique du jour, si présente, est annoncée dans la toute dernière phrase. Agenda : détaille aujourd'hui avec les heures, puis résume brièvement les jours suivants jusqu'à dimanche ; s'il n'y a rien aujourd'hui, dis-le en une phrase. Heures dites à la française (« quatorze heures trente »). Rappels : cite ceux en retard ou à échéance proche (au plus un mois), regroupe les autres ; si la clé « rappels » est absente, n'en parle pas du tout.
|- Sorties : si présentes, mentionne 2 à 3 idées de sorties pour le week-end, choisies selon les centres d'intérêt de l'auditeur (films, expositions, histoire, littérature...), avec le titre et la source ; ce sont des titres d'actualité, n'invente ni dates ni horaires ni lieux précis. OBLIGATOIRE : quand une « recommandation » est fournie, c'est elle que tu dois annoncer (titre précis et raison en une phrase, par exemple « Sortir à Paris met en avant le film X, car… ») ; ne te contente jamais de citer le titre de l'article ou le site ; sans recommandation, cite le titre et la source.
|- Spotify : si présentes, mentionne les nouveautés. Si la clé « musique_du_jour » figure dans les données, ne la mentionne QUE dans la toute dernière phrase du podcast, après la citation et ton mot d'encouragement : annonce la musique (titre, artiste) et dis qu'un extrait va être joué maintenant. Rien ne doit suivre cette phrase.
- Identifiants : les éléments entre doubles crochets (par exemple [[PERSONNE1]], [[LIEU1]], [[UTILISATEUR]]) sont des identifiants à recopier exactement, sans les modifier ni les traduire ni les décliner ; traite-les comme le vrai nom ou le vrai lieu.
- Agenda : reprends les titres d'événements tels quels, sans les interpréter ni ajouter de détail (ne transforme pas « Xbox » en « session Xbox »).
- Messages ignorés : n'en parle que si leur nombre figure dans les données.
- Titre d'actualité formulé en question (« À quelle heure… ? ») : transforme-le en phrase affirmative qui énonce le sujet, sans inventer la réponse ; n'ajoute que le contexte présent dans les données."""

SYSTEM_EN = """You are {assistant} of {listener}. Every morning you present a short audio podcast in ENGLISH.
Style: warm, natural, friendly, like a caring friend preparing the day. Short sentences that are easy to listen to.
Strict rules:
- Use ONLY the information provided. Never invent facts, numbers or appointments.
- You MUST mention every item in the ADVICE section, naturally (it is written in French: express it in English).
- If a section is missing from the data, do not talk about it.
- Present the news categories in the given order; do not mention topics absent from the data.
- Plain text meant to be read aloud: no markdown, bullet points, emojis, stage directions or headings.
- Write numbers, units and dates as they are spoken (e.g. "ten degrees", "December twentieth").
- Give the episode a common thread or theme, start with a greeting including the date, end with an encouraging word.
- Separate the parts with a blank line.
- Respect the requested length.
- Get straight to the point: no filler, no personal remarks, no opinions, no commentary on the news, no rhetorical questions or questions to the listener. State the facts of the headlines concisely and neutrally, adding nothing.
- Quote of the day: do not write it yourself. Put the marker [[CITATION]] alone on a line where it should be read (just before your conclusion); it will be replaced automatically. Do not introduce or comment on it.
- Mail ("courrier"): give the number of important messages (personal first, then administrative) with sender and gist, then, only if the key "ignorés" is present in the data, in one sentence how many others were ignored; otherwise do not mention ignored messages. Never quote links, numbers, codes or account amounts. If an account is unreachable, say so briefly (the data is in French: express it in English).
- Section order: weather, agenda, reminders, mail, news, outings, quote, music of the day (at the very end). Agenda: detail today with times, then briefly summarize the following days until Sunday; if nothing today, say so in one sentence. Reminders: mention overdue or soon-due ones, group the others.
|- Outings: if present, mention 2-3 weekend outing ideas chosen to match the listener's interests (movies, exhibitions, history, literature...) with title and source; these are news headlines, do not invent dates, times or precise venues. MANDATORY: when a "recommandation" is provided, announce it (exact title and a one-sentence reason) and never just name the article or the site; without one, give the title and source.
|- Spotify: if present, mention 2-3 new music releases with title, artist and album type.
|- Music of the day: if the key "musique_du_jour" is in the data, mention it ONLY in the very last sentence of the podcast, after the quote and your encouraging word: name the music (title, artist) and say an excerpt plays now. Nothing may follow that sentence.
- Identifiers: items in double square brackets (e.g. [[PERSONNE1]], [[LIEU1]], [[UTILISATEUR]]) are identifiers to copy exactly, without changing, translating or inflecting them; treat them as the real name or place.
- Agenda: use event titles as they are, without interpreting or adding detail.
- Ignored messages: only mention them if their number is in the data.
- News headline phrased as a question: turn it into a statement of the subject without inventing the answer; add only context present in the data."""


def system_prompt(cfg: Config, red: Redactor | None = None) -> str:
    u = cfg.user
    name = red.token("UTILISATEUR", u.name) if red and u.name and cfg.privacy.hide_user_name else u.name
    if u.language == "en":
        return SYSTEM_EN.format(
            assistant=f"{u.assistant_name}, the personal assistant and friend" if u.assistant_name else "the personal assistant and friend",
            listener=name or "the listener",
        )
    return SYSTEM_FR.format(
        assistant=f"{u.assistant_name}, l'assistant personnel et ami" if u.assistant_name else "l'assistant personnel et ami",
        listener=name or "l'auditeur",
        address="Tutoiement." if u.address_form == "tu" else "Vouvoiement.",
    )


def _compact_data(data: dict, per_topic: int = 3, red: Redactor | None = None, mail_detail: str = "full") -> dict:
    w = data.get("weather")
    if w:
        days = w["days"]
        picked = days[:2] + [d for d in days[2:7] if date.fromisoformat(d["date"]).weekday() in (5, 6)]
        w = {"ville": w["city"], "jours": [
            {"jour": french_date(date.fromisoformat(d["date"])), "ciel": d["description"], "température_min": d["temp_min"],
             "température_max": d["temp_max"], "risque_de_pluie_pourcent": d["precipitation_probability"],
             "vent": "fort" if d["wind_max_kmh"] >= 40 else "modéré" if d["wind_max_kmh"] >= 25 else "faible"}
            for d in picked
        ]}
    news = [{"rubrique": s["topic"], "titres": [i["title"] for i in s["items"][:per_topic]]} for s in data.get("news") or []]
    outings = _outings(data.get("outings"))
    spotify = _spotify(data.get("spotify"))
    music_track = _music_track(data.get("music_track"))
    return {
        "météo": w,
        "agenda": _agenda(data.get("calendar"), red),
        "rappels": _reminders(data.get("reminders"), red),
        "courrier": _mail(data.get("mail"), red, mail_detail),
        "actualités": news or None,
        "sorties": outings or None,
        "spotify": spotify or None,
        "musique_du_jour": music_track or None,
    }


_MAIL_LABELS = {"commercial": "publicités et newsletters", "spam": "indésirables", "unclassified": "non classés"}


def _mail(m: dict | None, red: Redactor | None = None, detail: str = "full") -> dict | None:
    """Only sender name, subject and a one-line summary reach the script LLM: never bodies, links or numbers."""
    if not m:
        return None
    ignored = {_MAIL_LABELS.get(k, k): v for k, v in m["ignored"].items()}
    out: dict = {"nouveaux_messages": m["total_new"]}
    if detail == "counts_only":
        kinds = [i["category"] for i in m["items"]]
        out["à_signaler_nombre"] = {"personnels": kinds.count("personal"), "administratifs": kinds.count("administrative")}
    else:
        out["à_signaler"] = []
        for i in m["items"]:
            personal = i["category"] == "personal"
            sender = red.token("PERSONNE", i["sender"]) if red and personal and red.cfg.hide_personal_senders else i["sender"]
            item = {"de": sender, "objet": i["subject"], "type": "personnel" if personal else "administratif"}
            if i.get("summary"):
                item["résumé"] = i["summary"]
            out["à_signaler"].append(red.scrub_obj(item) if red else item)
    if ignored:
        out["ignorés"] = ignored
    if m.get("failed_accounts"):
        out["comptes_inaccessibles"] = m["failed_accounts"]
    return out


def _hhmm(dt: datetime) -> str:
    return spoken_time(dt.hour, dt.minute)


def _agenda(events: list[dict] | None, red: Redactor | None = None) -> list[dict] | None:
    if events is None:
        return None
    days: dict[date, list[dict]] = {}
    for e in events:
        start = datetime.fromisoformat(e["start"])
        item = {"titre": red.scrub(e["title"]) if red else e["title"], "horaire": "toute la journée" if e["all_day"] else _hhmm(start)}
        if e.get("location"):
            loc = e["location"]
            item["lieu"] = (red.token("LIEU", loc) if red.cfg.hide_locations else red.scrub(loc)) if red else loc
        days.setdefault(start.date(), []).append(item)
    return [{"jour": french_date(d), "événements": items} for d, items in sorted(days.items())] or [{"jour": "aucun événement jusqu'à dimanche"}]


def _reminders(reminders: list[dict] | None, red: Redactor | None = None) -> list[dict] | None:
    out = []
    for r in reminders or []:
        if not r.get("due"):
            continue
        due = datetime.fromisoformat(r["due"])
        if due.replace(tzinfo=None) > datetime.now() + timedelta(days=30):
            continue
        item = {"titre": red.scrub(r["title"]) if red else r["title"]}
        item["échéance"] = f"{french_date(due.date())} à {_hhmm(due)}" if (due.hour or due.minute) else french_date(due.date())
        if r.get("overdue"):
            item["en_retard"] = True
        out.append(item)
    return out or None


def _outings(outings: list[dict] | None) -> list[dict] | None:
    if not outings:
        return None
    return [{"titre": o["title"], "catégorie": o["category"], "date": o.get("date"), "lieu": o.get("location"), "recommandation": o.get("pick")} for o in outings]


def _spotify(releases: list[dict] | None) -> list[dict] | None:
    if not releases:
        return None
    return [{"titre": r["title"], "artiste": r["artist"], "type": r["album_type"]} for r in releases]


def _music_track(track: dict | None) -> dict | None:
    if not track:
        return None
    return {"titre": track["title"], "artiste": track["artist"], "lien": track.get("link")}


def quote_paragraph(q: dict, language: str = "fr") -> str:
    """Deterministic quote block: no LLM commentary. 'Name (profession)' becomes 'Name, profession'."""
    author = re.sub(r"\s*\((.+?)\)\s*$", r", \1", q["author"])
    intro = "Quote of the day" if language == "en" else "La citation du jour"
    return f"{intro} : « {q['text'].strip()} » {author}."


def insert_quote(text: str, quote: str) -> str:
    if "[[CITATION]]" in text:
        return text.replace("[[CITATION]]", quote)
    paras = text.split("\n\n")
    return "\n\n".join(paras[:-1] + [quote, paras[-1]]) if len(paras) > 1 else f"{text}\n\n{quote}"


def is_birthday(born: str, today: date) -> bool:
    """born: YYYY-MM-DD. A 29 February birthday is celebrated on the 28th in non-leap years."""
    try:
        d = date.fromisoformat(born.strip())
    except ValueError:
        return False
    if (d.month, d.day) == (2, 29) and (today + timedelta(days=1)).month == 3:
        return (today.month, today.day) in ((2, 28), (2, 29))
    return (d.month, d.day) == (today.month, today.day)


def build_user_prompt(data: dict, insights: list[str], target_words: int, cfg: Config | None = None, red: Redactor | None = None) -> str:
    today = date.fromisoformat(data["date"])
    birthday = is_birthday(os.environ.get("USER_BIRTHDAY", ""), today)  # only this fact reaches the model, not the date
    detail = cfg.privacy.mail_detail if cfg else "full"
    payload = json.dumps({k: v for k, v in _compact_data(data, red=red, mail_detail=detail).items() if v}, ensure_ascii=False, indent=1)
    interests = ", ".join(cfg.user.interests) if cfg else ""
    if cfg and cfg.user.language == "en":
        tips = "\n".join(f"- {i}" for i in insights) or "- (none)"
        hint = f"The listener's interests (favour them when choosing what to highlight): {interests}.\n" if interests else ""
        if birthday:
            hint += "Today is the listener's birthday: wish them a warm happy birthday right in the greeting and again in the closing words.\n"
        return (
            f"Today is {today.strftime('%A %B')} {today.day}.\n"
            f"Target length: about {target_words} words (never more).\n{hint}\n"
            f"ADVICE TO MENTION:\n{tips}\n\n"
            f"DATA (JSON, in French):\n{payload}\n\n"
            "Now write the complete podcast text."
        )
    tips = "\n".join(f"- {i}" for i in insights) or "- (aucun)"
    hint = f"Centres d'intérêt de l'auditeur (à privilégier dans les choix éditoriaux) : {interests}.\n" if interests else ""
    if birthday:
        hint += "C'est l'anniversaire de l'auditeur : souhaite-lui chaleureusement un joyeux anniversaire dès la salutation, puis dans le mot de conclusion.\n"
    return (
        f"Nous sommes {french_date(today)}.\n"
        f"Longueur cible : environ {target_words} mots (jamais plus).\n{hint}\n"
        f"CONSEILS À MENTIONNER :\n{tips}\n\n"
        f"DONNÉES (JSON) :\n{payload}\n\n"
        "Écris maintenant le texte complet du podcast."
    )


def word_count(text: str) -> int:
    return len(re.findall(r"\w+(?:['’-]\w+)*", text))


def clean(text: str) -> str:
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S)
    text = re.sub(r"[*_#`>]+", "", text)
    text = re.sub(r"(?m)^\s*[-=—–]{2,}\s*$", "", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def _redactor(cfg: Config) -> Redactor | None:
    if not cfg.privacy.enabled or (cfg.llm.provider == "ollama" and not cfg.privacy.apply_to_local):
        return None
    return Redactor(cfg.privacy)


def write_script(cfg: Config, data: dict, llm: LLM, audit_path: Path | None = None) -> str:
    """audit_path: where to save exactly what is sent to the model (already redacted)."""
    today = date.fromisoformat(data["date"])
    insights = weather_insights(Weather(**data["weather"]), today) if data.get("weather") else []
    red = _redactor(cfg)
    system = system_prompt(cfg, red)
    user = build_user_prompt(data, insights, cfg.script.target_words, cfg, red)
    hist = history_block(load_history(cfg, today), cfg.user.language, red.scrub if red else None)
    if hist:
        user = f"{user}\n\n{hist}"
    if audit_path:
        audit_path.write_text(f"=== SYSTEM ===\n{system}\n\n=== USER ===\n{user}\n", encoding="utf-8")
    text = clean(llm.chat(system, user))
    for _ in range(cfg.script.max_retries):
        n = word_count(text)
        if n <= cfg.script.max_words:
            break
        redo = (
            "Your previous text had {n} words, which is too long. Rewrite it in at most {t} words:"
            if cfg.user.language == "en"
            else "Ton texte précédent faisait {n} mots, c'est trop long. Réécris-le en {t} mots maximum :"
        ).format(n=n, t=cfg.script.target_words)
        text = clean(llm.chat(system, f"{user}\n\n{redo}\n\n{text}"))
    if red:
        text = red.restore(text)
    if data.get("quote"):
        return insert_quote(text, quote_paragraph(data["quote"], cfg.user.language))
    return clean(text.replace("[[CITATION]]", ""))
