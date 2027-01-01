"""Redaction before data leaves the machine (cloud script writer).

Two mechanisms:
- reversible pseudonyms: names, places and sensitive terms become tokens such as [[PERSONNE1]] / [[LIEU1]]. The cloud
  model writes the script with the tokens, and they are restored locally in the final text. The provider never sees
  the real values.
- irreversible masking: e-mail addresses, phone numbers, URLs, IBAN and long numbers are simply removed.
"""

import re

from .config import PrivacyConfig

_TOKEN = re.compile(r"\[\[\s*([A-Z]+?)\s*_?\s*(\d*)\s*\]\]")
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_URL = re.compile(r"https?://\S+|www\.\S+")
_PHONE = re.compile(r"(?<!\d)(?:\+33|0033|0)\s?[1-9](?:[\s.-]?\d{2}){4}(?!\d)")
_IBAN = re.compile(r"\b[A-Z]{2}\d{2}(?:\s?[A-Z0-9]{4}){3,7}\s?[A-Z0-9]{1,3}\b")
_LONG_NUMBER = re.compile(r"\b\d(?:[\s.-]?\d){7,}\b")
_ADDRESS = re.compile(
    r"\b\d{1,4}\s?(?:bis|ter|[A-Za-z])?,?\s+(?:rue|avenue|av\.|boulevard|bd|cours|place|quai|impasse|chemin|allée|route|passage|square)"
    r"\s+[^,;\n]{2,50}?(?:,?\s*\d{5}\s+[A-Za-zÀ-ÿ'’ -]{2,30})?(?=[,;.\n]|$)",
    re.IGNORECASE,
)
_NAME = r"[A-ZÉÈÀÂÎÔÛÇ][\w'’-]+"
_TITLED = re.compile(rf"\b(Dr\.?|Docteur|Dre|Mme|Madame|Mlle|M\.|Monsieur|Maître|Me|Pr\.?|Professeur)\s+({_NAME}(?:\s+{_NAME}){{0,3}})")


class Redactor:
    def __init__(self, cfg: PrivacyConfig):
        self.cfg = cfg
        self._tokens: dict[tuple[str, str], str] = {}
        self._originals: dict[str, str] = {}
        self._counts: dict[str, int] = {}

    def token(self, kind: str, value: str) -> str:
        key = (kind, value.strip().lower())
        if key not in self._tokens:
            self._counts[kind] = self._counts.get(kind, 0) + 1
            tok = f"[[{kind}]]" if kind == "UTILISATEUR" else f"[[{kind}{self._counts[kind]}]]"
            self._tokens[key] = tok
            self._originals[tok] = value.strip()
        return self._tokens[key]

    def mask(self, text: str) -> str:
        """Irreversible removal of contact details and identifiers."""
        for pat in (_EMAIL, _URL, _PHONE, _IBAN, _LONG_NUMBER):
            text = pat.sub("", text)
        return re.sub(r"[ \t]{2,}", " ", text).strip()

    def scrub(self, text: str) -> str:
        """Mask identifiers and pseudonymize addresses, titled names and configured sensitive terms in free text."""
        text = self.mask(text)
        for term in sorted(self.cfg.sensitive_terms, key=len, reverse=True):
            text = re.sub(re.escape(term), lambda m: self.token("TERME", m.group(0)), text, flags=re.IGNORECASE)
        if self.cfg.hide_locations:
            text = _ADDRESS.sub(lambda m: self.token("LIEU", m.group(0)), text)
        if self.cfg.hide_titled_names:
            text = _TITLED.sub(lambda m: f"{m.group(1)} {self.token('PERSONNE', m.group(2))}", text)
        return text

    def scrub_obj(self, obj):
        if isinstance(obj, str):
            return self.scrub(obj)
        if isinstance(obj, list):
            return [self.scrub_obj(x) for x in obj]
        if isinstance(obj, dict):
            return {k: self.scrub_obj(v) for k, v in obj.items()}
        return obj

    def restore(self, text: str) -> str:
        """Put the real values back; tokens the model invented are dropped."""

        def repl(m):
            if m.group(1) == "CITATION":
                return m.group(0)
            return self._originals.get(f"[[{m.group(1)}{m.group(2)}]]", "")

        return _TOKEN.sub(repl, text)

    @property
    def mapping(self) -> dict[str, str]:
        return dict(self._originals)
