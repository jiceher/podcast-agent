# iPhone Shortcuts: send location and reminders to the agent

The agent runs `podcast-agent serve` (default `127.0.0.1:8787`). The phone posts to it over HTTPS with a secret token.

## Location through iCloud Drive (simplest when the agent runs on a Mac)

No receiver, token or VPN: the iPhone saves a file to iCloud Drive and the Mac reads it. Sections 1 and 2 are then not needed.

Shortcut "Podcast - Position", actions in this order:

1. **Dictionary** with three entries of type **Text** (a Number entry truncates the coordinates): `latitude` and
   `longitude` (the **Current Location** variable, then pick Latitude / Longitude) and `city` (its City)
2. **Save File**: the Dictionary, **Ask Where to Save** off, folder `iCloud Drive/Documents/podcast-agent`,
   subpath `podcast-location.json`, **Overwrite If File Exists** on

No date is needed: the agent uses the time the file was saved.

Run it once by hand and allow the location and file permissions. Then schedule it daily at 05:30:
- iOS 27: edit the shortcut, **Automation > Time of Day**, every day, **Confirm Before Run** off, then in the shortcut's
  **Info > Privacy** turn **Allow Running When Locked** on
- iOS 26 and earlier: **Automation tab > Time of Day**, Daily, **Run Immediately**

With "Desktop & Documents" in iCloud Drive turned on, the Mac sees the file at
`~/Documents/podcast-agent/podcast-location.json`, the default `location.icloud_file`.

macOS protects this folder: the first time the scheduled job reads the file, allow the access prompt on the Mac
(or enable it under System Settings > Privacy & Security > Files and Folders). Without it, the read is abandoned
after 20 seconds, a warning is logged and the previous position or home city is used.

Check on the Mac: `uv run podcast-agent collect`, then the `location` entry of today's `data.json` must say `"source": "phone"`.

## 1. Make the receiver reachable from the phone (HTTPS required)

Pick one. Never expose the plain HTTP port directly to the internet.

| Option | How | Notes |
|---|---|---|
| **Tailscale** (recommended for a home Mac/Linux) | Install Tailscale on the host and the iPhone, then `tailscale serve --bg 8787` on the host. The URL is `https://<host>.<tailnet>.ts.net`. | Private: only your devices can reach it. The iPhone needs Tailscale connected (set VPN "On Demand" or leave it on). |
| Cloudflare Tunnel | `cloudflared tunnel --url http://localhost:8787` (quick test) or a named tunnel with your own domain | Public URL, protected only by the bearer token. Add Cloudflare Access for more safety. |
| VPS with reverse proxy (Caddy) | `caddy reverse-proxy --from podcast.example.com --to localhost:8787` | Needed later if the agent moves to a VPS. |

Start the receiver on the host (token read from `.env`, `RECEIVER_TOKEN`):

```
uv run podcast-agent serve            # 127.0.0.1:8787
```

Test from any machine: `curl https://YOUR_HOST/health` must return `{"ok":true}`.

## 2. Shortcut "Podcast - Position"

1. **Get Current Location**
2. **Get Details of Locations**: Latitude (from the location above)
3. **Get Details of Locations**: Longitude
4. **Get Details of Locations**: City (Locality)
5. **Get Contents of URL**
   - URL: `https://YOUR_HOST/location`
   - Method: `POST`
   - Headers: `Authorization` = `Bearer YOUR_RECEIVER_TOKEN`
   - Request Body: `JSON` with
     - `latitude` (Number) = Latitude
     - `longitude` (Number) = Longitude
     - `city` (Text) = City

Automation: **Automation tab > New > Time of Day**, 06:00 (or 15 minutes before the agent runs), Daily, **Run Immediately**, notifications off.
Optional second automation: "When I arrive/leave" a place, to refresh the location when you travel.

## 3. Shortcut "Podcast - Rappels" (only if the agent does NOT run on a Mac)

On a Mac signed in to your iCloud account, skip this section: with `icloud.reminders_source: auto` (default) the agent
reads the Reminders app directly (see section 5). Use this Shortcut for a Linux host or a VPS (`reminders_source: file`).

1. **Find Reminders** where **Is Completed** is **No** (optionally filter by list or limit to 50)
2. **Repeat with Each** item in Reminders
   - **Text**: `Name|Due Date|List`
     - Set the *Due Date* variable to **Format Date: ISO 8601** (do this before, inside the loop) so the text contains e.g. `2026-12-17T09:00:00+01:00`. An empty due date is fine.
   - **Add to Variable** `lines`
3. **End Repeat**
4. **Combine Text** (`lines`) with **New Lines**
5. **Get Contents of URL**
   - URL: `https://YOUR_HOST/reminders`
   - Method: `POST`
   - Headers: `Authorization` = `Bearer YOUR_RECEIVER_TOKEN`
   - Request Body: `File` = the combined text

The receiver also accepts JSON `{"reminders": [{"title": "...", "due": "...", "list": "..."}]}`.
Each push **replaces** the previous list, so completed reminders disappear automatically.

Automation: Time of Day, 06:05, Daily, Run Immediately.

## 4. Check on the host

```
cat data/location.json
cat data/reminders.json
uv run podcast-agent collect     # location source must be "phone", reminders must be listed
```

If the phone is off or offline at 06:00, the agent uses the last known position (flagged `last_known` after 12 hours) and the last reminders file.

## 5. Reminders read directly on the Mac (recommended when the host is a Mac)

Config (`config.yaml`), optional because `auto` already picks `macos` on a Mac:

```yaml
icloud:
  reminders_source: macos      # auto | macos | file | caldav
  reminder_lists: []           # e.g. ["Perso", "Maison"] (empty = all lists)
```

Requirements on the Mac:
1. Reminders is signed in to the same iCloud account and the lists are synced (open the app once).
2. First run from a terminal: macOS asks "Terminal wants to control Reminders", click Allow. If you missed it:
   System Settings > Privacy & Security > Automation (and Reminders), enable your terminal.
3. For a scheduled job (launchd/cron), grant the same permission to the program that launches it (Terminal, or the
   Python binary), by running the command once manually from that context.

Quick test on the Mac (should print your uncompleted reminders as JSON):

```
osascript -l JavaScript -e "const a=Application('Reminders');JSON.stringify(a.lists().map(l=>[l.name(),l.reminders.whose({completed:false}).name()]))"
uv run podcast-agent collect && grep -A4 '"reminders"' output/*/data.json
```

If access is refused or `osascript` fails, the agent logs a warning and falls back to `data/reminders.json`
(the Shortcut file), so the episode is still produced.
