import re

from ..insights import spoken_time
from .numbers import decimal_to_fr, int_to_fr, ordinal_fr, postal_code_fr

_ABBREVIATIONS_FR = [
    (r"\bDr\.?(?=\s+[A-ZÉÈ])", "docteur"),
    (r"\bDre\.?(?=\s+[A-ZÉÈ])", "docteure"),
    (r"\bMme\b\.?", "madame"),
    (r"\bMlle\b\.?", "mademoiselle"),
    (r"\bM\.(?=\s+[A-ZÉÈ])", "monsieur"),
    (r"\bPr\.?(?=\s+[A-ZÉÈ])", "professeur"),
    (r"\bSte\b\.?(?=\s+[A-ZÉÈ])", "sainte"),
    (r"\bSt\b\.?(?=\s+[A-ZÉÈ])", "saint"),
    (r"\bn°\s?(?=\d)", "numéro "),
    (r"(?<=\d)B\b(?=\s+(?i:rue|avenue|boulevard|bd|cours|place|quai|impasse|chemin|allée|route|passage|square)\b)", " bis,"),
    (r"\bbd\b\.?", "boulevard"),
    (r"\bav\.(?=\s)", "avenue"),
]

# Acronyms read letter by letter (a TTS engine would otherwise guess between a word and spelling).
_SPELLED = ["RN", "PDG", "TVA", "IA", "PSG", "SNCF", "RATP", "EDF", "CAF", "UE", "ONU", "USA", "AFP", "FMI", "CGT", "LFI", "CAC"]
_SPELLED_RE = re.compile(r"\b(" + "|".join(_SPELLED) + r")\b")

_UNITS_FR = [
    (r"(\d)\s?km/h", r"\1 kilomètres par heure"),
    (r"(\d)\s?°\s?C\b", r"\1 degrés"),
    (r"(\d)\s?°", r"\1 degrés"),
    (r"(\d)\s?%", r"\1 pour cent"),
    (r"(\d)\s?mm\b", r"\1 millimètres"),
    (r"(\d)\s?€", r"\1 euros"),
    (r"\bkm/h\b", "kilomètres par heure"),
    (r"\bG20\b", "G vingt"),
    (r"\bNBA\b", "N B A"),
    (r"\b49\.3\b", "quarante-neuf trois"),
]

_TIME = re.compile(r"(?<![\d.,])(\d{1,2})\s?h(?:\s?([0-5]\d))?\b")
_ORDINAL = re.compile(r"\b(\d+)(er|re|ère|ème|eme|e)\b")
_POSTAL = re.compile(r"(?<![\d.,])(\d{5})(?=\s+[A-ZÉÈÀÂÎÔÛÇ])")
_GROUPED = re.compile(r"(?<![\d.,])\d{1,3}(?:[ \u00a0\u202f]\d{3})+(?![\d])")
_DECIMAL = re.compile(r"(?<![\d.,])(\d+)([,.])(\d+)(?![\d])")
_NEGATIVE = re.compile(r"(?<![\w])-(?=\d)")
_INTEGER = re.compile(r"\d+(?P<glued>(?=[A-Za-zÀ-ÿ]))?")


def _time(m: re.Match) -> str:
    h, mi = int(m.group(1)), int(m.group(2) or 0)
    return spoken_time(0 if h == 24 else h, mi) if h <= 24 else m.group(0)


def _ordinal(m: re.Match) -> str:
    n, suffix = int(m.group(1)), m.group(2)
    if n == 1 and suffix in ("re", "ère"):
        return "première"
    return ordinal_fr(n) if n else m.group(0)


def _decimal(m: re.Match) -> str:
    int_part, sep, frac = m.groups()
    if sep == "." and len(frac) == 3 and len(int_part) <= 3:  # 12.000 is a thousands separator
        return int_to_fr(int(int_part + frac))
    return decimal_to_fr(int_part, frac)


def numbers_to_words_fr(text: str) -> str:
    """Spell out every number: times, ordinals, postal codes, thousands groups, decimals, negatives, integers."""
    text = _TIME.sub(_time, text)
    text = _ORDINAL.sub(_ordinal, text)
    text = _POSTAL.sub(lambda m: postal_code_fr(m.group(1)), text)
    text = _GROUPED.sub(lambda m: int_to_fr(int(re.sub(r"\D", "", m.group(0)))), text)
    text = _DECIMAL.sub(_decimal, text)
    text = _NEGATIVE.sub("moins ", text)
    return _INTEGER.sub(lambda m: int_to_fr(int(m.group(0))) + (" " if m.group("glued") is not None else ""), text)


def apply_lexicon(text: str, lexicon: dict[str, str] | None) -> str:
    """Respell words the voice mispronounces (names, places), longest entries first, case-insensitive."""
    for word in sorted(lexicon or {}, key=len, reverse=True):
        text = re.sub(rf"(?<!\w){re.escape(word)}(?!\w)", lambda _m, w=word: lexicon[w], text, flags=re.IGNORECASE)
    return text


def normalize_for_speech(text: str, language: str = "fr", lexicon: dict[str, str] | None = None) -> str:
    text = apply_lexicon(text, lexicon)
    if language == "fr":
        for pat, rep in _ABBREVIATIONS_FR:
            text = re.sub(pat, rep, text)
        text = _SPELLED_RE.sub(lambda m: " ".join(m.group(1)), text)
        for pat, rep in _UNITS_FR:
            text = re.sub(pat, rep, text)
        text = numbers_to_words_fr(text)
    return text
