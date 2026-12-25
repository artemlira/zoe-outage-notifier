"""Utility announcements for the user's area, such as technological shutdowns."""
import datetime, html, json, re, urllib.request
from pathlib import Path

DIR = Path(__file__).resolve().parent
STATE = DIR / "announcements.json"
CHANNEL = "Zaporizhzhyaoblenergo_news"
SHUTDOWN = re.compile(r"(?i)відключ|знеструм|без світла|без електропостачання")
FOLLOW_UP = re.compile(r"(?i)технологічн\w* відключенн")
QUEUE_TABLE = "по чергам (підчергам)"  # schedules are handled by the site parser

def fetch():
    req = urllib.request.Request(f"https://t.me/s/{CHANNEL}", headers={"User-Agent": "Mozilla/5.0"})
    return urllib.request.urlopen(req, timeout=30).read().decode("utf8", "replace")

def parse(page):
    """Return [(post_id, datetime, text)], oldest first."""
    res = []
    for block in page.split("tgme_widget_message_wrap")[1:]:
        post = re.search(rf'data-post="{CHANNEL}/(\d+)"', block)
        body = re.search(r"js-message_text[^>]*>(.*?)</div>", block, re.S)
        times = re.findall(r'<time datetime="([^"]+)"', block)
        if post and body and times:
            text = html.unescape(re.sub(r"<[^>]+>", "", re.sub(r"<br\s*/?>", "\n", body.group(1))))
            res.append((int(post.group(1)), datetime.datetime.fromisoformat(times[-1]), text.strip()))
    return res

def select(posts, keywords, state, now):
    """Posts to send, and the new state. Follow-ups without an area name count for a day."""
    seen = state.get("seen", [])
    last = state.get("last_match")
    send = []
    for post_id, when, text in posts:
        if post_id in seen:
            continue
        seen.append(post_id)
        if QUEUE_TABLE in text:
            continue
        near = any(k.lower() in text.lower() for k in keywords) and SHUTDOWN.search(text)
        follow = FOLLOW_UP.search(text) and last and \
            when - datetime.datetime.fromisoformat(last) < datetime.timedelta(hours=24)
        if not (near or follow):
            continue
        if near:
            last = when.isoformat()
        if now - when < datetime.timedelta(hours=24):  # never replay old news
            send.append((post_id, text))
    return send, {"seen": seen[-200:], "last_match": last}

def message(post_id, text):
    short = text if len(text) <= 900 else text[:900].rsplit(" ", 1)[0] + "…"
    return (f"📢 <b>Оголошення для вашого району</b>\n<blockquote expandable>{html.escape(short)}</blockquote>\n"
            f'<a href="https://t.me/{CHANNEL}/{post_id}">Повний пост</a>')

def check(cfg, send, dry=False):
    keywords = cfg.get("area_keywords")
    if not keywords:
        return
    state = json.loads(STATE.read_text()) if STATE.exists() else {}
    posts, new = select(parse(fetch()), keywords, state, datetime.datetime.now(datetime.timezone.utc))
    for post_id, text in posts:
        print(message(post_id, text))
        if not dry:
            send(cfg, message(post_id, text))
    if not dry:
        STATE.write_text(json.dumps(new))
