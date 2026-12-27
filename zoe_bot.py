#!/usr/bin/env python3
"""Monitors zoe.com.ua/outage for queue changes and notifies via Telegram."""
import datetime, html, json, os, re, sys, urllib.parse, urllib.request
from zoneinfo import ZoneInfo
from pathlib import Path

DIR = Path(__file__).resolve().parent
CONFIG = DIR / "config.json"
STATE = DIR / "state.json"
URL = "https://www.zoe.com.ua/outage/"
QUEUE = "6.1"

def fetch():
    req = urllib.request.Request(URL, headers={"User-Agent": "Mozilla/5.0"})
    return urllib.request.urlopen(req, timeout=30).read().decode("utf8", "replace")

def parse(page, area=None):
    """Return {date_text: (updated_time, intervals)} using the newest block per date."""
    t = re.sub(r"<script.*?</script>|<style.*?</style>", "", page, flags=re.S)
    t = html.unescape(re.sub(r"<[^>]+>", "\n", t))
    lines = [x.strip() for x in t.split("\n") if x.strip()]
    res, cur = {}, None
    for ln in lines:
        # "ОНОВЛЕНО ГПВ НА 25 ГРУДНЯ ПО ..." and "26 ГРУДНЯ ПО ... ДІЯТИМУТЬ ГПВ"
        m = re.match(r"(?:ОНОВЛЕНО ГПВ НА )?(\d{1,2} [А-ЯІЇЄҐ]+) ПО ЗАПОРІЗЬКІЙ ОБЛАСТІ(.*)", ln)
        if m:
            upd = re.search(r"\(оновлено (\d\d:\d\d)\)", m.group(2))
            part = re.search(r"\((для мешканців[^)]*)\)", m.group(2))
            own = part and area and area in part.group(1)
            key = m.group(1).lower() + (f" ({part.group(1)})" if part and not own else "")
            cur = (key, upd.group(1) if upd else "")
            continue
        if ln.startswith(("ПРОГНОЗ ГПВ", "ОНОВЛЕНО ГПВ")):
            cur = None  # header without a parsable queue schedule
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

def render(title, date, upd, hours, was=None, note=None):
    off = intervals(hours)
    on, last = [], 0
    for a, b in off:
        if a > last: on.append((last, a))
        last = b
    if last < 1440: on.append((last, 1440))
    span = lambda a, b: f"{fmt_min(a)} – {fmt_min(b)}"
    out = [f"🕯 <b>{span(a, b)}</b>" for a, b in off] or ["💡 <b>Відключень не заплановано</b>"]
    out.append(f"{title} · {html.escape(date)}")
    if off:
        out.append(f"без світла {dur(sum(b - a for a, b in off))}")
    if was:
        out.append(f"Було: <s>{html.escape(was)}</s>")
    if note:
        out.append(f"<i>{note}</i>")
    details = [f"Черга {QUEUE}"]
    if off:
        details.append("Зі світлом: " + ", ".join(span(a, b) for a, b in on))
    if upd:
        details.append(f"Оновлено: {upd}")
    if not note:
        details.append("Джерело: сайт обленерго")
    out += ["", "<blockquote expandable>" + "\n".join(details) + "</blockquote>"]
    return "\n".join(out)

MONTHS = ["січня", "лютого", "березня", "квітня", "травня", "червня", "липня",
          "серпня", "вересня", "жовтня", "листопада", "грудня"]

def is_past(date_text):
    """True if the schedule date (e.g. '15 грудня') is before today in Kyiv."""
    m = re.match(r"(\d+)\s+(\S+)", date_text)
    if not m or m.group(2) not in MONTHS:
        return False
    today = datetime.datetime.now(ZoneInfo("Europe/Kyiv")).date()
    d = datetime.date(today.year, MONTHS.index(m.group(2)) + 1, int(m.group(1)))
    if (d - today).days < -180:
        d = d.replace(year=today.year + 1)
    return d < today

def send(cfg, text):
    data = urllib.parse.urlencode({"chat_id": cfg["chat_id"], "text": text, "parse_mode": "HTML", "disable_web_page_preview": "true",
        "reply_markup": json.dumps({"inline_keyboard": [[{"text": "🌐 Графік на сайті", "url": URL}]]})}).encode()
    urllib.request.urlopen(
        f"https://api.telegram.org/bot{cfg['token']}/sendMessage", data, timeout=30).read()

def share_state(cfg, cur):
    """Publish what was sent to the repo, so the channel backup skips it."""
    if not cfg.get("github_repo"):
        return
    try:
        import backup_sync
        backup_sync.publish(cfg, {d: v[1] for d, v in cur.items()})
    except Exception as e:
        print("Не вдалося передати стан у GitHub:", type(e).__name__)

def remind():
    """Runs even when the site is unreachable: it only needs the saved schedule."""
    import reminders, backup_sync
    cfg = json.loads(CONFIG.read_text())
    if not STATE.exists():
        return
    schedule = {d: v["hours"] for d, v in json.loads(STATE.read_text()).items()}
    log = DIR / "reminded.json"
    done = json.loads(log.read_text()) if log.exists() else []
    for key, text in reminders.due(schedule, int(cfg.get("remind_minutes", 30)), done):
        send(cfg, text)
        print(text)
        done = (done + [key])[-20:]
        log.write_text(json.dumps(done))
    if cfg.get("github_repo") and done:
        try:
            backup_sync.publish(cfg, schedule, done)
        except Exception as e:
            print("Не вдалося передати стан у GitHub:", type(e).__name__)

def check_emergency():
    """A failure here must not stop schedule messages or reminders."""
    try:
        import emergency
        emergency.check(json.loads(CONFIG.read_text()), send)
    except Exception as e:
        print("Не вдалося перевірити аварійні відключення:", type(e).__name__)

def check_announcements():
    try:
        import announcements
        announcements.check(json.loads(CONFIG.read_text()), send)
    except Exception as e:
        print("Не вдалося перевірити оголошення:", type(e).__name__)

def collect():
    """Collector mode: GitHub sends the messages, this machine only supplies the site data."""
    import backup_sync
    cfg = json.loads(CONFIG.read_text())
    page = fetch()
    # the owner's hours may include district-only updates; the general ones are for the channel
    for name, area in (("site_snapshot", cfg.get("area_block")), ("site_general", None)):
        cur = {d: list(v) for d, v in parse(page, area).items() if "(" not in d and not is_past(d)}
        if cur and backup_sync.publish_snapshot(cfg, cur, name):
            print("Передано на GitHub:", name, ", ".join(cur))
    return 0

def main():
    dry = "--dry-run" in sys.argv
    test = "--test" in sys.argv
    cfg = json.loads(CONFIG.read_text()) if CONFIG.exists() else {}
    cfg["token"] = os.environ.get("TELEGRAM_TOKEN", cfg.get("token", ""))
    cfg["chat_id"] = os.environ.get("TELEGRAM_CHAT_ID", cfg.get("chat_id", ""))
    if not dry and not str(cfg.get('chat_id','')).lstrip('-').isdigit():
        print('config.json не заповнений: запустіть python3 setup.py'); return 2
    cur = parse(fetch(), cfg.get("area_block"))
    if not cur:
        print("Не знайдено графік для черги", QUEUE); return 1
    if test:
        d, (u, h) = next(iter(cur.items())); send(cfg, render("🧪 Тест · бот працює", d, u, h)); return 0
    old = json.loads(STATE.read_text()) if STATE.exists() else {}
    msgs = []
    cur = {d: v for d, v in cur.items() if not is_past(d)}
    newest = list(dict.fromkeys(d.split(" (")[0] for d in cur))[:2]  # two newest dates only
    cur = {d: v for d, v in cur.items() if d.split(" (")[0] in newest}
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
        share_state(cfg, cur)
    return 0

if __name__ == "__main__":
    flags = {"--dry-run", "--test"} & set(sys.argv)
    if not flags and CONFIG.exists() and json.loads(CONFIG.read_text()).get("collector_only"):
        sys.exit(collect())
    try:
        code = main()
    finally:
        if not {"--dry-run", "--test"} & set(sys.argv):
            check_emergency()
            check_announcements()
            remind()
    sys.exit(code)
