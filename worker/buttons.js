// Answers the "today" and "tomorrow" buttons with a popup only the person who tapped can see.
const QUEUE = "6.1";

// the secret Telegram must send back, derived from the token so there is nothing extra to store
export async function webhookSecret(token) {
  const bytes = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(`webhook:${token}`));
  return [...new Uint8Array(bytes)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

// "27 грудня", as the schedule state names its days
export function dayName(offset, now = new Date()) {
  const parts = new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/Kyiv" }).format(now).split("-");
  const date = new Date(Date.UTC(+parts[0], +parts[1] - 1, +parts[2] + offset, 12));
  return new Intl.DateTimeFormat("uk-UA", { timeZone: "UTC", day: "numeric", month: "long" }).format(date);
}

const minutes = (t) => +t.slice(0, 2) * 60 + +t.slice(3);

export function describe(date, hours, partial = false) {
  if (hours === undefined) return `Графік на ${date} ще не опубліковано.`;
  const spans = [...hours.matchAll(/(\d\d:\d\d)\s*[–-]\s*(\d\d:\d\d)/g)];
  if (!spans.length) return `📅 ${date}, черга ${QUEUE}\n💡 Відключень не заплановано`;
  const total = spans.reduce((sum, [, a, b]) => sum + minutes(b) - minutes(a), 0);
  const length = [total >= 60 && `${Math.floor(total / 60)} год`, total % 60 && `${total % 60} хв`];
  const lines = spans.map(([, a, b]) => `🕯 ${a} – ${b}`);
  // Telegram allows 200 characters in a popup
  const tail = partial ? ["📍 Лише для частини міста"] : [];
  return [`📅 ${date}, черга ${QUEUE}`, ...lines, `Без світла: ${length.filter(Boolean).join(" ")}`, ...tail]
    .join("\n").slice(0, 200);
}

async function published(repo) {
  const res = await fetch(`https://raw.githubusercontent.com/${repo}/state/cloud.json`, {
    cf: { cacheTtl: 60 },
  });
  if (!res.ok) throw new Error(`state: ${res.status}`);
  return res.json();
}

export async function handleUpdate(request, env) {
  if (request.method !== "POST" || !env.TELEGRAM_TOKEN) return new Response("not found", { status: 404 });
  const secret = await webhookSecret(env.TELEGRAM_TOKEN);
  if (request.headers.get("X-Telegram-Bot-Api-Secret-Token") !== secret) {
    return new Response("forbidden", { status: 403 });
  }
  const query = (await request.json()).callback_query;
  const offset = { today: 0, tomorrow: 1 }[query?.data];
  if (offset === undefined) return new Response("ok");
  let text;
  try {
    const date = dayName(offset);
    const state = await published(env.REPO);
    text = describe(date, state.sent?.[date]?.at(-1), state.partial?.includes(date));
  } catch {
    text = "Не вдалося отримати графік. Спробуйте за хвилину.";
  }
  await fetch(`https://api.telegram.org/bot${env.TELEGRAM_TOKEN}/answerCallbackQuery`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ callback_query_id: query.id, text, show_alert: true }),
  });
  return new Response("ok");
}
