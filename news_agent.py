"""
Daily Triple Newspaper Agent (Broadsheet + Three.js Interactive Edition)
- 40% India Desk (6 top stories) + 60% Global Desk (9 top stories) = 15 top headlines per edition
- Applies to ALL THREE editions:
  1. The Frontier Chronicle (English: AI, Tech, Space, Defence, Business, Engineering) -> TECH_RECIPIENT_EMAIL
  2. The Global & India Financial Chronicle (English: Finance & Business) -> FINANCE_RECIPIENT_EMAIL
  3. दैनिक ऑटो एवं रक्षा समाचार (Hindi: Automobile & Defence) -> DAD_RECIPIENT_EMAIL
- Sends an email-safe Broadsheet HTML newspaper with article images, AND attaches
  the full Three.js interactive web newspaper (.html) for browser viewing.
"""

import argparse
import calendar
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
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email.mime.application import MIMEApplication
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from html.parser import HTMLParser
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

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
    "quick_view": "Quick View",
    "open_article": "Open Original Article",
    "published_label": "Published",
    "by_label": "By",
    "read_time_suffix": "min read",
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

# --- EDITION 1: AI, TECH, SPACE, DEFENCE, BUSINESS & ENGINEERING (40% India = 6, 60% Global = 9) ---
TECH_INDIA_FEEDS: List[Tuple[str, str, str]] = [
    ("IDRW", "https://idrw.org/feed", "India Defence"),
    ("Economic Times Tech", "https://economictimes.indiatimes.com/tech/rssfeeds/13357270.cms", "India Tech & AI"),
    ("ET Defence", "https://economictimes.indiatimes.com/news/defence/rssfeeds/46687796.cms", "India Defence"),
    ("The Hindu Sci-Tech", "https://www.thehindu.com/sci-tech/technology/feeder/default.rss", "India Tech & Science"),
    ("Indian Express Tech", "https://indianexpress.com/section/technology/feed/", "India Tech"),
    ("Business Standard Tech", "https://www.business-standard.com/rss/technology-108.rss", "India Tech"),
    ("Inc42", "https://inc42.com/feed/", "India Startups & AI"),
    ("Livemint Tech", "https://www.livemint.com/rss/technology", "India Tech"),
    ("ET Gov Defence", "https://government.economictimes.indiatimes.com/rss/Defence", "India Defence"),
]

TECH_GLOBAL_FEEDS: List[Tuple[str, str, str]] = [
    ("NYT Technology", "https://rss.nytimes.com/services/xml/rss/nyt/Technology.xml", "Global Tech & AI"),
    ("BBC Technology", "https://feeds.bbci.co.uk/news/technology/rss.xml", "Global Tech"),
    ("Ars Technica", "https://feeds.arstechnica.com/arstechnica/index", "Global Tech & Space"),
    ("Ars Technica AI", "https://arstechnica.com/ai/feed/", "Artificial Intelligence"),
    ("Breaking Defense", "https://breakingdefense.com/feed/", "Global Defence"),
    ("Defense News", "https://www.defensenews.com/arc/outboundfeeds/rss/", "Global Defence"),
    ("The War Zone", "https://www.twz.com/feed", "Global Defence & Aerospace"),
    ("NYT Science", "https://rss.nytimes.com/services/xml/rss/nyt/Science.xml", "Space & Science"),
    ("Hacker News Top", "https://hnrss.org/frontpage", "Engineering & Tech"),
    ("The Verge AI", "https://www.theverge.com/rss/ai-artificial-intelligence/index.xml", "Artificial Intelligence"),
    ("MIT Tech Review", "https://www.technologyreview.com/feed/", "Artificial Intelligence"),
    ("SpaceNews", "https://spacenews.com/feed/", "Space & Aerospace"),
    ("Interesting Engineering", "https://interestingengineering.com/feed", "Engineering & Defence Tech"),
    ("IEEE Spectrum", "https://spectrum.ieee.org/feeds/feed.rss", "Engineering"),
    ("Quanta Magazine", "https://api.quantamagazine.org/feed/", "Science & AI"),
    ("CNBC Business", "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=10001147", "Global Business"),
]

# --- EDITION 2: FINANCE & BUSINESS (40% India = 6, 60% Global = 9) ---
FINANCE_INDIA_FEEDS: List[Tuple[str, str, str]] = [
    ("The Hindu Business", "https://www.thehindu.com/business/feeder/default.rss", "India Business & Economy"),
    ("Economic Times Markets", "https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms", "India Markets"),
    ("Business Standard", "https://www.business-standard.com/rss/finance-103.rss", "India Banking & RBI"),
    ("Economic Times Economy", "https://economictimes.indiatimes.com/news/economy/rssfeeds/1373380680.cms", "India Economy"),
    ("Indian Express Business", "https://indianexpress.com/section/business/feed/", "India Business"),
    ("Livemint Markets", "https://www.livemint.com/rss/markets", "India Equities"),
    ("Livemint Companies", "https://www.livemint.com/rss/companies", "India Corporate"),
]

FINANCE_GLOBAL_FEEDS: List[Tuple[str, str, str]] = [
    ("Financial Times", "https://www.ft.com/rss/home", "Global Markets"),
    ("FT Markets", "https://www.ft.com/markets?format=rss", "Global Markets"),
    ("NYT Business", "https://rss.nytimes.com/services/xml/rss/nyt/Business.xml", "Global Business"),
    ("BBC Business", "https://feeds.bbci.co.uk/news/business/rss.xml", "Global Business"),
    ("CNBC Finance", "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=10000664", "Global Finance"),
    ("CNBC World", "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=100727362", "World Markets"),
    ("CNBC Economy", "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=20910258", "Macro & Central Banks"),
    ("CNBC Investing", "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=15839069", "Global Investing"),
]

SOURCE_AUTHORITY: Dict[str, float] = {
    "NYT Technology": 14.0,
    "NYT Business": 14.0,
    "NYT Science": 12.0,
    "Financial Times": 15.0,
    "FT Markets": 14.0,
    "BBC Technology": 13.0,
    "BBC Business": 13.0,
    "Ars Technica": 12.0,
    "Ars Technica AI": 12.0,
    "Hacker News Top": 11.0,
    "Breaking Defense": 12.0,
    "Defense News": 12.0,
    "The War Zone": 11.0,
    "MIT Tech Review": 11.0,
    "SpaceNews": 10.0,
    "The Verge AI": 10.0,
    "IDRW": 13.0,
    "Economic Times Tech": 12.0,
    "ET Defence": 12.0,
    "ET Markets": 12.0,
    "ET Economy": 12.0,
    "Economic Times Economy": 12.0,
    "The Hindu Business": 12.0,
    "The Hindu Sci-Tech": 12.0,
    "Business Standard": 11.0,
    "Business Standard Tech": 11.0,
    "Indian Express Tech": 11.0,
    "Indian Express Business": 11.0,
    "Inc42": 11.0,
    "Motor1": 12.0,
    "InsideEVs": 11.0,
    "RushLane": 11.0,
    "GaadiWaadi": 10.0,
}

_LOW_SIGNAL_TITLE_RE = re.compile(
    r"("
    r"\bpromo\s*codes?\b|\bcoupon\b|\bdiscount\s*codes?\b|\bmembership\s+deals?\b|"
    r"\bblack\s+friday\b|\bcyber\s+monday\b|\bbest\b.*\bdeals\b|\bgift\s+guide\b|"
    r"\bcity\s+gold\s+prices?\b|\bgold\s+(price|rate)\s+today\b|\bsilver\s+rate\s+today\b|"
    r"\bhow\s+to\s+add\b.*\bstickers\b|\bi['’]m\s+\d+,\s+inherited\b|"
    r"\bhoroscope\b|\bwordle\b|\bcrossword\b|\bapod:\s+\d{4}\b|"
    r"\bmattress\b|\bvacuum\s+cleaner\b|\bbest\s+buy\b.*\bsale\b"
    r")",
    re.IGNORECASE,
)

_STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "but", "by", "for", "from", "has", "have",
    "how", "in", "into", "is", "it", "its", "may", "more", "new", "not", "of", "on", "or",
    "out", "over", "says", "said", "than", "that", "the", "their", "this", "to", "up",
    "us", "was", "what", "when", "why", "will", "with", "after", "amid", "says", "over",
}


def clean_html_text(raw: str) -> str:
    text = html.unescape(raw or "")
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _is_valid_image_url(url: Optional[str]) -> bool:
    if not url or not url.startswith("http"):
        return False
    lower = url.lower()
    if any(bad in lower for bad in ("youtube.com/embed", "youtu.be/", "player.vimeo.com")):
        return False
    return True


def extract_image_url(entry: Dict) -> Optional[str]:
    for key in ("media_content", "media_thumbnail"):
        media = entry.get(key)
        if isinstance(media, list) and media:
            url = media[0].get("url")
            if _is_valid_image_url(url):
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


SENT_HISTORY_FILE = BASE_DIR / "sent_history.json"


def load_sent_history(max_age_days: int = 7) -> set:
    if not SENT_HISTORY_FILE.exists():
        return set()
    cutoff = time.time() - max_age_days * 86400
    try:
        data = json.loads(SENT_HISTORY_FILE.read_text(encoding="utf-8"))
        return {k for k, ts in data.items() if isinstance(ts, (int, float)) and ts >= cutoff}
    except Exception:
        return set()


def save_sent_history(stories: List[Dict], max_age_days: int = 7) -> None:
    now = time.time()
    cutoff = now - max_age_days * 86400
    data: Dict[str, float] = {}
    if SENT_HISTORY_FILE.exists():
        try:
            raw = json.loads(SENT_HISTORY_FILE.read_text(encoding="utf-8"))
            data = {k: ts for k, ts in raw.items() if isinstance(ts, (int, float)) and ts >= cutoff}
        except Exception:
            data = {}
    for item in stories:
        link = (item.get("link") or "").strip()
        title = (item.get("title") or "").strip().lower()
        if link:
            data[link] = now
        if title:
            data[title] = now
    SENT_HISTORY_FILE.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _entry_timestamp(entry: Dict) -> float:
    pub_struct = entry.get("published_parsed") or entry.get("updated_parsed")
    if pub_struct:
        try:
            return float(calendar.timegm(pub_struct))
        except Exception:
            return 0.0
    return 0.0


def _title_tokens(title: str) -> set:
    words = re.findall(r"[a-z0-9]{3,}", (title or "").lower())
    return {w for w in words if w not in _STOPWORDS}


def _is_near_duplicate(tokens: set, seen_token_sets: List[set]) -> bool:
    if len(tokens) < 3:
        return False
    for prev in seen_token_sets:
        if not prev:
            continue
        overlap = len(tokens & prev)
        smaller = min(len(tokens), len(prev))
        if overlap >= 4 or (overlap >= 3 and smaller > 0 and overlap / smaller >= 0.48):
            return True
    return False


def _fetch_single_feed(item: Tuple[str, str, str]) -> Tuple[str, str, List[Dict]]:
    source_name, url, tag = item
    try:
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36",
                "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml;q=0.9, */*;q=0.8",
            },
        )
        with urllib.request.urlopen(req, timeout=8) as resp:
            raw = resp.read()
        parsed = feedparser.parse(raw)
        entries = sorted(parsed.entries or [], key=_entry_timestamp, reverse=True)[:15]
        return source_name, tag, entries
    except Exception as exc:
        logging.warning("Failed to fetch %s: %s", source_name, exc)
        return source_name, tag, []


def fetch_stories(
    feeds: List[Tuple[str, str, str]],
    limit: int,
    seen_titles: set,
    history_seen: Optional[set] = None,
) -> List[Dict]:
    history_seen = history_seen or set()
    now_ts = time.time()

    with ThreadPoolExecutor(max_workers=10) as pool:
        parsed_feeds = list(pool.map(_fetch_single_feed, feeds))

    candidates: List[Dict] = []
    for source_name, tag, entries in parsed_feeds:
        for entry in entries:
            title = clean_html_text(entry.get("title") or "")
            link = (entry.get("link") or "").strip()
            if not title or not link or _LOW_SIGNAL_TITLE_RE.search(title):
                continue

            ts = _entry_timestamp(entry)
            raw_summary = clean_html_text(entry.get("summary") or entry.get("description") or "")
            if source_name == "Hacker News Top" and "Comments URL:" in raw_summary:
                raw_summary = ""
            content_val = ""
            if isinstance(entry.get("content"), list) and entry["content"]:
                content_val = clean_html_text(entry["content"][0].get("value") or "")
            full_text = content_val if len(content_val) > len(raw_summary) else raw_summary
            full_summary = full_text[:1200] + ("..." if len(full_text) > 1200 else "")
            if not raw_summary:
                raw_summary = title

            pub_struct = entry.get("published_parsed") or entry.get("updated_parsed")
            if pub_struct:
                try:
                    published = time.strftime("%b %d, %Y • %I:%M %p", pub_struct)
                except Exception:
                    published = ""
            else:
                published = clean_html_text(entry.get("published") or entry.get("updated") or "")[:32]
            author = clean_html_text(entry.get("author") or "")[:60]

            img = extract_image_url(entry)
            tokens = _title_tokens(title)
            age_hours = max(0.0, (now_ts - ts) / 3600.0) if ts > 0 else 36.0
            freshness = max(0.0, 48.0 - age_hours)
            authority = SOURCE_AUTHORITY.get(source_name, 8.0)

            candidates.append({
                "source": source_name,
                "tag": tag,
                "title": title,
                "link": link,
                "summary": raw_summary[:280] + ("..." if len(raw_summary) > 280 else ""),
                "full_summary": full_summary or title,
                "published": published,
                "author": author,
                "image": img,
                "_ts": ts,
                "_age_hours": age_hours,
                "_tokens": tokens,
                "_base_score": freshness + authority + (3.0 if img else 0.0),
            })

    # Boost breaking headlines corroborated across multiple independent sources
    for cand in candidates:
        toks = cand["_tokens"]
        corroborating_sources = {cand["source"]}
        if len(toks) >= 3:
            for other in candidates:
                if other["source"] in corroborating_sources:
                    continue
                other_toks = other["_tokens"]
                overlap = len(toks & other_toks)
                smaller = min(len(toks), len(other_toks))
                if overlap >= 3 and (smaller == 0 or overlap / smaller >= 0.45):
                    corroborating_sources.add(other["source"])
        extra_sources = min(3, len(corroborating_sources) - 1)
        cand["_score"] = cand["_base_score"] + extra_sources * 14.0

    candidates.sort(key=lambda c: (c["_score"], c["_ts"]), reverse=True)

    stories: List[Dict] = []
    seen_token_sets: List[set] = [_title_tokens(t) for t in seen_titles]
    source_counts: Dict[str, int] = {}

    def _collect(skip_history: bool, max_age_hours: Optional[int], max_per_source: int) -> None:
        for cand in candidates:
            if len(stories) >= limit:
                break
            title_key = cand["title"].lower()
            if title_key in seen_titles:
                continue
            if skip_history and (cand["link"] in history_seen or title_key in history_seen):
                continue
            if max_age_hours is not None and cand["_ts"] > 0 and cand["_age_hours"] > max_age_hours:
                continue
            if source_counts.get(cand["source"], 0) >= max_per_source:
                continue
            if _is_near_duplicate(cand["_tokens"], seen_token_sets):
                continue

            seen_titles.add(title_key)
            seen_token_sets.append(cand["_tokens"])
            source_counts[cand["source"]] = source_counts.get(cand["source"], 0) + 1
            stories.append(cand)

    # Pass 1-4: fresh unseen stories with max 2 per outlet; Pass 5: relax outlet cap; Pass 6: backfill
    for age_cap in (12, 24, 48, None):
        if len(stories) < limit:
            _collect(skip_history=True, max_age_hours=age_cap, max_per_source=2)
    if len(stories) < limit:
        _collect(skip_history=True, max_age_hours=None, max_per_source=5)
    if len(stories) < limit:
        _collect(skip_history=False, max_age_hours=None, max_per_source=5)

    stories.sort(key=lambda s: (s.get("_score", 0.0), s.get("_ts", 0.0)), reverse=True)
    for s in stories:
        for k in ("_ts", "_age_hours", "_tokens", "_base_score", "_score"):
            s.pop(k, None)
    return stories


_SKIP_TAGS = {"script", "style", "noscript", "nav", "header", "footer", "aside", "form", "svg", "button"}
_BOILERPLATE_RE = re.compile(
    r"(cookie|subscribe|subscription|sign up|newsletter|all rights reserved|privacy policy|terms of use|advertisement|read more:|follow us|download the app|copyright \d{4}|catch all the .* news|also read:|most read|trending now|apod science apod)",
    re.IGNORECASE,
)


def _split_into_paragraphs(text: str, max_chars: int = 1800) -> str:
    cleaned = html.unescape(re.sub(r"<[^>]+>", " ", text or ""))
    cleaned = re.sub(r"[ \t\r\f\v]+", " ", cleaned).strip()
    raw_paras = [p.strip() for p in re.split(r"\n{2,}", cleaned) if len(p.strip()) >= 50]
    if len(raw_paras) >= 2:
        out: List[str] = []
        total = 0
        for p in raw_paras:
            if len(out) >= 5 or (out and total + len(p) > max_chars):
                break
            out.append(p)
            total += len(p)
        return "\n\n".join(out)

    # Single long block (common in JSON-LD articleBody): group every 2-3 sentences into paragraphs
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"'“])", cleaned) if s.strip()]
    if len(sentences) <= 2:
        return cleaned[:max_chars]

    out = []
    buf: List[str] = []
    total = 0
    for s in sentences:
        if total + len(s) > max_chars and out:
            break
        buf.append(s)
        total += len(s)
        if len(buf) >= 2 and sum(len(x) for x in buf) >= 220:
            out.append(" ".join(buf))
            buf = []
            if len(out) >= 5:
                break
    if buf and len(out) < 5:
        out.append(" ".join(buf))
    return "\n\n".join(out)


def _extract_jsonld_article_body(raw_html: str) -> Optional[str]:
    blocks = re.findall(r"<script[^>]+application/ld\+json[^>]*>(.*?)</script>", raw_html, re.IGNORECASE | re.DOTALL)
    for block in blocks:
        try:
            data = json.loads(block.strip())
        except Exception:
            continue
        stack = [data]
        while stack:
            node = stack.pop(0)
            if isinstance(node, list):
                stack.extend(node)
            elif isinstance(node, dict):
                body = node.get("articleBody")
                if isinstance(body, str) and len(body.strip()) >= 220:
                    return body.strip()
                if "@graph" in node and isinstance(node["@graph"], list):
                    stack.extend(node["@graph"])
    return None


class _ArticleParagraphParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self._skip_depth = 0
        self._main_depth = 0
        self._in_p = False
        self._p_in_main = False
        self._buf: List[str] = []
        self.paragraphs: List[Tuple[bool, str]] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        t = tag.lower()
        if t in _SKIP_TAGS:
            self._skip_depth += 1
            return
        if t in ("article", "main"):
            self._main_depth += 1
        if t == "p" and self._skip_depth == 0:
            self._in_p = True
            self._p_in_main = self._main_depth > 0
            self._buf = []

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in _SKIP_TAGS and self._skip_depth > 0:
            self._skip_depth -= 1
            return
        if t in ("article", "main") and self._main_depth > 0:
            self._main_depth -= 1
        if t == "p" and self._in_p:
            text = re.sub(r"\s+", " ", "".join(self._buf)).strip()
            if text:
                self.paragraphs.append((self._p_in_main, text))
            self._in_p = False
            self._buf = []

    def handle_data(self, data: str) -> None:
        if self._in_p and self._skip_depth == 0:
            self._buf.append(data)


def _extract_og_image(raw_html: str, page_url: str) -> Optional[str]:
    for pattern in (
        r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)["\']',
        r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:image["\']',
        r'<meta[^>]+name=["\']twitter:image["\'][^>]+content=["\']([^"\']+)["\']',
    ):
        m = re.search(pattern, raw_html, re.IGNORECASE)
        if m:
            cand = html.unescape(m.group(1).strip())
            if cand.startswith("//"):
                cand = "https:" + cand
            elif cand.startswith("/"):
                cand = urllib.parse.urljoin(page_url, cand)
            if cand.startswith("http"):
                return cand
    return None


def fetch_article_detail_and_image(url: str, fallback: str) -> Tuple[str, Optional[str]]:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=6) as resp:
            ctype = resp.headers.get("Content-Type", "")
            if "html" not in ctype.lower() and ctype:
                return fallback, None
            charset = resp.headers.get_content_charset() or "utf-8"
            raw_html = resp.read(512_000).decode(charset, errors="replace")
    except Exception:
        return fallback, None

    og_img = _extract_og_image(raw_html, url)

    ld_body = _extract_jsonld_article_body(raw_html)
    if ld_body:
        formatted = _split_into_paragraphs(ld_body)
        if len(formatted) >= max(220, len(fallback)):
            return formatted, og_img

    parser = _ArticleParagraphParser()
    try:
        parser.feed(raw_html)
    except Exception:
        return fallback, og_img

    def filter_paras(items: List[str]) -> List[str]:
        kept: List[str] = []
        seen: set = set()
        for p in items:
            if len(p) < 65 or _BOILERPLATE_RE.search(p):
                continue
            if not re.search(r'[.!?…”’"\'\u0964]$', p):
                continue
            key = p[:80].lower()
            if key in seen:
                continue
            seen.add(key)
            kept.append(p)
        return kept

    main_paras = filter_paras([txt for in_main, txt in parser.paragraphs if in_main])
    chosen = main_paras if len(main_paras) >= 2 else filter_paras([txt for _, txt in parser.paragraphs])
    if not chosen:
        return fallback, og_img

    out: List[str] = []
    total_len = 0
    for p in chosen:
        if len(out) >= 5 or (out and total_len + len(p) > 1800):
            break
        out.append(p)
        total_len += len(p)

    joined = "\n\n".join(out)
    if len(joined) < max(200, len(fallback)):
        return fallback, og_img
    return joined, og_img


def fetch_article_detail(url: str, fallback: str) -> str:
    detail, _ = fetch_article_detail_and_image(url, fallback)
    return detail


def enrich_stories_with_details(stories: List[Dict]) -> None:
    if not stories:
        return

    def _enrich(item: Dict) -> None:
        fallback = item.get("full_summary") or item.get("summary") or ""
        detail, og_img = fetch_article_detail_and_image(item["link"], fallback)
        item["full_summary"] = detail
        item["read_time"] = max(1, round(len(detail.split()) / 180))
        if not item.get("image") and og_img:
            item["image"] = og_img

    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(_enrich, stories))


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

    def story_payload(item: Dict, region: str) -> str:
        desk_label = labels["india_desk"] if region == "india" else labels["global_desk"]
        return html.escape(json.dumps({
            "title": item["title"],
            "summary": item["summary"],
            "full_summary": item.get("full_summary") or item["summary"],
            "source": item["source"],
            "tag": item["tag"],
            "desk": desk_label,
            "published": item.get("published") or "",
            "author": item.get("author") or "",
            "read_time": item.get("read_time") or 1,
            "link": item["link"],
            "image": item.get("image") or "",
        }, ensure_ascii=False))

    def interactive_card(item: Dict, region: str, idx: int) -> str:
        img_tag = ""
        if item.get("image"):
            img_tag = f'<div class="img-wrap"><img class="story-img" src="{html.escape(item["image"])}" alt="" loading="lazy" referrerpolicy="no-referrer" onerror="var w=this.parentElement;if(w)w.style.display=\'none\';" /></div>'
        payload = story_payload(item, region)
        delay = min(idx * 55, 360)
        return f"""
        <article class="news-card reveal" data-region="{region}" data-story="{payload}" style="transition-delay:{delay}ms">
          {img_tag}
          <div class="kicker">{html.escape(item['tag'])} &bull; {html.escape(item['source'])}</div>
          <h3><a href="{html.escape(item['link'])}" target="_blank" rel="noopener">{html.escape(item['title'])}</a></h3>
          <p>{html.escape(item['summary'])}</p>
          <div class="card-actions">
            <button type="button" class="quick-btn" onclick="openStoryModal(this)">{html.escape(labels['quick_view'])}</button>
            <a class="read-more" href="{html.escape(item['link'])}" target="_blank" rel="noopener">{html.escape(labels['read_more'])} &rarr;</a>
          </div>
        </article>
        """

    india_cards = "".join(interactive_card(s, "india", i) for i, s in enumerate(india_stories))
    global_cards = "".join(interactive_card(s, "global", i) for i, s in enumerate(other_global))
    lead_region = "global" if global_stories else "india"
    lead_payload = story_payload(lead, lead_region)
    lead_img = f'<div class="lead-img-wrap"><img class="lead-img" src="{html.escape(lead["image"])}" alt="" referrerpolicy="no-referrer" onerror="var w=this.parentElement;if(w)w.style.display=\'none\';" /></div>' if lead.get("image") else ""

    return f"""<!DOCTYPE html>
<html lang="{html.escape(lang)}">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>{html.escape(masthead)} — {html.escape(date_str)}</title>
<script src="https://cdnjs.cloudflare.com/ajax/libs/three.js/r128/three.min.js"></script>
<style>
  :root {{
    --paper: #f8f4ec;
    --paper-deep: #efe8da;
    --ink: #161513;
    --muted: #5c5449;
    --rule: #d5cbb9;
    --accent: {accent_color};
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    background: #e2dacb;
    color: var(--ink);
    font-family: Georgia, "Noto Sans Devanagari", "Times New Roman", serif;
    -webkit-font-smoothing: antialiased;
  }}
  #read-progress {{
    position: fixed;
    top: 0;
    left: 0;
    height: 3px;
    width: 0%;
    background: var(--accent);
    z-index: 100;
    transition: width 0.08s linear;
  }}
  .hero-canvas-wrap {{
    position: relative;
    height: 245px;
    background: radial-gradient(circle at 50% 45%, #1c2430 0%, #0d1117 100%);
    overflow: hidden;
    border-bottom: 4px solid var(--accent);
    cursor: grab;
  }}
  .hero-canvas-wrap:active {{ cursor: grabbing; }}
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
    text-shadow: 0 2px 18px rgba(0,0,0,0.85);
  }}
  .masthead-overlay .sub {{
    font-family: Arial, sans-serif;
    font-size: 11px;
    letter-spacing: 2.8px;
    text-transform: uppercase;
    color: #d6cfc2;
  }}
  .masthead-overlay h1 {{
    margin: 8px 0 6px;
    font-size: clamp(24px, 4vw, 44px);
    letter-spacing: 1.4px;
  }}
  .masthead-overlay .meta {{
    font-size: 13px;
    font-style: italic;
    color: #e6dfd2;
  }}
  .paper-sheet {{
    max-width: 1200px;
    margin: -22px auto 48px;
    position: relative;
    z-index: 3;
    background: var(--paper);
    border: 1px solid #2b2723;
    box-shadow: 0 22px 54px rgba(0,0,0,0.18);
    padding: 22px 30px 40px;
  }}
  .edition-bar {{
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: center;
    gap: 12px;
    border-top: 2px solid var(--ink);
    border-bottom: 1px solid var(--rule);
    padding: 12px 0;
    margin-bottom: 24px;
    font-family: Arial, sans-serif;
    font-size: 12px;
  }}
  .filter-bar {{
    display: flex;
    gap: 6px;
    flex-wrap: wrap;
  }}
  .filter-btn {{
    border: 1px solid var(--rule);
    background: transparent;
    color: var(--ink);
    padding: 6px 13px;
    border-radius: 999px;
    font-family: Arial, sans-serif;
    font-size: 11px;
    font-weight: bold;
    letter-spacing: 0.6px;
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
    grid-template-columns: 1.12fr 1fr;
    gap: 26px;
    padding-bottom: 24px;
    margin-bottom: 26px;
    border-bottom: 3px double var(--ink);
    align-items: center;
  }}
  .lead-img-wrap {{
    overflow: hidden;
    border: 1px solid var(--rule);
  }}
  .lead-img {{
    width: 100%;
    max-height: 310px;
    object-fit: cover;
    display: block;
    transition: transform 0.5s ease;
  }}
  .lead-story:hover .lead-img {{ transform: scale(1.02); }}
  .lead-text h2 {{
    font-size: 27px;
    line-height: 1.2;
    margin: 8px 0 12px;
  }}
  .lead-text h2 a {{ color: var(--ink); text-decoration: none; }}
  .lead-text h2 a:hover {{ color: var(--accent); }}
  .lead-text p {{
    font-size: 15px;
    line-height: 1.62;
    color: #2b2926;
  }}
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
    gap: 26px;
  }}
  .col-india {{
    border-right: 1px solid var(--rule);
    padding-right: 24px;
  }}
  .col-header {{
    font-family: Arial, sans-serif;
    font-size: 11px;
    letter-spacing: 1.6px;
    text-transform: uppercase;
    color: #fff;
    background: var(--accent);
    padding: 8px 12px;
    margin: 0 0 18px;
  }}
  .col-global .col-header {{ background: #1d1c1a; }}
  .global-subgrid {{
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 20px;
  }}
  .news-card {{
    background: #fcfaf5;
    border: 1px solid #e7dfd0;
    padding: 14px;
    margin-bottom: 14px;
    transition: transform 0.3s cubic-bezier(.22,.61,.36,1), box-shadow 0.3s ease, border-color 0.3s ease;
  }}
  .news-card:hover {{
    transform: translateY(-4px);
    box-shadow: 0 10px 24px rgba(0,0,0,0.08);
    border-color: var(--accent);
  }}
  .img-wrap {{
    overflow: hidden;
    margin-bottom: 10px;
    border: 1px solid var(--rule);
  }}
  .story-img {{
    width: 100%;
    height: 152px;
    object-fit: cover;
    display: block;
    transition: transform 0.45s ease;
  }}
  .news-card:hover .story-img {{ transform: scale(1.04); }}
  .kicker {{
    font-family: Arial, sans-serif;
    font-size: 10px;
    font-weight: bold;
    letter-spacing: 1px;
    text-transform: uppercase;
    color: var(--accent);
  }}
  .news-card h3 {{
    margin: 6px 0 8px;
    font-size: 16.5px;
    line-height: 1.3;
  }}
  .news-card h3 a {{ color: var(--ink); text-decoration: none; }}
  .news-card h3 a:hover {{ color: var(--accent); }}
  .news-card p {{
    margin: 0 0 12px;
    font-size: 13.5px;
    line-height: 1.52;
    color: #32302c;
  }}
  .card-actions {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 8px;
    padding-top: 8px;
    border-top: 1px solid #ece5d8;
  }}
  .quick-btn {{
    border: 1px solid var(--rule);
    background: var(--paper-deep);
    color: var(--ink);
    font-family: Arial, sans-serif;
    font-size: 10.5px;
    font-weight: bold;
    padding: 4px 10px;
    border-radius: 999px;
    cursor: pointer;
    transition: all 0.2s ease;
  }}
  .quick-btn:hover {{
    background: var(--accent);
    border-color: var(--accent);
    color: #fff;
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
    transform: translateY(16px);
    transition: opacity 0.55s ease, transform 0.55s ease;
  }}
  .reveal.visible {{
    opacity: 1;
    transform: translateY(0);
  }}
  .hidden {{ display: none !important; }}
  .modal-backdrop {{
    position: fixed;
    inset: 0;
    background: rgba(12, 14, 18, 0.72);
    backdrop-filter: blur(4px);
    display: none;
    align-items: center;
    justify-content: center;
    z-index: 200;
    padding: 20px;
  }}
  .modal-backdrop.open {{ display: flex; }}
  .modal-card {{
    background: var(--paper);
    max-width: 680px;
    width: 100%;
    max-height: 88vh;
    display: flex;
    flex-direction: column;
    border: 2px solid #222;
    box-shadow: 0 24px 60px rgba(0,0,0,0.4);
    overflow: hidden;
    animation: modalIn 0.22s ease;
  }}
  @keyframes modalIn {{
    from {{ opacity: 0; transform: scale(0.96) translateY(10px); }}
    to {{ opacity: 1; transform: scale(1) translateY(0); }}
  }}
  .modal-img {{
    width: 100%;
    max-height: 250px;
    object-fit: cover;
    display: block;
    flex-shrink: 0;
  }}
  .modal-body {{ padding: 22px 24px; overflow-y: auto; }}
  .modal-body h2 {{ margin: 8px 0 10px; font-size: 22px; line-height: 1.25; }}
  .modal-meta {{
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    margin: 0 0 14px;
    font-family: Arial, sans-serif;
    font-size: 11px;
    color: var(--muted);
  }}
  .meta-pill {{
    background: var(--paper-deep);
    border: 1px solid var(--rule);
    padding: 3px 9px;
    border-radius: 999px;
  }}
  .modal-body p, .modal-summary p {{ font-size: 15px; line-height: 1.72; color: #2b2926; margin: 0 0 12px; }}
  .modal-summary p:last-child {{ margin-bottom: 18px; }}
  .modal-footer {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    border-top: 1px solid var(--rule);
    padding-top: 14px;
    font-family: Arial, sans-serif;
  }}
  .btn-primary {{
    background: var(--accent);
    color: #fff;
    text-decoration: none;
    padding: 9px 16px;
    font-size: 12px;
    font-weight: bold;
    border-radius: 999px;
  }}
  .btn-close {{
    background: transparent;
    border: 1px solid var(--rule);
    color: var(--ink);
    padding: 8px 14px;
    font-size: 12px;
    border-radius: 999px;
    cursor: pointer;
  }}
  @media (max-width: 880px) {{
    .lead-story, .broadsheet-grid, .global-subgrid {{ grid-template-columns: 1fr; }}
    .col-india {{ border-right: none; padding-right: 0; }}
  }}
</style>
</head>
<body>
  <div id="read-progress"></div>
  <header class="hero-canvas-wrap" id="hero-wrap">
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

    <section class="lead-story reveal visible" id="lead-story" data-story="{lead_payload}">
      {lead_img}
      <div class="lead-text">
        <div class="kicker">{html.escape(labels['lead_kicker'])} &bull; {html.escape(lead['tag'])} &bull; {html.escape(lead['source'])}</div>
        <h2><a href="{html.escape(lead['link'])}" target="_blank" rel="noopener">{html.escape(lead['title'])}</a></h2>
        <p>{html.escape(lead['summary'])}</p>
        <div class="card-actions">
          <button type="button" class="quick-btn" onclick="openStoryModal(this)">{html.escape(labels['quick_view'])}</button>
          <a class="read-more" href="{html.escape(lead['link'])}" target="_blank" rel="noopener">{html.escape(labels['continue_reading'])} &rarr;</a>
        </div>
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

  <div class="modal-backdrop" id="story-modal" onclick="if(event.target===this) closeStoryModal()">
    <div class="modal-card">
      <img class="modal-img hidden" id="modal-img" src="" alt="" />
      <div class="modal-body">
        <div class="kicker" id="modal-kicker"></div>
        <h2 id="modal-title"></h2>
        <div class="modal-meta" id="modal-meta"></div>
        <div class="modal-summary" id="modal-summary"></div>
        <div class="modal-footer">
          <button type="button" class="btn-close" onclick="closeStoryModal()">&times;</button>
          <a class="btn-primary" id="modal-link" href="#" target="_blank" rel="noopener">{html.escape(labels['open_article'])} &rarr;</a>
        </div>
      </div>
    </div>
  </div>

  <script>
    let globePulse = 0;
    let targetTiltX = 0, targetTiltY = 0;

    // Interactive Three.js 3D Globe, Orbital Satellites & Dynamic Network
    (function() {{
      if (typeof THREE === 'undefined') return;
      const canvas = document.getElementById('three-globe');
      const wrap = document.getElementById('hero-wrap');
      const scene = new THREE.Scene();
      const camera = new THREE.PerspectiveCamera(45, wrap.clientWidth / wrap.clientHeight, 0.1, 100);
      camera.position.z = 5.3;

      const renderer = new THREE.WebGLRenderer({{ canvas, alpha: true, antialias: true }});
      renderer.setSize(wrap.clientWidth, wrap.clientHeight);
      renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));

      const group = new THREE.Group();
      scene.add(group);

      const sphereGeo = new THREE.SphereGeometry(1.72, 32, 24);
      const wireMat = new THREE.MeshBasicMaterial({{ color: 0x7ab8ff, wireframe: true, transparent: true, opacity: 0.24 }});
      const globe = new THREE.Mesh(sphereGeo, wireMat);
      group.add(globe);

      const coreGeo = new THREE.SphereGeometry(1.45, 24, 18);
      const coreMat = new THREE.MeshBasicMaterial({{ color: 0x1e3a5f, transparent: true, opacity: 0.28 }});
      group.add(new THREE.Mesh(coreGeo, coreMat));

      const ring1 = new THREE.Mesh(
        new THREE.TorusGeometry(2.25, 0.015, 8, 96),
        new THREE.MeshBasicMaterial({{ color: 0xe6b86a, transparent: true, opacity: 0.62 }})
      );
      ring1.rotation.x = 1.15;
      ring1.rotation.y = 0.35;
      group.add(ring1);

      const ring2 = new THREE.Mesh(
        new THREE.TorusGeometry(2.55, 0.01, 8, 96),
        new THREE.MeshBasicMaterial({{ color: 0x6ea8fe, transparent: true, opacity: 0.38 }})
      );
      ring2.rotation.x = -0.95;
      ring2.rotation.y = -0.45;
      group.add(ring2);

      // Orbiting dispatch nodes + connecting beams
      const nodeCount = 12;
      const nodes = [];
      const nodeGeo = new THREE.SphereGeometry(0.055, 12, 12);
      const nodeMat = new THREE.MeshBasicMaterial({{ color: 0xf7d08a }});
      for (let i = 0; i < nodeCount; i++) {{
        const m = new THREE.Mesh(nodeGeo, nodeMat);
        const angle = (i / nodeCount) * Math.PI * 2;
        const radius = 2.1 + (i % 3) * 0.24;
        m.userData = {{ angle, radius, speed: 0.005 + (i % 4) * 0.002, yAmp: 0.55 + (i % 3) * 0.25 }};
        group.add(m);
        nodes.push(m);
      }}

      const lineGeo = new THREE.BufferGeometry();
      const linePos = new Float32Array(nodeCount * 6);
      lineGeo.setAttribute('position', new THREE.BufferAttribute(linePos, 3));
      const lineMat = new THREE.LineBasicMaterial({{ color: 0x8cc2ff, transparent: true, opacity: 0.28 }});
      const lines = new THREE.LineSegments(lineGeo, lineMat);
      group.add(lines);

      const starGeo = new THREE.BufferGeometry();
      const starCount = 300;
      const positions = new Float32Array(starCount * 3);
      for (let i = 0; i < starCount * 3; i++) positions[i] = (Math.random() - 0.5) * 15;
      starGeo.setAttribute('position', new THREE.BufferAttribute(positions, 3));
      const stars = new THREE.Points(starGeo, new THREE.PointsMaterial({{ color: 0xf7f3ea, size: 0.035, transparent: true, opacity: 0.65 }}));
      scene.add(stars);

      let mouseX = 0, mouseY = 0;
      wrap.addEventListener('mousemove', (e) => {{
        const rect = wrap.getBoundingClientRect();
        mouseX = ((e.clientX - rect.left) / rect.width - 0.5) * 0.9;
        mouseY = ((e.clientY - rect.top) / rect.height - 0.5) * 0.5;
      }});
      wrap.addEventListener('click', () => {{ globePulse = 1.0; }});

      window.addEventListener('resize', () => {{
        camera.aspect = wrap.clientWidth / wrap.clientHeight;
        camera.updateProjectionMatrix();
        renderer.setSize(wrap.clientWidth, wrap.clientHeight);
      }});

      function animate() {{
        requestAnimationFrame(animate);
        const boost = 1 + globePulse * 2.5;
        globePulse *= 0.94;
        globe.rotation.y += 0.004 * boost;
        ring1.rotation.z += 0.003 * boost;
        ring2.rotation.z -= 0.0022 * boost;
        stars.rotation.y -= 0.0007;

        const posAttr = lineGeo.attributes.position;
        for (let i = 0; i < nodes.length; i++) {{
          const u = nodes[i].userData;
          u.angle += u.speed * boost;
          const x = Math.cos(u.angle) * u.radius;
          const z = Math.sin(u.angle) * u.radius;
          const y = Math.sin(u.angle * 2) * u.yAmp;
          nodes[i].position.set(x, y, z);
          const next = nodes[(i + 1) % nodes.length].position;
          posAttr.setXYZ(i * 2, x, y, z);
          posAttr.setXYZ(i * 2 + 1, next.x, next.y, next.z);
        }}
        posAttr.needsUpdate = true;

        const s = 1 + globePulse * 0.08;
        group.scale.set(s, s, s);
        group.rotation.y += (mouseX + targetTiltY - group.rotation.y) * 0.06;
        group.rotation.x += (mouseY + targetTiltX - group.rotation.x) * 0.06;
        renderer.render(scene, camera);
      }}
      animate();
    }})();

    // Reading progress bar
    window.addEventListener('scroll', () => {{
      const doc = document.documentElement;
      const scrolled = (doc.scrollTop / (doc.scrollHeight - doc.clientHeight || 1)) * 100;
      document.getElementById('read-progress').style.width = scrolled + '%';
    }});

    // Scroll reveal animation
    const observer = new IntersectionObserver((entries) => {{
      entries.forEach((entry) => {{
        if (entry.isIntersecting) entry.target.classList.add('visible');
      }});
    }}, {{ threshold: 0.06 }});
    document.querySelectorAll('.reveal').forEach((el) => observer.observe(el));

    function filterRegion(region, btn) {{
      document.querySelectorAll('.filter-btn').forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      globePulse = 0.85;
      targetTiltY = region === 'india' ? -0.45 : region === 'global' ? 0.45 : 0;

      const colIndia = document.getElementById('col-india');
      const colGlobal = document.getElementById('col-global');
      const grid = document.getElementById('broadsheet-grid');
      const lead = document.getElementById('lead-story');

      if (region === 'india') {{
        colIndia.classList.remove('hidden');
        colGlobal.classList.add('hidden');
        lead.classList.add('hidden');
        grid.style.gridTemplateColumns = '1fr';
      }} else if (region === 'global') {{
        colIndia.classList.add('hidden');
        colGlobal.classList.remove('hidden');
        lead.classList.remove('hidden');
        grid.style.gridTemplateColumns = '1fr';
      }} else {{
        colIndia.classList.remove('hidden');
        colGlobal.classList.remove('hidden');
        lead.classList.remove('hidden');
        grid.style.gridTemplateColumns = window.innerWidth > 880 ? '40% 60%' : '1fr';
      }}
    }}

    function openStoryModal(btn) {{
      const card = btn.closest('[data-story]');
      const data = JSON.parse(card.getAttribute('data-story'));
      const modalImg = document.getElementById('modal-img');
      if (data.image) {{
        modalImg.src = data.image;
        modalImg.classList.remove('hidden');
      }} else {{
        modalImg.classList.add('hidden');
      }}
      document.getElementById('modal-kicker').textContent = data.tag + ' • ' + data.source;
      document.getElementById('modal-title').textContent = data.title;

      const metaEl = document.getElementById('modal-meta');
      metaEl.innerHTML = '';
      const pills = [data.desk, data.source];
      if (data.read_time) pills.push(data.read_time + ' {html.escape(labels['read_time_suffix'])}');
      if (data.published) pills.push('{html.escape(labels['published_label'])}: ' + data.published);
      if (data.author) pills.push('{html.escape(labels['by_label'])}: ' + data.author);
      pills.filter(Boolean).forEach((text) => {{
        const span = document.createElement('span');
        span.className = 'meta-pill';
        span.textContent = text;
        metaEl.appendChild(span);
      }});

      const summaryEl = document.getElementById('modal-summary');
      summaryEl.innerHTML = '';
      const fullText = data.full_summary || data.summary || '';
      fullText.split(/\\n{{2,}}/).filter(Boolean).forEach((para) => {{
        const p = document.createElement('p');
        p.textContent = para.trim();
        summaryEl.appendChild(p);
      }});
      document.getElementById('modal-link').href = data.link;
      document.getElementById('story-modal').classList.add('open');
    }}

    function closeStoryModal() {{
      document.getElementById('story-modal').classList.remove('open');
    }}

    document.addEventListener('keydown', (e) => {{ if (e.key === 'Escape') closeStoryModal(); }});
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
    parser = argparse.ArgumentParser(description="Run Daily Triple Newspaper Agent")
    parser.add_argument("--preview", action="store_true", help="Generate HTML locally without sending email")
    args = parser.parse_args()

    if not args.preview and (not SENDER_EMAIL or not GMAIL_APP_PASSWORD):
        raise RuntimeError("GMAIL_SENDER_EMAIL and GMAIL_APP_PASSWORD must be set for email delivery")

    try:
        now_ist = datetime.now(ZoneInfo("Asia/Kolkata"))
    except Exception:
        now_ist = datetime.now(timezone(timedelta(hours=5, minutes=30)))

    date_str = now_ist.strftime("%A, %B %d, %Y")
    history_seen = load_sent_history()

    tech_india, tech_global = [], []
    tech_interactive_path = BASE_DIR / "latest_edition.html"
    for _ in range(3):
        seen_tech = set()
        tech_india = fetch_stories(TECH_INDIA_FEEDS, 6, seen_tech, history_seen=history_seen)
        tech_global = fetch_stories(TECH_GLOBAL_FEEDS, 9, seen_tech, history_seen=history_seen)
        if len(tech_india) >= 5 and len(tech_global) >= 8:
            break
        time.sleep(10)
    enrich_stories_with_details(tech_india + tech_global)
    tech_interactive_path.write_text(
        build_interactive_threejs_html(
            masthead="THE FRONTIER CHRONICLE",
            subtitle="AI • Tech • Space • Defence • Business • Engineering",
            recipient=TECH_RECIPIENT_EMAIL,
            india_stories=tech_india,
            global_stories=tech_global,
            date_str=date_str,
            accent_color="#1b4965",
        ),
        encoding="utf-8",
    )

    fin_india, fin_global = [], []
    fin_interactive_path = BASE_DIR / "latest_finance_edition.html"
    for _ in range(3):
        seen_fin = set()
        fin_india = fetch_stories(FINANCE_INDIA_FEEDS, 6, seen_fin, history_seen=history_seen)
        fin_global = fetch_stories(FINANCE_GLOBAL_FEEDS, 9, seen_fin, history_seen=history_seen)
        if len(fin_india) >= 5 and len(fin_global) >= 8:
            break
        time.sleep(10)
    enrich_stories_with_details(fin_india + fin_global)
    fin_interactive_path.write_text(
        build_interactive_threejs_html(
            masthead="THE GLOBAL & INDIA FINANCIAL CHRONICLE",
            subtitle="Global Markets • Corporate Finance • Indian Economy",
            recipient=FINANCE_RECIPIENT_EMAIL,
            india_stories=fin_india,
            global_stories=fin_global,
            date_str=date_str,
            accent_color="#8b1e1e",
        ),
        encoding="utf-8",
    )

    dad_india, dad_global = [], []
    hindi_date_str = format_hindi_date(now_ist)
    dad_interactive_path = BASE_DIR / "latest_dad_edition.html"
    for _ in range(3):
        seen_dad = set()
        dad_india = fetch_stories(AUTO_DEFENCE_INDIA_FEEDS, 6, seen_dad, history_seen=history_seen)
        dad_global = fetch_stories(AUTO_DEFENCE_GLOBAL_FEEDS, 9, seen_dad, history_seen=history_seen)
        if len(dad_india) >= 5 and len(dad_global) >= 8:
            break
        time.sleep(10)

    enrich_stories_with_details(dad_india + dad_global)
    dad_india = translate_stories_to_hindi(dad_india)
    dad_global = translate_stories_to_hindi(dad_global)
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

    if args.preview:
        logging.info("Preview mode active (no emails sent).")
        return

    tech_email_html = build_email_broadsheet_html(
        masthead="THE FRONTIER CHRONICLE",
        subtitle="AI • Tech • Space • Defence • Business • Engineering",
        recipient=TECH_RECIPIENT_EMAIL,
        india_stories=tech_india,
        global_stories=tech_global,
        date_str=date_str,
        accent_color="#1b4965",
    )
    send_email(TECH_RECIPIENT_EMAIL, f"The Frontier Chronicle — {date_str}", tech_email_html, tech_interactive_path)
    logging.info("Sent Tech broadsheet + Three.js interactive edition to %s", TECH_RECIPIENT_EMAIL)

    fin_email_html = build_email_broadsheet_html(
        masthead="THE GLOBAL & INDIA FINANCIAL CHRONICLE",
        subtitle="Global Markets • Corporate Finance • Indian Economy",
        recipient=FINANCE_RECIPIENT_EMAIL,
        india_stories=fin_india,
        global_stories=fin_global,
        date_str=date_str,
        accent_color="#8b1e1e",
    )
    send_email(FINANCE_RECIPIENT_EMAIL, f"The Global & India Financial Chronicle — {date_str}", fin_email_html, fin_interactive_path)
    logging.info("Sent Finance broadsheet + Three.js interactive edition to %s", FINANCE_RECIPIENT_EMAIL)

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
    send_email(DAD_RECIPIENT_EMAIL, f"दैनिक ऑटो एवं रक्षा समाचार — {hindi_date_str}", dad_email_html, dad_interactive_path)
    logging.info("Sent Dad Hindi Auto & Defence edition to %s", DAD_RECIPIENT_EMAIL)

    save_sent_history(tech_india + tech_global + fin_india + fin_global + dad_india + dad_global)


if __name__ == "__main__":
    main()
