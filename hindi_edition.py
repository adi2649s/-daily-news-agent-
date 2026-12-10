from datetime import datetime
from typing import Dict, List, Tuple

AUTO_DEFENCE_INDIA_FEEDS: List[Tuple[str, str, str]] = [
    ("IDRW", "https://idrw.org/feed", "भारतीय रक्षा क्षेत्र"),
    ("ET Defence", "https://economictimes.indiatimes.com/news/defence/rssfeeds/46687796.cms", "भारतीय रक्षा क्षेत्र"),
    ("RushLane", "https://www.rushlane.com/feed", "भारतीय ऑटो उद्योग"),
    ("GaadiWaadi", "https://gaadiwaadi.com/feed/", "भारतीय ऑटो उद्योग"),
    ("ET Gov Defence", "https://government.economictimes.indiatimes.com/rss/Defence", "भारतीय रक्षा क्षेत्र"),
]

AUTO_DEFENCE_GLOBAL_FEEDS: List[Tuple[str, str, str]] = [
    ("Motor1", "https://www.motor1.com/rss/news/all/", "वैश्विक ऑटोमोबाइल"),
    ("InsideEVs", "https://insideevs.com/rss/news/all/", "वैश्विक ईवी व ऑटो"),
    ("Breaking Defense", "https://breakingdefense.com/feed/", "वैश्विक रक्षा क्षेत्र"),
    ("Defense News", "https://www.defensenews.com/arc/outboundfeeds/rss/", "वैश्विक रक्षा क्षेत्र"),
    ("The War Zone", "https://www.twz.com/feed", "वैश्विक रक्षा व एयरोस्पेस"),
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
    "read_time_suffix": "मिनट पढ़ें",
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
    pending: List[Tuple[int, str, int, str]] = []
    para_store: Dict[int, List[str]] = {}
    for idx, item in enumerate(translated):
        if item.get("title") and not is_mostly_devanagari(item["title"]):
            pending.append((idx, "title", 0, item["title"].replace("\n", " ")[:900]))
        full_txt = item.get("full_summary") or item.get("summary") or ""
        if full_txt and not is_mostly_devanagari(full_txt):
            paras = [p.strip() for p in full_txt.split("\n\n") if p.strip()]
            trimmed_paras: List[str] = []
            acc = 0
            for p in paras:
                if trimmed_paras and acc + len(p) > 1600:
                    break
                trimmed_paras.append(p[:900])
                acc += len(p)
            para_store[idx] = list(trimmed_paras)
            for p_idx, p_txt in enumerate(trimmed_paras):
                pending.append((idx, "para", p_idx, p_txt))

    google_tr = GoogleTranslator(source="auto", target="hi")
    mymemory_tr = MyMemoryTranslator(source="en-GB", target="hi-IN")
    google_blocked = False
    sep = "\n[[[SEP]]]\n"
    chunk: List[Tuple[int, str, int, str]] = []
    chunk_len = 0

    def apply_translation(idx: int, field: str, p_idx: int, text: str) -> None:
        if field == "title":
            translated[idx]["title"] = text
        elif field == "para":
            para_store[idx][p_idx] = text

    def flush_chunk(items: List[Tuple[int, str, int, str]]) -> None:
        nonlocal google_blocked
        if not items:
            return
        if not google_blocked:
            joined = sep.join(t for _, _, _, t in items)
            try:
                res = google_tr.translate(joined)
                if res:
                    parts = [p.strip() for p in res.split("[[[SEP]]]")]
                    if len(parts) == len(items):
                        for (idx, field, p_idx, _), part in zip(items, parts):
                            if part:
                                apply_translation(idx, field, p_idx, part)
                        return
            except Exception:
                google_blocked = True

        for idx, field, p_idx, txt in items:
            try:
                res = mymemory_tr.translate(txt[:480])
                if res:
                    apply_translation(idx, field, p_idx, res)
            except Exception:
                pass
            time.sleep(0.15)

    for entry in pending:
        txt_len = len(entry[3]) + len(sep)
        if chunk and (chunk_len + txt_len > 3600 or len(chunk) >= 8):
            flush_chunk(chunk)
            time.sleep(0.5)
            chunk = []
            chunk_len = 0
        chunk.append(entry)
        chunk_len += txt_len
    if chunk:
        flush_chunk(chunk)

    for idx, item in enumerate(translated):
        if idx in para_store and para_store[idx]:
            item["full_summary"] = "\n\n".join(para_store[idx])
        if item.get("full_summary"):
            fs = item["full_summary"].replace("\n\n", " ")
            item["summary"] = fs[:280] + ("..." if len(fs) > 280 else "")

    return translated
