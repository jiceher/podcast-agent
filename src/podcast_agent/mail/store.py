"""Local mail store (SQLite + optional raw .eml copies). Everything here is local: it can be re-sorted, edited or purged
freely without ever touching the mailboxes on the servers."""

import sqlite3
from datetime import datetime
from pathlib import Path

from .parse import ParsedMail

SCHEMA = """
CREATE TABLE IF NOT EXISTS mails (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  account TEXT NOT NULL, uidvalidity INTEGER NOT NULL, uid INTEGER NOT NULL,
  message_id TEXT, date TEXT NOT NULL,
  sender_name TEXT, sender_email TEXT, subject TEXT, excerpt TEXT,
  bulk INTEGER DEFAULT 0, spam INTEGER DEFAULT 0,
  category TEXT, summary TEXT DEFAULT '', reason TEXT,
  eml_path TEXT, fetched_at TEXT NOT NULL,
  UNIQUE (account, uidvalidity, uid)
)"""


class MailStore:
    def __init__(self, directory: Path):
        self.dir = Path(directory)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.dir / "mail.db")
        self.db.row_factory = sqlite3.Row
        self.db.execute(SCHEMA)

    def has(self, account: str, uidvalidity: int, uid: int) -> bool:
        return self.db.execute(
            "SELECT 1 FROM mails WHERE account=? AND uidvalidity=? AND uid=?", (account, uidvalidity, uid)
        ).fetchone() is not None

    def add(self, account: str, uidvalidity: int, uid: int, m: ParsedMail, raw: bytes | None, now: datetime) -> None:
        eml_path = None
        if raw is not None:
            d = self.dir / "raw" / account
            d.mkdir(parents=True, exist_ok=True)
            p = d / f"{uidvalidity}_{uid}.eml"
            p.write_bytes(raw)
            eml_path = str(p)
        self.db.execute(
            "INSERT OR IGNORE INTO mails (account, uidvalidity, uid, message_id, date, sender_name, sender_email,"
            " subject, excerpt, bulk, spam, eml_path, fetched_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (account, uidvalidity, uid, m.message_id, m.date.isoformat(), m.sender_name, m.sender_email, m.subject,
             m.text, int(m.bulk), int(m.spam), eml_path, now.isoformat()),
        )
        self.db.commit()

    def set_category(self, row_id: int, category: str, reason: str, summary: str = "") -> None:
        self.db.execute("UPDATE mails SET category=?, reason=?, summary=? WHERE id=?", (category, reason, summary, row_id))
        self.db.commit()

    def unclassified(self) -> list[sqlite3.Row]:
        return self.db.execute("SELECT * FROM mails WHERE category IS NULL ORDER BY date DESC").fetchall()

    def recent(self, since: datetime) -> list[sqlite3.Row]:
        rows = self.db.execute("SELECT * FROM mails ORDER BY date DESC").fetchall()
        return [r for r in rows if datetime.fromisoformat(r["date"]) >= since]

    def purge(self, before: datetime) -> int:
        """Delete LOCAL copies older than `before`. Never touches the servers."""
        n = 0
        for r in self.db.execute("SELECT id, date, eml_path FROM mails").fetchall():
            if datetime.fromisoformat(r["date"]) < before:
                if r["eml_path"]:
                    Path(r["eml_path"]).unlink(missing_ok=True)
                self.db.execute("DELETE FROM mails WHERE id=?", (r["id"],))
                n += 1
        self.db.commit()
        return n

    def close(self) -> None:
        self.db.close()
