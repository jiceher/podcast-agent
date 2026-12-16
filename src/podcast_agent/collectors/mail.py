import imaplib
import logging
import re
from datetime import datetime, timedelta, timezone

from ..config import Config, MailAccount, MailConfig
from ..mail.classify import classify_by_rules, classify_with_llm
from ..mail.imap_ro import ReadOnlyIMAP
from ..mail.parse import parse_mail
from ..mail.store import MailStore
from ..mail.maildir import check_maildir, read_maildir
from ..models import MailDigest, MailDigestItem
from ..secrets import get_secret
from ..writer.llm import LLM

log = logging.getLogger("podcast_agent")


def _sync_maildir(acc: MailAccount, mc: MailConfig, store: MailStore, since: datetime, now: datetime) -> int:
    key = re.sub(r"[^\w.-]", "_", acc.name)
    new = 0
    for uid, raw in read_maildir(acc, since, mc.max_messages_per_account):
        if store.has(key, 0, uid):
            continue
        parsed = parse_mail(raw)
        if parsed.date < since:
            continue
        store.add(key, 0, uid, parsed, raw if mc.store_raw else None, now)
        new += 1
    return new


def _sync_account(acc: MailAccount, mc: MailConfig, store: MailStore, since: datetime, now: datetime, factory) -> int:
    if acc.type == "maildir":
        return _sync_maildir(acc, mc, store, since, now)
    user, pwd = get_secret(acc.username_env), get_secret(acc.password_env)
    if not user or not pwd:
        raise RuntimeError(f"credentials missing ({acc.username_env}, {acc.password_env})")
    key = re.sub(r"[^\w.-]", "_", acc.name)
    imap = ReadOnlyIMAP(acc.host, acc.port, factory)
    new = 0
    try:
        imap.login(user, pwd)
        for folder in acc.folders:
            uidvalidity = imap.select(folder)
            for uid in sorted(imap.search_since(since), reverse=True)[: mc.max_messages_per_account]:
                if store.has(key, uidvalidity, uid):
                    continue
                raw = imap.fetch(uid)
                if raw is None:
                    continue
                parsed = parse_mail(raw)
                if parsed.date < since:
                    continue
                store.add(key, uidvalidity, uid, parsed, raw if mc.store_raw else None, now)
                new += 1
    finally:
        imap.logout()
    return new


def _classify_pending(mc: MailConfig, store: MailStore, llm: LLM) -> None:
    pending = []
    for r in store.unclassified():
        verdict = classify_by_rules(r["sender_email"], r["sender_name"], r["subject"], bool(r["bulk"]), bool(r["spam"]), mc.rules)
        if verdict:
            store.set_category(r["id"], verdict[0], verdict[1])
        else:
            pending.append(r)
    for i in range(0, len(pending), mc.batch_size):
        batch = pending[i : i + mc.batch_size]
        try:
            res = classify_with_llm(
                [{"id": r["id"], "de": f"{r['sender_name']} <{r['sender_email']}>", "objet": r["subject"], "extrait": (r["excerpt"] or "")[: mc.excerpt_chars]} for r in batch],
                llm,
            )
        except Exception as e:
            log.warning("mail classification failed: %r", e)
            continue
        for r in batch:
            if r["id"] in res:
                cat, summary = res[r["id"]]
                store.set_category(r["id"], cat, "llm", summary if cat in ("personal", "administrative") else "")


def build_digest(mc: MailConfig, store: MailStore, since: datetime, failed: list[str]) -> MailDigest:
    rows = store.recent(since)
    keep = [r for r in rows if r["category"] in ("personal", "administrative")]
    keep.sort(key=lambda r: (r["category"] != "personal", -datetime.fromisoformat(r["date"]).timestamp()))
    ignored: dict[str, int] = {}
    for r in rows:
        if r["category"] not in ("personal", "administrative"):
            k = r["category"] or "unclassified"
            ignored[k] = ignored.get(k, 0) + 1
    items = [
        MailDigestItem(account=r["account"], sender=r["sender_name"] or r["sender_email"], subject=r["subject"],
                       category=r["category"], summary=r["summary"] or "", date=datetime.fromisoformat(r["date"]))
        for r in keep[: mc.max_items_in_digest]
    ]
    return MailDigest(total_new=len(rows), items=items, ignored=ignored, failed_accounts=failed)


def collect_mail(cfg: Config, llm: LLM, now: datetime | None = None, factory=imaplib.IMAP4_SSL) -> MailDigest | None:
    mc = cfg.mail
    if not mc.accounts:
        return None
    now = now or datetime.now(timezone.utc)
    since = now - timedelta(hours=mc.lookback_hours)
    store = MailStore(mc.store_dir)
    failed: list[str] = []
    try:
        for acc in mc.accounts:
            try:
                _sync_account(acc, mc, store, since, now, factory)
            except Exception as e:
                log.warning("mail account %s failed: %r", acc.name, e)
                failed.append(acc.name)
        _classify_pending(mc, store, llm)
        store.purge(now - timedelta(days=mc.retention_days))
        return build_digest(mc, store, since, failed)
    finally:
        store.close()


def check_accounts(cfg: Config, factory=imaplib.IMAP4_SSL) -> list[str]:
    """Connectivity/credentials diagnostic (read-only): one line per account, no message content is read."""
    lines = []
    since = datetime.now(timezone.utc) - timedelta(hours=cfg.mail.lookback_hours)
    for acc in cfg.mail.accounts:
        if acc.type == "maildir":
            lines.append(f"{acc.name}: " + check_maildir(acc))
            continue
        user, pwd = get_secret(acc.username_env), get_secret(acc.password_env)
        if not user or not pwd:
            lines.append(f"{acc.name}: credentials missing ({acc.username_env}, {acc.password_env})")
            continue
        try:
            imap = ReadOnlyIMAP(acc.host, acc.port, factory)
        except OSError as e:
            lines.append(f"{acc.name}: cannot reach {acc.host}:{acc.port} ({type(e).__name__}); a firewall may block IMAP ports")
            continue
        try:
            imap.login(user, pwd)
            counts = {f: (imap.select(f), len(imap.search_since(since)))[1] for f in acc.folders}
            lines.append(f"{acc.name}: OK, messages in the last {cfg.mail.lookback_hours}h: {counts}")
        except Exception as e:
            hint = " (try the full e-mail address as username)" if "@" not in user else ""
            lines.append(f"{acc.name}: login/read failed ({type(e).__name__}: {str(e)[:100]}){hint}")
        finally:
            imap.logout()
    return lines
