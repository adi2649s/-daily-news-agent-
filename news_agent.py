"""
Daily Dual Newspaper Agent (macOS Edition)
Runs silently via macOS launchd at 8:00 AM daily with zero user input.
1. Sends AI, Tech, Space, Business & Engineering ("The Frontier Chronicle") to TECH_RECIPIENT_EMAIL.
2. Sends Global & India Finance ("The Global & India Financial Chronicle", 2+ India compulsory) to FINANCE_RECIPIENT_EMAIL.
"""

import argparse
import html
import logging
import os
import re
import smtplib
import sys
import time
from datetime import datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path
from typing import Dict, List, Tuple

import feedparser

BASE_DIR = Path(__file__).resolve().parent
LOG_DIR = BASE_DIR / "logs"
LOG_DIR.mkdir(exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler(LOG_DIR / "news_agent.log", encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ],
)


def load_dotenv(env_path: Path) -> None:
    """Load key=value pairs from a .env file without external dependencies."""
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)


load_dotenv(BASE_DIR / ".env")

TECH_RECIPIENT_EMAIL = os.getenv("TECH_RECIPIENT_EMAIL", "adityasinghchauhan891@gmail.com").strip()
FINANCE_RECIPIENT_EMAIL = os.getenv("FINANCE_RECIPIENT_EMAIL", "jainmannika245@gmail.com").strip()
SENDER_EMAIL = os.getenv("GMAIL_SENDER_EMAIL", "").strip()
GMAIL_APP_PASSWORD = os.getenv("GMAIL_APP_PASSWORD", "").replace(" ", "").strip()

TECH_CATEGORIES: List[Tuple[str, List[Tuple[str, str]], int]] = [
    (
        "Artificial Intelligence",
        [
            ("MIT Technology Review", "https://www.technologyreview.com/feed/"),
            ("The Verge AI", "https://www.theverge.com/rss/ai-artificial-intelligence/index.xml"),
            ("VentureBeat AI", "https://venturebeat.com/category/ai/feed/"),
        ],
        2,
    ),
    (
        "Global Tech",
        [
            ("TechCrunch", "https://techcrunch.com/feed/"),
            ("Ars Technica", "https://feeds.arstechnica.com/arstechnica/technology-lab"),
        ],
        2,
    ),
    (
        "Space & Aerospace",
        [
            ("SpaceNews", "https://spacenews.com/feed/"),
            ("Space.com", "https://www.space.com/feeds/all"),
            ("NASA", "https://www.nasa.gov/news-release/feed/"),
        ],
        2,
    ),
    (
        "Global Business",
        [
            ("CNBC Business", "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=10001147"),
            ("BBC Business", "https://feeds.bbci.co.uk/news/business/rss.xml"),
        ],
        2,
    ),
    (
        "Engineering",
        [
            ("IEEE Spectrum", "https://spectrum.ieee.org/feeds/feed.rss"),
            ("Interesting Engineering", "https://interestingengineering.com/feed"),
        ],
        2,
    ),
]

FINANCE_INDIA_FEEDS: List[Tuple[str, str]] = [
    ("Economic Times", "https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms"),
    ("Livemint", "https://www.livemint.com/rss/money"),
    ("Business Standard", "https://www.business-standard.com/rss/finance-103.rss"),
]

FINANCE_GLOBAL_FEEDS: List[Tuple[str, str]] = [
    ("CNBC Finance", "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=10000664"),
    ("CNBC World", "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=100727362"),
    ("BBC Business", "https://feeds.bbci.co.uk/news/business/rss.xml"),
    ("Financial Times", "https://www.ft.com/rss/home"),
]


def clean_html_text(raw: str) -> str:
    text = html.unescape(raw or "")
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def fetch_stories(feeds: List[Tuple[str, str]], limit: int, seen_titles: set) -> List[Dict]:
    stories: List[Dict] = []
    for source_name, url in feeds:
        if len(stories) >= limit:
            break
        try:
            parsed = feedparser.parse(url)
        except Exception as exc:
            logging.warning("Failed to fetch %s: %s", source_name, exc)
            continue

        for entry in parsed.entries:
            title = clean_html_text(entry.get("title") or "")
            link = (entry.get("link") or "").strip()
            summary = clean_html_text(entry.get("summary") or entry.get("description") or "")
            if not title or not link or title.lower() in seen_titles:
                continue
            seen_titles.add(title.lower())
            stories.append({
                "source": source_name,
                "title": title,
                "link": link,
                "summary": summary[:320] + ("..." if len(summary) > 320 else ""),
            })
            if len(stories) >= limit:
                break
    return stories


def render_story_card(item: Dict, accent_color: str) -> str:
    return f"""
    <div style="margin-bottom:16px; padding-bottom:12px; border-bottom:1px solid #e2ddd3;">
      <div style="font-size:11px; text-transform:uppercase; letter-spacing:1px; color:#7a6f64; font-family:Arial,sans-serif;">
        {html.escape(item['source'])}
      </div>
      <h3 style="margin:4px 0 6px 0; font-size:17px; line-height:1.3; color:#1a1a1a;">
        <a href="{html.escape(item['link'])}" style="color:#1a1a1a; text-decoration:none;">{html.escape(item['title'])}</a>
      </h3>
      <p style="margin:0 0 6px 0; font-size:14px; line-height:1.55; color:#333333;">
        {html.escape(item['summary'])}
      </p>
      <a href="{html.escape(item['link'])}" style="font-size:12px; color:{accent_color}; text-decoration:none; font-family:Arial,sans-serif;">
        Read full dispatch &rarr;
      </a>
    </div>
    """


def build_newspaper_html(
    masthead: str,
    subtitle: str,
    recipient: str,
    sections: List[Tuple[str, List[Dict]]],
    date_str: str,
    accent_color: str,
    bg_color: str,
) -> str:
    total_stories = sum(len(items) for _, items in sections)
    lead = next((items[0] for _, items in sections if items), None)

    lead_html = ""
    if lead:
        lead_html = f"""
        <div style="background:#f4f2ed; padding:18px 20px; border-left:4px solid {accent_color}; margin-bottom:24px;">
          <div style="font-size:11px; text-transform:uppercase; letter-spacing:1.2px; color:{accent_color}; font-weight:bold; font-family:Arial,sans-serif;">
            Lead Story &bull; {html.escape(lead['source'])}
          </div>
          <h2 style="margin:6px 0 8px 0; font-size:22px; line-height:1.25; color:#111111;">
            <a href="{html.escape(lead['link'])}" style="color:#111111; text-decoration:none;">{html.escape(lead['title'])}</a>
          </h2>
          <p style="margin:0 0 8px 0; font-size:15px; line-height:1.6; color:#2b2b2b;">
            {html.escape(lead['summary'])}
          </p>
          <a href="{html.escape(lead['link'])}" style="font-size:13px; color:{accent_color}; font-weight:bold; text-decoration:none; font-family:Arial,sans-serif;">
            Read full report &rarr;
          </a>
        </div>
        """

    sections_html = ""
    for category_name, items in sections:
        if not items:
            continue
        cards = "".join(render_story_card(item, accent_color) for item in items)
        sections_html += f"""
        <h2 style="font-size:14px; text-transform:uppercase; letter-spacing:1.5px; color:{accent_color}; border-bottom:2px solid {accent_color}; padding-bottom:4px; margin:24px 0 14px 0; font-family:Arial,sans-serif;">
          {html.escape(category_name)}
        </h2>
        {cards}
        """

    return f"""<!DOCTYPE html>
<html>
<body style="margin:0; padding:0; background:{bg_color}; font-family:Georgia,'Times New Roman',serif;">
  <div style="max-width:680px; margin:24px auto; background:#fcfcfa; border:1px solid #d5d8dc; padding:28px 32px;">
    <div style="text-align:center; border-bottom:3px double #1a1a1a; padding-bottom:14px; margin-bottom:22px;">
      <div style="font-size:11px; letter-spacing:2px; text-transform:uppercase; color:#666; font-family:Arial,sans-serif;">
        {html.escape(subtitle)}
      </div>
      <h1 style="margin:8px 0 4px 0; font-size:29px; letter-spacing:0.5px; color:#111111;">
        {html.escape(masthead)}
      </h1>
      <div style="font-size:13px; color:#555555; font-style:italic;">
        {html.escape(date_str)} &bull; {total_stories} Dispatches &bull; Compiled for {html.escape(recipient)}
      </div>
    </div>

    {lead_html}
    {sections_html}

    <div style="text-align:center; font-size:11px; color:#777777; margin-top:24px; padding-top:12px; border-top:1px solid #d5d8dc; font-family:Arial,sans-serif;">
      Automated Daily Briefing &bull; macOS Scheduled Agent
    </div>
  </div>
</body>
</html>"""


def send_email(recipient: str, subject: str, html_body: str) -> None:
    if not SENDER_EMAIL or not GMAIL_APP_PASSWORD:
        raise RuntimeError("GMAIL_SENDER_EMAIL and GMAIL_APP_PASSWORD must be set in .env")

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = SENDER_EMAIL
    msg["To"] = recipient
    msg.attach(MIMEText(html_body, "html"))

    for attempt in range(1, 4):
        try:
            with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30) as server:
                server.login(SENDER_EMAIL, GMAIL_APP_PASSWORD)
                server.sendmail(SENDER_EMAIL, [recipient], msg.as_string())
            return
        except Exception as exc:
            logging.warning("SMTP attempt %d to %s failed: %s", attempt, recipient, exc)
            if attempt == 3:
                raise
            time.sleep(15)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Daily Dual Newspaper Agent")
    parser.add_argument("--preview", action="store_true", help="Generate HTML locally without sending email")
    args = parser.parse_args()

    date_str = datetime.now().strftime("%A, %B %d, %Y")

    # 1. Tech / AI / Space / Business / Engineering edition
    tech_sections: List[Tuple[str, List[Dict]]] = []
    for attempt in range(1, 4):
        tech_sections = []
        seen_tech = set()
        for category_name, feeds, limit in TECH_CATEGORIES:
            tech_sections.append((category_name, fetch_stories(feeds, limit, seen_tech)))
        if sum(len(items) for _, items in tech_sections) >= 5:
            break
        time.sleep(15)

    tech_html = build_newspaper_html(
        masthead="THE FRONTIER CHRONICLE",
        subtitle="Daily World Edition • AI • Tech • Space • Business • Engineering",
        recipient=TECH_RECIPIENT_EMAIL,
        sections=tech_sections,
        date_str=date_str,
        accent_color="#1b4965",
        bg_color="#eceff1",
    )
    (BASE_DIR / "latest_edition.html").write_text(tech_html, encoding="utf-8")

    # 2. Finance & Business edition (2 compulsory India stories + global)
    india_stories: List[Dict] = []
    global_finance: List[Dict] = []
    for attempt in range(1, 4):
        seen_fin = set()
        india_stories = fetch_stories(FINANCE_INDIA_FEEDS, 2, seen_fin)
        global_finance = fetch_stories(FINANCE_GLOBAL_FEEDS, 6, seen_fin)
        if len(india_stories) >= 2 and global_finance:
            break
        time.sleep(15)

    if len(india_stories) < 2:
        raise RuntimeError(f"Expected at least 2 India finance stories, got {len(india_stories)}.")

    finance_html = build_newspaper_html(
        masthead="THE GLOBAL & INDIA FINANCIAL CHRONICLE",
        subtitle="Daily Morning Edition • Global & India Finance Markets",
        recipient=FINANCE_RECIPIENT_EMAIL,
        sections=[
            ("India Desk (Compulsory — 2 Stories)", india_stories),
            ("World Markets & Business", global_finance),
        ],
        date_str=date_str,
        accent_color="#8b1e1e",
        bg_color="#ede8de",
    )
    (BASE_DIR / "latest_finance_edition.html").write_text(finance_html, encoding="utf-8")
    logging.info("Compiled both HTML editions locally.")

    if args.preview or not GMAIL_APP_PASSWORD or not SENDER_EMAIL:
        logging.info("Preview mode active (no emails sent).")
        return

    send_email(TECH_RECIPIENT_EMAIL, f"The Frontier Chronicle — {date_str}", tech_html)
    logging.info("Sent Tech/AI/Space newspaper to %s", TECH_RECIPIENT_EMAIL)

    send_email(FINANCE_RECIPIENT_EMAIL, f"The Global & India Financial Chronicle — {date_str}", finance_html)
    logging.info("Sent Finance newspaper to %s", FINANCE_RECIPIENT_EMAIL)


if __name__ == "__main__":
    main()
