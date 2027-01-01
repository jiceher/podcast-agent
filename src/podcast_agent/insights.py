from datetime import date

from .models import Weather

JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
MOIS = [
    "janvier", "février", "mars", "avril", "mai", "juin",
    "juillet", "août", "septembre", "octobre", "novembre", "décembre",
]


def french_date(d: date) -> str:
    return f"{JOURS[d.weekday()]} {d.day} {MOIS[d.month - 1]}"


def weather_insights(w: Weather, today: date) -> list[str]:
    """Rule-based advice that the script MUST mention (reliable, not left to the LLM)."""
    out: list[str] = []
    t = next((d for d in w.days if d.date == today), None)
    if t:
        if t.precipitation_probability >= 50 or t.precipitation_mm >= 1:
            out.append(f"Pluie probable aujourd'hui ({t.precipitation_probability} % de risque) : ne pas oublier le parapluie.")
        if t.temp_min <= 1:
            out.append("Risque de gel ce matin : bien se couvrir, attention aux routes et trottoirs glissants.")
        elif t.temp_max <= 6:
            out.append("Journée très fraîche : prévoir un manteau chaud, bonnet et gants.")
        if t.temp_max >= 28:
            out.append("Forte chaleur : penser à bien s'hydrater et à éviter les heures les plus chaudes.")
        if t.wind_max_kmh >= 50:
            out.append(f"Vent fort annoncé (jusqu'à {t.wind_max_kmh:.0f} km/h) : prudence dehors.")
    wk = [d for d in w.days if d.date.weekday() in (5, 6) and d.date >= today]
    if wk and any(d.precipitation_probability >= 60 for d in wk):
        out.append("Le week-end s'annonce pluvieux : privilégier des idées de sorties à l'abri.")
    elif wk and all(d.precipitation_probability < 30 and d.temp_max >= 12 for d in wk):
        out.append("Beau week-end en perspective : bon moment pour une sortie en extérieur.")
    return out


_UNITS = ["zéro", "un", "deux", "trois", "quatre", "cinq", "six", "sept", "huit", "neuf", "dix", "onze", "douze",
          "treize", "quatorze", "quinze", "seize", "dix-sept", "dix-huit", "dix-neuf"]
_TENS = {20: "vingt", 30: "trente", 40: "quarante", 50: "cinquante"}


def _num_fr(n: int, fem: bool = False) -> str:
    one = "une" if fem else "un"
    if n < 20:
        return one if n == 1 else _UNITS[n]
    tens, unit = n - n % 10, n % 10
    if unit == 0:
        return _TENS[tens]
    return f"{_TENS[tens]} et {one}" if unit == 1 else f"{_TENS[tens]}-{_UNITS[unit]}"


def spoken_time(hour: int, minute: int) -> str:
    """14:30 -> 'quatorze heures trente', 12:30 -> 'midi trente', 0:00 -> 'minuit'."""
    if hour == 12:
        head = "midi"
    elif hour == 0:
        head = "minuit"
    else:
        head = f"{_num_fr(hour, fem=True)} heure{'s' if hour > 1 else ''}"
    return head if minute == 0 else f"{head} {_num_fr(minute)}"
