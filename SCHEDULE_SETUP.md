# Daily generation

## macOS
Open the settings page (`uv run podcast-agent setup`), choose the hour under **Daily schedule** and press
**Save and turn on daily generation**. The same can be done with `./deploy/install-launchd.sh`, which reads
`schedule.hour` and `schedule.minute` from `config.yaml`.

The launch agent runs `deploy/run-daily.sh` at that time and retries 19, 49 and 94 minutes later if today's episode is
still missing. The script keeps the Mac awake with `caffeinate`, and a run is stopped after 30 minutes.

To wake a sleeping Mac, schedule the wake one minute before the chosen time (keep it plugged in and stay logged in):

```
sudo pmset repeat wake MTWRFSU 05:55:00   # for a 05:56 job
pmset -g sched
```

Logs: `tail -f logs/daily.log`

Stop: `launchctl unload ~/Library/LaunchAgents/com.podcast-agent.daily.plist` and `sudo pmset repeat cancel`

## Linux
Call `deploy/run-daily.sh` from cron or a systemd timer.
