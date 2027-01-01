import argparse
import asyncio
import json
import logging
import os
import signal
import sys
from datetime import date
from pathlib import Path

import httpx

from .collectors.mail import collect_mail
from .collectors.icloud import collect_icloud
from .collectors.location import collect_location
from .collectors.news import collect_news
from .collectors.quote import collect_quote
from .collectors.weather import collect_weather
from .collectors.outings import collect_outings
from .collectors.spotify_playlist import collect_spotify_playlist_tracks, select_random_track
from .config import load_config
from .tts.normalize import normalize_for_speech
from .tts.azure import synthesize as synthesize_azure
from .writer.history import load_history
from .writer.llm import make_llm
from .writer.script import word_count, write_script

log = logging.getLogger("podcast_agent")
RUN_LIMIT_S = 1800


async def collect_all(cfg) -> dict:
    headers = {"User-Agent": "Mozilla/5.0 (podcast-agent personal use)"}
    async with httpx.AsyncClient(timeout=20, follow_redirects=True, headers=headers) as client:
        loc = collect_location(cfg)
        history = load_history(cfg, date.today())
        names = ["weather", "news", "quote", "icloud", "mail", "outings", "spotify"]
        tasks = [
            collect_weather(cfg, loc, client),
            collect_news(cfg, client, None if loc.city == "votre position" else loc.city),
            collect_quote(cfg, client),
            collect_icloud(cfg, date.today()),
            asyncio.to_thread(collect_mail, cfg, make_llm(cfg.mail.llm or cfg.llm)),
        ]
        if cfg.outings.enabled:
            tasks.append(collect_outings(cfg, client, loc.city, make_llm(cfg.llm), history))
        else:
            tasks.append(asyncio.sleep(0))  # Placeholder
        if cfg.spotify.enabled:
            tasks.append(collect_spotify_playlist_tracks(cfg, client))
        else:
            tasks.append(asyncio.sleep(0))  # Placeholder
        res = await asyncio.gather(*tasks, return_exceptions=True)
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
        elif r is None or isinstance(r, float):  # asyncio.sleep returns 0.0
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


async def _spotify_auth(code: str | None = None, code_verifier: str | None = None) -> None:
    """Handle Spotify OAuth 2.0 authorization flow using PKCE method (secure, no redirect URI needed)."""
    import webbrowser

    from .collectors.spotify_playlist import (
        SPOTIFY_ACCESS_TOKEN_ENV,
        SPOTIFY_CLIENT_ID_ENV,
        SPOTIFY_CLIENT_SECRET_ENV,
        SPOTIFY_REFRESH_TOKEN_ENV,
        SPOTIFY_TOKEN_EXPIRES_AT_ENV,
        REDIRECT_URI,
        exchange_code_for_tokens,
        generate_pkce,
        get_auth_url,
    )
    from .secrets import delete_secret, get_secret, set_secret

    client_id = get_secret(SPOTIFY_CLIENT_ID_ENV)
    client_secret = get_secret(SPOTIFY_CLIENT_SECRET_ENV)

    if not client_id or not client_secret:
        print(f"Error: Spotify credentials not set. Set {SPOTIFY_CLIENT_ID_ENV} and {SPOTIFY_CLIENT_SECRET_ENV} first.")
        return

    # Generate PKCE if not provided
    if not code_verifier:
        code_verifier, code_challenge = generate_pkce()
        print(f"PKCE code_verifier: {code_verifier}")
    else:
        # We need to regenerate the challenge from the verifier
        import base64
        import hashlib
        code_challenge = base64.urlsafe_b64encode(
            hashlib.sha256(code_verifier.encode()).digest()
        ).rstrip(b"=").decode()

    auth_url = get_auth_url(client_id, code_challenge)

    print("Opening Spotify authorization page in your browser...")
    print(f"If it doesn't open, visit this URL manually:\n{auth_url}\n")
    webbrowser.open(auth_url)

    print("\n" + "="*60)
    print("AUTHORIZATION INSTRUCTIONS")
    print("="*60)
    print("1. Log in to Spotify if prompted")
    print("2. Click 'Authorize' to grant permission")
    print("3. Your browser will redirect to http://127.0.0.1:8080/callback?code=...")
    print("4. Copy the 'code' parameter from the URL")
    print("5. Run: uv run podcast-agent spotify-auth --code YOUR_CODE --code-verifier YOUR_VERIFIER")
    print("="*60 + "\n")
    print(f"IMPORTANT: Save this code_verifier for later: {code_verifier}")
    print(f"Redirect URI to add in Spotify Dashboard: {REDIRECT_URI}")
    print("="*60 + "\n")

    if not code or not code_verifier:
        print("No authorization code or code_verifier provided via --code and --code-verifier arguments.")
        print("Please run: uv run podcast-agent spotify-auth --code YOUR_CODE --code-verifier YOUR_VERIFIER")
        return

    print("\nExchanging authorization code for tokens...")
    tokens = await exchange_code_for_tokens(client_id, client_secret, code, code_verifier)
    access_token = tokens.get("access_token")
    refresh_token = tokens.get("refresh_token")
    expires_in = tokens.get("expires_in", 3600)

    # Store tokens
    set_secret(SPOTIFY_ACCESS_TOKEN_ENV, access_token)
    set_secret(SPOTIFY_REFRESH_TOKEN_ENV, refresh_token)
    from datetime import datetime
    expires_at = datetime.now().timestamp() + expires_in - 300  # 5 min buffer
    set_secret(SPOTIFY_TOKEN_EXPIRES_AT_ENV, str(expires_at))

    print("✓ Authorization successful!")
    print("✓ Tokens have been stored in the OS keychain")
    print("✓ Spotify playlist access is now enabled")


def _spotify_auth_sync(code: str | None = None, code_verifier: str | None = None) -> None:
    """Synchronous wrapper for Spotify OAuth."""
    asyncio.run(_spotify_auth(code, code_verifier))


async def _find_and_download_preview(title: str, artist: str, out: Path) -> bool:
    """Find and download iTunes preview, then append to episode."""
    import httpx
    from .audio.excerpt import download_preview, find_itunes_preview_url

    episode_mp3_path = out / "episode.mp3"
    if not episode_mp3_path.exists():
        return False

    episode_mp3 = episode_mp3_path.read_bytes()

    async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
        preview_url = await find_itunes_preview_url(client, title, artist)
        if not preview_url:
            return False

        preview_path = out / "music_preview.mp3"
        if not await download_preview(client, preview_url, preview_path):
            return False

    from .audio.excerpt import append_excerpt

    episode_path = out / "episode_voice.mp3"
    episode_path.write_bytes(episode_mp3)
    if append_excerpt(episode_path, preview_path, episode_mp3_path):
        return True
    episode_mp3_path.write_bytes(episode_mp3)
    return False


def _published_path(cfg) -> Path:
    return cfg.publish_dir.expanduser() / f"episode-{date.today():%d-%m-%Y}.mp3"


def main() -> None:
    p = argparse.ArgumentParser(prog="podcast-agent")
    p.add_argument("command", choices=["collect", "write", "tts", "run", "serve", "mail-check", "secret-set", "secret-delete", "secret-check", "secret-migrate", "spotify-auth", "setup", "published"])
    p.add_argument("--code", help="spotify-auth: authorization code from Spotify (OAuth PKCE flow)")
    p.add_argument("--code-verifier", help="spotify-auth: PKCE code verifier (from spotify-auth output)")
    p.add_argument("name", nargs="?", help="secret-set / secret-delete: name of the secret")
    p.add_argument("--config", default="config.yaml")
    p.add_argument("--date", help="output day folder (default: today)")
    p.add_argument("--tts", choices=["azure", "piper", "pocket"], help="tts: use this engine instead of the configured one; writes episode_<engine>.mp3")
    p.add_argument("--host", default="127.0.0.1", help="serve: bind address (put HTTPS in front of it)")
    p.add_argument("--port", type=int, default=8787, help="serve/setup: port")
    args = p.parse_args()
    logging.basicConfig(level=logging.WARNING)
    for noisy in ("caldav", "urllib3", "httpx"):
        logging.getLogger(noisy).setLevel(logging.ERROR)
    _load_dotenv()
    if args.command == "setup":  # before load_config: the page must open even with a broken config.yaml
        from .setup_ui.app import serve

        serve(Path.cwd(), args.port)
        return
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

    if cmd == "spotify-auth":
        _spotify_auth_sync(args.code, args.code_verifier)
        return

    if cmd == "published":  # exit status 0 if today's episode exists (used by deploy/run-daily.sh)
        sys.exit(0 if _published_path(cfg).exists() else 1)

    needs = {"write": "data.json", "tts": "script.md"}.get(cmd)
    out = _day_dir(cfg, args.date, needs)

    if cmd == "run" and hasattr(signal, "SIGALRM"):
        signal.alarm(RUN_LIMIT_S)  # a hung run would block every later launchd retry

    if cmd in ("collect", "run"):
        data = asyncio.run(collect_all(cfg))
        # Select a random track from Spotify playlist if enabled
        if cfg.spotify.enabled and data.get("spotify"):
            from .collectors.spotify_playlist import select_random_track
            random_track = select_random_track(data["spotify"])
            if random_track:
                # Handle both SpotifyRelease object and dict
                if hasattr(random_track, 'model_dump'):
                    data["music_track"] = random_track.model_dump(mode="json")
                else:
                    data["music_track"] = random_track
                data["spotify"] = []  # Clear the list, keep only the selected track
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
        episode_mp3 = synthesize(text, cfg)
        target.write_bytes(episode_mp3)
        print(f"wrote {target}")

        # Append music excerpt if a track was selected
        data_path = out / "data.json"
        if data_path.exists():
            data = json.loads(data_path.read_text(encoding="utf-8"))
        else:
            data = {}
        music_track = data.get("music_track")
        if music_track and music_track.get("title") and music_track.get("artist"):
            title = music_track["title"]
            artist = music_track["artist"]
            print(f"Looking for audio excerpt: {title} by {artist}")

            try:
                success = asyncio.run(_find_and_download_preview(title, artist, out))
                if success:
                    print(f"Appended music excerpt to {out / 'episode.mp3'}")
            except Exception as e:
                print(f"Error appending music excerpt: {e}, keeping voice-only episode")
        if not args.tts:
            import shutil
            final = _published_path(cfg)
            final.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(target), final)
            print(f"moved episode to {final}")
