# Zoe outage notifier

Telegram notifications about power outages for queue 6.1: schedules, reminders, utility
announcements and outages at one address.

- `cloud_bot.py` runs on GitHub Actions and is the only sender.
- The site https://www.zoe.com.ua/outage/ is reachable only from Ukraine. A machine there runs
  `zoe_bot.py` with `collector_only` in its config and uploads the schedule to the `state`
  branch. Without it an open copy of the site is used
  (https://github.com/milkmann/gpv-zoe-zaporizhzhia, a third-party project), then the public
  channel. Both can lag behind the site.
- `worker/` is a Cloudflare cron that starts the workflow every 5 minutes.
  Deploy with `npx wrangler deploy` and set `GH_DISPATCH_TOKEN` with
  `npx wrangler secret put GH_DISPATCH_TOKEN` (fine-grained token, this repository only,
  Actions: read and write).

State about the address and area is kept encrypted in the Actions cache, not in the repository.

Secrets: `TELEGRAM_TOKEN`, `TELEGRAM_CHAT_ID`, `ADDRESS` (JSON with `street` and `building`),
`AREA` (JSON list of words that mark announcements as relevant).

Optional secret `TELEGRAM_CHANNEL`: send every message to a channel where the bot is an admin, instead of the owner's chat. That
includes outage and announcement messages chosen by the owner's address and area.

The Worker also answers the channel's "today" and "tomorrow" buttons (Telegram webhook). It needs the
`TELEGRAM_TOKEN` Worker secret.
