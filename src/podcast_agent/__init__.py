import argparse
import asyncio
import json
import logging
import os
from datetime import date
from pathlib import Path

import httpx

from .collectors.mail import collect_mail
from .collectors.icloud import collect_icloud
from .collectors.location import collect_location
from .collectors.news import collect_news
from .collectors.quote import collect_quote
from .collectors.weather import collect_weather
from .config import load_config
from .tts.normalize import normalize_for_speech
from .tts.azure import synthesize as synthesize_azure
from .writer.llm import make_llm
from .writer.script import word_count, write_script

log = logging.getLogger("podcast_agent")


async def collect_all(cfg) -> dict:
    headers = {"User-Agent": "Mozilla/5.0 (podcast-agent personal use)"}
    async with httpx.AsyncClient(timeout=20, follow_redirects=True, headers=headers) as client:
        loc = collect_location(cfg)
        names = ["weather", "news", "quote", "icloud", "mail"]
        res = await asyncio.gather(
            collect_weather(cfg, loc, client),
            collect_news(cfg, client, None if loc.city == "votre position" else loc.city),
            collect_quote(cfg, client),
            collect_icloud(cfg, date.today()),
            asyncio.to_thread(collect_mail, cfg, make_llm(cfg.mail.llm or cfg.llm)),
            return_exceptions=True,
        )
    data: dict = {"date": date.today().isoformat(), "location": loc.model_dump(mode="json")}
    for name, r in zip(names, res):
        if name == "icloud" and not isinstance(r, Exception):
            events, reminders = r
            data["calendar"] = None if events is None else [e.model_dump(mode="json") for e in events]
            data["reminders"] = [x.model_dump(mode="json") for x in reminders]
        elif name == "icloud":
            log.warning("collector icloud failed: %r", r)
            data["calendar"], data["reminders"] = None, []
        elif isinstance(r, Exception):
            log.warning("collector %s failed: %r", name, r)
            data[name] = None
        elif r is None:
            data[name] = None
        else:
            data[name] = [x.model_dump(mode="json") for x in r] if isinstance(r, list) else r.model_dump(mode="json")
    return data


def _load_dotenv(path: str = ".env") -> None:
    f = Path(path)
    if f.exists():
        for line in f.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip("\"'"))


def _day_dir(cfg, day: str | None, needs: str | None = None) -> Path:
    """Output folder of the day. When `needs` (an input file) is missing today and no --date was given, reuse the
    latest folder that has it, so `write` / `tts` can be re-run after midnight on the last collected data."""
    d = cfg.output_dir / (day or date.today().isoformat())
    if needs and not day and not (d / needs).exists():
        found = sorted(p for p in cfg.output_dir.glob("*") if (p / needs).exists())
        if found:
            print(f"no {needs} in {d}, using {found[-1]}")
            return found[-1]
    d.mkdir(parents=True, exist_ok=True)
    return d


def _secret_command(cmd: str, name: str | None, cfg, dotenv: str = ".env") -> None:
    import getpass

    from .secrets import delete_secret, get_secret, known_secret_names, set_secret

    if cmd == "secret-check":
        for n in known_secret_names(cfg):
            print(f"{n}: {'set' if get_secret(n) else 'MISSING'}")
    elif cmd in ("secret-set", "secret-delete"):
        if not name:
            raise SystemExit(f"usage: podcast-agent {cmd} NAME")
        if cmd == "secret-set":
            set_secret(name, getpass.getpass(f"Value for {name} (hidden): "))
            print(f"{name} stored in the OS keychain")
        else:
            delete_secret(name)
            print(f"{name} deleted from the OS keychain")
    else:  # secret-migrate: .env -> keychain, then blank the values in .env
        f = Path(dotenv)
        if not f.exists():
            raise SystemExit("no .env file to migrate")
        lines, moved = [], []
        for line in f.read_text(encoding="utf-8").splitlines():
            k, sep, v = line.partition("=")
            if sep and not line.lstrip().startswith("#") and v.strip():
                set_secret(k.strip(), v.strip().strip("\"'"))
                moved.append(k.strip())
                line = f"{k}="
            lines.append(line)
        f.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"moved {len(moved)} secrets to the OS keychain and blanked them in {f}: {', '.join(moved)}")


def main() -> None:
    p = argparse.ArgumentParser(prog="podcast-agent")
    p.add_argument("command", choices=["collect", "write", "tts", "run", "serve", "mail-check", "secret-set", "secret-delete", "secret-check", "secret-migrate"])
    p.add_argument("name", nargs="?", help="secret-set / secret-delete: name of the secret")
    p.add_argument("--config", default="config.yaml")
    p.add_argument("--date", help="output day folder (default: today)")
    p.add_argument("--tts", choices=["azure", "piper", "pocket"], help="tts: use this engine instead of the configured one; writes episode_<engine>.mp3")
    p.add_argument("--host", default="127.0.0.1", help="serve: bind address (put HTTPS in front of it)")
    p.add_argument("--port", type=int, default=8787, help="serve: port")
    args = p.parse_args()
    logging.basicConfig(level=logging.WARNING)
    for noisy in ("caldav", "urllib3", "httpx"):
        logging.getLogger(noisy).setLevel(logging.ERROR)
    _load_dotenv()
    cfg = load_config(args.config)
    cmd = args.command
    if cmd == "serve":
        import uvicorn

        from .receiver import create_app

        uvicorn.run(create_app(cfg), host=args.host, port=args.port)
        return
    if cmd.startswith("secret-"):
        _secret_command(cmd, args.name, cfg)
        return
    if cmd == "mail-check":
        from .collectors.mail import check_accounts

        for line in check_accounts(cfg) or ["no mail accounts configured"]:
            print(line)
        return
    needs = {"write": "data.json", "tts": "script.md"}.get(cmd)
    out = _day_dir(cfg, args.date, needs)

    if cmd in ("collect", "run"):
        data = asyncio.run(collect_all(cfg))
        (out / "data.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"wrote {out / 'data.json'}")
    if cmd in ("write", "run"):
        data = json.loads((out / "data.json").read_text(encoding="utf-8"))
        text = write_script(cfg, data, make_llm(cfg.llm), audit_path=out / "prompt_sent.txt")
        (out / "script.md").write_text(text, encoding="utf-8")
        n = word_count(text)
        print(f"wrote {out / 'script.md'} ({n} words, about {n / 150:.1f} min)")
    if cmd in ("tts", "run"):
        text = normalize_for_speech((out / "script.md").read_text(encoding="utf-8"), cfg.user.language, cfg.tts.pronunciations)
        provider = args.tts or cfg.tts.provider
        if provider == "piper":
            from .tts.piper import synthesize_local as synthesize
        elif provider == "pocket":
            from .tts.pocket import synthesize_pocket as synthesize
        else:
            synthesize = lambda text, c: synthesize_azure(text, c.tts)  # noqa: E731
        target = out / ("episode.mp3" if not args.tts else f"episode_{args.tts}.mp3")
        target.write_bytes(synthesize(text, cfg))
        print(f"wrote {target}")
