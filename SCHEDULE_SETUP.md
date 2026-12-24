# Schedule Setup for podcast-agent

## Configuration Added

### 1. config.yaml - Schedule Section
Added a new `schedule` section to configure when the podcast is generated:
```yaml
schedule:
  hour: 6  # 0-23: when the daily podcast is generated
  timezone: Europe/Paris
```

To change the hour, edit the `hour` value in `config.yaml` and update the plist file below.

### 2. macOS Launch Agent (launchd)
- **File**: `deploy/com.podcast-agent.daily.plist`
- **Schedule**: Daily at 6:00 AM (Europe/Paris)
- **Path**: Configured for this computer (`/Users/jiceher/podcast-agent/deploy/run-daily.sh`)

### 3. Automatic Wake-Up (Optional)
- **File**: `deploy/setup-wake.sh`
- **Schedule**: Daily at 5:55 AM (5 minutes before the podcast job)
- **Purpose**: Wakes the computer from sleep so the job can run
- **Requirement**: Requires sudo to modify power management settings

### 3. Daily Script
- **File**: `deploy/run-daily.sh`
- **Actions**:
  1. Syncs mail via mbsync (read-only)
  2. Runs the full pipeline: `uv run podcast-agent run`
  3. Logs to `logs/daily.log`
- **Added**: `PYTHONPATH` export to fix module import issues

### 4. Installation Script
- **File**: `deploy/install-launchd.sh`
- **Usage**: `./deploy/install-launchd.sh`

## Installation

### 1. Install the Launch Agent
Run the installation script:
```bash
cd /Users/jiceher/podcast-agent
./deploy/install-launchd.sh
```

This will:
1. Copy the plist file to `~/Library/LaunchAgents/`
2. Load the launch agent
3. Start the daily schedule

### 2. Enable Automatic Wake-Up (Optional)
To ensure the computer wakes up for the job, set up automatic wake-up:
```bash
sudo ./deploy/setup-wake.sh
```

This will:
1. Schedule the computer to wake at 5:55 AM daily (5 minutes before the job)
2. Requires sudo to modify power management settings
3. Works even if the computer is in sleep mode

**Note:** The computer must be plugged in for automatic wake-up to work reliably. If on battery only, wake-up may not occur.

## Management

### Check status
```bash
launchctl list | grep podcast-agent
pmset -g sched  # Check wake-up schedule
```

### View logs
```bash
tail -f /Users/jiceher/podcast-agent/logs/daily.log
```

### Stop the schedule
```bash
launchctl unload ~/Library/LaunchAgents/com.podcast-agent.daily.plist
sudo pmset repeat cancel  # Remove wake-up schedule
```

### Restart after changes
```bash
launchctl unload ~/Library/LaunchAgents/com.podcast-agent.daily.plist
launchctl load ~/Library/LaunchAgents/com.podcast-agent.daily.plist
sudo ./deploy/setup-wake.sh  # Re-apply wake-up schedule
```

## Change Schedule Time

1. Edit `config.yaml` - change `schedule.hour` to desired hour (0-23)
2. Edit `deploy/com.podcast-agent.daily.plist` - change the `Hour` integer
3. Reload the launch agent (see "Restart after changes" above)

## What Runs Daily

The daily script (`run-daily.sh`) executes:
1. `mbsync -a` - Pulls new emails from Free and 1&1 accounts (read-only)
2. `uv run podcast-agent run` - Runs the full pipeline:
   - Collect: weather, news, calendar, reminders, mail, location, quotes
   - Write: generates the script
   - Render: generates the audio file (if TTS is configured)

All output goes to `output/YYYY-MM-DD/` with timestamps in `logs/daily.log`.
