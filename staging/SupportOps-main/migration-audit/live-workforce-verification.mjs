import { chromium, request as playwrightRequest } from "../frontend/node_modules/@playwright/test/index.mjs";
import fs from "node:fs/promises";
import path from "node:path";

const FRONTEND = "http://127.0.0.1:3000";
const API = "http://127.0.0.1:8000";
const ADMIN_EMAIL = "test-admin-6d8b598b-7437-4427-bf72-572c6dc94980@example.com";
const ADMIN_PASSWORD = "StrongPassword123!";
const SCREENSHOT_DIR = path.resolve("migration-audit", "screenshots");

async function main() {
  await fs.mkdir(SCREENSHOT_DIR, { recursive: true });
  const api = await playwrightRequest.newContext({ baseURL: API });
  const loginResponse = await api.post("/auth/login", {
    form: { username: ADMIN_EMAIL, password: ADMIN_PASSWORD },
  });
  if (!loginResponse.ok()) throw new Error(`Admin login failed: ${loginResponse.status()}`);
  const { access_token: token } = await loginResponse.json();
  const [agentsResponse, queuesResponse] = await Promise.all([
    api.get("/assignments/agents", { headers: { Authorization: `Bearer ${token}` } }),
    api.get("/analytics/queues", { headers: { Authorization: `Bearer ${token}` } }),
  ]);
  const agents = await agentsResponse.json();
  const queuesPayload = await queuesResponse.json();
  const queues = queuesPayload.queues ?? [];

  const browser = await chromium.launch({ headless: true });
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  await context.addInitScript((value) => {
    window.localStorage.setItem("supportops.staff.session", value);
  }, token);
  const page = await context.newPage();
  const requests = [];
  const consoleErrors = [];
  page.on("response", (response) => {
    const request = response.request();
    const url = response.url();
    if (url.startsWith(API) || url.startsWith(FRONTEND)) {
      requests.push({ method: request.method(), url, status: response.status() });
    }
  });
  page.on("console", (message) => {
    if (message.type() === "error") consoleErrors.push(message.text());
  });

  await page.goto(`${FRONTEND}/dashboard/workforce`);
  await page.waitForLoadState("networkidle");
  await page.getByRole("heading", { name: "Workforce Capacity" }).waitFor({ timeout: 20_000 });
  await page.screenshot({ path: path.join(SCREENSHOT_DIR, "workforce-capacity-1440x900.png"), fullPage: true });

  await page.setViewportSize({ width: 1366, height: 768 });
  await page.goto(`${FRONTEND}/dashboard/workforce`);
  await page.waitForLoadState("networkidle");
  await page.screenshot({ path: path.join(SCREENSHOT_DIR, "workforce-capacity-1366x768.png"), fullPage: true });

  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto(`${FRONTEND}/dashboard/workforce`);
  await page.waitForLoadState("networkidle");
  const firstAgent = agents[0];
  const secondAgent = agents[1] ?? agents[0];
  const firstQueue = queues[0];
  const secondQueue = queues[1] ?? queues[0];
  const bodyText = await page.locator("body").innerText();
  const firstAgentVisible = firstAgent ? bodyText.includes(firstAgent.user_full_name) : false;
  const secondAgentVisible = secondAgent ? bodyText.includes(secondAgent.user_full_name) : false;
  const firstQueueVisible = firstQueue ? bodyText.includes(firstQueue.queue_name.replaceAll("_", " ").replace(/\b\w/g, (letter) => letter.toUpperCase())) || bodyText.includes(firstQueue.queue_name) : false;
  const secondQueueVisible = secondQueue ? bodyText.includes(secondQueue.queue_name.replaceAll("_", " ").replace(/\b\w/g, (letter) => letter.toUpperCase())) || bodyText.includes(secondQueue.queue_name) : false;
  const rawIdVisible = agents.slice(0, 5).some((agent) => bodyText.includes(agent.id) || bodyText.includes(agent.user_id));

  await page.getByRole("button", { name: /workforce detail/ }).first().click();
  await page.getByRole("dialog").waitFor({ timeout: 10_000 });
  await page.screenshot({ path: path.join(SCREENSHOT_DIR, "workforce-agent-detail-1440x900.png"), fullPage: true });
  await page.keyboard.press("Escape");

  const searchName = firstAgent?.user_full_name?.split(" ")[0] ?? "";
  if (searchName) {
    await page.getByPlaceholder("Name, role, or specialty").fill(searchName);
  }
  await page.screenshot({ path: path.join(SCREENSHOT_DIR, "workforce-filtered-state-1440x900.png"), fullPage: true });

  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(`${FRONTEND}/dashboard/workforce`);
  await page.waitForLoadState("networkidle");
  const mobileOverflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
  await page.screenshot({ path: path.join(SCREENSHOT_DIR, "workforce-mobile-390x844.png"), fullPage: true });

  await browser.close();
  await api.dispose();

  const required = [
    "workforce-capacity-1440x900.png",
    "workforce-capacity-1366x768.png",
    "workforce-agent-detail-1440x900.png",
    "workforce-filtered-state-1440x900.png",
    "workforce-mobile-390x844.png",
  ];
  const screenshots = {};
  for (const file of required) {
    const stat = await fs.stat(path.join(SCREENSHOT_DIR, file));
    screenshots[file] = { bytes: stat.size };
  }

  const legacyAgentsRequests = requests.filter((event) => new URL(event.url).pathname === "/agents").length;
  const failedRequests = requests.filter((event) => event.status >= 400 && !new URL(event.url).pathname.startsWith("/_next"));

  console.log(JSON.stringify({
    agentsEndpoint: { status: agentsResponse.status(), count: Array.isArray(agents) ? agents.length : null },
    queuesEndpoint: { status: queuesResponse.status(), count: queues.length },
    manualAgentComparison: [
      firstAgent ? { name: firstAgent.user_full_name, active: firstAgent.active_workload, max: firstAgent.max_active_assignments, visible: firstAgentVisible } : null,
      secondAgent ? { name: secondAgent.user_full_name, active: secondAgent.active_workload, max: secondAgent.max_active_assignments, visible: secondAgentVisible } : null,
    ].filter(Boolean),
    manualSpecialtyComparison: [
      firstQueue ? { name: firstQueue.queue_name, active: firstQueue.capacity_used, capacity: firstQueue.capacity_total, visible: firstQueueVisible } : null,
      secondQueue ? { name: secondQueue.queue_name, active: secondQueue.capacity_used, capacity: secondQueue.capacity_total, visible: secondQueueVisible } : null,
    ].filter(Boolean),
    legacyAgentsRequests,
    failedRequests,
    consoleErrors,
    rawIdVisible,
    mobileOverflow,
    screenshots,
  }, null, 2));
}

main().catch((error) => {
  console.error(error);
  process.exit(1);
});
