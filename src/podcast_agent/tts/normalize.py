import re

_RULES_FR = [
    (r"(\d)\s?km/h", r"\1 kilomètres par heure"),
    (r"(\d)\s?°\s?C\b", r"\1 degrés"),
    (r"(\d)\s?°", r"\1 degrés"),
    (r"(\d)\s?%", r"\1 pour cent"),
    (r"(\d)\s?mm\b", r"\1 millimètres"),
    (r"\bkm/h\b", "kilomètres par heure"),
    (r"(\d),(\d)", r"\1 virgule \2"),
    (r"\bG20\b", "G vingt"),
    (r"\bNBA\b", "N B A"),
]


def normalize_for_speech(text: str, language: str = "fr") -> str:
    if language == "fr":
        for pat, rep in _RULES_FR:
            text = re.sub(pat, rep, text)
    return text
