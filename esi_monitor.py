#!/usr/bin/env python3
"""مراقب أخبار ESI: يكتشف المنشورات الجديدة فقط ويرسلها عبر Telegram.

المتغيرات البيئية المطلوبة:
  TELEGRAM_BOT_TOKEN  توكن البوت من @BotFather
  TELEGRAM_CHAT_ID    معرّف محادثتك مع البوت
التبعيات: pip install requests beautifulsoup4 lxml
"""
import json, os, re, sys, html
from datetime import datetime
from zoneinfo import ZoneInfo
from urllib.parse import unquote

import requests
from bs4 import BeautifulSoup

CATEGORY = "https://www.esi.dz/ar/category/%d8%a3%d8%ae%d8%a8%d9%80%d9%80%d8%a7%d8%b1-%d8%a7%d9%84%d9%85%d8%af%d8%b1%d8%b3%d8%a9/"
FEED = CATEGORY + "feed/"
STATE = os.environ.get("ESI_STATE", "seen.json")
LOG = os.environ.get("ESI_LOG", "monitor.log")
TZ = ZoneInfo("Africa/Algiers")
HEADERS = {"User-Agent": "Mozilla/5.0 (ESI-news-monitor)"}


def log(msg):
    line = f"{datetime.now(TZ):%Y-%m-%d %H:%M:%S} {msg}"
    print(line)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def norm(url):
    """رابط موحّد (بدون ترميز أو شرطة أخيرة) لمنع التكرار."""
    return unquote(url).rstrip("/")


def clean(text, n=300):
    text = re.sub(r"\s+", " ", BeautifulSoup(text or "", "lxml").get_text(" ")).strip()
    return text[: n - 1] + "…" if len(text) > n else text


def from_feed():
    r = requests.get(FEED, headers=HEADERS, timeout=30)
    r.raise_for_status()
    soup = BeautifulSoup(r.content, "xml")
    items = []
    for it in soup.find_all("item"):
        items.append({
            "title": clean(it.title.text, 200),
            "url": it.link.text.strip(),
            "date": it.pubDate.text.strip() if it.pubDate else "",
            "summary": clean(it.description.text if it.description else ""),
        })
    if not items:
        raise ValueError("feed empty")
    return items


def from_html():
    r = requests.get(CATEGORY, headers=HEADERS, timeout=30)
    r.raise_for_status()
    soup = BeautifulSoup(r.text, "lxml")
    items = []
    for h in soup.select("h3 a[href]"):
        link = h["href"]
        if "/category/" in link:
            continue
        date, node = "", h.find_parent("h3")
        prev = node.find_previous("a", href=re.compile(r"/ar/\d{4}/\d{2}/"))
        if prev:
            date = prev.get_text(strip=True)
        p = node.find_next_sibling()
        items.append({"title": clean(h.get_text(), 200), "url": link,
                      "date": date, "summary": clean(p.get_text() if p else "")})
    if not items:
        raise ValueError("no posts parsed from HTML")
    return items


def fetch():
    try:
        return from_feed()
    except Exception as e:
        log(f"feed failed ({e}); falling back to HTML")
        return from_html()


def summarize(item):
    """يحاول جلب مقدمة الخبر من صفحته إن لم يوجد ملخص."""
    if item["summary"] and item["summary"] != item["title"]:
        return item["summary"]
    try:
        r = requests.get(item["url"], headers=HEADERS, timeout=30)
        soup = BeautifulSoup(r.text, "lxml")
        paras = [clean(p.get_text()) for p in soup.select("article p, .entry-content p")]
        paras = [p for p in paras if len(p) > 30]
        if paras:
            return paras[0]
    except Exception:
        pass
    return "(لا يوجد ملخص نصي، راجع الرابط لتحميل المرفق)"


def notify(item):
    text = (f"🆕 خبر جديد من ESI\n\n📰 {item['title']}\n📅 {item['date']}\n\n"
            f"📝 {summarize(item)}\n\n🔗 {item['url']}")
    token, chat = os.environ["TELEGRAM_BOT_TOKEN"], os.environ["TELEGRAM_CHAT_ID"]
    r = requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                      data={"chat_id": chat, "text": text}, timeout=30)
    r.raise_for_status()


def main():
    first_run = not os.path.exists(STATE)
    seen = {}
    if not first_run:
        with open(STATE, encoding="utf-8") as f:
            seen = json.load(f)

    try:
        items = fetch()
    except Exception as e:
        log(f"ERROR: site unreachable or parse failed: {e}")  # تُعاد المحاولة في الدورة التالية
        return 0

    new = [i for i in items if norm(i["url"]) not in seen]
    if first_run:
        log(f"first run: baseline of {len(items)} posts saved, no notifications")
        new = []

    for item in reversed(new):  # الأقدم أولاً
        try:
            notify(item)
            seen[norm(item["url"])] = {"title": item["title"], "date": item["date"],
                                       "first_seen": datetime.now(TZ).isoformat()}
            log(f"NEW notified: {item['title']}")
        except Exception as e:
            log(f"ERROR sending notification (will retry next cycle): {e}")

    if first_run:
        for i in items:
            seen[norm(i["url"])] = {"title": i["title"], "date": i["date"],
                                    "first_seen": datetime.now(TZ).isoformat()}
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(seen, f, ensure_ascii=False, indent=1)
    if not new and not first_run:
        log("no new posts")
    return 0


if __name__ == "__main__":
    sys.exit(main())
