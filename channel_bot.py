#!/usr/bin/env python3
"""Backup source: the public @svitlo_zaporozhye channel (works from outside Ukraine)."""
import html, json, os, re, sys, urllib.request
from pathlib import Path

import reminders
import zoe_bot as z

CHANNEL = "https://t.me/s/svitlo_zaporozhye"
NOTE = "📡 Резервне джерело: канал @svitlo_zaporozhye, може відставати від сайту"

def fetch():
    req = urllib.request.Request(CHANNEL, headers={"User-Agent": "Mozilla/5.0"})
    return urllib.request.urlopen(req, timeout=30).read().decode("utf8", "replace")

def parse(page):
    """Return {date: hours}; posts go oldest first, so later ones win."""
    res = {}
    months = "|".join(z.MONTHS)
    for body in re.findall(r"js-message_text[^>]*>(.*?)</div>", page, flags=re.S):
        text = html.unescape(re.sub(r"<[^>]+>", "", re.sub(r"<br\s*/?>", "\n", body)))
        head = re.search(rf"[Гг]рафік[^\n]*?(\d{{1,2}})\s+({months})", text)
        line = re.search(rf"^\s*{re.escape(z.QUEUE)}:\s*(\d\d:\d\d.*?)\s*$", text, flags=re.M)
        if head and line:
            res[f"{head.group(1)} {head.group(2)}"] = line.group(1)
    return res

def newest(found, count=2):
    """The latest upcoming dates, newest first."""
    order = lambda d: (z.MONTHS.index(d.split()[1]), int(d.split()[0]))
    upcoming = [d for d in found if not z.is_past(d)]
    if any(d.endswith("січня") for d in upcoming):  # December -> January wrap
        order = lambda d: ((z.MONTHS.index(d.split()[1]) + 1) % 12, int(d.split()[0]))
    return {d: found[d] for d in sorted(upcoming, key=order, reverse=True)[:count]}

def load(path):
    return json.loads(path.read_text()) if path.exists() else {}

def remind(cfg, state_dir, site, channel, dry):
    """Later than the Mac (20 min vs 30), so it only speaks when the Mac did not."""
    schedule = {d: v[-1] for d, v in site.items() if d != "reminders" and v}
    for date, hours in channel.items():
        if z.intervals(hours) not in [z.intervals(h) for h in site.get(date, [])]:
            schedule[date] = hours  # the channel knows something the Mac hasn't sent
    path = state_dir / "reminded.json"
    done = load(path) or []
    for key, text in reminders.due(schedule, 20, done + site.get("reminders", [])):
        print(text)
        if not dry:
            z.send(cfg, text)
            done = (done + [key])[-20:]
            path.write_text(json.dumps(done))

def main(state_dir, dry):
    site, sent = load(state_dir / "site.json"), load(state_dir / "channel.json")
    cur = newest(parse(fetch()))
    print("Дат у каналі:", len(cur))
    cfg = {"token": os.environ.get("TELEGRAM_TOKEN", ""), "chat_id": os.environ.get("TELEGRAM_CHAT_ID", "")}
    result = {}
    for date, hours in cur.items():
        prev = sent.get(date)
        result[date] = hours
        seen = site.get(date, []) + ([prev] if prev else [])
        if z.intervals(hours) in [z.intervals(h) for h in seen]:
            continue
        known = prev or (site.get(date) or [None])[-1]
        title = "🔄 Графік змінено" if known else "⚡ Опубліковано графік"
        message = z.render(title, date, "", hours, known, NOTE)
        print(message)
        if not dry:
            z.send(cfg, message)
    remind(cfg, state_dir, site, result, dry)
    if not dry and result and result != sent:
        (state_dir / "channel.json").write_text(json.dumps(result, ensure_ascii=False))
    return 0 if cur else 1

if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--dry-run"]
    sys.exit(main(Path(args[0] if args else "."), "--dry-run" in sys.argv))
