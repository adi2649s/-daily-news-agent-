"""
Daily Dual Newspaper Agent (Broadsheet + Three.js Interactive Edition)
- 40% India Desk (6 stories) + 60% Global Desk (9 stories) = 15 stories per edition
- Applies to BOTH:
  1. The Frontier Chronicle (AI, Tech, Space, Business, Engineering) -> TECH_RECIPIENT_EMAIL
  2. The Global & India Financial Chronicle (Finance & Business) -> FINANCE_RECIPIENT_EMAIL
- Sends an email-safe Broadsheet HTML newspaper with article images, AND attaches
  the full Three.js interactive web newspaper (.html) for browser viewing.
"""

import argparse
import html
import json
import logging
import os
import re
import smtplib
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime
from email.mime.application import MIMEApplication
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import feedparser

from hindi_edition import (
    AUTO_DEFENCE_GLOBAL_FEEDS,
    AUTO_DEFENCE_INDIA_FEEDS,
    HI_LABELS,
    format_hindi_date,
    translate_stories_to_hindi,
)

EN_LABELS = {
    "date": "DATE",
    "coverage": "COVERAGE",
    "india_short": "INDIA",
    "global_short": "GLOBAL",
    "edition": "EDITION",
    "stories": "STORIES",
    "interactive_note": "Interactive 3D Edition Attached: Open the attached .html newspaper file in your browser for the full Three.js 3D animated broadsheet experience.",
    "lead_kicker": "FRONT PAGE LEAD",
    "read_more": "READ DISPATCH",
    "continue_reading": "CONTINUE READING",
    "india_desk": "India Desk",
    "global_desk": "Global Desk",
    "all_btn": "All",
    "footer": "Automated 8:00 AM IST Broadsheet",
    "prepared_for": "Prepared for",
}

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
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


load_dotenv(BASE_DIR / ".env")

TECH_RECIPIENT_EMAIL = os.getenv("TECH_RECIPIENT_EMAIL", "adityasinghchauhan891@gmail.com").strip()
FINANCE_RECIPIENT_EMAIL = os.getenv("FINANCE_RECIPIENT_EMAIL", "jainmannika245@gmail.com").strip()
DAD_RECIPIENT_EMAIL = os.getenv("DAD_RECIPIENT_EMAIL", "tngdgm@gmail.com").strip()
SENDER_EMAIL = os.getenv("GMAIL_SENDER_EMAIL", "").strip()
GMAIL_APP_PASSWORD = os.getenv("GMAIL_APP_PASSWORD", "").replace(" ", "").strip()

# --- EDITION 1: AI, TECH, SPACE, BUSINESS & ENGINEERING (40% India = 10, 60% Global = 15) ---
TECH_INDIA_FEEDS: List[Tuple[str, str, str]] = [
    ("Economic Times Tech", "https://economictimes.indiatimes.com/tech/rssfeeds/13357270.cms", "India Tech & AI"),
    ("Livemint Tech", "https://www.livemint.com/rss/technology", "India Tech"),
    ("Inc42", "https://inc42.com/feed/", "India Startups & AI"),
    ("Economic Times Science", "https://economictimes.indiatimes.com/news/science/rssfeeds/39872847.cms", "India Space & Engineering"),
    ("Livemint Companies", "https://www.livemint.com/rss/companies", "India Business"),
    ("Gadgets 360", "https://www.gadgets360.com/rss/feeds", "India Tech"),
    ("YourStory", "https://yourstory.com/feed", "India Startups & Tech"),
]

TECH_GLOBAL_FEEDS: List[Tuple[str, str, str]] = [
    ("MIT Tech Review", "https://www.technologyreview.com/feed/", "Artificial Intelligence"),
    ("The Verge AI", "https://www.theverge.com/rss/ai-artificial-intelligence/index.xml", "Artificial Intelligence"),
    ("VentureBeat AI", "https://venturebeat.com/category/ai/feed/", "Artificial Intelligence"),
    ("TechCrunch", "https://techcrunch.com/feed/", "Global Tech"),
    ("Ars Technica", "https://feeds.arstechnica.com/arstechnica/technology-lab", "Global Tech"),
    ("Wired", "https://www.wired.com/feed/rss", "Global Tech & Science"),
    ("SpaceNews", "https://spacenews.com/feed/", "Space & Aerospace"),
    ("Space.com", "https://www.space.com/feeds/all", "Space & Aerospace"),
    ("NASA", "https://www.nasa.gov/news-release/feed/", "Space & Aerospace"),
    ("IEEE Spectrum", "https://spectrum.ieee.org/feeds/feed.rss", "Engineering"),
    ("Interesting Engineering", "https://interestingengineering.com/feed", "Engineering"),
    ("CNBC Business", "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=10001147", "Global Business"),
]

# --- EDITION 2: FINANCE & BUSINESS (40% India = 10, 60% Global = 15) ---
FINANCE_INDIA_FEEDS: List[Tuple[str, str, str]] = [
    ("Economic Times Markets", "https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms", "India Markets"),
    ("Livemint Money", "https://www.livemint.com/rss/money", "India Finance"),
    ("Business Standard", "https://www.business-standard.com/rss/finance-103.rss", "India Banking & RBI"),
    ("Economic Times Economy", "https://economictimes.indiatimes.com/news/economy/rssfeeds/1373380680.cms", "India Economy"),
    ("Livemint Markets", "https://www.livemint.com/rss/markets", "India Equities"),
    ("Financial Express Economy", "https://www.financialexpress.com/economy/feed/", "India Economy"),
    ("Financial Express Market", "https://www.financialexpress.com/market/feed/", "India Markets"),
]

FINANCE_GLOBAL_FEEDS: List[Tuple[str, str, str]] = [
    ("CNBC Finance", "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=10000664", "Global Finance"),
    ("CNBC World", "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=100727362", "World Markets"),
    ("BBC Business", "https://feeds.bbci.co.uk/news/business/rss.xml", "Global Business"),
    ("Financial Times", "https://www.ft.com/rss/home", "Global Markets"),
    ("CNBC Economy", "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=20910258", "Macro & Central Banks"),
    ("CNBC Investing", "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=15839069", "Global Investing"),
    ("MarketWatch", "https://feeds.content.dowjones.io/public/rss/mw_topstories", "Wall Street & Markets"),
]


def clean_html_text(raw: str) -> str:
    text = html.unescape(raw or "")
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def extract_image_url(entry: Dict) -> Optional[str]:
    for key in ("media_content", "media_thumbnail"):
        media = entry.get(key)
        if isinstance(media, list) and media:
            url = media[0].get("url")
            if url and url.startswith("http"):
                return url

    for enc in entry.get("enclosures", []) or []:
        if isinstance(enc, dict):
            href = enc.get("href") or enc.get("url")
            mtype = enc.get("type", "")
            if href and href.startswith("http") and ("image" in mtype or href.lower().endswith((".jpg", ".jpeg", ".png", ".webp"))):
                return href

    for field in (entry.get("summary", ""), entry.get("description", "")):
        match = re.search(r'<img[^>]+src=["\'](https?://[^"\']+)["\']', field or "", re.IGNORECASE)
        if match:
            return match.group(1)

    content = entry.get("content")
    if isinstance(content, list) and content:
        val = content[0].get("value", "")
        match = re.search(r'<img[^>]+src=["\'](https?://[^"\']+)["\']', val, re.IGNORECASE)
        if match:
            return match.group(1)

    return None


def fetch_stories(feeds: List[Tuple[str, str, str]], limit: int, seen_titles: set) -> List[Dict]:
    stories: List[Dict] = []
    # Round-robin across feeds so we get diverse sources
    parsed_feeds = []
    for source_name, url, tag in feeds:
        try:
            parsed = feedparser.parse(url)
            if parsed.entries:
                parsed_feeds.append((source_name, tag, parsed.entries))
        except Exception as exc:
            logging.warning("Failed to fetch %s: %s", source_name, exc)

    idx = 0
    while len(stories) < limit and parsed_feeds:
        progressed = False
        for source_name, tag, entries in parsed_feeds:
            if len(stories) >= limit:
                break
            if idx >= len(entries):
                continue
            entry = entries[idx]
            progressed = True
            title = clean_html_text(entry.get("title") or "")
            link = (entry.get("link") or "").strip()
            summary = clean_html_text(entry.get("summary") or entry.get("description") or "")
            if not title or not link or title.lower() in seen_titles:
                continue
            seen_titles.add(title.lower())
            stories.append({
                "source": source_name,
                "tag": tag,
                "title": title,
                "link": link,
                "summary": summary[:280] + ("..." if len(summary) > 280 else ""),
                "image": extract_image_url(entry),
            })
        if not progressed:
            break
        idx += 1
    return stories


def build_email_broadsheet_html(
    masthead: str,
    subtitle: str,
    recipient: str,
    india_stories: List[Dict],
    global_stories: List[Dict],
    date_str: str,
    accent_color: str,
    labels: Optional[Dict[str, str]] = None,
) -> str:
    labels = labels or EN_LABELS
    total = len(india_stories) + len(global_stories)
    lead = global_stories[0] if global_stories else india_stories[0]
    other_global = global_stories[1:] if global_stories else []

    def card_html(item: Dict, show_img: bool = True) -> str:
        img_block = ""
        if show_img and item.get("image"):
            img_block = f'<img src="{html.escape(item["image"])}" alt="" style="width:100%; max-height:155px; object-fit:cover; display:block; margin-bottom:8px; border:1px solid #d2cabd;" />'
        return f"""
        <div style="margin-bottom:16px; padding-bottom:14px; border-bottom:1px solid #d8d0c3;">
          {img_block}
          <div style="font-size:10px; font-weight:bold; text-transform:uppercase; letter-spacing:1.1px; color:{accent_color}; font-family:Arial,sans-serif;">
            {html.escape(item['tag'])} &bull; {html.escape(item['source'])}
          </div>
          <h3 style="margin:4px 0 6px 0; font-size:16px; line-height:1.28; color:#141414;">
            <a href="{html.escape(item['link'])}" style="color:#141414; text-decoration:none;">{html.escape(item['title'])}</a>
          </h3>
          <p style="margin:0 0 6px 0; font-size:13px; line-height:1.5; color:#2f2f2f;">
            {html.escape(item['summary'])}
          </p>
          <a href="{html.escape(item['link'])}" style="font-size:11px; font-weight:bold; color:{accent_color}; text-decoration:none; font-family:Arial,sans-serif;">
            {html.escape(labels['read_more'])} &rarr;
          </a>
        </div>
        """

    lead_img = ""
    if lead.get("image"):
        lead_img = f'<img src="{html.escape(lead["image"])}" alt="" style="width:100%; max-height:260px; object-fit:cover; display:block; margin-bottom:12px; border:1px solid #cfc6b8;" />'

    india_col = "".join(card_html(s, show_img=True) for s in india_stories)
    global_col = "".join(card_html(s, show_img=True) for s in other_global)

    return f"""<!DOCTYPE html>
<html>
<body style="margin:0; padding:0; background:#e7e0d3; font-family:Georgia,'Noto Sans Devanagari','Times New Roman',serif;">
  <div style="max-width:780px; margin:20px auto; background:#f7f3ea; border:2px solid #222222; padding:24px 28px;">
    <!-- Newspaper Masthead -->
    <div style="text-align:center; border-bottom:4px double #141414; padding-bottom:12px; margin-bottom:14px;">
      <div style="font-size:10px; letter-spacing:2.5px; text-transform:uppercase; color:#555; font-family:Arial,sans-serif;">
        {html.escape(subtitle)}
      </div>
      <h1 style="margin:6px 0 6px 0; font-size:34px; letter-spacing:1px; color:#111111; font-weight:900;">
        {html.escape(masthead)}
      </h1>
      <table width="100%" cellpadding="4" cellspacing="0" style="border-top:1px solid #141414; border-bottom:1px solid #141414; font-family:Arial,sans-serif; font-size:11px; color:#333;">
        <tr>
          <td align="left"><b>{html.escape(labels['date'])}:</b> {html.escape(date_str)}</td>
          <td align="center"><b>{html.escape(labels['coverage'])}:</b> 40% {html.escape(labels['india_short'])} ({len(india_stories)}) &bull; 60% {html.escape(labels['global_short'])} ({len(global_stories)})</td>
          <td align="right"><b>{html.escape(labels['edition'])}:</b> {total} {html.escape(labels['stories'])}</td>
        </tr>
      </table>
    </div>

    <div style="background:#efe8da; border:1px solid #d0c7b7; padding:9px 14px; margin-bottom:18px; font-family:Arial,sans-serif; font-size:12px; color:#2b2b2b;">
      {html.escape(labels['interactive_note'])}
    </div>

    <!-- Lead Banner Story -->
    <div style="padding-bottom:16px; margin-bottom:20px; border-bottom:2px solid #141414;">
      {lead_img}
      <div style="font-size:11px; text-transform:uppercase; letter-spacing:1.3px; color:{accent_color}; font-weight:bold; font-family:Arial,sans-serif;">
        {html.escape(labels['lead_kicker'])} &bull; {html.escape(lead['tag'])} &bull; {html.escape(lead['source'])}
      </div>
      <h2 style="margin:6px 0 8px 0; font-size:25px; line-height:1.2; color:#111111;">
        <a href="{html.escape(lead['link'])}" style="color:#111111; text-decoration:none;">{html.escape(lead['title'])}</a>
      </h2>
      <p style="margin:0 0 8px 0; font-size:15px; line-height:1.6; color:#222222;">
        {html.escape(lead['summary'])}
      </p>
      <a href="{html.escape(lead['link'])}" style="font-size:12px; color:{accent_color}; font-weight:bold; text-decoration:none; font-family:Arial,sans-serif;">
        {html.escape(labels['continue_reading'])} &rarr;
      </a>
    </div>

    <!-- Broadsheet 40% India / 60% Global Columns -->
    <table width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse;">
      <tr valign="top">
        <td width="40%" style="padding-right:16px; border-right:1px solid #bfb6a6;">
          <h2 style="font-size:13px; text-transform:uppercase; letter-spacing:1.5px; color:#ffffff; background:{accent_color}; padding:6px 10px; margin:0 0 14px 0; font-family:Arial,sans-serif;">
            {html.escape(labels['india_desk'])} (40% &bull; {len(india_stories)})
          </h2>
          {india_col}
        </td>
        <td width="60%" style="padding-left:16px;">
          <h2 style="font-size:13px; text-transform:uppercase; letter-spacing:1.5px; color:#ffffff; background:#1c1c1c; padding:6px 10px; margin:0 0 14px 0; font-family:Arial,sans-serif;">
            {html.escape(labels['global_desk'])} (60% &bull; {len(global_stories)})
          </h2>
          {global_col}
        </td>
      </tr>
    </table>

    <div style="text-align:center; font-size:11px; color:#666666; margin-top:20px; padding-top:12px; border-top:3px double #141414; font-family:Arial,sans-serif;">
      {html.escape(labels['prepared_for'])}: {html.escape(recipient)} &bull; {html.escape(labels['footer'])}
    </div>
  </div>
</body>
</html>"""


def build_interactive_threejs_html(
    masthead: str,
    subtitle: str,
    recipient: str,
    india_stories: List[Dict],
    global_stories: List[Dict],
    date_str: str,
    accent_color: str,
    labels: Optional[Dict[str, str]] = None,
    lang: str = "en",
) -> str:
    labels = labels or EN_LABELS
    total = len(india_stories) + len(global_stories)
    lead = global_stories[0] if global_stories else india_stories[0]
    other_global = global_stories[1:] if global_stories else []

    def interactive_card(item: Dict, region: str) -> str:
        img_tag = ""
        if item.get("image"):
            img_tag = f'<img class="story-img" src="{html.escape(item["image"])}" alt="" loading="lazy" />'
        return f"""
        <article class="news-card reveal" data-region="{region}">
          {img_tag}
          <div class="kicker">{html.escape(item['tag'])} &bull; {html.escape(item['source'])}</div>
          <h3><a href="{html.escape(item['link'])}" target="_blank" rel="noopener">{html.escape(item['title'])}</a></h3>
          <p>{html.escape(item['summary'])}</p>
          <a class="read-more" href="{html.escape(item['link'])}" target="_blank" rel="noopener">{html.escape(labels['read_more'])} &rarr;</a>
        </article>
        """

    india_cards = "".join(interactive_card(s, "india") for s in india_stories)
    global_cards = "".join(interactive_card(s, "global") for s in other_global)
    lead_img = f'<img class="lead-img" src="{html.escape(lead["image"])}" alt="" />' if lead.get("image") else ""

    return f"""<!DOCTYPE html>
<html lang="{html.escape(lang)}">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>{html.escape(masthead)} — {html.escape(date_str)}</title>
<script src="https://cdnjs.cloudflare.com/ajax/libs/three.js/r128/three.min.js"></script>
<style>
  :root {{
    --paper: #f6f1e7;
    --ink: #141414;
    --muted: #5b5349;
    --rule: #c8beae;
    --accent: {accent_color};
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    background: #dcd3c2;
    color: var(--ink);
    font-family: Georgia, "Noto Sans Devanagari", "Times New Roman", serif;
  }}
  .hero-canvas-wrap {{
    position: relative;
    height: 220px;
    background: #11161c;
    overflow: hidden;
    border-bottom: 4px solid var(--accent);
  }}
  #three-globe {{
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    display: block;
  }}
  .masthead-overlay {{
    position: relative;
    z-index: 2;
    height: 100%;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    text-align: center;
    color: #faf6ed;
    padding: 16px;
    pointer-events: none;
    text-shadow: 0 2px 14px rgba(0,0,0,0.75);
  }}
  .masthead-overlay .sub {{
    font-family: Arial, sans-serif;
    font-size: 11px;
    letter-spacing: 3px;
    text-transform: uppercase;
    color: #d6cfc2;
  }}
  .masthead-overlay h1 {{
    margin: 8px 0 6px;
    font-size: clamp(24px, 4vw, 44px);
    letter-spacing: 1.5px;
  }}
  .masthead-overlay .meta {{
    font-size: 13px;
    font-style: italic;
    color: #e6dfd2;
  }}
  .paper-sheet {{
    max-width: 1220px;
    margin: -18px auto 40px;
    position: relative;
    z-index: 3;
    background: var(--paper);
    border: 2px solid #222;
    box-shadow: 0 18px 48px rgba(0,0,0,0.22);
    padding: 20px 28px 36px;
  }}
  .edition-bar {{
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: center;
    gap: 10px;
    border-top: 2px solid var(--ink);
    border-bottom: 2px solid var(--ink);
    padding: 8px 0;
    margin-bottom: 20px;
    font-family: Arial, sans-serif;
    font-size: 12px;
  }}
  .filter-bar {{
    display: flex;
    gap: 8px;
    flex-wrap: wrap;
  }}
  .filter-btn {{
    border: 1px solid var(--ink);
    background: transparent;
    color: var(--ink);
    padding: 5px 12px;
    font-family: Arial, sans-serif;
    font-size: 11px;
    font-weight: bold;
    letter-spacing: 0.8px;
    text-transform: uppercase;
    cursor: pointer;
    transition: all 0.2s ease;
  }}
  .filter-btn.active, .filter-btn:hover {{
    background: var(--accent);
    border-color: var(--accent);
    color: #fff;
  }}
  .lead-story {{
    display: grid;
    grid-template-columns: 1.15fr 1fr;
    gap: 24px;
    padding-bottom: 22px;
    margin-bottom: 24px;
    border-bottom: 3px double var(--ink);
    align-items: center;
  }}
  .lead-img {{
    width: 100%;
    max-height: 320px;
    object-fit: cover;
    border: 1px solid var(--rule);
  }}
  .lead-text h2 {{
    font-size: 28px;
    line-height: 1.18;
    margin: 8px 0 12px;
  }}
  .lead-text h2 a {{ color: var(--ink); text-decoration: none; }}
  .lead-text h2 a:hover {{ color: var(--accent); }}
  .lead-text p::first-letter {{
    float: left;
    font-size: 46px;
    line-height: 0.85;
    padding-right: 8px;
    font-weight: bold;
    color: var(--accent);
  }}
  .broadsheet-grid {{
    display: grid;
    grid-template-columns: 40% 60%;
    gap: 24px;
  }}
  .col-india {{
    border-right: 1px solid var(--rule);
    padding-right: 22px;
  }}
  .col-header {{
    font-family: Arial, sans-serif;
    font-size: 12px;
    letter-spacing: 1.6px;
    text-transform: uppercase;
    color: #fff;
    background: var(--accent);
    padding: 7px 12px;
    margin: 0 0 16px;
  }}
  .col-global .col-header {{ background: #1a1a1a; }}
  .global-subgrid {{
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 18px;
  }}
  .news-card {{
    border-bottom: 1px solid var(--rule);
    padding-bottom: 14px;
    margin-bottom: 14px;
    transition: transform 0.25s ease, box-shadow 0.25s ease;
  }}
  .news-card:hover {{
    transform: translateY(-3px);
  }}
  .story-img {{
    width: 100%;
    height: 150px;
    object-fit: cover;
    border: 1px solid var(--rule);
    margin-bottom: 8px;
    display: block;
  }}
  .kicker {{
    font-family: Arial, sans-serif;
    font-size: 10px;
    font-weight: bold;
    letter-spacing: 1px;
    text-transform: uppercase;
    color: var(--accent);
  }}
  .news-card h3 {{
    margin: 5px 0 7px;
    font-size: 17px;
    line-height: 1.28;
  }}
  .news-card h3 a {{ color: var(--ink); text-decoration: none; }}
  .news-card h3 a:hover {{ color: var(--accent); text-decoration: underline; }}
  .news-card p {{
    margin: 0 0 8px;
    font-size: 13.5px;
    line-height: 1.5;
    color: #2c2c2c;
  }}
  .read-more {{
    font-family: Arial, sans-serif;
    font-size: 11px;
    font-weight: bold;
    text-transform: uppercase;
    color: var(--accent);
    text-decoration: none;
  }}
  .reveal {{
    opacity: 0;
    transform: translateY(14px);
    transition: opacity 0.55s ease, transform 0.55s ease;
  }}
  .reveal.visible {{
    opacity: 1;
    transform: translateY(0);
  }}
  .hidden {{ display: none !important; }}
  @media (max-width: 880px) {{
    .lead-story, .broadsheet-grid, .global-subgrid {{
      grid-template-columns: 1fr;
    }}
    .col-india {{
      border-right: none;
      padding-right: 0;
    }}
  }}
</style>
</head>
<body>
  <header class="hero-canvas-wrap">
    <canvas id="three-globe"></canvas>
    <div class="masthead-overlay">
      <div class="sub">{html.escape(subtitle)}</div>
      <h1>{html.escape(masthead)}</h1>
      <div class="meta">{html.escape(date_str)} &bull; {html.escape(labels['prepared_for'])}: {html.escape(recipient)}</div>
    </div>
  </header>

  <main class="paper-sheet">
    <div class="edition-bar">
      <div><strong>{html.escape(labels['edition'])}:</strong> {total} {html.escape(labels['stories'])} &bull; <strong>40% {html.escape(labels['india_short'])} ({len(india_stories)})</strong> / <strong>60% {html.escape(labels['global_short'])} ({len(global_stories)})</strong></div>
      <div class="filter-bar">
        <button class="filter-btn active" onclick="filterRegion('all', this)">{html.escape(labels['all_btn'])} ({total})</button>
        <button class="filter-btn" onclick="filterRegion('india', this)">{html.escape(labels['india_desk'])} 40% ({len(india_stories)})</button>
        <button class="filter-btn" onclick="filterRegion('global', this)">{html.escape(labels['global_desk'])} 60% ({len(global_stories)})</button>
      </div>
    </div>

    <section class="lead-story reveal visible">
      {lead_img}
      <div class="lead-text">
        <div class="kicker">{html.escape(labels['lead_kicker'])} &bull; {html.escape(lead['tag'])} &bull; {html.escape(lead['source'])}</div>
        <h2><a href="{html.escape(lead['link'])}" target="_blank" rel="noopener">{html.escape(lead['title'])}</a></h2>
        <p>{html.escape(lead['summary'])}</p>
        <a class="read-more" href="{html.escape(lead['link'])}" target="_blank" rel="noopener">{html.escape(labels['continue_reading'])} &rarr;</a>
      </div>
    </section>

    <section class="broadsheet-grid" id="broadsheet-grid">
      <div class="col-india" id="col-india">
        <h2 class="col-header">{html.escape(labels['india_desk'])} &bull; 40% ({len(india_stories)} {html.escape(labels['stories'])})</h2>
        {india_cards}
      </div>
      <div class="col-global" id="col-global">
        <h2 class="col-header">{html.escape(labels['global_desk'])} &bull; 60% ({len(global_stories)} {html.escape(labels['stories'])})</h2>
        <div class="global-subgrid">
          {global_cards}
        </div>
      </div>
    </section>
  </main>

  <script>
    // Interactive Three.js 3D Globe & Particle Network in Masthead
    (function() {{
      if (typeof THREE === 'undefined') return;
      const canvas = document.getElementById('three-globe');
      const wrap = canvas.parentElement;
      const scene = new THREE.Scene();
      const camera = new THREE.PerspectiveCamera(45, wrap.clientWidth / wrap.clientHeight, 0.1, 100);
      camera.position.z = 5.2;

      const renderer = new THREE.WebGLRenderer({{ canvas, alpha: true, antialias: true }});
      renderer.setSize(wrap.clientWidth, wrap.clientHeight);
      renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));

      const group = new THREE.Group();
      scene.add(group);

      const sphereGeo = new THREE.SphereGeometry(1.75, 28, 20);
      const wireMat = new THREE.MeshBasicMaterial({{ color: 0x6ea8fe, wireframe: true, transparent: true, opacity: 0.24 }});
      const globe = new THREE.Mesh(sphereGeo, wireMat);
      group.add(globe);

      const ringGeo = new THREE.TorusGeometry(2.35, 0.015, 8, 90);
      const ringMat = new THREE.MeshBasicMaterial({{ color: 0xe6b86a, transparent: true, opacity: 0.55 }});
      const ring = new THREE.Mesh(ringGeo, ringMat);
      ring.rotation.x = 1.15;
      ring.rotation.y = 0.35;
      group.add(ring);

      const starGeo = new THREE.BufferGeometry();
      const starCount = 260;
      const positions = new Float32Array(starCount * 3);
      for (let i = 0; i < starCount * 3; i++) {{
        positions[i] = (Math.random() - 0.5) * 14;
      }}
      starGeo.setAttribute('position', new THREE.BufferAttribute(positions, 3));
      const starMat = new THREE.PointsMaterial({{ color: 0xf7f3ea, size: 0.035, transparent: true, opacity: 0.7 }});
      const stars = new THREE.Points(starGeo, starMat);
      scene.add(stars);

      let mouseX = 0, mouseY = 0;
      wrap.addEventListener('mousemove', (e) => {{
        const rect = wrap.getBoundingClientRect();
        mouseX = ((e.clientX - rect.left) / rect.width - 0.5) * 0.8;
        mouseY = ((e.clientY - rect.top) / rect.height - 0.5) * 0.5;
      }});

      window.addEventListener('resize', () => {{
        camera.aspect = wrap.clientWidth / wrap.clientHeight;
        camera.updateProjectionMatrix();
        renderer.setSize(wrap.clientWidth, wrap.clientHeight);
      }});

      function animate() {{
        requestAnimationFrame(animate);
        globe.rotation.y += 0.0045;
        ring.rotation.z += 0.003;
        stars.rotation.y -= 0.0008;
        group.rotation.y += (mouseX - group.rotation.y) * 0.05;
        group.rotation.x += (mouseY - group.rotation.x) * 0.05;
        renderer.render(scene, camera);
      }}
      animate();
    }})();

    // Scroll reveal animation
    const observer = new IntersectionObserver((entries) => {{
      entries.forEach((entry) => {{
        if (entry.isIntersecting) entry.target.classList.add('visible');
      }});
    }}, {{ threshold: 0.08 }});
    document.querySelectorAll('.reveal').forEach((el) => observer.observe(el));

    // Region filter
    function filterRegion(region, btn) {{
      document.querySelectorAll('.filter-btn').forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      const colIndia = document.getElementById('col-india');
      const colGlobal = document.getElementById('col-global');
      const grid = document.getElementById('broadsheet-grid');
      if (region === 'india') {{
        colIndia.classList.remove('hidden');
        colGlobal.classList.add('hidden');
        grid.style.gridTemplateColumns = '1fr';
      }} else if (region === 'global') {{
        colIndia.classList.add('hidden');
        colGlobal.classList.remove('hidden');
        grid.style.gridTemplateColumns = '1fr';
      }} else {{
        colIndia.classList.remove('hidden');
        colGlobal.classList.remove('hidden');
        grid.style.gridTemplateColumns = window.innerWidth > 880 ? '40% 60%' : '1fr';
      }}
    }}
  </script>
</body>
</html>"""


def send_email(recipient: str, subject: str, html_body: str, attachment_path: Path) -> None:
    if not SENDER_EMAIL or not GMAIL_APP_PASSWORD:
        raise RuntimeError("GMAIL_SENDER_EMAIL and GMAIL_APP_PASSWORD must be set in .env")

    msg = MIMEMultipart("mixed")
    msg["Subject"] = subject
    msg["From"] = SENDER_EMAIL
    msg["To"] = recipient

    alt = MIMEMultipart("alternative")
    alt.attach(MIMEText(html_body, "html"))
    msg.attach(alt)

    with open(attachment_path, "rb") as f:
        part = MIMEApplication(f.read(), _subtype="html")
        part.add_header("Content-Disposition", "attachment", filename=attachment_path.name)
        msg.attach(part)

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

    # 1. Tech / AI / Space / Business / Engineering (40% India = 10, 60% Global = 15)
    tech_india, tech_global = [], []
    for _ in range(3):
        seen_tech = set()
        tech_india = fetch_stories(TECH_INDIA_FEEDS, 10, seen_tech)
        tech_global = fetch_stories(TECH_GLOBAL_FEEDS, 15, seen_tech)
        if len(tech_india) >= 8 and len(tech_global) >= 12:
            break
        time.sleep(10)

    tech_email_html = build_email_broadsheet_html(
        masthead="THE FRONTIER CHRONICLE",
        subtitle="AI &bull; Tech &bull; Space &bull; Business &bull; Engineering",
        recipient=TECH_RECIPIENT_EMAIL,
        india_stories=tech_india,
        global_stories=tech_global,
        date_str=date_str,
        accent_color="#1b4965",
    )
    tech_interactive_html = build_interactive_threejs_html(
        masthead="THE FRONTIER CHRONICLE",
        subtitle="AI &bull; Tech &bull; Space &bull; Business &bull; Engineering",
        recipient=TECH_RECIPIENT_EMAIL,
        india_stories=tech_india,
        global_stories=tech_global,
        date_str=date_str,
        accent_color="#1b4965",
    )
    tech_interactive_path = BASE_DIR / "latest_edition.html"
    tech_interactive_path.write_text(tech_interactive_html, encoding="utf-8")

    # 2. Finance & Business (40% India = 10, 60% Global = 15)
    fin_india, fin_global = [], []
    for _ in range(3):
        seen_fin = set()
        fin_india = fetch_stories(FINANCE_INDIA_FEEDS, 10, seen_fin)
        fin_global = fetch_stories(FINANCE_GLOBAL_FEEDS, 15, seen_fin)
        if len(fin_india) >= 8 and len(fin_global) >= 12:
            break
        time.sleep(10)

    fin_email_html = build_email_broadsheet_html(
        masthead="THE GLOBAL & INDIA FINANCIAL CHRONICLE",
        subtitle="Global Markets &bull; Corporate Finance &bull; Indian Economy",
        recipient=FINANCE_RECIPIENT_EMAIL,
        india_stories=fin_india,
        global_stories=fin_global,
        date_str=date_str,
        accent_color="#8b1e1e",
    )
    fin_interactive_html = build_interactive_threejs_html(
        masthead="THE GLOBAL & INDIA FINANCIAL CHRONICLE",
        subtitle="Global Markets &bull; Corporate Finance &bull; Indian Economy",
        recipient=FINANCE_RECIPIENT_EMAIL,
        india_stories=fin_india,
        global_stories=fin_global,
        date_str=date_str,
        accent_color="#8b1e1e",
    )
    fin_interactive_path = BASE_DIR / "latest_finance_edition.html"
    fin_interactive_path.write_text(fin_interactive_html, encoding="utf-8")

    # 3. Dad's Hindi Automobile & Defence Newspaper (40% India = 10, 60% Global = 15)
    dad_india, dad_global = [], []
    for _ in range(3):
        seen_dad = set()
        dad_india = fetch_stories(AUTO_DEFENCE_INDIA_FEEDS, 10, seen_dad)
        dad_global = fetch_stories(AUTO_DEFENCE_GLOBAL_FEEDS, 15, seen_dad)
        if len(dad_india) >= 6 and len(dad_global) >= 10:
            break
        time.sleep(10)

    dad_india = translate_stories_to_hindi(dad_india)
    dad_global = translate_stories_to_hindi(dad_global)
    hindi_date_str = format_hindi_date(datetime.now())

    dad_email_html = build_email_broadsheet_html(
        masthead="दैनिक ऑटो एवं रक्षा समाचार",
        subtitle="ऑटोमोबाइल उद्योग • रक्षा क्षेत्र • भारत (40%) व विश्व (60%)",
        recipient=DAD_RECIPIENT_EMAIL,
        india_stories=dad_india,
        global_stories=dad_global,
        date_str=hindi_date_str,
        accent_color="#2d5a27",
        labels=HI_LABELS,
    )
    dad_interactive_path = BASE_DIR / "latest_dad_edition.html"
    dad_interactive_path.write_text(
        build_interactive_threejs_html(
            masthead="दैनिक ऑटो एवं रक्षा समाचार",
            subtitle="ऑटोमोबाइल उद्योग • रक्षा क्षेत्र • भारत (40%) व विश्व (60%)",
            recipient=DAD_RECIPIENT_EMAIL,
            india_stories=dad_india,
            global_stories=dad_global,
            date_str=hindi_date_str,
            accent_color="#2d5a27",
            labels=HI_LABELS,
            lang="hi",
        ),
        encoding="utf-8",
    )

    logging.info(
        "Compiled Tech (India=%d, Global=%d), Finance (India=%d, Global=%d), Dad Hindi Auto/Defence (India=%d, Global=%d)",
        len(tech_india), len(tech_global), len(fin_india), len(fin_global), len(dad_india), len(dad_global),
    )

    if args.preview or not GMAIL_APP_PASSWORD or not SENDER_EMAIL:
        logging.info("Preview mode active (no emails sent).")
        return

    send_email(TECH_RECIPIENT_EMAIL, f"The Frontier Chronicle — {date_str}", tech_email_html, tech_interactive_path)
    logging.info("Sent Tech broadsheet + Three.js interactive edition to %s", TECH_RECIPIENT_EMAIL)

    send_email(FINANCE_RECIPIENT_EMAIL, f"The Global & India Financial Chronicle — {date_str}", fin_email_html, fin_interactive_path)
    logging.info("Sent Finance broadsheet + Three.js interactive edition to %s", FINANCE_RECIPIENT_EMAIL)

    send_email(DAD_RECIPIENT_EMAIL, f"दैनिक ऑटो एवं रक्षा समाचार — {hindi_date_str}", dad_email_html, dad_interactive_path)
    logging.info("Sent Dad Hindi Auto & Defence edition to %s", DAD_RECIPIENT_EMAIL)


if __name__ == "__main__":
    main()
