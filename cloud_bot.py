#!/usr/bin/env python3
"""The only sender. Runs on GitHub Actions.

Schedule state is public and lives in the `state` branch. Anything derived from the address or
the area stays in a private directory (the Actions cache) and is never counted in the log:
in a public repository, the timing of those changes would help to guess the address.

Sources: site_snapshot.json (uploaded by a machine in Ukraine, when it is on), the public
channels and the utility's outage lookup app.
"""
import datetime, hashlib, hmac, json, os, sys
from pathlib import Path
from zoneinfo import ZoneInfo

import announcements, channel_bot, emergency, reminders
import zoe_bot as z

def same(a, b):
    return z.intervals(a) == z.intervals(b)

def schedules(state, site, channel):
    """Messages for new or changed hours. A source only speaks when its own value changes."""
    sent = state.setdefault("sent", {})
    for source, values in (("site", site), ("channel", channel)):
        seen = state.setdefault(source, {})
        for date, (upd, hours) in values.items():
            if z.is_past(date):
                continue
            history = sent.get(date, [])
            unchanged = date in seen and same(seen[date], hours)
            seen[date] = hours
            if unchanged or (history and same(history[-1], hours)):
                continue
            # the channel lags: hours it repeats after the site moved on are old news
            if source == "channel" and any(same(h, hours) for h in history):
                continue
            title = "🔄 Графік змінено" if history else "⚡ Опубліковано графік"
            note = channel_bot.NOTE if source == "channel" else None
            yield z.render(title, date, upd, hours, history[-1] if history else None, note)
            sent[date] = (history + [hours])[-10:]
    for part in ("sent", "site", "channel"):
        state[part] = {d: v for d, v in state.get(part, {}).items() if not z.is_past(d)}

def due_reminders(state, now=None):
    done = state.setdefault("reminded", [])
    current = {d: v[-1] for d, v in state.get("sent", {}).items() if v}
    for key, text in reminders.due(current, 30, done, now):
        yield text
        done.append(key)
    del done[:-20]

def address_outages(state, data, address, secret, today):
    digest = lambda s: hmac.new(secret.encode(), s.encode(), hashlib.sha256).hexdigest()[:24]
    current = emergency.mine(data, address["street"], address["building"], today)
    stored = state.get("emergency", {})
    seen = {k: (end if stored[digest(k)] == digest(end) else None)
            for k, end in current.items() if digest(k) in stored}
    kept = {digest(k): stored[digest(k)] for k in seen}
    state["emergency"] = kept
    for key, end, text in emergency.messages(current, seen):
        yield text
        kept[digest(key)] = digest(end)

def news(state, posts, keywords, now):
    send, new = announcements.select(posts, keywords, state.get("announcements", {}), now)
    for post_id, text in send:
        yield announcements.message(post_id, text)
    state["announcements"] = new

def load(path):
    return json.loads(path.read_text()) if path.exists() else {}

SIZE = 32 * 1024  # every private file has the same size, whatever it holds

def keystream(key, nonce, length):
    blocks = (hmac.new(key, nonce + i.to_bytes(4, "big"), hashlib.sha256).digest()
              for i in range(length // 32 + 1))
    return b"".join(blocks)[:length]

def keys(secret):
    return [hmac.new(secret.encode(), use, hashlib.sha256).digest() for use in (b"encrypt", b"verify")]

def seal(data, secret):
    """Encrypt-then-MAC: the Actions cache of a public repository is not a private place."""
    encrypt, verify = keys(secret)
    plain = json.dumps(data, ensure_ascii=False).encode().ljust(SIZE, b" ")
    nonce = os.urandom(16)
    body = nonce + bytes(a ^ b for a, b in zip(plain, keystream(encrypt, nonce, len(plain))))
    return body + hmac.new(verify, body, hashlib.sha256).digest()

def unseal(path, secret):
    if not path.exists():
        return {}
    encrypt, verify = keys(secret)
    blob = path.read_bytes()
    body, tag = blob[:-32], blob[-32:]
    if not hmac.compare_digest(tag, hmac.new(verify, body, hashlib.sha256).digest()):
        return {}
    nonce, data = body[:16], body[16:]
    return json.loads(bytes(a ^ b for a, b in zip(data, keystream(encrypt, nonce, len(data)))))

def main(state_dir, private_dir, dry):
    path, private_path = state_dir / "cloud.json", private_dir / "private.bin"
    state = load(path)
    for key in ("emergency", "announcements"):
        state.pop(key, None)
    private_dir.mkdir(parents=True, exist_ok=True)
    cfg = {"token": os.environ.get("TELEGRAM_TOKEN", ""), "chat_id": os.environ.get("TELEGRAM_CHAT_ID", "")}
    address = json.loads(os.environ.get("ADDRESS") or "{}")
    keywords = json.loads(os.environ.get("AREA") or "[]")
    secret = cfg["token"] or "dry-run"
    private = unseal(private_path, secret)
    now = datetime.datetime.now(ZoneInfo("Europe/Kyiv"))
    failed = []

    def deliver(name, messages, quiet=False):
        count = 0
        try:
            for text in messages:
                if not dry:
                    z.send(cfg, text)
                count += 1
        except Exception as e:  # one broken source must not silence the others
            failed.append(name)
            # naming a private source would show that it had something to say
            print("помилка одного з джерел" if quiet else f"{name}: помилка {type(e).__name__}")
        if not quiet:
            print(f"{name}: повідомлень {count}")
        if not dry:
            path.write_text(json.dumps(state, ensure_ascii=False, sort_keys=True))
            private_path.write_bytes(seal(private, secret))

    def site_and_channel():
        try:
            found = channel_bot.parse(channel_bot.fetch())
        except Exception as e:
            print(f"канал: помилка {type(e).__name__}")
            failed.append("канал")
            found = {}
        site = load(state_dir / "site_snapshot.json")
        print(f"джерела: сайт {len(site)}, канал {len(found)}")
        yield from schedules(state, site, {d: ["", h] for d, h in found.items()})

    deliver("графік", site_and_channel())
    deliver("нагадування", due_reminders(state))
    if address:
        def outages():
            data = emergency.fetch()
            yield from address_outages(private, data, address, secret, now.date())
        deliver("адреса", outages(), quiet=True)
    if keywords:
        def area():
            posts = announcements.parse(announcements.fetch())
            yield from news(private, posts, keywords, now)
        deliver("оголошення", area(), quiet=True)
    return 1 if len(failed) >= 3 else 0

if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--dry-run"]
    state_dir = Path(args[0] if args else ".")
    private_dir = Path(args[1]) if len(args) > 1 else state_dir / "private"
    sys.exit(main(state_dir, private_dir, "--dry-run" in sys.argv))
