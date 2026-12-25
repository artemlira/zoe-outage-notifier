"""Schedule from an open JSON copy of the utility site, kept by a third party on GitHub.

https://github.com/milkmann/gpv-zoe-zaporizhzhia - reachable from outside Ukraine.
"""
import datetime, json, urllib.request
from zoneinfo import ZoneInfo

import zoe_bot as z

URL = "https://raw.githubusercontent.com/milkmann/gpv-zoe-zaporizhzhia/main/data/Zaporizhzhiaoblenergo.json"
NOTE = "📡 Джерело: відкрита копія сайту обленерго (сторонній проєкт)"
# which halves of an hour are without power
HALVES = {"yes": (), "no": (0, 30), "first": (0,), "second": (30,)}

def fetch():
    req = urllib.request.Request(URL, headers={"User-Agent": "Mozilla/5.0"})
    return json.load(urllib.request.urlopen(req, timeout=30))

def to_hours(slots):
    """{'1'..'24': status} -> '16:30 – 20:30, ...'; None if the day can't be trusted."""
    if len(slots) != 24 or any(v not in HALVES for v in slots.values()):
        return None
    spans = []
    for hour in range(24):
        for half in HALVES[slots[str(hour + 1)]]:
            start = hour * 60 + half
            if spans and spans[-1][1] == start:
                spans[-1][1] = start + 30
            else:
                spans.append([start, start + 30])
    return ", ".join(f"{z.fmt_min(a)} – {z.fmt_min(b)}" for a, b in spans)

def parse(data):
    """Return {date: hours}; an empty string means the day has no outages."""
    res = {}
    for stamp, queues in data["fact"]["data"].items():
        day = datetime.datetime.fromtimestamp(int(stamp), ZoneInfo("Europe/Kyiv")).date()
        hours = to_hours(queues.get(f"GPV{z.QUEUE}", {}))
        if hours is not None:
            res[f"{day.day} {z.MONTHS[day.month - 1]}"] = hours
    return res

def age_hours(data):
    updated = datetime.datetime.fromisoformat(data["lastUpdated"])
    return (datetime.datetime.now(datetime.timezone.utc) - updated).total_seconds() / 3600
