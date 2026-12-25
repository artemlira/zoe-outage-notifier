# Zoe outage notifier

Sends Telegram messages when the outage schedule for queue 6.1 is published or changed.

- `zoe_bot.py`: primary source, https://www.zoe.com.ua/outage/. The site is reachable only
  from Ukraine, so this runs on a local machine.
- `channel_bot.py`: backup that runs on GitHub Actions and reads the public channel
  https://t.me/s/svitlo_zaporozhye. It can lag behind the site.

The `state` branch prevents duplicates: the local machine writes `site.json` (what it has
already sent), the workflow writes `channel.json`.

Reminders are sent 30 minutes before the power goes off or comes back by the local machine, and\n20 minutes before by the workflow if the local machine did not. Scheduled workflows can be delayed.\n\nSecrets: `TELEGRAM_TOKEN`, `TELEGRAM_CHAT_ID`.
