"""Emergency, urgent and planned outages for one address, from the utility's lookup app.

The app returns the whole list; the address is matched here and never sent anywhere.
"""
import datetime, html, json, urllib.parse, urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo

DIR = Path(__file__).resolve().parent
STATE = DIR / "emergency.json"
APP = ("https://script.google.com/macros/s/"
       "AKfycbwW2bpU0MQ_u6x0jc6DuqbYTZwjFL71ctwlm8PEXppraZFf4-viWn2_PZHcX_S-Ekgl")
TITLES = {"Аварійне відключення": "🚨 Аварійне відключення",
          "Термінова": "🛠 Терміновий ремонт",
          "Планова": "🗓 Планове відключення"}

def fetch():
    request = ["getOutageData", json.dumps(["Свод_план"], ensure_ascii=False), None, [0], None, None, 1, 0]
    body = urllib.parse.urlencode({"request": json.dumps(request)}).encode()
    req = urllib.request.Request(APP + "/callback?nocache_id=1", body, {
        "X-Same-Domain": "1", "User-Agent": "Mozilla/5.0",
        "Content-Type": "application/x-www-form-urlencoded;charset=utf-8"})
    raw = urllib.request.urlopen(req, timeout=40).read().decode("utf8")
    data = json.loads(json.loads(raw[raw.index("["):])[0][1][1])
    if not data:
        raise ValueError("empty outage list")
    return data

def moment(date, time):
    if not date:
        return ""
    return f"{date} {time.replace('-', ':')}".strip()

def mine(data, street, building, today):
    """Records for this address that have not ended before today, keyed by type and start."""
    res = {}
    for item in data:
        if street.lower() not in item.get("Вулиця", "").lower():
            continue
        if building not in [b.strip() for b in item.get("Будинки", "").split("|")]:
            continue
        end = item.get("Дата закінчення", "")
        if end and datetime.datetime.strptime(end, "%d.%m.%Y").date() < today:
            continue
        kind = item.get("Вид робіт", "")
        start = moment(item.get("Дата початку", ""), item.get("Час початку", ""))
        res[f"{kind}|{start}"] = moment(end, item.get("Час закінчення", ""))
    return res

def messages(current, seen):
    res = []
    for key, end in current.items():
        if key in seen and seen[key] == end:
            continue
        kind, start = key.split("|", 1)
        title = TITLES.get(kind, "⚠️ Відключення")
        if key in seen:
            title += " · оновлено"
        lines = [f"<b>{html.escape(title)}</b>", f"Початок: {html.escape(start or 'не вказано')}",
                 f"Закінчення: {html.escape(end or 'ще не вказано')}"]
        res.append((key, end, "\n".join(lines)))
    return res

def check(cfg, send, dry=False):
    if not cfg.get("street") or not cfg.get("building"):
        return
    today = datetime.datetime.now(ZoneInfo("Europe/Kyiv")).date()
    current = mine(fetch(), cfg["street"], cfg["building"], today)
    seen = json.loads(STATE.read_text()) if STATE.exists() else {}
    for key, end, text in messages(current, seen):
        print(text)
        if not dry:
            send(cfg, text)
            seen[key] = end
    if not dry:
        STATE.write_text(json.dumps({k: seen[k] for k in current if k in seen}, ensure_ascii=False))
