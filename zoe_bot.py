#!/usr/bin/env python3
"""Monitors zoe.com.ua/outage for queue changes and notifies via Telegram."""
import html, json, os, re, sys, urllib.parse, urllib.request
from pathlib import Path

DIR = Path(__file__).resolve().parent
CONFIG = DIR / "config.json"
STATE = DIR / "state.json"
URL = "https://www.zoe.com.ua/outage/"
QUEUE = "6.1"

def fetch():
    req = urllib.request.Request(URL, headers={"User-Agent": "Mozilla/5.0"})
    return urllib.request.urlopen(req, timeout=30).read().decode("utf8", "replace")

def parse(page):
    """Return {date_text: (updated_time, intervals)} using the newest block per date."""
    t = re.sub(r"<script.*?</script>|<style.*?</style>", "", page, flags=re.S)
    t = html.unescape(re.sub(r"<[^>]+>", "\n", t))
    lines = [x.strip() for x in t.split("\n") if x.strip()]
    res, cur = {}, None
    for ln in lines:
        m = re.match(r"ОНОВЛЕНО ГПВ НА (.+?) ПО .*?\(оновлено (\d\d:\d\d)\)", ln)
        if m:
            cur = (m.group(1).lower(), m.group(2))
            continue
        m = re.match(rf"{re.escape(QUEUE)}:\s*(.+)", ln)
        if m and cur and cur[0] not in res:
            res[cur[0]] = (cur[1], m.group(1).strip())
    return res

def to_min(t):
    h, m = t.split(":")
    return int(h) * 60 + int(m)

def fmt_min(t):
    return f"{t // 60:02d}:{t % 60:02d}" if t < 1440 else "24:00"

def dur(m):
    h, mm = divmod(m, 60)
    return " ".join(x for x in (f"{h} год" if h else "", f"{mm} хв" if mm else "") if x)

def intervals(hours):
    return [(to_min(a), to_min(b)) for a, b in re.findall(r"(\d\d:\d\d)\s*[–-]\s*(\d\d:\d\d)", hours)]

def render(title, date, upd, hours, was=None):
    off = intervals(hours)
    on, last = [], 0
    for a, b in off:
        if a > last: on.append((last, a))
        last = b
    if last < 1440: on.append((last, 1440))
    line = lambda a, b: f"  ▫️ {fmt_min(a)}–{fmt_min(b)}  <i>({dur(b - a)})</i>"
    out = [f"{title} <b>на {html.escape(date)}</b>", f"Черга <b>{QUEUE}</b> · оновлено {upd}", "",
           "🔴 <b>Без світла</b>"] + [line(a, b) for a, b in off]
    out += ["", "🟢 <b>Зі світлом</b>"] + [line(a, b) for a, b in on]
    out += ["", f"⏱ Всього без світла: <b>{dur(sum(b - a for a, b in off))}</b>"]
    if was:
        out += ["", f"<i>Було: {html.escape(was)}</i>"]
    out += ["", f'<a href="{URL}">zoe.com.ua/outage</a>']
    return "\n".join(out)

def send(cfg, text):
    data = urllib.parse.urlencode({"chat_id": cfg["chat_id"], "text": text, "parse_mode": "HTML", "disable_web_page_preview": "true"}).encode()
    urllib.request.urlopen(
        f"https://api.telegram.org/bot{cfg['token']}/sendMessage", data, timeout=30).read()

def main():
    dry = "--dry-run" in sys.argv
    test = "--test" in sys.argv
    cfg = json.loads(CONFIG.read_text()) if CONFIG.exists() else {}
    cfg["token"] = os.environ.get("TELEGRAM_TOKEN", cfg.get("token", ""))
    cfg["chat_id"] = os.environ.get("TELEGRAM_CHAT_ID", cfg.get("chat_id", ""))
    if not dry and not str(cfg.get('chat_id','')).lstrip('-').isdigit():
        print('config.json не заповнений: запустіть python3 setup.py'); return 2
    cur = parse(fetch())
    if not cur:
        print("Не знайдено графік для черги", QUEUE); return 1
    if test:
        d, (u, h) = next(iter(cur.items())); send(cfg, render("🧪 Тест · бот працює", d, u, h)); return 0
    old = json.loads(STATE.read_text()) if STATE.exists() else {}
    msgs = []
    cur = dict(list(cur.items())[:2])  # two newest dates only
    for date, (upd, hours) in cur.items():
        prev = old.get(date)
        if prev is None:
            msgs.append(render("⚡ Опубліковано графік", date, upd, hours))
        elif prev["hours"] != hours:
            msgs.append(render("🔄 Графік змінено", date, upd, hours, prev["hours"]))
    for m in msgs:
        print(m)
        if not dry: send(cfg, m)
    if not dry:
        STATE.write_text(json.dumps({d: {"hours": h} for d, (u, h) in cur.items()}, ensure_ascii=False))
    return 0

if __name__ == "__main__":
    sys.exit(main())
