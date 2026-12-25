"""Schedule from the public @svitlo_zaporozhye channel (reachable from outside Ukraine)."""
import html, re, urllib.request

import zoe_bot as z

CHANNEL = "https://t.me/s/svitlo_zaporozhye"
NOTE = "📡 Джерело: канал @svitlo_zaporozhye, може відставати від сайту"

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
