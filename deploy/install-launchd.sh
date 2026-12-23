#!/bin/bash
# Install the podcast-agent daily job to macOS launchd
set -euo pipefail

PROJECT_DIR="/Users/jiceher/Documents/podcast-agent"
PLIST_FILE="$PROJECT_DIR/deploy/com.podcast-agent.daily.plist"
LAUNCH_AGENT_DIR="$HOME/Library/LaunchAgents"
TARGET_PLIST="$LAUNCH_AGENT_DIR/com.podcast-agent.daily.plist"

echo "Installing podcast-agent daily job..."
echo "Project directory: $PROJECT_DIR"
echo "Launch agent will be installed at: $TARGET_PLIST"

# Copy the plist file
cp "$PLIST_FILE" "$TARGET_PLIST"

# Load the launch agent
launchctl unload "$TARGET_PLIST" 2>/dev/null || true
launchctl load "$TARGET_PLIST"

echo "✓ Launch agent installed and loaded"
echo "The podcast will be generated daily at 6:00 AM (Europe/Paris)"
echo "Logs will be saved to: $PROJECT_DIR/logs/daily.log"
echo ""
echo "To enable automatic wake-up at 5:55 AM (5 min before the job):"
echo "  sudo ./deploy/setup-wake.sh"
echo ""
echo "To check the status: launchctl list | grep podcast-agent"
echo "To stop: launchctl unload $TARGET_PLIST"
echo "To view logs: tail -f $PROJECT_DIR/logs/daily.log"
