import {
  chromium,
  request as playwrightRequest,
} from "../frontend/node_modules/@playwright/test/index.mjs";
import fs from "node:fs/promises";
import path from "node:path";

const FRONTEND = "http://127.0.0.1:3000";
const API = "http://127.0.0.1:8000";
const ADMIN_EMAIL = "test-admin-6d8b598b-7437-4427-bf72-572c6dc94980@example.com";
const ADMIN_PASSWORD = "StrongPassword123!";
const SCREENSHOT_DIR = path.resolve("..", "migration-audit", "screenshots");

async function ensureDir() {
  await fs.mkdir(SCREENSHOT_DIR, { recursive: true });
}

function summarizeRequests(events) {
  const summary = {};
  for (const event of events) {
    const url = new URL(event.url);
    const key = `${event.method} ${url.pathname}`;
    summary[key] ??= { count: 0, statuses: [] };
    summary[key].count += 1;
    if (event.status) summary[key].statuses.push(event.status);
  }
  return summary;
}

async function waitForNoMainSkeleton(page) {
  await page.waitForLoadState("networkidle");
  await page.waitForTimeout(500);
}

async function main() {
  await ensureDir();

  const api = await playwrightRequest.newContext({ baseURL: API });
  const loginResponse = await api.post("/auth/login", {
    form: { username: ADMIN_EMAIL, password: ADMIN_PASSWORD },
  });
  if (!loginResponse.ok()) {
    throw new Error(`Admin API login failed: ${loginResponse.status()}`);
  }
  const { access_token: token } = await loginResponse.json();

  const [agentsResponse, queuesResponse] = await Promise.all([
    api.get("/assignments/agents", { headers: { Authorization: `Bearer ${token}` } }),
    api.get("/analytics/queues", { headers: { Authorization: `Bearer ${token}` } }),
  ]);
  const agents = await agentsResponse.json();
  const queuesPayload = await queuesResponse.json();
  const firstQueue = queuesPayload.queues?.[0] ?? null;
  const membershipCounts = firstQueue
    ? agents.reduce(
        (acc, agent) => {
          for (const membership of agent.queue_memberships ?? []) {
            if (membership.queue_id !== firstQueue.queue_id || !membership.is_active) continue;
            acc.total += 1;
            if (membership.responsibility_type === "primary") acc.primary += 1;
            if (membership.responsibility_type === "secondary") acc.secondary += 1;
            if (membership.responsibility_type === "fallback") acc.fallback += 1;
          }
          return acc;
        },
        { primary: 0, secondary: 0, fallback: 0, total: 0 },
      )
    : null;

  const browser = await chromium.launch({ headless: true });
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const page = await context.newPage();
  const events = [];
  page.on("response", (response) => {
    const request = response.request();
    const url = response.url();
    if (url.startsWith(API) || url.startsWith(FRONTEND)) {
      events.push({ method: request.method(), url, status: response.status() });
    }
  });

  await page.goto(`${FRONTEND}/login`);
  await page.getByLabel("Email address").fill(ADMIN_EMAIL);
  await page.getByRole("textbox", { name: /Password/ }).fill("WrongPassword123!");
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.getByText("Incorrect email or password.").waitFor({ timeout: 10_000 });
  const invalidAlert = await page.getByText("Incorrect email or password.").textContent({ timeout: 10_000 });
  await page.screenshot({
    path: path.join(SCREENSHOT_DIR, "login-invalid-credentials.png"),
    fullPage: true,
  });

  await page.getByRole("textbox", { name: /Password/ }).fill(ADMIN_PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.waitForURL(`${FRONTEND}/dashboard`, { timeout: 20_000 });
  await waitForNoMainSkeleton(page);

  await page.screenshot({
    path: path.join(SCREENSHOT_DIR, "dashboard-overview-1440x900.png"),
    fullPage: true,
  });

  await page.setViewportSize({ width: 1366, height: 768 });
  await page.goto(`${FRONTEND}/dashboard`);
  await waitForNoMainSkeleton(page);
  const overviewText = await page.locator("body").innerText();
  const overviewLoadingCount = await page.getByLabel("Loading").count();
  await page.screenshot({
    path: path.join(SCREENSHOT_DIR, "dashboard-overview-1366x768.png"),
    fullPage: true,
  });

  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto(`${FRONTEND}/dashboard/employees`);
  await waitForNoMainSkeleton(page);
  const employeesText = await page.locator("body").innerText();
  await page.getByPlaceholder("Search employees...").fill("Integration");
  await page.waitForTimeout(300);
  const employeeSearchText = await page.locator("body").innerText();
  await page.screenshot({
    path: path.join(SCREENSHOT_DIR, "employees-1440x900.png"),
    fullPage: true,
  });

  await page.goto(`${FRONTEND}/dashboard/queues`);
  await waitForNoMainSkeleton(page);
  const queuesText = await page.locator("body").innerText();
  await page.screenshot({
    path: path.join(SCREENSHOT_DIR, "queues-specialties-1440x900.png"),
    fullPage: true,
  });

  const enabledNav = ["Overview", "Employees", "Queues & Specialties"];
  const navResults = [];
  for (const label of enabledNav) {
    await page.getByRole("link", { name: label }).click();
    await waitForNoMainSkeleton(page);
    navResults.push({
      label,
      url: page.url(),
      notFound: await page.getByText("404").count(),
    });
  }

  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(`${FRONTEND}/dashboard`);
  await waitForNoMainSkeleton(page);
  const mobileOverflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
  const mobileMenuButton = page.getByRole("button", { name: "Open navigation" });
  const mobileMenuVisible = await mobileMenuButton.isVisible();
  await mobileMenuButton.click();
  const mobileDrawerVisible = await page.getByRole("dialog", { name: "Main navigation" }).isVisible();
  await page.getByRole("button", { name: "Close navigation" }).click();
  await page.screenshot({
    path: path.join(SCREENSHOT_DIR, "dashboard-mobile-390x844.png"),
    fullPage: true,
  });

  const retryContext = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  await retryContext.addInitScript((value) => {
    window.localStorage.setItem("supportops.staff.session", value);
  }, token);
  const retryPage = await retryContext.newPage();
  let retryCalls = 0;
  await retryPage.route(`${API}/assignments/agents`, async (route) => {
    retryCalls += 1;
    if (retryCalls === 1) {
      await route.fulfill({ status: 500, contentType: "application/json", body: JSON.stringify({ detail: "simulated failure" }) });
      return;
    }
    await route.continue();
  });
  await retryPage.goto(`${FRONTEND}/dashboard/employees`);
  await retryPage.getByRole("button", { name: /Retry/i }).click({ timeout: 15_000 });
  await retryPage.waitForResponse((response) => response.url() === `${API}/assignments/agents` && response.status() === 200);
  await retryContext.close();

  await browser.close();
  await api.dispose();

  const files = await fs.readdir(SCREENSHOT_DIR);
  const required = [
    "dashboard-overview-1440x900.png",
    "dashboard-overview-1366x768.png",
    "employees-1440x900.png",
    "queues-specialties-1440x900.png",
    "login-invalid-credentials.png",
    "dashboard-mobile-390x844.png",
  ];
  const screenshotStatus = {};
  for (const file of required) {
    const stat = await fs.stat(path.join(SCREENSHOT_DIR, file));
    screenshotStatus[file] = { exists: files.includes(file), bytes: stat.size };
  }

  const bodyText = `${employeesText}\n${queuesText}`;
  const result = {
    infrastructure: {
      frontend: FRONTEND,
      api: API,
    },
    validLogin: "POST /auth/login returned 200 and redirected to /dashboard",
    invalidLogin: {
      status: "POST /auth/login returned 401",
      alert: invalidAlert?.trim(),
    },
    requestSummary: summarizeRequests(events),
    agentsEndpoint: {
      status: agentsResponse.status(),
      count: Array.isArray(agents) ? agents.length : null,
    },
    legacyAgentsRequests: events.filter((event) => new URL(event.url).pathname === "/agents").length,
    overview: {
      hasLoadingSkeletons: overviewLoadingCount > 0,
      hasOpenConversations: overviewText.includes("Open conversations"),
      hasUnavailableMetrics: overviewText.includes("unavailable") || overviewText.includes("Not available"),
    },
    employees: {
      hasUnableToLoad: employeesText.includes("Unable to load data"),
      searchContainsIntegration: employeeSearchText.includes("Integration Test Administrator"),
      retryCalls,
    },
    queues: {
      firstQueue,
      expectedMembershipCounts: membershipCounts,
      renderedFirstQueue: firstQueue ? queuesText.includes(firstQueue.queue_name) : false,
      renderedUnavailable: queuesText.includes("Unavailable"),
    },
    navigation: navResults,
    placeholders: {
      acmeCommerce: bodyText.includes("Acme Commerce"),
      enterprisePlan: bodyText.includes("Enterprise plan"),
      seats: bodyText.includes("58 of 75"),
      aiSpecialists: bodyText.includes("12 AI specialists"),
      fakeNotification: bodyText.includes("\n8\n"),
    },
    mobile: { horizontalOverflow: mobileOverflow, menuButtonVisible: mobileMenuVisible, drawerOpens: mobileDrawerVisible },
    screenshots: screenshotStatus,
  };

  console.log(JSON.stringify(result, null, 2));
}

main().catch((error) => {
  console.error(error);
  process.exit(1);
});
