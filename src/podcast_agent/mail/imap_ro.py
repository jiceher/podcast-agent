"""Strictly read-only IMAP access.

Only LOGIN, SELECT (read-only / EXAMINE), UID SEARCH, UID FETCH BODY.PEEK and LOGOUT are ever issued. Nothing that can
modify a mailbox (STORE, EXPUNGE, DELETE, APPEND, COPY, MOVE, CLOSE...) is implemented, the mailbox is opened with
EXAMINE so the server refuses changes anyway, and BODY.PEEK keeps messages unread.
"""

import imaplib
from datetime import datetime

_MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


class ReadOnlyIMAP:
    def __init__(self, host: str, port: int = 993, factory=imaplib.IMAP4_SSL):
        self._c = factory(host, port)

    def login(self, username: str, password: str) -> None:
        typ, _ = self._c.login(username, password)
        if typ != "OK":
            raise RuntimeError("IMAP login refused")

    def select(self, folder: str) -> int:
        """Open a folder read-only (EXAMINE). Returns UIDVALIDITY."""
        typ, _ = self._c.select(f'"{folder}"', readonly=True)
        if typ != "OK":
            raise RuntimeError(f"cannot open folder {folder!r}")
        return int(self._c.response("UIDVALIDITY")[1][0])

    def search_since(self, since: datetime) -> list[int]:
        date_str = f"{since.day:02d}-{_MONTHS[since.month - 1]}-{since.year}"
        typ, data = self._c.uid("SEARCH", None, "SINCE", date_str)
        if typ != "OK":
            raise RuntimeError("IMAP search failed")
        return [int(x) for x in (data[0] or b"").split()]

    def fetch(self, uid: int, max_bytes: int = 300_000) -> bytes | None:
        typ, data = self._c.uid("FETCH", str(uid), f"(BODY.PEEK[]<0.{max_bytes}>)")
        if typ != "OK":
            return None
        for part in data or []:
            if isinstance(part, tuple):
                return part[1]
        return None

    def logout(self) -> None:
        try:
            self._c.logout()
        except Exception:
            pass
