# podcast-agent

A personal assistant that produces a short **daily audio podcast** each morning: weather, your agenda and reminders,
your important mail, news highlights, a quote of the day and weekend ideas, written like a friend would tell it.

Pipeline: **collect** data, **write** a script with an LLM, **voice** it with a TTS engine, **publish** the mp3.

> Status: collection, script writing and voice work end to end. Publishing (RSS feed, protected access) and weekend
> outings suggestions are not built yet.

## What it does

| Source | How | Notes |
|---|---|---|
| Weather | Open-Meteo, 7 days | Location comes from your phone (see `SHORTCUTS.md`), fallback: last known, then home city |
| Agenda | iCloud CalDAV (app-specific password) | Today until the coming Sunday |
| Reminders | Reminders app on a Mac, or an iPhone Shortcut | iCloud hides upgraded lists from CalDAV |
| Mail | Read-only IMAP, or a local Maildir kept by `mbsync` | Local sorting, see `MAIL.md` |
| News | Google News RSS per category | Order and categories are configurable |
| Quote | citationdujour.fr | Built into the script without LLM commentary |
| Outings | Optional (event APIs) | Weekend outing suggestions (concerts, exhibitions, movies, theater) - see `OUTINGS_SPOTIFY.md` |
| Music Releases | iTunes Search API (no auth) | New album releases - free, no authentication required |
| Insights | Rules (umbrella, frost, heat, wind, weekend) | Always mentioned in the script |

Script: French by default (English supported), friendly tone, 1 to 8 minutes. Voice: Piper, Kyutai Pocket TTS (both
local) or Azure Neural TTS (cloud).

## Quick start

Requirements: Python 3.12 and [uv](https://docs.astral.sh/uv/).

```
uv sync                       # add --extra pocket to enable Kyutai Pocket TTS
uv run pytest -q              # all tests, no network or credentials needed
uv run podcast-agent collect  # writes output/<date>/data.json
uv run podcast-agent write    # writes output/<date>/script.md
uv run podcast-agent tts      # writes output/<date>/episode.mp3
uv run podcast-agent run      # all three in a row
```

**Settings:** run `uv run podcast-agent setup`. A page opens in your browser where you set everything (your name, voice,
news, calendar, mailboxes, schedule, API keys) and turn on the daily generation. It is served only to your own computer.
On a first run it starts from `config.example.yaml`; you can also copy that file to `config.yaml` and edit it by hand.
Your `config.yaml` and `.env` are personal and ignored by git.

## Commands

| Command | Purpose |
|---|---|
| `collect` | Gather weather, agenda, reminders, mail, news, quote, music releases into `data.json` |
| `write` | Write the script from `data.json` (saves `prompt_sent.txt`, exactly what the LLM received) |
| `tts` | Voice `script.md`. `--tts piper\|pocket\|azure` tries another engine and writes `episode_<engine>.mp3` |
| `run` | `collect`, `write`, `tts` |
| `setup` | Local web page to edit `config.yaml`, keys and the daily schedule |
| `serve` | Small authenticated receiver for the phone (location, reminders), `--host` / `--port` |
| `mail-check` | Read-only connectivity test of the mail accounts |
| `secret-check` / `secret-set NAME` / `secret-delete NAME` / `secret-migrate` | Manage secrets in the OS keychain |

Options: `--config FILE`, `--date YYYY-MM-DD` (output folder).

## Configuration highlights (`config.yaml`)

- `user`: `name`, `assistant_name`, `language` (`fr` | `en`), `voice_gender`, `address_form` (`tu` | `vous`), `interests`.
- `schedule`: `hour` (0-23) and `minute` of the daily generation.
- `news`: `categories` in episode order (`local`, `national`, `world`, `business`, `science`, `technology`, `sports`,
  `entertainment`, `health`), `items_per_category`.
- `llm`: script writer. `provider: ollama` (local) or `openai` (any OpenAI-compatible API, with `base_url`) or
  `anthropic`; the API key name goes in `api_key_env`.
- `mail.llm`: model that classifies mail; keep it local.
- `tts`: `provider: piper | pocket | azure`; voice defaults come from `user.language` + `user.voice_gender`.
- `itunes`: music releases from iTunes Search API (no authentication required).
- `privacy`: what may leave the machine when a cloud model writes the script (see below).
- `icloud`, `mail`: accounts, filters and rules.

## Privacy and security

- **Secrets** live in the OS keychain (macOS Keychain, Windows Credential Manager, Linux Secret Service) or in
  environment variables, not in project files. Run `podcast-agent secret-migrate` to move a `.env` into the keychain.
  Do not keep secret files open next to an AI assistant.
- **Mail is read-only.** Only `LOGIN`, read-only `SELECT`, `SEARCH`, `FETCH BODY.PEEK` and `LOGOUT` are issued; there is
  no code path that modifies a mailbox. Mail is copied locally (`data/mail/`), cleaned (links, numbers, IBAN removed),
  sorted and purged there. Prefer the `mbsync` pull-only setup: the agent then needs no mail credentials. See `MAIL.md`.
- **Mail classification uses a local model**, mail bodies never go to a cloud API.
- **Redaction for cloud script writers:** names, addresses and sensitive terms are replaced by placeholders such as
  `[[PERSONNE1]]` or `[[LIEU1]]` before sending, and restored locally in the final text. Contact details and identifiers
  are removed. Check `output/<date>/prompt_sent.txt` to see what was sent. Add family names, employers or memberships to
  `privacy.sensitive_terms`; subjects can still reveal context. `privacy.mail_detail: counts_only` sends mail counts only.
- **Receiver** (`serve`): bearer token, validated payloads, HTTPS terminated in front of it (Tailscale, Cloudflare
  Tunnel or a reverse proxy). Never expose the plain HTTP port.

## Project layout

```
config.yaml            personalization and engines
src/podcast_agent/
  collectors/          location, weather, news, quote, icloud (calendar), macos_reminders, mail, outings, spotify_playlist
  mail/                read-only IMAP client, Maildir reader, parsing, local store, classification
  writer/              LLM clients (ollama, openai-compatible, anthropic), script prompts
  tts/                 piper, pocket (Kyutai), azure, speech normalisation, mp3 encoding
  insights.py          rule-based advice, French dates and spoken times
  privacy.py           redaction before cloud calls
  secrets.py           keychain / environment lookup
  receiver.py          FastAPI receiver for the phone
  voices.py            voice catalog per language and gender
deploy/                mbsync config, run-daily.sh, install-launchd.sh
tests/                 unit tests (fake servers, fake LLM, fake TTS)
output/<date>/         data.json, script.md, prompt_sent.txt, episode.mp3
data/                  local state: location, reminders, mail store (git-ignored where private)
```

## Deployment (target: always-on Mac or Linux)

1. `uv sync` and fill the secrets: `uv run podcast-agent secret-check`.
2. Mail: `deploy/mbsyncrc.example` (pull-only) and `MAIL.md`.
3. Phone: location (and reminders on non-Mac hosts) through iPhone Shortcuts, see `SHORTCUTS.md`.
4. Configure the schedule in `config.yaml` under `schedule.hour` and `schedule.minute` (default: 6:00).
5. On macOS, run `./deploy/install-launchd.sh` to install the launch agent (or use the button on the settings page).
   Logs go to `logs/daily.log`.
6. Optional: wake the computer just before the job, see `SCHEDULE_SETUP.md`.

## More documentation

- `MAIL.md`: read-only mail design, provider setup, secrets.
- `SHORTCUTS.md`: iPhone Shortcuts, reaching the receiver over HTTPS, reminders on Mac.
- `SCHEDULE_SETUP.md`: schedule configuration, launch agent installation and management.
- `OUTINGS_SPOTIFY.md`: outing suggestions and Spotify new releases configuration.

## Known limits

- Small local LLMs (about 8B) misread headlines and invent details; a cloud model writes noticeably better scripts.
- The Pocket TTS male voices and the Mac-only features (Reminders app, `mbsync`, `launchd`) are untested on real hardware.
- Weekend outings suggestions (concerts, exhibitions, movies, theater), Spotify new releases and RSS publishing are still to do.
