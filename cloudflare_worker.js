export default {
  async scheduled(event, env, ctx) {
    ctx.waitUntil(triggerGitHub(env));
  },
  async fetch(request, env) {
    const res = await triggerGitHub(env);
    const text = await res.text();
    return new Response(`GitHub status: ${res.status}${text ? ` - ${text}` : ""}`, {
      status: res.ok ? 200 : 500
    });
  }
};

async function triggerGitHub(env) {
  return fetch(
    "https://api.github.com/repos/adi2649s/-daily-news-agent-/actions/workflows/daily_news.yml/dispatches",
    {
      method: "POST",
      headers: {
        "Accept": "application/vnd.github+json",
        "Authorization": `Bearer ${env.GITHUB_TOKEN}`,
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "cloudflare-daily-news-trigger",
        "Content-Type": "application/json"
      },
      body: JSON.stringify({ ref: "main" })
    }
  );
}
