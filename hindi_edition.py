from datetime import datetime
from typing import Dict, List, Tuple

AUTO_DEFENCE_INDIA_FEEDS: List[Tuple[str, str, str]] = [
    ("ET Auto", "https://auto.economictimes.indiatimes.com/rss/topstories", "भारतीय ऑटो उद्योग"),
    ("ET Auto PV", "https://auto.economictimes.indiatimes.com/rss/passenger-vehicle", "भारतीय ऑटो उद्योग"),
    ("ET Defence", "https://economictimes.indiatimes.com/news/defence/rssfeeds/46687796.cms", "भारतीय रक्षा क्षेत्र"),
    ("ET Gov Defence", "https://government.economictimes.indiatimes.com/rss/Defence", "भारतीय रक्षा क्षेत्र"),
]

AUTO_DEFENCE_GLOBAL_FEEDS: List[Tuple[str, str, str]] = [
    ("Motor1", "https://www.motor1.com/rss/news/all/", "वैश्विक ऑटोमोबाइल"),
    ("Electrek", "https://electrek.co/feed/", "वैश्विक ईवी व ऑटो"),
    ("Car and Driver", "https://www.caranddriver.com/rss/all.xml/", "वैश्विक ऑटोमोबाइल"),
    ("Autoevolution", "https://www.autoevolution.com/rss/backend.xml", "वैश्विक ऑटोमोबाइल"),
    ("SpaceNews", "https://spacenews.com/feed/", "वैश्विक रक्षा व एयरोस्पेस"),
]

HI_LABELS = {
    "date": "दिनांक",
    "coverage": "कवरेज",
    "india_short": "भारत",
    "global_short": "विश्व",
    "edition": "संस्करण",
    "stories": "समाचार",
    "interactive_note": "इंटरैक्टिव 3D संस्करण संलग्न: पूरे Three.js 3D एनिमेटेड समाचार पत्र के अनुभव के लिए संलग्न .html फ़ाइल को अपने ब्राउज़र में खोलें।",
    "lead_kicker": "प्रमुख समाचार",
    "read_more": "पूरा समाचार पढ़ें",
    "continue_reading": "आगे पढ़ें",
    "india_desk": "भारतीय समाचार",
    "global_desk": "वैश्विक समाचार",
    "all_btn": "सभी",
    "footer": "स्वचालित दैनिक सुबह 8:00 बजे समाचार पत्र",
    "prepared_for": "विशेष संस्करण",
    "quick_view": "त्वरित पूर्वावलोकन",
    "open_article": "मूल लेख खोलें",
    "published_label": "प्रकाशित",
    "by_label": "लेखक",
}


def format_hindi_date(dt: datetime) -> str:
    months = [
        "", "जनवरी", "फ़रवरी", "मार्च", "अप्रैल", "मई", "जून",
        "जुलाई", "अगस्त", "सितंबर", "अक्टूबर", "नवंबर", "दिसंबर",
    ]
    days = ["सोमवार", "मंगलवार", "बुधवार", "गुरुवार", "शुक्रवार", "शनिवार", "रविवार"]
    return f"{days[dt.weekday()]}, {dt.day} {months[dt.month]} {dt.year}"


def is_mostly_devanagari(text: str) -> bool:
    if not text:
        return False
    dev = sum(1 for ch in text if "\u0900" <= ch <= "\u097f")
    return dev > len(text) * 0.25


def translate_to_hindi(text: str) -> str:
    if not text or is_mostly_devanagari(text):
        return text
    from deep_translator import GoogleTranslator, MyMemoryTranslator
    try:
        res = GoogleTranslator(source="auto", target="hi").translate(text[:900])
        if res:
            return res
    except Exception:
        pass
    try:
        res = MyMemoryTranslator(source="en-GB", target="hi-IN").translate(text[:480])
        if res:
            return res
    except Exception:
        pass
    return text


def translate_stories_to_hindi(stories: List[Dict]) -> List[Dict]:
    import time
    from deep_translator import GoogleTranslator, MyMemoryTranslator

    translated = [dict(item) for item in stories]
    pending: List[Tuple[int, str, str]] = []
    for idx, item in enumerate(translated):
        if item.get("title") and not is_mostly_devanagari(item["title"]):
            pending.append((idx, "title", item["title"].replace("\n", " ")[:900]))
        full_txt = item.get("full_summary") or item.get("summary") or ""
        if full_txt and not is_mostly_devanagari(full_txt):
            pending.append((idx, "full_summary", full_txt.replace("\n", " ")[:900]))

    google_tr = GoogleTranslator(source="auto", target="hi")
    mymemory_tr = MyMemoryTranslator(source="en-GB", target="hi-IN")
    google_blocked = False
    sep = "\n[[[SEP]]]\n"
    chunk: List[Tuple[int, str, str]] = []
    chunk_len = 0

    def flush_chunk(items: List[Tuple[int, str, str]]) -> None:
        nonlocal google_blocked
        if not items:
            return
        if not google_blocked:
            joined = sep.join(t for _, _, t in items)
            try:
                res = google_tr.translate(joined)
                if res:
                    parts = [p.strip() for p in res.split("[[[SEP]]]")]
                    if len(parts) == len(items):
                        for (idx, field, _), part in zip(items, parts):
                            if part:
                                translated[idx][field] = part
                        return
            except Exception:
                google_blocked = True

        for idx, field, txt in items:
            try:
                res = mymemory_tr.translate(txt[:480])
                if res:
                    translated[idx][field] = res
            except Exception:
                pass
            time.sleep(0.15)

    for entry in pending:
        txt_len = len(entry[2]) + len(sep)
        if chunk and (chunk_len + txt_len > 3800 or len(chunk) >= 8):
            flush_chunk(chunk)
            time.sleep(0.5)
            chunk = []
            chunk_len = 0
        chunk.append(entry)
        chunk_len += txt_len
    if chunk:
        flush_chunk(chunk)

    for item in translated:
        if item.get("full_summary"):
            fs = item["full_summary"]
            item["summary"] = fs[:280] + ("..." if len(fs) > 280 else "")

    return translated
