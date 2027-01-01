"""Read a local Maildir kept up to date by a pull-only sync tool (mbsync/isync, getmail...).

Files are only ever opened for reading. The agent needs no credentials for this source.
"""

import hashlib
import os
from datetime import datetime
from pathlib import Path

from ..config import MailAccount


def _expand(p: Path) -> Path:
    return Path(os.path.expanduser(str(p)))


def uid_for(filename: str) -> int:
    """Stable integer id from the Maildir unique name (the part before ':2,flags', which changes with flags)."""
    base = filename.split(":")[0].split(";")[0]  # ";" is mbsync's info delimiter on Windows file systems
    return int(hashlib.sha1(base.encode()).hexdigest()[:12], 16)


def _files(acc: MailAccount):
    root = _expand(acc.path)
    for folder in acc.folders:
        for sub in ("new", "cur"):
            d = root / folder / sub
            if d.is_dir():
                yield from (e for e in os.scandir(d) if e.is_file())


def read_maildir(acc: MailAccount, since: datetime, limit: int) -> list[tuple[int, bytes]]:
    """Newest `limit` messages whose file time is recent enough to be within the lookback window."""
    cutoff = since.timestamp() - 2 * 86400  # file mtime can lag the Date header; the exact date is checked later
    entries = sorted((e for e in _files(acc) if e.stat().st_mtime >= cutoff), key=lambda e: e.stat().st_mtime, reverse=True)
    out = []
    for e in entries[:limit]:
        with open(e.path, "rb") as f:
            out.append((uid_for(e.name), f.read(300_000)))
    return out


def check_maildir(acc: MailAccount) -> str:
    root = _expand(acc.path) if acc.path else None
    if not root or not root.is_dir():
        return f"Maildir not found: {root} (has mbsync run? see MAIL.md)"
    found = {f: sum(1 for _ in os.scandir(root / f / "cur")) + sum(1 for _ in os.scandir(root / f / "new"))
             for f in acc.folders if (root / f / "cur").is_dir()}
    missing = [f for f in acc.folders if f not in found]
    return f"OK (local copy), messages per folder: {found}" + (f"; missing folders: {missing}" if missing else "")
