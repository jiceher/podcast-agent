import email
import re
from datetime import datetime, timezone
from email import policy
from email.utils import parseaddr, parsedate_to_datetime

from bs4 import BeautifulSoup
from pydantic import BaseModel

_URL = re.compile(r"https?://\S+|www\.\S+")
_IBAN = re.compile(r"\b[A-Z]{2}\d{2}(?:\s?[A-Z0-9]{4}){3,7}\s?[A-Z0-9]{1,3}\b")
_LONG_NUMBER = re.compile(r"\b\d(?:[\s.-]?\d){11,}\b")
_REPLY_MARK = re.compile(r"(?im)^(le .{5,80} a écrit\s*:|on .{5,80} wrote\s*:|-{2,}\s*(message d'origine|original message).*)$")


class ParsedMail(BaseModel):
    message_id: str | None
    date: datetime
    sender_name: str
    sender_email: str
    subject: str
    text: str  # sanitized
    bulk: bool  # newsletter / mailing list headers
    spam: bool


def sanitize(text: str, max_chars: int) -> str:
    """Local clean-up before anything is analysed: no links, quoted replies, account or card numbers."""
    m = _REPLY_MARK.search(text)
    if m:
        text = text[: m.start()]
    text = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith(">"))
    text = _URL.sub("", text)
    text = _IBAN.sub("[IBAN]", text)
    text = _LONG_NUMBER.sub("[numéro]", text)
    return re.sub(r"\s+", " ", text).strip()[:max_chars]


def _body_text(msg) -> str:
    part = msg.get_body(preferencelist=("plain", "html"))
    if part is None:
        return ""
    try:
        content = part.get_content()
    except Exception:
        return ""
    if part.get_content_type() == "text/html":
        content = BeautifulSoup(content, "html.parser").get_text(" ")
    return content


def parse_mail(raw: bytes, max_chars: int = 1500) -> ParsedMail:
    msg = email.message_from_bytes(raw, policy=policy.default)
    name, addr = parseaddr(str(msg.get("From", "")))
    try:
        date = parsedate_to_datetime(str(msg["Date"]))
        date = date if date.tzinfo else date.replace(tzinfo=timezone.utc)
    except Exception:
        date = datetime.now(timezone.utc)
    precedence = str(msg.get("Precedence", "")).lower()
    return ParsedMail(
        message_id=str(msg["Message-ID"]).strip() if msg["Message-ID"] else None,
        date=date,
        sender_name=name or addr,
        sender_email=addr.lower(),
        subject=str(msg.get("Subject", "(sans objet)")).strip(),
        text=sanitize(_body_text(msg), max_chars),
        bulk=bool(msg.get("List-Unsubscribe") or msg.get("List-Id") or precedence in ("bulk", "list", "junk")),
        spam=str(msg.get("X-Spam-Flag", "")).upper() == "YES",
    )
