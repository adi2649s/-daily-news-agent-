#!/bin/bash
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
"$SCRIPT_DIR/.venv/bin/python3" "$SCRIPT_DIR/news_agent.py" --preview
if [ -f "$SCRIPT_DIR/latest_edition.html" ]; then
  open "$SCRIPT_DIR/latest_edition.html"
fi
