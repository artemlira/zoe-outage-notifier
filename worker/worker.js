// Wakes the GitHub workflow on time: GitHub's own schedule is often late or skipped.
export default {
  async scheduled(event, env) {
    const res = await fetch(
      `https://api.github.com/repos/${env.REPO}/actions/workflows/check.yml/dispatches`,
      {
        method: "POST",
        headers: {
          Authorization: `Bearer ${env.GH_DISPATCH_TOKEN}`,
          Accept: "application/vnd.github+json",
          "User-Agent": "zoe-notifier-trigger",
        },
        body: JSON.stringify({ ref: "main" }),
      },
    );
    if (!res.ok) throw new Error(`dispatch failed: ${res.status}`);
  },
};
