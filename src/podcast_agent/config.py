from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field, model_validator

from .voices import AZURE_VOICES, PIPER_VOICES


class HomeConfig(BaseModel):
    city: str = "Paris"
    latitude: float = 48.8566
    longitude: float = 2.3522


class LocationConfig(BaseModel):
    file: Path = Path("data/location.json")
    # written by the iPhone Shortcut into iCloud Drive/Documents (see SHORTCUTS.md); the newest of both files wins
    icloud_file: Path = Path("~/Documents/podcast-agent/podcast-location.json")
    max_age_hours: int = 12


class UserConfig(BaseModel):
    name: str = ""
    language: Literal["fr", "en"] = "fr"  # language of the script AND of the voice
    voice_gender: Literal["female", "male"] = "female"
    address_form: Literal["tu", "vous"] = "tu"  # French only
    assistant_name: str = ""  # optional name the host introduces itself with
    interests: list[str] = Field(default_factory=list)  # free hints, e.g. ["football", "astronomie"]


class NewsConfig(BaseModel):
    country: str = "FR"  # Google News edition (ISO country code)
    # Ordered: this is also the order in the episode.
    # Available: local, national, world, business, science, technology, sports, entertainment, health
    categories: list[str] = Field(default_factory=lambda: ["national", "world", "science", "sports"])
    items_per_category: int = 3
    topics: dict[str, str] = Field(default_factory=dict)  # optional custom RSS feeds {label: url}, overrides categories


class QuoteConfig(BaseModel):
    url: str = "https://citationdujour.fr/"
    fallback_file: Path = Path("data/quotes_fr.json")


class OutingsConfig(BaseModel):
    enabled: bool = False
    categories: list[str] = Field(default_factory=lambda: ["concert", "exhibition", "movie", "theater"])
    max_items: int = 5


class ITunesConfig(BaseModel):
    enabled: bool = False
    max_releases: int = 5


class SpotifyConfig(BaseModel):
    enabled: bool = False
    client_id_env: str = "SPOTIFY_CLIENT_ID"
    client_secret_env: str = "SPOTIFY_CLIENT_SECRET"
    playlist_id: str = "5oXFlMFTmq3LvXXQCrpMB6"
    max_releases: int = 5


class ICloudConfig(BaseModel):
    url: str = "https://caldav.icloud.com/"
    username_env: str = "ICLOUD_USERNAME"  # Apple ID
    password_env: str = "ICLOUD_APP_PASSWORD"  # app-specific password, NOT the Apple ID password
    calendars: list[str] = Field(default_factory=list)  # only these calendars (empty = all)
    exclude_calendars: list[str] = Field(default_factory=list)  # e.g. ["Anniversaires", "Jours fériés"]
    # auto = macos on a Mac, else file. macos: Reminders app on this Mac | file: pushed by iPhone Shortcut | caldav: legacy lists only
    reminders_source: Literal["auto", "macos", "file", "caldav"] = "auto"
    reminders_file: Path = Path("data/reminders.json")  # filled by an iPhone Shortcut (see docs)
    reminder_lists: list[str] = Field(default_factory=list)  # only these lists (empty = all)


class MailAccount(BaseModel):
    name: str
    # "maildir": read a local copy kept by mbsync/getmail (no credentials needed by the agent). "imap": direct read-only IMAP.
    type: Literal["imap", "maildir"] = "imap"
    path: Path | None = None  # maildir: root folder, e.g. ~/Mail/free (folders are sub-directories of it)
    host: str = ""  # imap: e.g. imap.gmail.com, imap.free.fr, imap.ionos.fr
    port: int = 993
    username_env: str = ""  # imap: secret names (OS keychain or environment)
    password_env: str = ""
    folders: list[str] = Field(default_factory=lambda: ["INBOX"])


class MailRules(BaseModel):
    """Substring matches on the sender address/name. Evaluated before any LLM call."""
    personal_senders: list[str] = Field(default_factory=list)
    administrative_senders: list[str] = Field(default_factory=list)  # e.g. impots.gouv.fr, ameli.fr
    deny_senders: list[str] = Field(default_factory=list)
    deny_subject_keywords: list[str] = Field(default_factory=lambda: ["newsletter", "promo", "soldes", "% de réduction", "offre exclusive"])


class MailConfig(BaseModel):
    accounts: list[MailAccount] = Field(default_factory=list)  # empty = mail section disabled
    lookback_hours: int = 24
    max_messages_per_account: int = 60
    store_dir: Path = Path("data/mail")
    store_raw: bool = True  # keep a local .eml copy of each message
    retention_days: int = 30  # local copies older than this are deleted (server mail is never touched)
    excerpt_chars: int = 600  # sent to the LLM for classification
    batch_size: int = 8
    max_items_in_digest: int = 8
    rules: MailRules = MailRules()
    llm: "LLMConfig | None" = None  # default: same as top-level llm (a local model is recommended for mail)


class PrivacyConfig(BaseModel):
    """What may leave the machine when the script is written by a cloud model (ignored for local Ollama models)."""
    enabled: bool = True
    apply_to_local: bool = False  # also redact for local models
    hide_user_name: bool = True
    hide_locations: bool = True  # agenda locations and street addresses
    hide_titled_names: bool = True  # "Dr X", "Mme Y", "Maître Z"...
    hide_personal_senders: bool = True  # names of people who wrote to you (organisations stay visible)
    sensitive_terms: list[str] = Field(default_factory=list)  # always replaced: family names, employer, ...
    mail_detail: Literal["full", "counts_only"] = "full"  # counts_only: no sender, subject or summary at all


class LLMConfig(BaseModel):
    provider: str = "ollama"  # ollama | anthropic | openai
    api_key_env: str = ""
    max_tokens: int = 8000  # includes the model's thinking tokens
    base_url: str = "http://localhost:11434"
    model: str = "qwen3:14b"
    temperature: float | None = 0.7  # None: omit (some newer models reject it)
    num_ctx: int = 8192
    timeout_s: int = 900


class ScriptConfig(BaseModel):
    target_words: int = 700
    max_words: int = 1100
    max_retries: int = 1
    history_days: int = 7  # past episodes kept in memory to avoid repeated recommendations and wording


class TTSConfig(BaseModel):
    provider: Literal["azure", "piper", "pocket"] = "azure"  # azure (cloud) | piper (local) | pocket (Kyutai, local)
    pocket_language: str | None = None  # default from user.language (french, english, french_24l...)
    pocket_temperature: float | None = None  # sampling temperature (None: model default 0.3); lower = steadier, fewer slips
    pocket_max_tokens: int | None = None  # max tokens per generated chunk (None: library default 50); lower = shorter chunks
    pocket_voice: str | None = None  # default from user.language + user.voice_gender (e.g. estelle)
    piper_dir: str = "models/piper"
    piper_model: str | None = None  # default: derived from user.language + user.voice_gender
    voice: str | None = None  # Azure voice, default: derived from user.language + user.voice_gender
    rate: str = "+0%"
    output_format: str = "audio-24khz-48kbitrate-mono-mp3"
    chunk_chars: int = 2500
    pronunciations: dict[str, str] = Field(default_factory=dict)  # {"Lefebvre": "Lefèbre"}: respell what the voice gets wrong
    key_env: str = "AZURE_SPEECH_KEY"
    region_env: str = "AZURE_SPEECH_REGION"


class Config(BaseModel):
    timezone: str = "Europe/Paris"
    user: UserConfig = UserConfig()
    home: HomeConfig = HomeConfig()
    location: LocationConfig = LocationConfig()
    news: NewsConfig = NewsConfig()
    quote: QuoteConfig = QuoteConfig()
    icloud: ICloudConfig = ICloudConfig()
    mail: MailConfig = MailConfig()
    outings: OutingsConfig = OutingsConfig()
    itunes: ITunesConfig = ITunesConfig()
    spotify: SpotifyConfig = SpotifyConfig()
    privacy: PrivacyConfig = PrivacyConfig()
    llm: LLMConfig = LLMConfig()
    script: ScriptConfig = ScriptConfig()
    tts: TTSConfig = TTSConfig()
    output_dir: Path = Path("output")
    publish_dir: Path = Path("~/Documents/podcast-agent/output")  # final episodes: episode-dd-mm-yyyy.mp3

    @model_validator(mode="after")
    def _derive_voices(self):
        key = (self.user.language, self.user.voice_gender)
        self.tts.voice = self.tts.voice or AZURE_VOICES[key]
        self.tts.piper_model = self.tts.piper_model or f"{self.tts.piper_dir}/{PIPER_VOICES[key].rsplit('/', 1)[1]}.onnx"
        return self


MailConfig.model_rebuild()


def load_config(path: Path | str = "config.yaml") -> Config:
    p = Path(path)
    return Config(**(yaml.safe_load(p.read_text(encoding="utf-8")) or {})) if p.exists() else Config()
