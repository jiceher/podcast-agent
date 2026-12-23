#!/bin/bash
# Schedule automatic wake-up at 5:55 AM daily (5 minutes before the podcast job)
# Requires sudo to modify power management settings
set -euo pipefail

echo "Setting up automatic wake-up at 5:55 AM daily..."
echo "This requires sudo privileges to modify power management settings."
echo ""

# Remove any existing scheduled wake
sudo pmset repeat cancel 2>/dev/null || true

# Schedule wake-up at 5:55 AM every day (MTWRFSU = Mon-Tue-Wed-Thu-Fri-Sat-Sun)
sudo pmset repeat wake MTWRFSU 05:55:00

echo ""
echo "✓ Computer will wake up automatically at 5:55 AM daily"
echo "The podcast job will run at 6:00 AM"
echo ""
echo "Important notes:"
echo "- Wake-up only works reliably when the computer is plugged in (AC power)"
echo "- If on battery only, wake-up may not occur"
echo "- The computer must not be in deep sleep (closed lid may prevent wake)"
echo ""
echo "To check the schedule: pmset -g sched"
echo "To remove the schedule: sudo pmset repeat cancel"
