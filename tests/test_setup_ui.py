import plistlib

import pytest
from fastapi.testclient import TestClient

from podcast_agent.config import load_config
from podcast_agent.setup_ui import schedule, store
from podcast_agent.setup_ui.app import create_app

YAML = """# my settings
user:
  name: "Ana"   # first name
llm: {provider: ollama, model: qwen3:8b}
"""


@pytest.fixture
def root(tmp_path, monkeypatch):
    for name in ("ANTHROPIC_API_KEY", "USER_BIRTHDAY"):
        monkeypatch.setenv(name, "")
    (tmp_path / "config.yaml").write_text(YAML)
    (tmp_path / ".env").write_text("# keys\nANTHROPIC_API_KEY=old-secret\nOTHER=1\n")
    return tmp_path


def test_save_keeps_comments_and_other_entries(root):
    store.save(root, {"user.name": "Bo", "news.items_per_category": 2, "llm.temperature": None},
               {"ANTHROPIC_API_KEY": "new-secret"}, "1990-04-02")
    text = (root / "config.yaml").read_text()
    assert "# my settings" in text and "# first name" in text
    cfg = load_config(root / "config.yaml")
    assert (cfg.user.name, cfg.news.items_per_category, cfg.llm.temperature) == ("Bo", 2, None)
    env = (root / ".env").read_text()
    assert env == "# keys\nANTHROPIC_API_KEY=new-secret\nOTHER=1\nUSER_BIRTHDAY=1990-04-02\n"
    assert (root / ".env").stat().st_mode & 0o777 == 0o600


@pytest.mark.parametrize("changes, secrets, birthday", [
    ({"user.language": "de"}, {}, None),
    ({"schedule.hour": 30}, {}, None),
    ({"unknown.key": 1}, {}, None),
    ({}, {"PATH": "/tmp"}, None),
    ({}, {"ANTHROPIC_API_KEY": "a\nPATH=x"}, None),
    ({}, {}, "soon"),
])
def test_invalid_input_writes_nothing(root, changes, secrets, birthday):
    before = (root / "config.yaml").read_text(), (root / ".env").read_text()
    with pytest.raises(ValueError):
        store.save(root, changes, secrets, birthday)
    assert ((root / "config.yaml").read_text(), (root / ".env").read_text()) == before


def test_first_run_starts_from_example(tmp_path):
    (tmp_path / "config.example.yaml").write_text("user: {name: Example}\n")
    store.save(tmp_path, {"user.language": "en"}, {})
    assert load_config(tmp_path / "config.yaml").user.name == "Example"


def test_api_needs_token_local_host_and_hides_secrets(root):
    client = TestClient(create_app(root, "tok"), base_url="http://127.0.0.1")
    assert client.get("/").status_code == 200
    assert client.get("/api/settings").status_code == 401
    assert client.get("/api/settings", headers={"x-setup-token": "tok", "host": "evil.example"}).status_code == 403
    r = client.get("/api/settings", headers={"x-setup-token": "tok"})
    assert r.status_code == 200 and "old-secret" not in r.text
    r = client.post("/api/settings", headers={"x-setup-token": "tok"}, json={"changes": {"user.language": "de"}})
    assert r.status_code == 422 and "language" in r.json()["detail"]


def test_every_config_option_is_on_the_page():
    from podcast_agent.config import Config

    def leaves(d, prefix=""):
        for k, v in d.items():
            path = prefix + k
            if isinstance(v, dict) and path not in store.FIELDS:
                yield from leaves(v, path + ".")
            else:
                yield path

    missing = set(leaves(Config().model_dump(mode="json"))) - set(store.FIELDS) - {"mail.llm"}
    assert not missing


def test_launch_agent_times(root):
    agent = plistlib.loads(plistlib.dumps(schedule.launch_agent(root, 5, 56)))
    assert [(t["Hour"], t["Minute"]) for t in agent["StartCalendarInterval"]] == [(5, 56), (6, 15), (6, 45), (7, 30)]
    assert agent["EnvironmentVariables"]["PODCAST_EARLIEST"] == "0456"
