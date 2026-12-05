#!/bin/bash
set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$SCRIPT_DIR"

echo "1. Setting up Python virtual environment..."
python3 -m venv .venv
"$SCRIPT_DIR/.venv/bin/pip" install --upgrade pip >/dev/null
"$SCRIPT_DIR/.venv/bin/pip" install -r requirements.txt

if [ ! -f ".env" ]; then
  cp .env.example .env
  echo ""
  echo "Created .env from .env.example."
  echo "IMPORTANT: Open .env and fill in GMAIL_SENDER_EMAIL and GMAIL_APP_PASSWORD."
fi

PLIST_PATH="$HOME/Library/LaunchAgents/com.mactechnews.daily.plist"
mkdir -p "$HOME/Library/LaunchAgents" "$SCRIPT_DIR/logs"

cat > "$PLIST_PATH" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>com.mactechnews.daily</string>
  <key>ProgramArguments</key>
  <array>
    <string>$SCRIPT_DIR/.venv/bin/python3</string>
    <string>$SCRIPT_DIR/news_agent.py</string>
  </array>
  <key>WorkingDirectory</key>
  <string>$SCRIPT_DIR</string>
  <key>StartCalendarInterval</key>
  <dict>
    <key>Hour</key>
    <integer>8</integer>
    <key>Minute</key>
    <integer>0</integer>
  </dict>
  <key>StandardOutPath</key>
  <string>$SCRIPT_DIR/logs/launchd_out.log</string>
  <key>StandardErrorPath</key>
  <string>$SCRIPT_DIR/logs/launchd_err.log</string>
  <key>RunAtLoad</key>
  <false/>
</dict>
</plist>
EOF

launchctl unload "$PLIST_PATH" 2>/dev/null || true
launchctl load "$PLIST_PATH"

echo ""
echo "Done! Daily agent (com.mactechnews.daily) is scheduled for 8:00 AM every day via macOS launchd."
echo "Once .env is filled in, no user input is ever required."
echo "Test preview anytime with: ./run_preview.sh"
