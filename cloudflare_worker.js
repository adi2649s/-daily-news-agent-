const GITHUB_API_VERSION = "2022-11-28";
const WORKFLOW_DISPATCH_URL =
  "https://api.github.com/repos/adi2649s/-daily-news-agent-/actions/workflows/daily_news.yml/dispatches";

export default {
  async scheduled(controller, env, ctx) {
    ctx.waitUntil(dispatchNewspaperWorkflow(controller, env));
  },

  async fetch(request) {
    if (request.method === "GET" && new URL(request.url).pathname === "/health") {
      return Response.json({ ok: true, service: "daily-news-trigger" });
    }
    return new Response("Not found", { status: 404 });
  },
};

async function dispatchNewspaperWorkflow(controller, env) {
  const run = {
    scheduled_at: new Date(controller.scheduledTime).toISOString(),
    cron: controller.cron,
    repository: "adi2649s/-daily-news-agent-",
    workflow: "daily_news.yml",
    ref: "main",
  };

  if (!env.GITHUB_ACTIONS_TOKEN) {
    console.error(JSON.stringify({ event: "dispatch_failed", ...run, error: "GITHUB_ACTIONS_TOKEN is not configured" }));
    throw new Error("GITHUB_ACTIONS_TOKEN is not configured");
  }

  console.log(JSON.stringify({ event: "dispatch_started", ...run }));

  let response;
  try {
    response = await fetch(WORKFLOW_DISPATCH_URL, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${env.GITHUB_ACTIONS_TOKEN}`,
        Accept: "application/vnd.github+json",
        "User-Agent": "daily-news-agent-cloudflare-worker",
        "X-GitHub-Api-Version": GITHUB_API_VERSION,
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ ref: "main" }),
    });
  } catch (error) {
    console.error(JSON.stringify({
      event: "dispatch_failed",
      ...run,
      error: error instanceof Error ? error.message : String(error),
    }));
    throw error;
  }

  if (response.status !== 204) {
    const responseBody = (await response.text()).slice(0, 1000);
    console.error(JSON.stringify({
      event: "dispatch_failed",
      ...run,
      http_status: response.status,
      response: responseBody,
    }));
    throw new Error(`GitHub workflow dispatch failed with HTTP ${response.status}`);
  }

  console.log(JSON.stringify({ event: "dispatch_accepted", ...run, http_status: 204 }));
}
