import json
from datetime import datetime, timedelta, timezone

from podcast_agent.collectors.mail import collect_mail
from podcast_agent.config import Config
from podcast_agent.mail.classify import classify_by_rules, parse_llm_answer
from podcast_agent.mail.imap_ro import ReadOnlyIMAP
from podcast_agent.mail.parse import parse_mail, sanitize
from podcast_agent.mail.store import MailStore
from podcast_agent.writer.script import _mail

NOW = datetime(2026, 12, 16, 8, tzinfo=timezone.utc)


def eml(frm, subject, body, date="Wed, 16 Dec 2026 06:00:00 +0000", extra=""):
    return (f"From: {frm}\r\nTo: me@example.org\r\nSubject: {subject}\r\nDate: {date}\r\nMessage-ID: <{abs(hash(subject))}@x>\r\n"
            f"{extra}Content-Type: text/plain; charset=utf-8\r\n\r\n{body}\r\n").encode()


class FakeIMAP:
    """Records every command so tests can prove nothing but read operations are issued."""

    log: list = []
    messages: dict[int, bytes] = {}

    def __init__(self, host, port):
        FakeIMAP.log.append(("CONNECT", host, port))

    def login(self, u, p):
        FakeIMAP.log.append(("LOGIN",))
        return "OK", [b""]

    def select(self, folder, readonly=False):
        FakeIMAP.log.append(("SELECT", folder, readonly))
        return "OK", [b"1"]

    def response(self, name):
        return name, [b"42"]

    def uid(self, cmd, *args):
        FakeIMAP.log.append(("UID", cmd, *args))
        if cmd == "SEARCH":
            return "OK", [" ".join(map(str, FakeIMAP.messages)).encode()]
        uid = int(args[0])
        return "OK", [(b"1 (BODY[] {n}", FakeIMAP.messages[uid]), b")"]

    def logout(self):
        FakeIMAP.log.append(("LOGOUT",))
        return "BYE", [b""]


class FakeLLM:
    def __init__(self):
        self.calls = 0

    def chat(self, system, user):
        self.calls += 1
        items = json.loads(user)
        return json.dumps([
            {"id": i["id"], "categorie": "personnel" if "Marie" in i["de"] else "administratif", "resume": "Résumé court."}
            for i in items
        ])


def test_sanitize_removes_links_numbers_and_quotes():
    t = sanitize("Bonjour https://x.fr/a?t=1 IBAN FR76 3000 6000 0112 3456 7890 189 carte 4970 1234 5678 9012\n> cité\nMerci\nLe lundi 1 déc. 2025, Bob a écrit :\nancien", 500)
    assert "http" not in t and "[IBAN]" in t and "[numéro]" in t and "cité" not in t and "ancien" not in t and "Merci" in t


def test_parse_mail_headers():
    m = parse_mail(eml("Marie Dupont <marie@perso.fr>", "Dîner ?", "On se voit samedi ?", extra="List-Unsubscribe: <mailto:x@y>\r\n"))
    assert (m.sender_name, m.sender_email, m.subject, m.bulk) == ("Marie Dupont", "marie@perso.fr", "Dîner ?", True)
    assert m.date.utcoffset() is not None


def test_rules_order():
    from podcast_agent.config import MailRules

    r = MailRules(personal_senders=["marie@"], administrative_senders=["impots.gouv.fr"], deny_senders=["pub@"])
    assert classify_by_rules("marie@perso.fr", "M", "x", True, False, r)[0] == "personal"
    assert classify_by_rules("noreply@impots.gouv.fr", "DGFiP", "x", True, False, r)[0] == "administrative"
    assert classify_by_rules("a@b.fr", "A", "x", False, True, r)[0] == "spam"
    assert classify_by_rules("pub@shop.fr", "Shop", "x", False, False, r)[0] == "commercial"
    assert classify_by_rules("a@b.fr", "A", "Soldes d'hiver", False, False, r)[0] == "commercial"
    assert classify_by_rules("a@b.fr", "A", "Bonjour", False, False, r) is None


def test_llm_answer_parsing_tolerates_noise():
    raw = 'Voici : [{"id": 3, "categorie": "Personnel", "resume": "ok"}, {"id": 4, "categorie": "bizarre"}] fin'
    assert parse_llm_answer(raw) == {3: ("personal", "ok")}
    assert parse_llm_answer("pas de json") == {}


def test_end_to_end_is_read_only_and_local(monkeypatch, tmp_path):
    FakeIMAP.log = []
    FakeIMAP.messages = {
        1: eml("Marie Dupont <marie@perso.fr>", "Dîner samedi", "On se voit samedi soir ?"),
        2: eml("Impots <noreply@impots.gouv.fr>", "Avis disponible", "Votre avis est disponible"),
        3: eml("Boutique <pub@shop.fr>", "Offre", "Achetez", extra="List-Unsubscribe: <mailto:u@shop.fr>\r\n"),
        4: eml("Inconnu <x@y.fr>", "Ancien", "vieux", date="Mon, 10 Dec 2026 06:00:00 +0000"),
    }
    monkeypatch.setenv("T_USER", "u")
    monkeypatch.setenv("T_PASS", "p")
    cfg = Config(mail={
        "accounts": [{"name": "Perso Free", "host": "imap.free.fr", "username_env": "T_USER", "password_env": "T_PASS"}],
        "store_dir": tmp_path / "mail",
        "rules": {"administrative_senders": ["impots.gouv.fr"]},
    })
    llm = FakeLLM()
    d = collect_mail(cfg, llm, NOW, factory=lambda h, p: FakeIMAP(h, p))

    kinds = {entry[0] for entry in FakeIMAP.log}
    assert kinds <= {"CONNECT", "LOGIN", "SELECT", "UID", "LOGOUT"}
    assert all(e[2] is True for e in FakeIMAP.log if e[0] == "SELECT")
    assert {e[1] for e in FakeIMAP.log if e[0] == "UID"} <= {"SEARCH", "FETCH"}
    assert all("PEEK" in e[3] for e in FakeIMAP.log if e[0] == "UID" and e[1] == "FETCH")

    assert d.total_new == 3 and d.ignored == {"commercial": 1}
    assert [(i.category, i.sender) for i in d.items] == [("personal", "Marie Dupont"), ("administrative", "Impots")]
    assert llm.calls == 1  # only the non-rule message went to the LLM
    assert len(list((tmp_path / "mail" / "raw" / "Perso_Free").glob("*.eml"))) == 3

    d2 = collect_mail(cfg, llm, NOW, factory=lambda h, p: FakeIMAP(h, p))  # idempotent
    assert d2.total_new == 3 and llm.calls == 1


def test_missing_credentials_marks_account_failed(tmp_path, monkeypatch):
    monkeypatch.delenv("NOPE_U", raising=False)
    cfg = Config(mail={"accounts": [{"name": "A", "host": "h", "username_env": "NOPE_U", "password_env": "NOPE_P"}], "store_dir": tmp_path})
    d = collect_mail(cfg, FakeLLM(), NOW, factory=lambda h, p: FakeIMAP(h, p))
    assert d.failed_accounts == ["A"] and d.items == []
    assert collect_mail(Config(), FakeLLM()) is None


def test_local_purge_never_touches_server(tmp_path):
    store = MailStore(tmp_path)
    m = parse_mail(eml("a@b.fr", "Vieux", "x", date="Mon, 01 Dec 2026 06:00:00 +0000"))
    store.add("A", 1, 1, m, b"raw", NOW)
    eml_path = next((tmp_path / "raw" / "A").glob("*.eml"))
    assert store.purge(NOW - timedelta(days=7)) == 1 and not eml_path.exists() and store.recent(NOW - timedelta(days=30)) == []


def test_script_payload_has_no_body_or_links():
    digest = {"total_new": 5, "items": [{"sender": "Marie", "subject": "Dîner", "category": "personal", "summary": "Propose samedi."}],
              "ignored": {"commercial": 3, "spam": 1}, "failed_accounts": ["Gmail"]}
    out = _mail(digest)
    assert out["à_signaler"][0] == {"de": "Marie", "objet": "Dîner", "type": "personnel", "résumé": "Propose samedi."}
    assert out["ignorés"] == {"publicités et newsletters": 3, "indésirables": 1} and out["comptes_inaccessibles"] == ["Gmail"]
    assert _mail(None) is None
