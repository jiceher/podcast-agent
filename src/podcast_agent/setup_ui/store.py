"""Read and write config.yaml (comments kept) and .env. Secret values are never sent back to the page."""
import io
import os
import re
import shutil
from datetime import date
from pathlib import Path

from ruamel.yaml import YAML
from ruamel.yaml.comments import CommentedMap

from ..config import Config
from ..secrets import get_secret
from .fields import SECTIONS

FIELDS = {x["path"]: x for _, fields in SECTIONS for x in fields}
NAME = re.compile(r"^[A-Z][A-Z0-9_]*$")
BIRTHDAY = "USER_BIRTHDAY"


def _yaml() -> YAML:
    y = YAML()
    y.preserve_quotes = True
    y.width = 4096
    y.indent(mapping=2, sequence=4, offset=2)
    return y


def load_raw(root: Path) -> CommentedMap:
    """config.yaml, else the example shipped with the project."""
    for name in ("config.yaml", "config.example.yaml"):
        if (root / name).exists():
            return _yaml().load((root / name).read_text(encoding="utf-8")) or CommentedMap()
    return CommentedMap()


def _get(data, path):
    for key in path.split("."):
        if not isinstance(data, dict) or key not in data:
            return None
        data = data[key]
    return data


def _default(path):
    value = Config().model_dump(mode="json")
    for key in path.split("."):
        value = value.get(key) if isinstance(value, dict) else None
    return value


def read_env(root: Path) -> dict[str, str]:
    f = root / ".env"
    lines = f.read_text(encoding="utf-8").splitlines() if f.exists() else []
    pairs = (line.split("=", 1) for line in lines if "=" in line and not line.lstrip().startswith("#"))
    return {k.strip(): v.strip().strip("\"'") for k, v in pairs}


def secret_names(data) -> list[str]:
    """API keys and passwords the current settings can use."""
    names = ["ANTHROPIC_API_KEY", "OPENAI_API_KEY", "DEEPSEEK_API_KEY", "AZURE_SPEECH_KEY", "AZURE_SPEECH_REGION",
             "ICLOUD_USERNAME", "ICLOUD_APP_PASSWORD", "SPOTIFY_CLIENT_ID", "SPOTIFY_CLIENT_SECRET", "RECEIVER_TOKEN"]
    names += [_get(data, p) for p in ("llm.api_key_env", "mail.llm.api_key_env")]
    for account in _get(data, "mail.accounts") or []:
        names += [account.get("username_env"), account.get("password_env")]
    return list(dict.fromkeys(n for n in names if n and NAME.match(n)))


def state(root: Path) -> dict:
    data, env = load_raw(root), read_env(root)
    sections = [{"title": title, "fields": [{**x, "value": _get(data, x["path"]), "default": _default(x["path"]),
                                             "present": _get(data, x["path"]) is not None} for x in fields]}
                for title, fields in SECTIONS]
    secrets = [{"name": n, "set": bool(env.get(n) or get_secret(n))} for n in secret_names(data)]
    return {"sections": sections, "secrets": secrets, "birthday": env.get(BIRTHDAY, "")}


def _apply(data: CommentedMap, path: str, value) -> None:
    *parents, key = path.split(".")
    node = data
    for p in parents:
        if not isinstance(node.get(p), dict):
            if value is None:
                return
            node[p] = CommentedMap()
        node = node[p]
    if value is None and FIELDS[path]["type"] != "nullable_float":
        node.pop(key, None)
    elif isinstance(node.get(key), dict) and isinstance(value, dict):
        for old in [k for k in node[key] if k not in value]:
            del node[key][old]
        node[key].update(value)
    elif isinstance(node.get(key), list) and isinstance(value, list):
        node[key][:] = value  # keeps the comments attached to the list
    else:
        node[key] = value


def _private_write(path: Path, text: str) -> None:
    tmp = path.with_name(path.name + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as out:
        out.write(text)
    tmp.replace(path)


def save(root: Path, changes: dict, secrets: dict[str, str], birthday: str | None = None) -> None:
    """changes: {field path: value} for edited fields only (None removes the entry). Nothing is written if invalid."""
    unknown = set(changes) - set(FIELDS)
    if unknown:
        raise ValueError(f"unknown settings: {', '.join(sorted(unknown))}")
    data = load_raw(root)
    for path, value in changes.items():
        _apply(data, path, value)
    out = io.StringIO()
    _yaml().dump(data, out)
    Config(**(YAML(typ="safe").load(out.getvalue()) or {}))  # raises if a value is invalid
    for path, limit in (("schedule.hour", 23), ("schedule.minute", 59)):
        value = _get(data, path)
        if value is not None and not (isinstance(value, int) and 0 <= value <= limit):
            raise ValueError(f"{path} must be between 0 and {limit}")

    env = {k: v for k, v in secrets.items() if v}
    allowed = secret_names(data)
    for name, value in env.items():
        if name not in allowed or "\n" in value or "\r" in value:
            raise ValueError(f"invalid key or password entry: {name}")
    if birthday is not None:
        if birthday:
            date.fromisoformat(birthday)
        env[BIRTHDAY] = birthday

    config = root / "config.yaml"
    if changes or not config.exists():
        if config.exists():
            shutil.copy2(config, root / "config.yaml.bak")
        _private_write(config, out.getvalue())
    if env:
        f = root / ".env"
        lines = f.read_text(encoding="utf-8").splitlines() if f.exists() else []
        pending = dict(env)
        for i, line in enumerate(lines):
            key = line.split("=", 1)[0].strip()
            if "=" in line and key in env:
                lines[i] = f"{key}={env[key]}"
                pending.pop(key, None)
        lines += [f"{k}={v}" for k, v in pending.items()]
        _private_write(f, "\n".join(lines) + "\n")
        os.environ.update(env)
