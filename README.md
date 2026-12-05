# Daily Global AI, Tech, Space, Business & Engineering Agent (macOS)

A self-contained daily scheduled agent for macOS, separate from the Windows files. Every morning at **8:00 AM**, it fetches global news across **AI, Tech, Space, Business, and Engineering**, compiles a formatted HTML newspaper (*The Frontier Chronicle*), and emails it to `adityasinghchauhan891@gmail.com` — **no AI API key or daily input required**.

## One-Time Activation on Mac

1. Open Terminal in this folder (`mac_tech_news_agent`) and run:
   ```bash
   chmod +x setup_mac.sh run_preview.sh && ./setup_mac.sh
   ```
   This creates `.venv`, installs `feedparser`, creates `.env`, and schedules `com.mactechnews.daily` via macOS `launchd` for **8:00 AM** every day (and catches up automatically if your Mac was asleep at 8:00 AM).
2. Open `.env` and fill in:
   - `GMAIL_SENDER_EMAIL`: Your Gmail address
   - `GMAIL_APP_PASSWORD`: Your 16-character [Google App Password](https://myaccount.google.com/apppasswords)
   - `RECIPIENT_EMAIL`: Already set to `adityasinghchauhan891@gmail.com`

## Testing & Logs
- **Preview in browser (no email sent):** `./run_preview.sh`
- **Send immediately:** `.venv/bin/python3 news_agent.py`
- **Check run history:** `logs/news_agent.log`
