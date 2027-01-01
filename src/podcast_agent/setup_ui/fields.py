"""What the settings page shows. Each field is (path in config.yaml, label, type, extra)."""


def f(path, label, kind="text", help="", options=None, advanced=False):
    return {"path": path, "label": label, "type": kind, "help": help, "options": options, "advanced": advanced}


NEWS = ["local", "national", "world", "business", "science", "technology", "sports", "entertainment", "health"]
PROVIDERS = ["anthropic", "openai", "ollama"]


def llm_fields(prefix, who):
    return [
        f(f"{prefix}.provider", f"{who}: AI service", "select", "anthropic (Claude), openai (or any compatible service), ollama (on this computer)", PROVIDERS),
        f(f"{prefix}.model", f"{who}: model name"),
        f(f"{prefix}.base_url", f"{who}: service address", help="https://api.anthropic.com, https://api.openai.com, http://localhost:11434..."),
        f(f"{prefix}.api_key_env", f"{who}: name of the API key", help="Enter the key itself in the Keys and passwords section"),
        f(f"{prefix}.temperature", f"{who}: creativity", "nullable_float", "Empty: not sent (required by some recent models)", advanced=True),
        f(f"{prefix}.max_tokens", f"{who}: maximum answer size", "int", advanced=True),
        f(f"{prefix}.num_ctx", f"{who}: context size (ollama)", "int", advanced=True),
        f(f"{prefix}.timeout_s", f"{who}: timeout in seconds", "int", advanced=True),
    ]


SECTIONS = [
    ("You", [
        f("user.name", "Your first name"),
        f("user.assistant_name", "Name of the host"),
        f("user.language", "Language", "select", options=["fr", "en"]),
        f("user.voice_gender", "Voice", "select", options=["female", "male"]),
        f("user.address_form", "Form of address (French)", "select", options=["tu", "vous"]),
        f("user.interests", "Your interests", "list", "Separated by commas"),
    ]),
    ("Daily schedule", [
        f("schedule.hour", "Hour", "int", "0 to 23"),
        f("schedule.minute", "Minute", "int"),
        f("timezone", "Time zone", help="For example Europe/Paris"),
        f("schedule.timezone", "Schedule time zone", advanced=True),
    ]),
    ("Place", [
        f("home.city", "Home city", help="Used when your phone position is unknown"),
        f("home.latitude", "Latitude", "float"),
        f("home.longitude", "Longitude", "float"),
        f("location.icloud_file", "Position file written by the iPhone", advanced=True),
        f("location.file", "Position file of the receiver", advanced=True),
        f("location.max_age_hours", "Position considered recent (hours)", "int", advanced=True),
    ]),
    ("News", [
        f("news.categories", "Topics, in episode order", "list", "Among: " + ", ".join(NEWS)),
        f("news.items_per_category", "Headlines per topic", "int"),
        f("news.country", "Country edition", help="FR, US, GB..."),
        f("news.topics", "Custom news feeds", "map", "One per line: label = RSS address. Replaces the topics.", advanced=True),
        f("quote.url", "Quote of the day page", advanced=True),
        f("quote.fallback_file", "Backup quotes file", advanced=True),
    ]),
    ("Calendar and reminders", [
        f("icloud.calendars", "Only these calendars", "list", "Empty: all"),
        f("icloud.exclude_calendars", "Ignored calendars", "list"),
        f("icloud.reminders_source", "Reminders come from", "select", "auto is right on a Mac", ["auto", "macos", "file", "caldav"]),
        f("icloud.reminder_lists", "Only these reminder lists", "list", "Empty: all"),
        f("icloud.reminders_file", "Reminders file", advanced=True),
        f("icloud.url", "Calendar server", advanced=True),
        f("icloud.username_env", "Name of the Apple ID entry", advanced=True),
        f("icloud.password_env", "Name of the password entry", advanced=True),
    ]),
    ("Mail", [
        f("mail.accounts", "Mailboxes (read only)", "accounts", "Type imap: server and names of the login and password entries. Type maildir: local folder."),
        f("mail.rules.personal_senders", "Always personal", "list", "Parts of sender addresses"),
        f("mail.rules.administrative_senders", "Always administrative", "list"),
        f("mail.rules.deny_senders", "Always ignored", "list"),
        f("mail.rules.deny_subject_keywords", "Ignored subject words", "list", advanced=True),
        f("mail.lookback_hours", "Look back (hours)", "int"),
        f("mail.retention_days", "Keep local copies (days)", "int"),
        f("mail.store_raw", "Keep a local copy of each message", "bool", advanced=True),
        f("mail.store_dir", "Local mail folder", advanced=True),
        f("mail.max_messages_per_account", "Messages read per mailbox", "int", advanced=True),
        f("mail.max_items_in_digest", "Messages mentioned at most", "int", advanced=True),
        f("mail.excerpt_chars", "Characters read per message", "int", advanced=True),
        f("mail.batch_size", "Messages sorted per request", "int", advanced=True),
        *[{**x, "advanced": True} for x in llm_fields("mail.llm", "Mail sorting")],
    ]),
    ("Outings and music", [
        f("outings.enabled", "Suggest weekend outings", "bool"),
        f("outings.max_items", "Number of ideas", "int"),
        f("outings.categories", "Kinds of outings", "list", advanced=True),
        f("spotify.enabled", "Play a song from a Spotify playlist", "bool", "Needs a one-time authorisation, see SPOTIFY_OAUTH_GUIDE.md"),
        f("spotify.playlist_id", "Playlist identifier"),
        f("spotify.max_releases", "Songs considered", "int", advanced=True),
        f("spotify.client_id_env", "Name of the client id entry", advanced=True),
        f("spotify.client_secret_env", "Name of the client secret entry", advanced=True),
        f("itunes.enabled", "New releases from iTunes", "bool", advanced=True),
        f("itunes.max_releases", "iTunes releases", "int", advanced=True),
    ]),
    ("Writer", [
        *llm_fields("llm", "Writer"),
        f("script.target_words", "Episode length (words)", "int", "About 150 words per minute"),
        f("script.max_words", "Maximum length (words)", "int"),
        f("script.max_retries", "Rewrites if too long", "int", advanced=True),
        f("script.history_days", "Days remembered to avoid repetition", "int", advanced=True),
    ]),
    ("Voice", [
        f("tts.provider", "Voice engine", "select", "piper and pocket run on this computer, azure is a cloud service", ["piper", "pocket", "azure"]),
        f("tts.pronunciations", "Pronunciation fixes", "map", "One per line: word = how to say it"),
        f("tts.pocket_voice", "Pocket voice"),
        f("tts.pocket_language", "Pocket language", advanced=True),
        f("tts.pocket_temperature", "Pocket variation", "float", advanced=True),
        f("tts.pocket_max_tokens", "Pocket chunk size", "int", advanced=True),
        f("tts.voice", "Azure voice", advanced=True),
        f("tts.rate", "Azure speed", advanced=True),
        f("tts.output_format", "Azure audio format", advanced=True),
        f("tts.chunk_chars", "Characters per audio chunk", "int", advanced=True),
        f("tts.piper_model", "Piper voice file", advanced=True),
        f("tts.piper_dir", "Piper folder", advanced=True),
        f("tts.key_env", "Name of the Azure key entry", advanced=True),
        f("tts.region_env", "Name of the Azure region entry", advanced=True),
    ]),
    ("Privacy", [
        f("privacy.enabled", "Hide personal data from cloud services", "bool"),
        f("privacy.sensitive_terms", "Words never sent", "list", "Family names, employer..."),
        f("privacy.mail_detail", "Mail detail sent", "select", options=["full", "counts_only"]),
        f("privacy.hide_user_name", "Hide your name", "bool"),
        f("privacy.hide_locations", "Hide addresses", "bool"),
        f("privacy.hide_titled_names", "Hide names after Dr, Mme...", "bool"),
        f("privacy.hide_personal_senders", "Hide names of people who write to you", "bool"),
        f("privacy.apply_to_local", "Also hide from local models", "bool", advanced=True),
    ]),
    ("Files", [
        f("publish_dir", "Folder of the finished episodes"),
        f("output_dir", "Working folder", advanced=True),
    ]),
]
