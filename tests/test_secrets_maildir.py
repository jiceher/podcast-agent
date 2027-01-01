import os
from datetime import datetime, timezone

from podcast_agent import _secret_command
from podcast_agent.collectors.mail import check_accounts, collect_mail
from podcast_agent.config import Config
from podcast_agent.mail.maildir import uid_for
from podcast_agent.secrets import get_secret, known_secret_names, set_secret

NOW = datetime(2026, 12, 16, 8, tzinfo=timezone.utc)
FLAGS = "" if os.name == "nt" else ":2,S"  # NTFS forbids ":" in file names


def eml(frm, subject, body, date="Wed, 16 Dec 2026 06:00:00 +0000"):
    return (f"From: {frm}\r\nSubject: {subject}\r\nDate: {date}\r\nMessage-ID: <{abs(hash(subject))}@x>\r\n"
            f"Content-Type: text/plain; charset=utf-8\r\n\r\n{body}\r\n").encode()


class LLM:
    def chat(self, system, user):
        return "[]"


def test_env_beats_keyring_and_keyring_fallback(monkeypatch):
    set_secret("MY_SECRET", "from-keyring")
    assert get_secret("MY_SECRET") == "from-keyring"
    monkeypatch.setenv("MY_SECRET", "from-env")
    assert get_secret("MY_SECRET") == "from-env"
    monkeypatch.setenv("MY_SECRET", "")
    assert get_secret("MY_SECRET") == "from-keyring"
    assert get_secret("NOPE") is None and get_secret("") is None


def test_known_names_include_mail_and_icloud():
    cfg = Config(mail={"accounts": [{"name": "Free", "host": "h", "username_env": "FREE_USER", "password_env": "FREE_PASS"},
                                    {"name": "Local", "type": "maildir", "path": "~/Mail/x"}]})
    names = known_secret_names(cfg)
    assert {"FREE_USER", "FREE_PASS", "ICLOUD_APP_PASSWORD", "RECEIVER_TOKEN", "AZURE_SPEECH_KEY"} <= set(names) and "" not in names


def test_migrate_env_to_keychain_blanks_file(tmp_path):
    f = tmp_path / ".env"
    f.write_text("A_SECRET=abc123\nEMPTY=\n# comment=zzz\nB_SECRET='quoted'\n", encoding="utf-8")
    _secret_command("secret-migrate", None, Config(), str(f))
    assert get_secret("A_SECRET") == "abc123" and get_secret("B_SECRET") == "quoted" and get_secret("EMPTY") is None
    text = f.read_text(encoding="utf-8")
    assert "abc123" not in text and "quoted" not in text and "A_SECRET=" in text and "# comment=zzz" in text


def test_secret_check_never_prints_values(capsys):
    set_secret("RECEIVER_TOKEN", "super-secret-value")
    _secret_command("secret-check", None, Config())
    out = capsys.readouterr().out
    assert "RECEIVER_TOKEN: set" in out and "super-secret-value" not in out


def test_maildir_source_needs_no_credentials_and_is_not_modified(tmp_path):
    box = tmp_path / "Mail" / "free"
    for d in ("INBOX/cur", "INBOX/new", "INBOX/tmp"):
        (box / d).mkdir(parents=True)
    (box / "INBOX/new" / "1700000000.1.host").write_bytes(eml("Marie <marie@perso.fr>", "Dîner", "Samedi ?"))
    (box / "INBOX/cur" / f"1700000001.2.host{FLAGS}").write_bytes(eml("Impots <noreply@impots.gouv.fr>", "Avis", "Disponible"))
    (box / "INBOX/cur" / f"1700000002.3.host{FLAGS}").write_bytes(eml("Vieux <v@x.fr>", "Ancien", "x", date="Mon, 01 Dec 2025 06:00:00 +0000"))
    for p in (box / "INBOX/new").iterdir():
        os.utime(p, (NOW.timestamp(), NOW.timestamp()))
    for p in (box / "INBOX/cur").iterdir():
        os.utime(p, (NOW.timestamp(), NOW.timestamp()))
    before = sorted(str(p.relative_to(box)) for p in box.rglob("*"))
    snapshot = {p: p.read_bytes() for p in box.rglob("*") if p.is_file()}

    cfg = Config(mail={
        "accounts": [{"name": "Free local", "type": "maildir", "path": str(box)}],
        "store_dir": tmp_path / "store",
        "rules": {"administrative_senders": ["impots.gouv.fr"], "personal_senders": ["marie@"]},
    })
    d = collect_mail(cfg, LLM(), NOW)
    assert d.failed_accounts == [] and d.total_new == 2
    assert [(i.category, i.sender) for i in d.items] == [("personal", "Marie"), ("administrative", "Impots")]
    assert sorted(str(p.relative_to(box)) for p in box.rglob("*")) == before
    assert {p: p.read_bytes() for p in box.rglob("*") if p.is_file()} == snapshot
    assert "OK" in check_accounts(cfg)[0] and "INBOX': 3" in check_accounts(cfg)[0]


def test_uid_ignores_maildir_flags():
    assert uid_for("1700000001.2.host:2,S") == uid_for("1700000001.2.host:2,SR") == uid_for("1700000001.2.host")
    assert uid_for("1700000001.2.host;2,S") == uid_for("1700000001.2.host")
    assert uid_for("a") != uid_for("b")


def test_maildir_missing_folder_is_reported(tmp_path):
    cfg = Config(mail={"accounts": [{"name": "X", "type": "maildir", "path": str(tmp_path / "nope")}]})
    assert "not found" in check_accounts(cfg)[0]
