from podcast_agent.config import Config, PrivacyConfig
from podcast_agent.privacy import Redactor
from podcast_agent.writer.script import write_script

DATA = {
    "date": "2026-12-16",
    "calendar": [
        {"title": "Rendez-vous chez Dr Jeremy PUYRAIMOND-ZEMMOUR", "start": "2026-12-16T16:30:00+01:00", "all_day": False,
         "location": "180B Rue de Charenton, 75012 Paris"},
        {"title": "Appeler Mme Mathilde EBNER au 06 12 34 56 78 ou m.ebner@example.org", "start": "2026-12-18T12:30:00+01:00", "all_day": False},
    ],
    "reminders": [{"title": "Payer facture IBAN FR76 3000 6000 0112 3456 7890 189 à Dupont SA", "due": None, "overdue": False}],
    "mail": {
        "total_new": 3,
        "items": [
            {"sender": "Camille Richefeu", "subject": "Fwd: Programme", "category": "personal", "summary": "Programme de maths, voir https://x.fr/abc", "account": "Free", "date": "2026-12-16T06:00:00+00:00"},
            {"sender": "Apple", "subject": "Votre reçu", "category": "administrative", "summary": "Facture mensuelle.", "account": "1&1", "date": "2026-12-16T06:00:00+00:00"},
        ],
        "ignored": {},
    },
    "news": [{"topic": "Monde", "items": [{"title": "Mme Le Pen dépose un recours", "link": "x"}]}],
    "quote": {"text": "Oser.", "author": "Kierkegaard (philosophe danois)"},
}


class EchoLLM:
    """Pretends to be a cloud model: records the prompt and answers with tokens copied from it."""

    def __init__(self):
        self.system = self.user = ""

    def chat(self, system, user):
        self.system, self.user = system, user
        return "Bonjour [[UTILISATEUR]]. Rendez-vous chez Dr [[PERSONNE1]] au [[LIEU1]].\n\n[[CITATION]]\n\nMessage de [[PERSONNE3]]. Jeton inventé [[LIEU99]]."


def cfg(**privacy):
    return Config(llm={"provider": "openai"}, user={"name": "Julien"}, privacy=privacy)


def test_pseudonyms_are_stable_and_reversible():
    r = Redactor(PrivacyConfig())
    t1, t2 = r.token("PERSONNE", "Marie Dupont"), r.token("PERSONNE", "Paul Martin")
    assert t1 == r.token("PERSONNE", "marie dupont") and t1 != t2
    assert r.restore(f"Salut {t1} et {t2}, [[ PERSONNE 1 ]]") == "Salut Marie Dupont et Paul Martin, Marie Dupont"
    assert r.restore("[[LIEU42]]") == ""


def test_scrub_masks_identifiers_and_names():
    r = Redactor(PrivacyConfig(sensitive_terms=["Acme"]))
    out = r.scrub("Mme Dupont, 12 rue de la Paix, 75002 Paris, tel 06 12 34 56 78, a@b.fr, https://x.fr, chez Acme")
    for secret in ("Dupont", "rue de la Paix", "06 12", "a@b.fr", "https", "Acme"):
        assert secret not in out
    assert "Mme [[PERSONNE1]]" in out and "[[LIEU1]]" in out and "[[TERME1]]" in out


def test_cloud_prompt_has_no_private_values_and_text_is_restored(tmp_path):
    llm, audit = EchoLLM(), tmp_path / "prompt.txt"
    text = write_script(cfg(), DATA, llm, audit_path=audit)
    sent = audit.read_text(encoding="utf-8")
    assert "[[UTILISATEUR]]" in sent
    for secret in ("Julien", "PUYRAIMOND", "Charenton", "EBNER", "06 12 34", "m.ebner", "FR76", "https://x.fr", "Camille", "Richefeu"):
        assert secret not in sent, secret
    for visible in ("Apple", "Fwd: Programme", "Le Pen", "quatorze heures trente".replace("quatorze", "seize")):
        assert visible in sent
    assert "Bonjour Julien." in text and "Dr Jeremy PUYRAIMOND-ZEMMOUR" in text and "180B Rue de Charenton, 75012 Paris" in text
    assert "Message de Camille Richefeu" in text and "LIEU99" not in text and "[[" not in text
    assert "La citation du jour" in text


def test_local_model_and_disabled_privacy_send_everything(tmp_path):
    for c in (Config(llm={"provider": "ollama"}, user={"name": "Julien"}), cfg(enabled=False)):
        audit = tmp_path / "p.txt"
        write_script(c, DATA, EchoLLM(), audit_path=audit)
        assert "PUYRAIMOND" in audit.read_text(encoding="utf-8") and "Julien" in audit.read_text(encoding="utf-8")


def test_counts_only_mail_and_empty_ignored_omitted(tmp_path):
    audit = tmp_path / "p.txt"
    write_script(cfg(mail_detail="counts_only"), DATA, EchoLLM(), audit_path=audit)
    sent = audit.read_text(encoding="utf-8").split("DONNÉES (JSON)")[1]
    assert "à_signaler_nombre" in sent and "Fwd: Programme" not in sent and "Apple" not in sent and "ignorés" not in sent
