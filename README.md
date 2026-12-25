# Zoe outage notifier

Sends Telegram messages when the outage schedule for queue 6.1 is published or changed.

- `zoe_bot.py`: primary source, https://www.zoe.com.ua/outage/. The site is reachable only
  from Ukraine, so this runs on a local machine.
- `channel_bot.py`: backup that runs on GitHub Actions and reads the public channel
  https://t.me/s/svitlo_zaporozhye. It can lag behind the site.

The `state` branch prevents duplicates: the local machine writes `site.json` (what it has
already sent), the workflow writes `channel.json`.

Secrets: `TELEGRAM_TOKEN`, `TELEGRAM_CHAT_ID`.
