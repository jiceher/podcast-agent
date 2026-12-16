"""Secret lookup: environment variable first (launchd, CI), then the OS keychain (macOS Keychain, Windows Credential
Manager, Linux Secret Service). Secrets never need to live in a file inside the project."""

import os

SERVICE = "podcast-agent"


def get_secret(name: str) -> str | None:
    if not name:
        return None
    if os.environ.get(name):
        return os.environ[name]
    try:
        import keyring

        return keyring.get_password(SERVICE, name) or None
    except Exception:
        return None


def set_secret(name: str, value: str) -> None:
    import keyring

    keyring.set_password(SERVICE, name, value)


def delete_secret(name: str) -> None:
    import keyring

    keyring.delete_password(SERVICE, name)


def known_secret_names(cfg) -> list[str]:
    names = [cfg.icloud.username_env, cfg.icloud.password_env, "RECEIVER_TOKEN", cfg.tts.key_env, cfg.tts.region_env]
    names += [cfg.llm.api_key_env or {"anthropic": "ANTHROPIC_API_KEY", "openai": "OPENAI_API_KEY"}.get(cfg.llm.provider, "")]
    for a in cfg.mail.accounts:
        names += [a.username_env, a.password_env]
    return sorted({n for n in names if n})
