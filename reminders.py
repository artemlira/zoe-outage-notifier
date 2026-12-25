"""Reminders shortly before the power goes off or comes back."""
import datetime, json
from zoneinfo import ZoneInfo

import zoe_bot as z

KYIV = ZoneInfo("Europe/Kyiv")

def day_of(date_text, now):
    day, month = date_text.split()[:2]
    d = datetime.date(now.year, z.MONTHS.index(month) + 1, int(day))
    if (d - now.date()).days < -180:
        d = d.replace(year=now.year + 1)
    elif (d - now.date()).days > 180:
        d = d.replace(year=now.year - 1)
    return d

def events(schedule, now):
    """schedule: {date_text: hours}. Returns [(time, 'off'|'on', next_time_or_None)]."""
    days, spans = set(), []
    for text, hours in schedule.items():
        if "(" in text:  # district-only updates don't drive reminders
            continue
        d = day_of(text, now)
        days.add(d)
        base = datetime.datetime.combine(d, datetime.time(), KYIV)
        spans += [[base + datetime.timedelta(minutes=a), base + datetime.timedelta(minutes=b)]
                  for a, b in z.intervals(hours)]
    merged = []
    for a, b in sorted(spans):
        if merged and a <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    res = []
    for i, (a, b) in enumerate(merged):
        # an end at midnight is unknown until the next day's schedule is published
        open_end = b.time() == datetime.time() and b.date() not in days
        res.append((a, "off", None if open_end else b))
        if not open_end:
            res.append((b, "on", merged[i + 1][0] if i + 1 < len(merged) else None))
    return res

def due(schedule, lead, done, now=None):
    """Messages for events that start within `lead` minutes and weren't reminded yet."""
    now = now or datetime.datetime.now(KYIV)
    res = []
    for when, kind, until in events(schedule, now):
        left = (when - now).total_seconds() / 60
        key = f"{kind} {when:%Y-%m-%d %H:%M}"
        if not 0 < left <= lead or key in done:
            continue
        if kind == "off":
            text = f"⏰ <b>О {when:%H:%M} вимкнуть світло</b>\nЗалишилось {max(1, round(left))} хв"
            if until:
                text += f" · без світла до {until:%H:%M}"
        else:
            text = f"💡 <b>О {when:%H:%M} увімкнуть світло</b>\nЗалишилось {max(1, round(left))} хв"
            if until:
                text += f" · світло буде до {until:%H:%M}"
        res.append((key, text))
    return res
