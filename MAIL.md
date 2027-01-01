# Mail and secrets: read-only by design, no passwords in files

## Architecture (recommended)

```
 Free / 1&1 / IONOS servers
        ^   (mbsync, PULL ONLY, password from the macOS Keychain)
        |
 ~/Mail/free, ~/Mail/ionos   (local Maildir copy)
        |   (agent: reads files only, no mail credentials)
        v
 data/mail/ (SQLite + .eml copies)  ->  rules + local LLM classification  ->  digest (names, subjects, 1-line summaries)
```

- `mbsync` runs with `Sync Pull`, `Remove None`, `Expunge None`, `Create Near`: nothing is ever written, flagged,
  moved or deleted on the servers. Its password comes from the Keychain through `PassCmd`.
- The agent opens Maildir files with read access only (a test checks the folder is byte-identical after a run).
- Sorting, cleaning (links, quoted replies, IBAN and long numbers removed), summarising and purging
  (`retention_days`) all act on local copies.
- The script LLM only receives sender name, subject, a one-line summary and counts. Never bodies.
- Classification uses `mail.llm` (a local Ollama model keeps content on the machine).

### Setup on the Mac
1. `brew install isync`
2. Copy `deploy/mbsyncrc.example` to `~/.mbsyncrc` and replace the `YOUR_...` placeholders (logins are not secrets).
3. Store each password in the Keychain (prompted, not echoed):
   `security add-generic-password -s mbsync-free -a YOUR_FREE_LOGIN -w`
4. First sync: `mbsync -a` then `ls ~/Mail/free/INBOX/cur | head`
5. `uv run podcast-agent mail-check` should print `OK (local copy), messages per folder: {...}`
6. Schedule: edit the path in `deploy/com.podcast-agent.daily.plist`, copy it to `~/Library/LaunchAgents/`, then
   `launchctl load ~/Library/LaunchAgents/com.podcast-agent.daily.plist`. It runs `deploy/run-daily.sh`
   (mbsync, then `podcast-agent run`) at 06:00. Logs: `logs/daily.log`.

On Linux use `PassCmd "secret-tool lookup service mbsync-free"` (or `pass show ...`) and cron or a systemd timer.

### Alternative: direct read-only IMAP (no mbsync)
Declare the account with `host`, `username_env`, `password_env` instead of `type: maildir`.
The client (`mail/imap_ro.py`) only issues LOGIN, read-only SELECT (EXAMINE), UID SEARCH, UID FETCH BODY.PEEK and
LOGOUT; a test records every command sent to a fake server to prove it. The provider password still carries full
rights, so mbsync with a Keychain password is the stronger setup. Check connectivity with
`uv run podcast-agent mail-check` (some networks block IMAP ports 993/143).

## Secrets: OS keychain, not files
Lookup order: environment variable, then the OS keychain (macOS Keychain, Windows Credential Manager,
Linux Secret Service), service name `podcast-agent`.

```
uv run podcast-agent secret-check            # lists every secret the config needs: set / MISSING (values never shown)
uv run podcast-agent secret-set ICLOUD_APP_PASSWORD   # prompts, hidden input
uv run podcast-agent secret-delete NAME
uv run podcast-agent secret-migrate          # moves every non-empty value of .env into the keychain and blanks the file
```

Recommended: run `secret-migrate` once, then keep `.env` empty or delete it. For launchd/CI you can still export
environment variables, they win over the keychain. Do not keep secret files open in your editor while using an AI
assistant: open files can end up in its context.

Rotate any password that has already been in a file shared with a tool or a chat.

## Rules
Order: personal sender allow-list, administrative allow-list, spam header, deny list, deny subject keywords,
bulk/newsletter headers, then the LLM for the rest (personal, administrative, commercial, spam).
Only personal and administrative messages are reported; the others are counted.
