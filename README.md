# Zoe outage notifier

Checks https://www.zoe.com.ua/outage/ every ~5 minutes and sends a Telegram message
when a schedule for queue 6.1 is published or changed.

Secrets: `TELEGRAM_TOKEN`, `TELEGRAM_CHAT_ID`. State is stored in `state.json`.
